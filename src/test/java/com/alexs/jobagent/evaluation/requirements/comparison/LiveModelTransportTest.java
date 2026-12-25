package com.alexs.jobagent.evaluation.requirements.comparison;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import java.io.IOException;
import java.math.BigDecimal;
import java.net.http.*;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Supplier;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.node.ObjectNode;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.*;
import static com.alexs.jobagent.evaluation.requirements.comparison.LiveModelTransport.*;
import static org.junit.jupiter.api.Assertions.*;

class LiveModelTransportTest {
    private static final String FAKE_KEY="synthetic-test-key-not-a-credential";
    private static final String DIGEST="a".repeat(64);
    private static final String CONTENT="""
      {"status":"COMPLETE","groups":[{"kind":"TECHNOLOGY","name":"C++","evidence":"C++ required","section":null,
      "strengthEvidence":"required","strength":"REQUIRED","role":"REQUIREMENT","constraints":[],"complete":true}]}
      """;
    @TempDir Path temp;
    private static HttpResult reply(int status,String body){return new HttpResult(status,body.getBytes(StandardCharsets.UTF_8));}
    private static String envelope(Provider provider,String content){
        var root=(ObjectNode)JSON.readTree(ModelComparisonRunner.wrap(provider,content));
        root.put("model",provider==Provider.ANTHROPIC?"claude-haiku-5-5":"qwen3:14b");
        if(provider==Provider.ANTHROPIC)root.putObject("usage").put("input_tokens",1800).put("output_tokens",100).put("cache_creation_input_tokens",0).put("cache_read_input_tokens",0);
        else root.put("prompt_eval_count",1800).put("eval_count",100);
        return JSON.writeValueAsString(root);
    }
    private static LocalModel model(){return new LocalModel(DIGEST,"Q4_K_M",40960,null,"0.13.5");}
    private static String body(HttpRequest request){
        var result=new CompletableFuture<String>(); var bytes=new java.io.ByteArrayOutputStream();
        request.bodyPublisher().orElseThrow().subscribe(new Flow.Subscriber<ByteBuffer>(){
            public void onSubscribe(Flow.Subscription subscription){subscription.request(Long.MAX_VALUE);}
            public void onNext(ByteBuffer buffer){byte[] data=new byte[buffer.remaining()];buffer.get(data);bytes.writeBytes(data);}
            public void onError(Throwable error){result.completeExceptionally(error);}
            public void onComplete(){result.complete(bytes.toString(StandardCharsets.UTF_8));}
        });
        return result.join();
    }
    private static Supplier<String> forbiddenKey(){return ()->{fail("Ollama must never read credentials");return null;};}
    private static final SourceDTO SAMPLE = new SourceDTO("private-id", "private-revision", "C++ required");

    @Test void equivalentRequestsExcludePrivateIdentifiers() {
        for (var provider : Provider.values()) {
            var pin = provider == Provider.ANTHROPIC ? cloudPin() : localPin(model());
            var request = ModelProtocol.request(pin, SAMPLE.text());
            var body = JSON.readTree(request.body());
            assertFalse(request.body().contains(SAMPLE.sourceItem()));
            assertFalse(request.body().contains(SAMPLE.revision()));
            if (provider == Provider.ANTHROPIC) {
                assertEquals(PROMPT, body.path("system").asText());
                assertEquals("disabled", body.at("/thinking/type").asText());
                assertEquals("medium", body.at("/output_config/effort").asText());
            } else {
                assertEquals(PROMPT, body.at("/messages/0/content").asText());
                assertFalse(body.path("think").asBoolean());
                assertEquals(CONTEXT, body.at("/options/num_ctx").asInt());
                assertEquals(0d, body.at("/options/temperature").asDouble());
                assertEquals(7, body.at("/options/seed").asInt());
            }
        }
    }

    private static void assertProviderRequest(Provider provider, HttpRequest request) {
        assertEquals("POST", request.method());
        assertEquals(TIMEOUT, request.timeout().orElseThrow().toMillis());
        assertEquals(provider == Provider.ANTHROPIC ? ANTHROPIC : OLLAMA, request.uri());
        if (provider == Provider.ANTHROPIC) {
            assertEquals("standard_only", JSON.readTree(body(request)).path("service_tier").asText());
            assertEquals(FAKE_KEY, request.headers().firstValue("x-api-key").orElseThrow());
            assertEquals(API_VERSION, request.headers().firstValue("anthropic-version").orElseThrow());
        } else {
            assertTrue(request.headers().firstValue("x-api-key").isEmpty());
        }
    }

