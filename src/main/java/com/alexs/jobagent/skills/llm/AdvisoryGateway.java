package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.service.ExtractionPolicy;
import com.alexs.jobagent.http.BoundedBodySubscriber;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpHeaders;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.time.Instant;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.TimeUnit;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** One bounded request. An ambiguous call remains charged against its reservation. */
@Component
public class AdvisoryGateway {
    private static final String API_VERSION="2026-10-21";
    private static final Duration TIMEOUT=Duration.ofSeconds(25);
    private static final long DEFAULT_RETRY_SECONDS=3600;
    private static final long MAX_RETRY_SECONDS=Duration.ofDays(7).toSeconds();
    private final JsonMapper json;
    private final HttpClient client;
    private final URI endpoint;

    @org.springframework.beans.factory.annotation.Autowired
    public AdvisoryGateway(JsonMapper json) {
        this(json,HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).followRedirects(HttpClient.Redirect.NEVER).build(),
            URI.create("https://api.anthropic.com/v1/messages"));
    }
    AdvisoryGateway(JsonMapper json,HttpClient client,URI endpoint) {this.json=json;this.client=client;this.endpoint=endpoint;}
    public record Prepared(byte[] bytes,long reservation,String configuration) {
        public Prepared {
            bytes=bytes.clone();
        }
        @Override public byte[] bytes(){return bytes.clone();}
        @Override public boolean equals(Object other) {
            if(this==other)return true;
            return other instanceof Prepared prepared&&reservation==prepared.reservation
                &&Objects.equals(configuration,prepared.configuration)&&Arrays.equals(bytes,prepared.bytes);
        }
        @Override public int hashCode() {
            int hash=Arrays.hashCode(bytes);
            hash=31*hash+Long.hashCode(reservation);
            return 31*hash+Objects.hashCode(configuration);
        }
        @Override public String toString(){return "Prepared[reservation="+reservation+"]";}
    }
    record RetryAfter(long delaySeconds,Instant notBefore) {}
    public record Result(String content,String reason,Long estimatedCost,Integer inputTokens,Integer outputTokens,String requestId,long latencyMillis,RetryAfter retryAfter) {
        boolean rateLimitRejected(){return "RATE_LIMIT_REJECTED".equals(reason)&&Long.valueOf(0).equals(estimatedCost);}
        boolean transientRejection(){return rateLimitRejected()&&retryAfter!=null;}
        boolean configurationFailure(){return "CONFIGURATION_FAILED".equals(reason);}
        boolean providerFailure(){return reason!=null&&!"INVALID_RESPONSE".equals(reason);}
        Result decodeFailure(String code){return new Result(null,code,estimatedCost,inputTokens,outputTokens,requestId,latencyMillis,null);}
    }

    public Prepared prepare(String source) {
        byte[] body=json.writeValueAsBytes(Map.of("model",AdvisoryConfiguration.MODEL,"system",AdvisoryConfiguration.PROMPT,
            "max_tokens",AdvisoryConfiguration.MAX_OUTPUT_TOKENS,"thinking",Map.of("type","disabled"),"service_tier","standard_only",
            "output_config",Map.of("effort","medium"),"messages",List.of(Map.of("role","user","content",AdvisoryContract.publicDescription(source)))));
        if(body.length>AdvisoryConfiguration.MAX_REQUEST_BYTES)throw new IllegalArgumentException("LLM_INPUT_BOUND");
        // Bound both the UTF-8 input token count and provider envelope overhead, at the reviewed high tier.
        long reservation=ExtractionPolicy.cost(AdvisoryConfiguration.MODEL,Math.addExact(body.length,4096),AdvisoryConfiguration.MAX_OUTPUT_TOKENS);
        return new Prepared(body,reservation,AdvisoryConfiguration.VERSION+":"+AdvisoryConfiguration.MODEL+":"+AdvisoryContract.sha(AdvisoryConfiguration.VERSION+API_VERSION+AdvisoryConfiguration.MODEL+AdvisoryConfiguration.PROMPT+"8192/medium/standard_only"));
    }
    public Result send(Prepared prepared,String key) {
        long start=System.nanoTime();
        var request=HttpRequest.newBuilder(endpoint).timeout(TIMEOUT).header("Content-Type","application/json")
            .header("x-api-key",key).header("anthropic-version",API_VERSION)
            .POST(HttpRequest.BodyPublishers.ofByteArray(prepared.bytes())).build();
        var future=client.sendAsync(request,ignored->new BoundedBodySubscriber(AdvisoryConfiguration.MAX_RESPONSE_BYTES,IllegalStateException::new));
        try {
            var response=future.get(TIMEOUT.toMillis(),TimeUnit.MILLISECONDS);
            if(response.statusCode()!=200)return rejected(response,start);
            JsonNode root=json.readTree(response.body());
            JsonNode usage=root.path("usage");
            int input=token(usage,"input_tokens",false),output=token(usage,"output_tokens",false);
            int cached=token(usage,"cache_read_input_tokens",true),created=token(usage,"cache_creation_input_tokens",true);
            long cost=estimatedCost(input,created,cached,output);
            String req=response.headers().firstValue("request-id").filter(v->v.matches("[A-Za-z0-9_-]{1,128}")).orElse(null);
            String content=null;String reason="INVALID_RESPONSE";
            if(AdvisoryConfiguration.MODEL.equals(root.path("model").asString())&&(!usage.has("service_tier")||"standard".equals(usage.path("service_tier").asString()))
                &&output<=AdvisoryConfiguration.MAX_OUTPUT_TOKENS&&"end_turn".equals(root.path("stop_reason").asString())
                &&root.path("content").isArray()&&root.path("content").size()==1&&"text".equals(root.path("content").get(0).path("type").asString())
                &&root.path("content").get(0).path("text").isString()) {
                content=root.path("content").get(0).path("text").asString();reason=null;
            }
            return new Result(content,reason,cost,Math.addExact(input,Math.addExact(cached,created)),output,req,elapsed(start),null);
        } catch(InterruptedException interrupted) {
            future.cancel(true);Thread.currentThread().interrupt();return failed("INTERRUPTED",start);
        } catch(Exception failure) {future.cancel(true);return failed("RESPONSE_UNCONFIRMED",start);}
    }
    /** A status alone is not evidence that a provider did not process a request. */
    private Result rejected(HttpResponse<byte[]> response,long start) {
        int status=response.statusCode();
        boolean configuration=java.util.Set.of(400,401,402,403,404,413,422).contains(status);
        if(!configuration&&status!=429)return failed("HTTP_UNCONFIRMED",start);
        boolean proven=false;
        try {
            JsonNode root=JsonMapper.builder().enable(tools.jackson.core.StreamReadFeature.STRICT_DUPLICATE_DETECTION)
                .enable(tools.jackson.databind.DeserializationFeature.FAIL_ON_TRAILING_TOKENS).build().readTree(response.body());
            JsonNode error=root.path("error");
            String type=error.path("type").asString();
            boolean envelope="error".equals(root.path("type").asString())&&error.isObject()&&switch(status) {
                case 400,422 -> "invalid_request_error".equals(type);
                case 401 -> "authentication_error".equals(type);
                case 402 -> "billing_error".equals(type);
                case 403 -> "permission_error".equals(type);
                case 404 -> "not_found_error".equals(type);
                case 413 -> "request_too_large".equals(type);
                case 429 -> "rate_limit_error".equals(type);
                default -> false;
            };
            if(status==429&&envelope&&"enforced_spend_limit_reached".equals(error.path("details").path("error_code").asString()))configuration=true;
            if(status==402||status==429) {
                envelope=envelope&&error.path("message").isString()&&!error.path("message").asString().isBlank()
                    &&(!error.hasNonNull("details")||error.path("details").isObject())
                    &&(!error.path("details").has("error_code")||error.path("details").path("error_code").isString());
            }
            proven=envelope&&!root.has("usage")&&!error.has("usage")&&!error.path("details").has("usage");
        }catch(RuntimeException malformed){/* Unconfirmed response retains its reservation. */}
        if(configuration)return new Result(null,"CONFIGURATION_FAILED",proven?0L:null,null,null,null,elapsed(start),null);
        if(proven)return new Result(null,"RATE_LIMIT_REJECTED",0L,null,null,null,elapsed(start),retryAfter(response.headers(),Instant.now()));
        return failed("HTTP_UNCONFIRMED",start);
    }

    /** Keep delayed retries within the existing work lifetime without shortening a provider delay. */
    private static RetryAfter retryAfter(HttpHeaders headers,Instant now) {
        if(headers.allValues("x-should-retry").stream().anyMatch(value->"false".equalsIgnoreCase(value.trim())))return null;
        var values=headers.allValues("retry-after");
        if(values.isEmpty())return new RetryAfter(DEFAULT_RETRY_SECONDS,null);
        long delay=0;
        Instant notBefore=null;
        for(String value:values) {
            String header=value.trim();
            if(header.matches("[0-9]+")) {
                try {
                    long seconds=Long.parseLong(header);
                    if(seconds>MAX_RETRY_SECONDS)return null;
                    delay=Math.max(delay,seconds);
                }catch(NumberFormatException excessive){return null;}
            } else {
                try {
                    Instant requested=ZonedDateTime.parse(header,DateTimeFormatter.RFC_1123_DATE_TIME).toInstant();
                    if(requested.isAfter(now.plusSeconds(MAX_RETRY_SECONDS)))return null;
                    if(notBefore==null||requested.isAfter(notBefore))notBefore=requested;
                }catch(DateTimeParseException malformed){delay=Math.max(delay,DEFAULT_RETRY_SECONDS);}
            }
        }
        return new RetryAfter(delay,notBefore);
    }
    // Reviewed standard/high input tiers. Cache creation uses the conservative maximum 2x input rate;
    // cache reads use 0.1x. One ceiling rounding after summing fractional micro-USD.
    static long estimatedCost(int input,int created,int cached,int output) {
        long inputRate=(long)input+created+cached<=100_000?10:50;
        long hundredths=(long)input*inputRate+(long)created*inputRate*2+(long)cached*inputRate/10+(long)output*inputRate*5;
        return (hundredths+99)/100;
    }
    private static int token(JsonNode usage,String field,boolean optional) {
        var value=usage.path(field);
        if(optional&&(value.isMissingNode()||value.isNull()))return 0;
        if(!value.isInt()||value.asInt()<0||value.asInt()>1_000_000)throw new IllegalArgumentException("LLM_USAGE_INVALID");
        return value.asInt();
    }
    private static Result failed(String reason,long start){return new Result(null,reason,null,null,null,null,elapsed(start),null);}
    private static long elapsed(long start){return TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-start);}
}
