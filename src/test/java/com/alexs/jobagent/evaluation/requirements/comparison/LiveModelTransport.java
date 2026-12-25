package com.alexs.jobagent.evaluation.requirements.comparison;

import com.alexs.jobagent.evaluation.requirements.service.RequirementsPolicy;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.math.BigDecimal;
import java.net.*;
import java.net.http.*;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.Flow;
import java.util.function.Supplier;
import tools.jackson.databind.JsonNode;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.*;

/** Evaluation-only transports. The sole live entry point is the explicitly authorized synthetic smoke. */
final class LiveModelTransport implements ReplayTransport {
    static final URI ANTHROPIC = URI.create("https://api.anthropic.com/v1/messages");
    static final URI OLLAMA = URI.create("http://localhost:11434/api/chat");
    static final String API_VERSION = "2026-10-21";
    static final int INPUT_LIMIT = 8192, OUTPUT_LIMIT = 4096, CONTEXT = 16384, TIMEOUT = 300_000;
    static final BigDecimal SMOKE_CEILING = new BigDecimal("0.05");
    // Reserve even at the higher long-context rates, although this request is below 100k tokens.
    static final BigDecimal RESERVED = cost(INPUT_LIMIT, OUTPUT_LIMIT, "0.50", "2.50");
    static final int METADATA_LIMIT = 1_000_000;
    record HttpResult(int status, byte[] body) {}
    @FunctionalInterface interface Exchange { HttpResult send(HttpRequest request, int limit) throws IOException, InterruptedException; }
    record Receipt(Integer httpStatus, int responseBytes, String transportCode, Long latencyMillis,
                   Long inputTokens, Long outputTokens, BigDecimal estimatedUsd) {}
    record LocalModel(String digest, String quantisation, int nativeContext, Integer modelContext, String runtimeVersion) {}
    record RunningModel(String digest, Integer context) {}
    static final class TransportFailure extends IOException {
        final String code;
        TransportFailure(String code) { super(code); this.code = code; }
    }
    private final Pin pin;
    private final Exchange exchange;
    private final Supplier<String> key;
    private boolean attempted;
    private Receipt receipt;
    private byte[] rawResponse;

    LiveModelTransport(Pin pin, Exchange exchange, Supplier<String> key) {
        this.pin = pin; this.exchange = exchange; this.key = key;
        if (pin.retries()!=0 || pin.maxInputTokens()>EvaluationSizing.STANDARD_INPUT_LIMIT || pin.outputTokens()>EvaluationSizing.OUTPUT || pin.timeoutMillis()!=TIMEOUT
            || pin.provider()==Provider.ANTHROPIC && pin.reservedUsdPerAttempt().compareTo(estimate(pin.maxInputTokens(),pin.outputTokens()))<0
            || pin.provider()==Provider.OLLAMA && (pin.context()==null || (long)pin.maxInputTokens()+pin.outputTokens()>pin.context() || pin.reservedUsdPerAttempt().signum()!=0
                || pin.localDigest()==null || !pin.localDigest().matches("[a-f0-9]{64}") || !"Q4_K_M".equals(pin.quantisation()))) {
            throw new IllegalArgumentException("LIVE_PIN_INVALID");
        }
    }
    static Pin cloudPin() { return new Pin(Provider.ANTHROPIC,"claude-haiku-5-5",null,null,null,false,"medium",API_VERSION,null,null,OUTPUT_LIMIT,TIMEOUT,0,INPUT_LIMIT,RESERVED); }
    static Pin localPin(LocalModel model) { return new Pin(Provider.OLLAMA,"qwen3:14b",model.digest(),model.quantisation(),CONTEXT,false,null,model.runtimeVersion(),0d,7L,OUTPUT_LIMIT,TIMEOUT,0,INPUT_LIMIT,BigDecimal.ZERO); }
    Receipt receipt() { return receipt; }
    byte[] rawResponse() { return rawResponse == null ? null : rawResponse.clone(); }

