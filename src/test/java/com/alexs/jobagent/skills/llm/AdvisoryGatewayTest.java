package com.alexs.jobagent.skills.llm;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpHeaders;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class AdvisoryGatewayTest {
    static final String BILLING="""
        {"type":"error","error":{"type":"billing_error","message":"synthetic billing rejection"}}
        """;
    static final String RATE_LIMIT="""
        {"type":"error","error":{"type":"rate_limit_error","message":"synthetic rate limit"}}
        """;
    static final String SPEND_LIMIT="""
        {"type":"error","error":{"type":"rate_limit_error","message":"synthetic spending limit","details":{"error_code":"enforced_spend_limit_reached"}}}
        """;

    @SuppressWarnings("unchecked")
    static AdvisoryGateway.Result reject(JsonMapper json,int status,String body,Map<String,List<String>> headers) {
        var client=mock(HttpClient.class);
        HttpResponse<byte[]> response=mock(HttpResponse.class);
        when(response.statusCode()).thenReturn(status);
        when(response.body()).thenReturn(body.getBytes(StandardCharsets.UTF_8));
        when(response.headers()).thenReturn(HttpHeaders.of(headers,(name,value)->true));
        when(client.sendAsync(any(HttpRequest.class),any(HttpResponse.BodyHandler.class))).thenReturn(CompletableFuture.completedFuture(response));
        var gateway=new AdvisoryGateway(json,client,URI.create("https://example.invalid/v1/messages"));
        var result=gateway.send(gateway.prepare("Java required"),"synthetic-key");
        verify(client).sendAsync(any(HttpRequest.class),any(HttpResponse.BodyHandler.class));
        return result;
    }

    private final JsonMapper json=new JsonMapper();
    @Test void confirmedBillingPausesAndReleasesOnlyWithoutUsage() {
        var confirmed=reject(json,402,BILLING,Map.of());
        assertTrue(confirmed.configurationFailure());assertEquals(0L,confirmed.estimatedCost());assertNull(confirmed.retryAfter());
        for(String body:List.of("{}", "not-json", BILLING+"{}", BILLING.replace("billing_error","authentication_error"),
                BILLING.replace(",\"message\":\"synthetic billing rejection\"",""),
                BILLING.replace("\"type\":\"error\"","\"type\":\"error\",\"usage\":null"))) {
            var ambiguous=reject(json,402,body,Map.of());
            assertTrue(ambiguous.configurationFailure());assertNull(ambiguous.estimatedCost());assertNull(ambiguous.retryAfter());
        }
    }
    @Test void spendingLimitPausesRegardlessOfRetryHeaders() {
        var result=reject(json,429,SPEND_LIMIT,Map.of("retry-after",List.of("30"),"x-should-retry",List.of("true")));
        assertTrue(result.configurationFailure());assertEquals(0L,result.estimatedCost());assertFalse(result.transientRejection());
        var ambiguous=reject(json,429,SPEND_LIMIT.replace("\"type\":\"error\"","\"type\":\"error\",\"usage\":{}"),Map.of());
        assertTrue(ambiguous.configurationFailure());assertNull(ambiguous.estimatedCost());assertNull(ambiguous.retryAfter());
        var incomplete=reject(json,429,SPEND_LIMIT.replace(",\"message\":\"synthetic spending limit\"",""),Map.of());
        assertTrue(incomplete.configurationFailure());assertNull(incomplete.estimatedCost());assertNull(incomplete.retryAfter());
    }
    @Test void temporaryRateLimitHasBoundedRetryAndExplicitVeto() {
        var ordinary=reject(json,429,RATE_LIMIT,Map.of());
        assertTrue(ordinary.transientRejection());assertEquals(0L,ordinary.estimatedCost());assertEquals(3600,ordinary.retryAfter().delaySeconds());
        var forbidden=reject(json,429,RATE_LIMIT,Map.of("x-should-retry",List.of("false"),"retry-after",List.of("7200")));
        assertTrue(forbidden.rateLimitRejected());assertFalse(forbidden.transientRejection());assertEquals(0L,forbidden.estimatedCost());assertFalse(forbidden.configurationFailure());
        var malformed=reject(json,429,"{}",Map.of("retry-after",List.of("3")));
        assertNull(malformed.estimatedCost());assertNull(malformed.retryAfter());
    }
    @Test void retryAfterHonorsSecondsDatesFallbackAndExcessiveDelays() {
        for(long seconds:new long[]{0,30,7200}) {
            var result=reject(json,429,RATE_LIMIT,Map.of("retry-after",List.of(Long.toString(seconds))));
            assertTrue(result.transientRejection());assertEquals(seconds,result.retryAfter().delaySeconds());
        }
        Instant requested=Instant.now().plusSeconds(7200).truncatedTo(ChronoUnit.SECONDS);
        String date=DateTimeFormatter.RFC_1123_DATE_TIME.format(requested.atZone(ZoneOffset.UTC));
        var dated=reject(json,429,RATE_LIMIT,Map.of("retry-after",List.of(date)));
        assertEquals(requested,dated.retryAfter().notBefore());
        for(String value:List.of("later","-1","1.5")) {
            var result=reject(json,429,RATE_LIMIT,Map.of("retry-after",List.of(value)));
            assertTrue(result.transientRejection());assertEquals(3600,result.retryAfter().delaySeconds());
        }
        var multiple=reject(json,429,RATE_LIMIT,Map.of("retry-after",List.of("later","7200",date)));
        assertEquals(7200,multiple.retryAfter().delaySeconds());assertEquals(requested,multiple.retryAfter().notBefore());
        for(String value:List.of("604801","9999999999999999999999999999",DateTimeFormatter.RFC_1123_DATE_TIME.format(requested.plusSeconds(604800).atZone(ZoneOffset.UTC)))) {
            var result=reject(json,429,RATE_LIMIT,Map.of("retry-after",List.of(value)));
            assertTrue(result.rateLimitRejected());assertFalse(result.transientRejection());assertEquals(0L,result.estimatedCost());
        }
    }
}
