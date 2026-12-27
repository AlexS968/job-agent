package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CompletableFuture;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class AdvisoryContractTest {
    private final JsonMapper json=new JsonMapper();
    private final AdvisoryContract contract=new AdvisoryContract();
    private String term(String name,String quote) {
        var value=json.createObjectNode().put("name",name).put("kind","TECHNOLOGY").put("quote",quote);value.putNull("cue");return value.toString();
    }
    private String extraction(String... groups){return "{\"complete\":true,\"groups\":["+String.join(",",groups)+"]}";}
    private String group(String operator,String... terms){return "{\"role\":\"QUALIFICATION\",\"importance\":\"REQUIRED\",\"operator\":\""+operator+"\",\"terms\":["+String.join(",",terms)+"]}";}
    @Test void requestContainsOnlySanitizedPublicContentAndBoundsReservation() {
        var gateway=new AdvisoryGateway(json);
        var request=gateway.prepare("Requirements:\nJava required\nContact: synthetic@example.invalid");
        var body=json.readTree(request.bytes());
        assertEquals(AdvisoryConfiguration.MODEL,body.path("model").asString());
        assertEquals("standard_only",body.path("service_tier").asString());
        assertEquals("disabled",body.at("/thinking/type").asString());
        assertFalse(new String(request.bytes(),StandardCharsets.UTF_8).contains("synthetic@example.invalid"));
        assertTrue(request.reservation()>0&&request.reservation()<=50000);
        assertThrows(IllegalArgumentException.class,()->gateway.prepare("X".repeat(25000)));
    }
    @Test @SuppressWarnings("unchecked") void oneHttpAttemptWithUsageAndFailClosedUnknownResult() {
        HttpClient client=mock(HttpClient.class);HttpResponse<byte[]> response=mock(HttpResponse.class);
        when(response.statusCode()).thenReturn(200);
        when(response.headers()).thenReturn(java.net.http.HttpHeaders.of(java.util.Map.of("request-id",java.util.List.of("req_test")),(a,b)->true));
        when(response.body()).thenReturn("""
            {"model":"claude-haiku-5-5","stop_reason":"end_turn","usage":{"input_tokens":20,"output_tokens":10,"service_tier":"standard"},"content":[{"type":"text","text":"{}"}]}
            """.getBytes(StandardCharsets.UTF_8));
        when(client.sendAsync(any(HttpRequest.class),any(HttpResponse.BodyHandler.class))).thenReturn(CompletableFuture.completedFuture(response));
        var gateway=new AdvisoryGateway(json,client,URI.create("https://example.invalid/v1/messages"));
        var result=gateway.send(gateway.prepare("Java required"),"synthetic-key");
        assertEquals("{}",result.content());assertEquals(7L,result.estimatedCost());assertEquals(20,result.inputTokens());
        var captured=ArgumentCaptor.forClass(HttpRequest.class);verify(client,times(1)).sendAsync(captured.capture(),any(HttpResponse.BodyHandler.class));
        assertEquals("synthetic-key",captured.getValue().headers().firstValue("x-api-key").orElseThrow());
        when(response.statusCode()).thenReturn(503);
        var failed=gateway.send(gateway.prepare("Java required"),"synthetic-key");
        assertNull(failed.estimatedCost());assertEquals("HTTP_UNCONFIRMED",failed.reason());verify(client,times(2)).sendAsync(any(HttpRequest.class),any(HttpResponse.BodyHandler.class));
    }
    @Test void verifiedTariffTierAndCeilingRounding() {
        assertEquals(1,AdvisoryGateway.estimatedCost(1,0,0,0));
        assertEquals(7,AdvisoryGateway.estimatedCost(20,0,0,10));
        assertEquals(10_000,AdvisoryGateway.estimatedCost(100_000,0,0,0));
        assertEquals(50_001,AdvisoryGateway.estimatedCost(100_001,0,0,0));
        assertEquals(12,AdvisoryGateway.estimatedCost(20,20,20,10));
    }
    @Test @SuppressWarnings("unchecked") void statusAloneCannotReleaseReservations() {
        var client=mock(HttpClient.class);HttpResponse<byte[]> response=mock(HttpResponse.class);
        when(client.sendAsync(any(HttpRequest.class),any(HttpResponse.BodyHandler.class))).thenReturn(CompletableFuture.completedFuture(response));
        var gateway=new AdvisoryGateway(json,client,URI.create("https://example.invalid/v1/messages"));var prepared=gateway.prepare("Java required");
        for(int code:new int[]{400,401,402,403,429,500,529}) {
            when(response.statusCode()).thenReturn(code);when(response.body()).thenReturn("{}".getBytes(StandardCharsets.UTF_8));
            var result=gateway.send(prepared,"synthetic-key");assertNull(result.estimatedCost());assertTrue(result.providerFailure());
            assertEquals(code<429,result.configurationFailure());
        }
        when(response.statusCode()).thenReturn(429);when(response.body()).thenReturn("{\"type\":\"error\",\"error\":{\"type\":\"rate_limit_error\",\"message\":\"synthetic\"}}".getBytes(StandardCharsets.UTF_8));
        when(response.headers()).thenReturn(java.net.http.HttpHeaders.of(java.util.Map.of(),(a,b)->true));
        assertTrue(gateway.send(prepared,"synthetic-key").transientRejection());
        for(var status:java.util.Map.of(400,"invalid_request_error",401,"authentication_error",403,"permission_error").entrySet()) {
            when(response.statusCode()).thenReturn(status.getKey());when(response.body()).thenReturn(("{\"type\":\"error\",\"error\":{\"type\":\""+status.getValue()+"\"}}").getBytes(StandardCharsets.UTF_8));
            var result=gateway.send(prepared,"synthetic-key");assertTrue(result.configurationFailure());assertEquals(0L,result.estimatedCost());
        }
        when(client.sendAsync(any(HttpRequest.class),any(HttpResponse.BodyHandler.class))).thenReturn(CompletableFuture.failedFuture(new java.net.http.HttpTimeoutException("synthetic")));
        assertNull(gateway.send(prepared,"synthetic-key").estimatedCost());
    }

    private static final String JAVA = "Java";
    private static final String SINGLE = "SINGLE";
    private static final String TEXT = "Java or Kotlin";
    private static final String KOTLIN = "Kotlin";

    private AdvisoryContract.Decoded decode(String content) {
        return contract.decode(content, new SourceDTO("1", "rev", TEXT));
    }

    @Test void discardedRootScalarsOnlyAddAnAnonymousCount() {
        var original = extraction(group(SINGLE, term(JAVA, TEXT)));
        var extras = """
            "privateKey":"privateValue","fraction":1.5,"flag":false,"empty":null,
            """;
        for (boolean complete : new boolean[]{true, false}) {
            var document = original.replace("true", Boolean.toString(complete));
            var decoded = decode("{" + extras + document.substring(1));
            assertEquals(complete, decoded.complete());
            assertEquals(0, decoded.rejectedGroups());
            assertEquals(decode(document).groups(), decoded.groups());
            assertEquals(java.util.List.of(new AdvisoryContract.Diagnostic(-1, null,
                "UNKNOWN_ROOT_FIELD", null, 4)), decoded.diagnostics());
            var stored = json.writeValueAsString(decoded);
            assertFalse(stored.contains("private"));
            assertEquals(decoded, json.readValue(stored, AdvisoryContract.Decoded.class));
        }
    }

    @Test void scalarToleranceDoesNotAdmitContainersDuplicatesOrTrailingContent() {
        var body = extraction(group(SINGLE, term(JAVA, TEXT))).substring(1);
        for (String prefix : java.util.List.of("{\"x\":{},", "{\"x\":[],", "{\"x\":0,\"x\":1,")) {
            assertThrows(AdvisoryContract.ContractFailure.class, () -> decode(prefix + body));
        }
        var valid = "{\"x\":1," + body;
        assertThrows(AdvisoryContract.ContractFailure.class, () -> decode(valid + " false"));
        assertThrows(AdvisoryContract.ContractFailure.class, () -> decode(valid.replace("complete", "missing")));
        assertThrows(AdvisoryContract.ContractFailure.class, () -> decode(valid.replace("groups", "missing")));
    }

    @Test void nestedExtraScalarsStillRejectTheirGroupOrTerm() {
        var child = term(JAVA, TEXT);
        var valid = group(SINGLE, child);
        var extra = "{\"extra\":true,";
        var value = decode(extraction(extra + valid.substring(1),
            group(SINGLE, extra + child.substring(1)), valid));
        assertFalse(value.complete());
        assertEquals(2, value.rejectedGroups());
        assertEquals(decode(extraction(valid)).groups(), value.groups());
        assertEquals(2, value.diagnostics().size());
        assertTrue(value.diagnostics().stream().allMatch(d -> "INVALID_FIELDS".equals(d.reason())));
    }

    @Test void rootWarningSurvivesDiagnosticSaturationWithoutChangingLossCounts() {
        var damaged = group("AND", term("Rust", TEXT), term("Scala", TEXT), term("Go", TEXT));
        var input = extraction(java.util.Collections.nCopies(64, damaged).toArray(String[]::new));
        var decoded = decode("{\"extra\":null," + input.substring(1));
        assertEquals(64, decoded.rejectedGroups());
        assertFalse(decoded.complete());
        assertEquals(128, decoded.diagnostics().size());
        assertEquals(new AdvisoryContract.Diagnostic(-1, null, "UNKNOWN_ROOT_FIELD", null, 1),
            decoded.diagnostics().getFirst());
    }

    @Test void strictDocumentAndCollectionBounds() {
        var valid = group(SINGLE, term(JAVA, TEXT));
        for (var raw : java.util.List.of("null", "{}", extraction(valid) + " {}",
                extraction(valid).replace("\"complete\":", "\"complete\":false,\"complete\":"),
                extraction(valid).replace("true", "1"), "x".repeat(256001),
                extraction(java.util.Collections.nCopies(65, valid).toArray(String[]::new)))) {
            assertThrows(AdvisoryContract.ContractFailure.class, () -> decode(raw));
        }
        var tooMany = group("AND", java.util.Collections.nCopies(17, term(JAVA, TEXT)).toArray(String[]::new));
        assertEquals(1, decode(extraction(tooMany, valid)).rejectedGroups());
        assertFalse(decode(extraction()).complete());
    }

    @Test void singleIsSplitWithoutInterpretingConnectorsAndSiblingsSurvive() {
        String group = group(SINGLE, term(JAVA, TEXT), term("Unsupported", TEXT), term(KOTLIN, TEXT))
            .replace("\"terms\"", "\"importanceQuote\":\"missing\",\"terms\"");
        var value = decode(extraction(group));
        assertFalse(value.complete());
        assertEquals(2, value.groups().size());
        for (var item : value.groups()) {
            assertEquals(SINGLE, item.operator());
            assertEquals(AdvisoryContract.UNSPECIFIED, item.importance());
            assertTrue(item.unresolved());
            assertNull(item.importanceQuote());
        }
        assertEquals(1, value.diagnostics().stream().filter(d -> d.reason().equals("SINGLE_SPLIT")).count());
        assertFalse(json.writeValueAsString(value.diagnostics()).contains("Unsupported"));
    }

    @Test void damagedChoicesStayUnresolved() {
        var value = decode(extraction(group("OR", term(JAVA, TEXT), term("Rust", TEXT))));
        var item = value.groups().getFirst();
        assertTrue(item.open());
        assertTrue(item.unresolved());
        assertFalse(value.complete());
        assertEquals(JAVA, item.terms().getFirst().name());
    }

    @Test void occurrenceIsDeduplicatedAcrossQuotesOnlyAtTheSameOffset() {
        String text = "Java preferred. Java required.";
        var value = contract.decode(extraction(group(SINGLE, term(JAVA, "Java preferred")),
            group(SINGLE, term(JAVA, "Java preferred.")), group(SINGLE, term(JAVA, "Java required"))),
            new SourceDTO("1", "rev", text));
        assertEquals(2, value.groups().size());
        assertEquals(1, value.rejectedGroups());
        assertEquals("DUPLICATE_TERM", value.diagnostics().getFirst().reason());
    }

    @Test void boundedDiagnosticsNeverEchoProviderFields() {
        var invalid = group("secret_operator", term(JAVA, TEXT));
        var privateTerm = group(SINGLE, term("secret_term", "secret_quote"));
        var result = decode(extraction(invalid, privateTerm, group(SINGLE, term(JAVA, TEXT))));
        assertEquals(2, result.rejectedGroups());
        assertEquals(1, result.groups().size());
        assertFalse(json.writeValueAsString(result.diagnostics()).contains("secret"));
        var bounded = decode(extraction(java.util.Collections.nCopies(64, privateTerm).toArray(String[]::new)));
        assertEquals(64, bounded.diagnostics().size());
        assertEquals(63, bounded.diagnostics().getLast().groupIndex());
    }

    @Test void damagedOpenSingleKeepsBothSurvivorsInOneUnresolvedChoice() {
        String list = group(SINGLE, term(JAVA, TEXT), term("Fabrication", TEXT), term(KOTLIN, TEXT))
            .replace("\"terms\"", "\"openAlternative\":true,\"terms\"");
        var result = decode(extraction(list));
        assertEquals(1, result.groups().size());
        var choice = result.groups().getFirst();
        assertTrue(choice.open());
        assertTrue(choice.unresolved());
        assertEquals("OR", choice.operator());
        assertEquals(2, choice.terms().size());
        assertEquals(AdvisoryContract.UNSPECIFIED, choice.importance());
        assertEquals(1, result.diagnostics().stream().filter(d -> d.reason().equals("OPEN_SINGLE_NORMALIZED")).count());
        assertFalse(result.complete());
    }
}