    @Override public synchronized Reply exchange(Request request) {
        if (attempted) return new Reply(Failure.BUDGET,null,Usage.unavailable(),null);
        attempted = true;
        long start = System.nanoTime(); Integer status = null; int size = 0;
        try {
            if (request.provider()!=pin.provider() || !request.model().equals(pin.model()) || request.timeoutMillis()!=pin.timeoutMillis()) throw new TransportFailure("REQUEST_MISMATCH");
            var parsed = JSON.readTree(request.body());
            String text = parsed.path("messages").get(parsed.path("messages").size()-1).path("content").asText();
            // Validate the shared request body, including exact prompt and model controls, before obtaining credentials.
            if (!request.equals(ModelProtocol.request(pin,text)) || text.isBlank() ||
                (long)text.getBytes(StandardCharsets.UTF_8).length + PROMPT.getBytes(StandardCharsets.UTF_8).length + EvaluationSizing.OVERHEAD > pin.maxInputTokens()) throw new TransportFailure("REQUEST_MISMATCH");
            // Bind the pricing tier without changing the model prompt, messages or extraction settings.
            String wireBody=request.body();
            if(pin.provider()==Provider.ANTHROPIC) {
                ((tools.jackson.databind.node.ObjectNode)parsed).put("service_tier","standard_only");
                wireBody=JSON.writeValueAsString(parsed);
            }
            var builder = HttpRequest.newBuilder(pin.provider()==Provider.ANTHROPIC?ANTHROPIC:OLLAMA)
                .timeout(Duration.ofMillis(pin.timeoutMillis())).header("Content-Type","application/json")
                .header("Accept","application/json").POST(HttpRequest.BodyPublishers.ofString(wireBody, StandardCharsets.UTF_8));
            String secret = null;
            if (pin.provider()==Provider.ANTHROPIC) {
                secret = key.get();
                if (secret==null || !secret.matches("[!-~]{16,8192}")) throw new TransportFailure("KEYCHAIN_UNAVAILABLE");
                builder.header("x-api-key",secret).header("anthropic-version",API_VERSION);
            }
            var response = exchange.send(builder.build(), RequirementsPolicy.MAX_OUTPUT_BYTES);
            status = response.status(); size = response.body().length;
            if (size>RequirementsPolicy.MAX_OUTPUT_BYTES) throw new TransportFailure("RESPONSE_LIMIT");
            if (status!=200) return failed(Failure.TRANSPORT,"HTTP_STATUS",status,size,start);
            String body = decodeUtf8(response.body());
            if (secret!=null && body.contains(secret)) throw new TransportFailure("SENSITIVE_RESPONSE");
            rawResponse = response.body().clone();
            var envelope = JSON.readTree(body);
            if (!pin.model().equals(envelope.path("model").asText())) throw new TransportFailure("MODEL_IDENTITY");
            var usage = pin.provider()==Provider.ANTHROPIC?envelope.path("usage"):envelope;
            long input = tokens(usage,pin.provider()==Provider.ANTHROPIC?"input_tokens":"prompt_eval_count");
            long output = tokens(usage,pin.provider()==Provider.ANTHROPIC?"output_tokens":"eval_count");
            if (pin.provider()==Provider.ANTHROPIC && usage.has("service_tier") && !"standard".equals(usage.path("service_tier").asText()))
                throw new TransportFailure("UNEXPECTED_SERVICE_TIER");
            if (pin.provider()==Provider.ANTHROPIC && (optionalTokens(usage,"cache_creation_input_tokens")!=0 || optionalTokens(usage,"cache_read_input_tokens")!=0))
                throw new TransportFailure("UNEXPECTED_CACHE_USAGE");
            BigDecimal estimate = pin.provider()==Provider.ANTHROPIC?estimate(input,output):BigDecimal.ZERO;
            boolean exhausted=pin.provider()==Provider.ANTHROPIC?"max_tokens".equals(envelope.path("stop_reason").asText()):"length".equals(envelope.path("done_reason").asText());
            Failure failure = input>pin.maxInputTokens()?Failure.INPUT_LIMIT:output>pin.outputTokens()||exhausted?Failure.OUTPUT_LIMIT:estimate.compareTo(pin.reservedUsdPerAttempt())>0?Failure.LIMIT:Failure.NONE;
            long elapsed = elapsed(start);
            receipt = new Receipt(status,size,failure==Failure.NONE?"OK":failure.name(),elapsed,input,output,estimate);
            // An estimate is deliberately kept separate from billed actualUsd.
            return new Reply(failure,body,new Usage(input,output,null),elapsed);
        } catch (HttpTimeoutException failure) { return failed(Failure.TIMEOUT,"TIMEOUT",status,size,start); }
        catch (TransportFailure failure) {
            return failed(failure.code.equals("RESPONSE_LIMIT")?Failure.LIMIT:Failure.TRANSPORT,failure.code,status,size,start);
        } catch (InterruptedException failure) { Thread.currentThread().interrupt(); return failed(Failure.TRANSPORT,"INTERRUPTED",status,size,start); }
        catch (java.nio.charset.CharacterCodingException failure) { return failed(Failure.MALFORMED,"INVALID_UTF8",status,size,start); }
        catch (IOException failure) { return failed(Failure.TRANSPORT,"IO",status,size,start); }
        catch (RuntimeException failure) { return failed(Failure.MALFORMED,"INVALID_RESPONSE_OR_CREDENTIAL",status,size,start); }
    }
    private Reply failed(Failure failure,String code,Integer status,int size,long start) {
        long elapsed=elapsed(start); receipt=new Receipt(status,size,code,elapsed,null,null,null);
        return new Reply(failure,null,Usage.unavailable(),elapsed);
    }
    private static long elapsed(long start) { return TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-start); }
    private static long tokens(JsonNode value,String name) throws TransportFailure {
        var token=value.path(name);
        if (!token.isIntegralNumber() || !token.canConvertToLong() || token.asLong()<0) throw new TransportFailure("USAGE_MISSING_OR_INVALID");
        return token.asLong();
    }
    private static long optionalTokens(JsonNode value,String name) throws TransportFailure { return value.has(name) && !value.path(name).isNull()?tokens(value,name):0; }
    static BigDecimal estimate(long input,long output) {
        return input<=100_000?cost(input,output,"0.10","0.50"):cost(input,output,"0.50","2.50");
    }
    private static BigDecimal cost(long input,long output,String in,String out) {
        return BigDecimal.valueOf(input).multiply(new BigDecimal(in)).add(BigDecimal.valueOf(output).multiply(new BigDecimal(out))).movePointLeft(6);
    }
    private static String decodeUtf8(byte[] bytes) throws IOException {
        return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
    }
    static String keychainKey() {
        Process process=null;
        try {
            process=new ProcessBuilder("/usr/bin/security","find-generic-password","-s","job-agent-local","-a",System.getProperty("user.name"),"-w")
                .redirectError(ProcessBuilder.Redirect.DISCARD).start();
            process.getOutputStream().close();
            if (!process.waitFor(15,TimeUnit.SECONDS) || process.exitValue()!=0) return null;
            try(var stream=process.getInputStream()) {
                byte[] bytes=stream.readNBytes(8194);
                try { return bytes.length>8193?null:decodeUtf8(bytes).strip(); }
                finally {Arrays.fill(bytes,(byte)0);}
            }
        } catch (IOException failure) { return null; }
        catch (InterruptedException failure) { Thread.currentThread().interrupt(); return null; }
        finally { if(process!=null && process.isAlive())process.destroyForcibly(); }
    }
    static Exchange http() {
        if (Boolean.getBoolean("jdk.httpclient.enableAllMethodRetry") || System.getProperty("jdk.httpclient.HttpClient.log")!=null) throw new IllegalStateException("LIVE_HTTP_CONFIGURATION_UNSAFE");
        // No system proxy, redirect or authentication handler, and no application retry.
        var client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).followRedirects(HttpClient.Redirect.NEVER)
            .proxy(new ProxySelector() {
                @Override public List<Proxy> select(URI uri) {
                    return List.of(Proxy.NO_PROXY);
                }
                @Override public void connectFailed(URI uri, SocketAddress address, IOException failure) {
                    // Direct connections only. There is no proxy pool to update or retry.
                }
            })
            .version(HttpClient.Version.HTTP_1_1).build();
        return (request,limit)->{
            var future=client.sendAsync(request,ignored->new LimitedBody(limit));
            try {
                var result=future.get(request.timeout().orElseThrow().toMillis(),TimeUnit.MILLISECONDS);
                return new HttpResult(result.statusCode(),result.body());
            } catch (TimeoutException failure) { future.cancel(true); throw new HttpTimeoutException("TIMEOUT"); }
            catch (InterruptedException failure) { future.cancel(true); throw failure; }
            catch (ExecutionException failure) {
                Throwable cause=failure.getCause();
                for (Throwable nested=cause;nested!=null;nested=nested.getCause()) {
                    if (nested instanceof TransportFailure limitFailure) throw limitFailure;
                    if (nested instanceof HttpTimeoutException timeout) throw timeout;
                }
                throw new IOException("HTTP_IO");
            }
        };
    }
    static final class LimitedBody implements HttpResponse.BodySubscriber<byte[]> {
        private final int limit; private final ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        private final CompletableFuture<byte[]> body=new CompletableFuture<>(); private Flow.Subscription subscription;
        LimitedBody(int limit){this.limit=limit;}
        public CompletionStage<byte[]> getBody(){return body;}
        public void onSubscribe(Flow.Subscription value){subscription=value;value.request(1);}
        public void onNext(List<ByteBuffer> buffers){
            for(var buffer:buffers){
                if(buffer.remaining()>limit-bytes.size()){subscription.cancel();body.completeExceptionally(new TransportFailure("RESPONSE_LIMIT"));return;}
                byte[] chunk=new byte[buffer.remaining()];buffer.get(chunk);bytes.writeBytes(chunk);
            }
            subscription.request(1);
        }
        public void onError(Throwable error){body.completeExceptionally(error);}
        public void onComplete(){body.complete(bytes.toByteArray());}
    }
    static LocalModel inspectLocal(Exchange exchange) throws IOException, InterruptedException {
        var version=metadata(exchange,"/api/version",null); var tags=metadata(exchange,"/api/tags",null);
        var models=tags.path("models"); if(!models.isArray())throw new TransportFailure("OLLAMA_METADATA");
        var matches=new ArrayList<JsonNode>();for(var model:models)if("qwen3:14b".equals(model.path("name").asText()))matches.add(model);
        if(matches.size()!=1)throw new TransportFailure("OLLAMA_MODEL_MISSING_OR_AMBIGUOUS");
        var installed=matches.getFirst(); String digest=installed.path("digest").asText(); String quant=installed.path("details").path("quantization_level").asText();
        if(!digest.matches("[a-f0-9]{64}") || !"Q4_K_M".equals(quant) || remote(installed))throw new TransportFailure("OLLAMA_MODEL_IDENTITY");
        var show=metadata(exchange,"/api/show",JSON.writeValueAsString(Map.of("model","qwen3:14b")));
        var info=show.path("model_info"); long nativeContext=tokens(info,"qwen3.context_length");
        if(remote(show) || !"Q4_K_M".equals(show.path("details").path("quantization_level").asText()) || !"qwen3".equals(info.path("general.architecture").asText()) || nativeContext<CONTEXT || nativeContext>Integer.MAX_VALUE)
            throw new TransportFailure("OLLAMA_MODEL_DETAILS");
        Integer modelContext=null;
        for(String line:show.path("parameters").asText("").split("\\R"))if(line.strip().startsWith("num_ctx")){
            var parts=line.strip().split("\\s+"); if(parts.length!=2 || modelContext!=null)throw new TransportFailure("OLLAMA_CONTEXT_SETTING");
            try{modelContext=Integer.valueOf(parts[1]);}catch(NumberFormatException failure){throw new TransportFailure("OLLAMA_CONTEXT_SETTING");}
        }
        String runtime=version.path("version").asText(); if(!runtime.matches("[0-9]+\\.[0-9]+\\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?"))throw new TransportFailure("OLLAMA_VERSION");
        return new LocalModel(digest,quant,(int)nativeContext,modelContext,runtime);
    }
    static RunningModel inspectRunning(Exchange exchange,LocalModel expected) throws IOException,InterruptedException {
        return inspectRunning(exchange,expected,CONTEXT);
    }
    static RunningModel inspectRunning(Exchange exchange,LocalModel expected,int expectedContext) throws IOException,InterruptedException {
        var models=metadata(exchange,"/api/ps",null).path("models"); if(!models.isArray())throw new TransportFailure("OLLAMA_RUNNING_METADATA");
        for(var model:models)if("qwen3:14b".equals(model.path("name").asText())) {
            String digest=model.path("digest").asText();if(!expected.digest().equals(digest))throw new TransportFailure("OLLAMA_DIGEST_CHANGED");
            Integer context=model.path("context_length").isIntegralNumber()?model.path("context_length").asInt():null;
            if(context!=null && context!=expectedContext)throw new TransportFailure("OLLAMA_CONTEXT_MISMATCH");
            return new RunningModel(digest,context);
        }
        throw new TransportFailure("OLLAMA_RUNNING_MODEL_MISSING");
    }
    private static boolean remote(JsonNode model){return !model.path("remote_model").asText("").isBlank()||!model.path("remote_host").asText("").isBlank();}
    private static JsonNode metadata(Exchange exchange,String path,String body) throws IOException,InterruptedException {
        var request=HttpRequest.newBuilder(URI.create("http://localhost:11434"+path)).timeout(Duration.ofSeconds(10)).header("Accept","application/json");
        if(body!=null)request.header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(body));else request.GET();
        var result=exchange.send(request.build(),METADATA_LIMIT);
        if(result.status()!=200 || result.body().length>METADATA_LIMIT)throw new TransportFailure("OLLAMA_METADATA_HTTP");
        try {return JSON.readTree(decodeUtf8(result.body()));} catch(RuntimeException failure){throw new TransportFailure("OLLAMA_METADATA_JSON");}
    }
}