    @Test void fixedEndpointsAndUsageWithNoPaidRetry() {
        for (var provider : Provider.values()) {
            boolean cloud = provider == Provider.ANTHROPIC;
            var pin = cloud ? cloudPin() : localPin(model());
            var calls = new AtomicInteger();
            var transport = new LiveModelTransport(pin, (request, limit) -> {
                calls.incrementAndGet();
                assertProviderRequest(provider, request);
                return reply(200, envelope(provider, CONTENT));
            }, cloud ? () -> FAKE_KEY : forbiddenKey());
            var request = ModelProtocol.request(pin, SAMPLE.text());
            var budget = new Budget(1, INPUT_LIMIT + OUTPUT_LIMIT, cloud ? SMOKE_CEILING : BigDecimal.ZERO);
            var trial = ModelProtocol.run(pin, budget, transport, SAMPLE, 1);
            assertEquals(Failure.NONE, trial.failure());
            assertEquals(1800L, trial.attempts().getFirst().usage().inputTokens());
            assertNull(trial.attempts().getFirst().usage().actualUsd());
            var estimated = cloud ? new BigDecimal("0.00023") : BigDecimal.ZERO;
            assertEquals(0, transport.receipt().estimatedUsd().compareTo(estimated));
            assertEquals(Failure.BUDGET, transport.exchange(request).failure());
            assertEquals(1, calls.get());
        }
        assertTrue(RESERVED.compareTo(SMOKE_CEILING) < 0);
        assertEquals(0, RESERVED.compareTo(new BigDecimal("0.014336")));
    }

    @Test void safeFailuresDoNotRetryOrPersistErrorBody(){
        var pin=cloudPin();var request=ModelProtocol.request(pin,"C++ required");
        for(int status:new int[]{302,400,401,429,500,529}){
            var transport=new LiveModelTransport(pin,(r,n)->reply(status,"error "+FAKE_KEY),()->FAKE_KEY);
            assertEquals(Failure.TRANSPORT,transport.exchange(request).failure());assertEquals(status,transport.receipt().httpStatus());assertNull(transport.rawResponse());
            assertFalse(JSON.writeValueAsString(transport.receipt()).contains(FAKE_KEY));assertEquals(Failure.BUDGET,transport.exchange(request).failure());
        }
    }

    @Test void transportAndCredentialFailuresStaySanitized() {
        var pin = cloudPin();
        var request = ModelProtocol.request(pin, "C++ required");
        var timeout=new LiveModelTransport(pin,(r,n)->{throw new HttpTimeoutException("secret "+FAKE_KEY);},()->FAKE_KEY);
        assertEquals(Failure.TIMEOUT,timeout.exchange(request).failure());assertEquals("TIMEOUT",timeout.receipt().transportCode());
        var missing=new LiveModelTransport(pin,(r,n)->{fail("no key, no HTTP");return null;},()->null);
        assertEquals(Failure.TRANSPORT,missing.exchange(request).failure());assertEquals("KEYCHAIN_UNAVAILABLE",missing.receipt().transportCode());
        var sensitive=new LiveModelTransport(pin,(r,n)->reply(200,FAKE_KEY),()->FAKE_KEY);
        assertEquals(Failure.TRANSPORT,sensitive.exchange(request).failure());assertNull(sensitive.rawResponse());
    }

    @Test void malformedAndOversizedResponsesRemainDistinct() {
        var pin = cloudPin();
        var request = ModelProtocol.request(pin, "C++ required");
        var malformed=new LiveModelTransport(pin,(r,n)->reply(200,"{"),()->FAKE_KEY);
        assertEquals(Failure.MALFORMED,malformed.exchange(request).failure());assertNotNull(malformed.rawResponse());
        var tooLarge=new LiveModelTransport(pin,(r,n)->new HttpResult(200,new byte[n+1]),()->FAKE_KEY);
        assertEquals(Failure.LIMIT,tooLarge.exchange(request).failure());assertNull(tooLarge.rawResponse());
        var excess=(ObjectNode)JSON.readTree(envelope(Provider.ANTHROPIC,CONTENT));((ObjectNode)excess.path("usage")).put("output_tokens",OUTPUT_LIMIT+1);
        var limit=new LiveModelTransport(pin,(r,n)->reply(200,JSON.writeValueAsString(excess)),()->FAKE_KEY);
        assertEquals(Failure.OUTPUT_LIMIT,limit.exchange(request).failure());assertEquals(OUTPUT_LIMIT+1L,limit.receipt().outputTokens());
    }
    @Test void streamingBodyBoundCancelsBeforeBufferGrowth(){
        var body=new LimitedBody(4);var cancelled=new boolean[1];
        var demand = new AtomicInteger();
        body.onSubscribe(new Flow.Subscription() {
            @Override public void request(long n) {
                demand.addAndGet(Math.toIntExact(n));
            }
            @Override public void cancel() {
                cancelled[0] = true;
            }
        });
        body.onNext(List.of(ByteBuffer.wrap(new byte[3])));body.onNext(List.of(ByteBuffer.wrap(new byte[2])));
        assertEquals(2, demand.get());
        var completion = body.getBody().toCompletableFuture();
        var error = assertThrows(CompletionException.class, completion::join);
        assertTrue(cancelled[0]);assertEquals("RESPONSE_LIMIT",((TransportFailure)error.getCause()).code);
    }
    private static HttpResult metadata(String path){
        return switch(path){
            case "/api/version" -> reply(200,"{\"version\":\"0.13.5\"}");
            case "/api/tags" -> reply(200,"{\"models\":[{\"name\":\"qwen3:14b\",\"digest\":\""+DIGEST+"\",\"details\":{\"quantization_level\":\"Q4_K_M\"}}]}");
            case "/api/show" -> reply(200,"{\"details\":{\"quantization_level\":\"Q4_K_M\"},\"model_info\":{\"general.architecture\":\"qwen3\",\"qwen3.context_length\":40960},\"parameters\":\"num_ctx 4096\"}");
            case "/api/ps" -> reply(200,"{\"models\":[{\"name\":\"qwen3:14b\",\"digest\":\""+DIGEST+"\",\"context_length\":16384}]}");
            default -> throw new AssertionError("Unexpected endpoint");
        };
    }
    @Test void validatesInstalledDigestQuantisationAndObservedContext() throws Exception {
        Exchange metadata=(request,limit)->{assertEquals("localhost",request.uri().getHost());assertTrue(request.headers().firstValue("x-api-key").isEmpty());return metadata(request.uri().getPath());};
        var installed=inspectLocal(metadata);assertEquals(DIGEST,installed.digest());assertEquals(40960,installed.nativeContext());assertEquals(4096,installed.modelContext());assertEquals(CONTEXT,inspectRunning(metadata,installed).context());
        Exchange wrong=(request,limit)->request.uri().getPath().equals("/api/tags")?reply(200,"{\"models\":[]}"):metadata(request.uri().getPath());
        assertEquals("OLLAMA_MODEL_MISSING_OR_AMBIGUOUS",assertThrows(TransportFailure.class,()->inspectLocal(wrong)).code);
        Exchange changed=(request,limit)->reply(200,new String(metadata("/api/ps").body(),StandardCharsets.UTF_8).replace(DIGEST,"b".repeat(64)));
        assertEquals("OLLAMA_DIGEST_CHANGED",assertThrows(TransportFailure.class,()->inspectRunning(changed,installed)).code);
    }
    @Test void completeSyntheticSmokeUsesRealPipelineWithMockedHttpAndCreateOnlyEvidence() throws Exception {
        var local=new AtomicInteger();var cloud=new AtomicInteger();
        Exchange exchange=(request,limit)->{
            if(request.uri().equals(ANTHROPIC)){cloud.incrementAndGet();return reply(200,envelope(Provider.ANTHROPIC,CONTENT));}
            if(request.uri().equals(OLLAMA)){local.incrementAndGet();return reply(200,envelope(Provider.OLLAMA,CONTENT));}
            return metadata(request.uri().getPath());
        };
        var directory=Files.createDirectory(temp.resolve("smoke"),PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
        var root = Path.of(".").toAbsolutePath();
        var report = LiveModelSmoke.run(root, directory, exchange, () -> FAKE_KEY);
        assertTrue(report.passed());assertEquals(1,local.get());assertEquals(1,cloud.get());
        for(var result:report.results()){
            assertEquals(SkillsReplay.Decision.EXCLUDE,result.evaluation().visibility());assertEquals("NONE",result.evaluation().outcome());assertEquals(0,result.evaluation().quoteIssues().total());
            assertEquals(1L,result.evaluation().raw().counts().get("requiredCorrect"));
            assertNotNull(result.transport().latencyMillis());assertNotNull(result.transport().estimatedUsd());
        }
        var evidence=Files.readString(directory.resolve("smoke-report.json"));assertFalse(evidence.contains(FAKE_KEY));
        assertEquals(PosixFilePermissions.fromString("rw-------"),Files.getPosixFilePermissions(directory.resolve("anthropic-response.json")));
        assertThrows(IOException.class,() -> LiveModelSmoke.run(root, directory, exchange, () -> FAKE_KEY));
        assertEquals(1,local.get());assertEquals(1,cloud.get());
    }
    @Test void malformedQuoteIsRecordedThroughUnchangedDecoder() throws Exception {
        Exchange exchange=(request,limit)->{
            if(request.uri().equals(ANTHROPIC))return reply(200,envelope(Provider.ANTHROPIC,CONTENT.replace("C++ required","C++ invented")));
            if(request.uri().equals(OLLAMA))return reply(200,envelope(Provider.OLLAMA,CONTENT));return metadata(request.uri().getPath());
        };
        var directory=Files.createDirectory(temp.resolve("negative"),PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
        var report=LiveModelSmoke.run(Path.of(".").toAbsolutePath(),directory,exchange,()->FAKE_KEY);
        assertFalse(report.passed());var cloud=report.results().getLast();assertEquals("VALIDATION_FAILED",cloud.status());assertEquals("QUOTE",cloud.evaluation().outcome());assertEquals(1,cloud.evaluation().quoteIssues().absent());
        assertEquals(200,cloud.transport().httpStatus());assertNotNull(cloud.transport().estimatedUsd());
    }
}
