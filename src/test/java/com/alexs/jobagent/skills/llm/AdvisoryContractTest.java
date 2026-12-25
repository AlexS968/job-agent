package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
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
    private final com.alexs.jobagent.evaluation.requirements.model.SkillDictionary dictionary=new SkillDictionaryConfiguration().reviewedSkillDictionary();
    private String term(String name,String quote) {
        var value=json.createObjectNode().put("name",name).put("kind","TECHNOLOGY").put("quote",quote);value.putNull("cue");return value.toString();
    }
    private String extraction(String... groups){return "{\"complete\":true,\"groups\":["+String.join(",",groups)+"]}";}
    private String group(String operator,String... terms){return "{\"operator\":\""+operator+"\",\"terms\":["+String.join(",",terms)+"]}";}
    @Test void exactQuotesPartialGroupsAndAlternativeIntegrity() {
        var source=new SourceDTO("1","rev","Requirements:\nJava or C++17 required\nDocker preferred\nContact: synthetic@example.invalid");
        var result=contract.decode(extraction(group("OR",term("Java","Java or C++17 required"),term("C++17","Java or C++17 required")),
            group("SINGLE",term("Docker","Docker preferred")),group("SINGLE",term("Java","Java")),group("SINGLE",term("invented","invented required"))),source,dictionary);
        assertFalse(result.complete());assertEquals(2,result.rejectedGroups());assertEquals(2,result.groups().size());
        assertEquals("OR",result.groups().getFirst().operator());
        assertEquals("Requirements:",result.groups().getFirst().terms().getFirst().section().text());
        assertEquals(source.text().indexOf("Docker"),result.groups().getLast().terms().getFirst().evidence().start());
        assertFalse(AdvisoryContract.publicDescription(source.text()).contains("synthetic@example.invalid"));
        assertEquals(source.text().length(),AdvisoryContract.publicDescription(source.text()).length());
    }
    @Test void rejectsMissingOrBranchMalformedJsonAndDuplicateKeys() {
        var source=new SourceDTO("1","rev","Java or C++ or Go required");
        assertTrue(contract.decode(extraction(group("OR",term("Java","Java or C++"),term("C++","Java or C++"))),source,dictionary).groups().isEmpty());
        assertThrows(RuntimeException.class,()->contract.decode("{\"complete\":true,\"complete\":false,\"groups\":[]}",source,dictionary));
        assertThrows(RuntimeException.class,()->contract.decode(extraction()+"{}",source,dictionary));
    }
    @Test void requestContainsOnlySanitizedPublicContentAndBoundsReservation() {
        var gateway=new AdvisoryGateway(json);
        var request=gateway.prepare("Requirements:\nJava required\nContact: synthetic@example.invalid");
        var body=json.readTree(request.bytes());
        assertEquals(AdvisoryContract.MODEL,body.path("model").asString());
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
    @Test void independentProseAndVersionedAlternativesRemainUsable() {
        var source=new SourceDTO("1","rev","Strong Java 17 skills. Kafka or RabbitMQ is a plus. Go oder Rust sind erwünscht. JavaScript oder TypeScript erforderlich.");
        var decoded=contract.decode(extraction(group("SINGLE",term("Java 17","Strong Java 17 skills")),
            group("OR",term("Kafka","Kafka or RabbitMQ is a plus"),term("RabbitMQ","Kafka or RabbitMQ is a plus")),
            group("OR",term("Go","Go oder Rust sind erwünscht"),term("Rust","Go oder Rust sind erwünscht")),
            group("SINGLE",term("JavaScript","JavaScript")),group("SINGLE",term("TypeScript","TypeScript"))),source,dictionary);
        assertEquals(4,decoded.groups().size());assertEquals(0,decoded.rejectedGroups());
        assertTrue(decoded.complete());
        assertEquals("OR",decoded.groups().getLast().operator());
        assertEquals(java.util.List.of("JavaScript","TypeScript"),
            decoded.groups().getLast().terms().stream().map(AdvisoryContract.Term::name).toList());
        assertTrue(decoded.groups().getFirst().terms().getFirst().constraints().stream().anyMatch(c->c.kind().name().equals("VERSION")));
        assertEquals(java.util.List.of("OR_RECONSTRUCTED"),decoded.diagnostics().stream().map(AdvisoryContract.Diagnostic::reason).toList());
    }
    @Test void incompleteAlternativeAndInvalidQuotesAndKindsAreDiagnosedWithoutText() {
        var source=new SourceDTO("1","rev","Java or C++ or Go required. Docker preferred.");
        var wrongKind=term("Docker","Docker preferred").replace("TECHNOLOGY","PRIVATE_VALUE");
        var decoded=contract.decode(extraction(group("OR",term("Java","Java or C++"),term("C++","Java or C++")),
            group("SINGLE",term("invented","private quote")),group("SINGLE",wrongKind),group("SINGLE",term("Docker","Docker preferred"))),source,dictionary);
        assertEquals(1,decoded.groups().size());assertEquals(java.util.List.of("INCOMPLETE_ALTERNATIVE","QUOTE_NOT_EXACT","KIND_INVALID"),decoded.diagnostics().stream().map(AdvisoryContract.Diagnostic::reason).toList());
        assertFalse(json.writeValueAsString(decoded.diagnostics()).contains("private"));
        var repeated=java.util.Collections.nCopies(64,group("SINGLE",term("invented","private quote")));
        assertEquals(64,contract.decode(extraction(repeated.toArray(String[]::new)),source,dictionary).diagnostics().size());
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

    @Test void embeddedVersionsPreservePrefixBoundariesAndOffsets() {
        for(var item:java.util.Map.of("C++14","14","c++17+","17+","Java 17","17","Java v17","17",
                "Java VERSION 17.0.2+","17.0.2+","Java  version17","17").entrySet()) {
            var version=AdvisoryContract.embeddedVersion(item.getKey());
            assertNotNull(version,item.getKey());assertEquals(item.getValue(),version.text());
            assertEquals(item.getValue(),item.getKey().substring(version.start(),version.end()));
            assertEquals(item.getKey().length(),version.end());
        }
        for(String name:java.util.List.of("Java17","C#17","C++1234","prefix C++17","Java 1.2.3.4","Java 1234",
                "Java 17x","Java version","Java v17 extra","Java\t17","Java 17\n","17")) {
            assertNull(AdvisoryContract.embeddedVersion(name),name);
        }
        var source=new SourceDTO("1","rev","C++17 required\nJava version 21.0.2+ preferred");
        var decoded=contract.decode(extraction(group("SINGLE",term("C++17","C++17 required")),
            group("SINGLE",term("Java version 21.0.2+","Java version 21.0.2+ preferred"))),source,dictionary);
        assertTrue(decoded.complete());
        for(var leaf:decoded.groups().stream().flatMap(g->g.terms().stream()).toList()) {
            var version=leaf.constraints().stream().filter(c->c.kind()==com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.ConstraintKind.VERSION).findFirst().orElseThrow().evidence();
            assertEquals(version.text(),source.text().substring(version.start(),version.end()));
        }
    }
    @Test void versionSuffixScanningIsBoundedForLongNearMisses() {
        String spaces=" ".repeat(100_000);
        assertTimeout(java.time.Duration.ofSeconds(2),()->{
            assertNull(AdvisoryContract.embeddedVersion("Java"+spaces+"version x"));
            assertNull(AdvisoryContract.embeddedVersion("Java"+spaces+"123456"));
            var version=AdvisoryContract.embeddedVersion("Java"+spaces+"v17.2+");
            assertNotNull(version);assertEquals("17.2+",version.text());assertEquals(100_005,version.start());
        });
    }
    @Test void rejectsInvalidRootAndIndependentMalformedGroupsWithoutLosingValidEvidence() {
        var source=new SourceDTO("1","rev","Requirements:\r\nJava required required. Docker preferred. C++ required.\nContact: synthetic@example.invalid");
        for(String invalid:java.util.List.of("{}","[]","{\"complete\":\"true\",\"groups\":[]}","{\"complete\":true,\"groups\":{}}",
                "x".repeat(AdvisoryContract.MAX_RESPONSE_BYTES+1),extraction(java.util.Collections.nCopies(65,group("SINGLE",term("Docker","Docker preferred"))).toArray(String[]::new)))) {
            assertThrows(RuntimeException.class,()->contract.decode(invalid,source,dictionary));
        }
        assertFalse(contract.decode(extraction(),source,dictionary).complete());
        assertFalse(contract.decode(extraction(group("SINGLE",term("Docker","Docker preferred"))).replace("true","false"),source,dictionary).complete());
        var repeatedCue=term("Java","Java required required").replace("\"cue\":null","\"cue\":\"required\"");
        var wrongCue=term("Docker","Docker preferred").replace("\"cue\":null","\"cue\":\"missing\"");
        var invalidName=term(" Docker","Docker preferred");
        var badKind=term("Docker","Docker preferred").replace("TECHNOLOGY","UNKNOWN");
        var contact=term("synthetic","Contact: synthetic@example.invalid");
        var decoded=contract.decode(extraction(group("SINGLE",repeatedCue),group("SINGLE",wrongCue),group("SINGLE",invalidName),
            group("SINGLE",badKind),group("SINGLE",contact),group("SINGLE",term("C++","C++ required"))),source,dictionary);
        assertEquals(3,decoded.groups().size());assertFalse(decoded.complete());
        assertEquals(3,decoded.rejectedGroups());
        assertNull(decoded.groups().get(0).terms().getFirst().strengthEvidence());
        assertNull(decoded.groups().get(1).terms().getFirst().strengthEvidence());
        assertEquals(java.util.List.of("WARNING_CUE_DROPPED","WARNING_CUE_DROPPED","NAME_INVALID","KIND_INVALID","QUOTE_MASKED"),decoded.diagnostics().stream().map(AdvisoryContract.Diagnostic::reason).toList());
    }

    @Test void sourceOffsetsKeepRecoveredSpellingAndVersionEvidence() {
        String text="📌 Spring–Boot 17 required";
        var source=new SourceDTO("1","rev",text);
        var decoded=contract.decode(extraction(group("SINGLE",term("Spring Boot",text))),source,dictionary);
        assertTrue(decoded.complete());
        var recovered=decoded.groups().getFirst().terms().getFirst();
        assertEquals("Spring–Boot",recovered.name());
        assertEquals("17",recovered.constraints().getFirst().evidence().text());
        assertEquals(text.indexOf("17"),recovered.constraints().getFirst().evidence().start());
        assertEquals("TERM_RECOVERED_DASH",decoded.diagnostics().getFirst().reason());
        assertEquals(0,decoded.rejectedGroups());
    }

    @Test void reconstructionCannotReuseAnExistingAlternativeOrCrossARejectedGroup() {
        String text="Java or Kotlin required";
        var source=new SourceDTO("1","rev",text);
        var java=term("Java",text);
        var kotlin=term("Kotlin",text);
        var left=group("SINGLE",java);
        var right=group("SINGLE",kotlin);
        var reused=contract.decode(extraction(left,right,group("OR",java,kotlin)),source,dictionary);
        assertEquals(1,reused.groups().size());
        assertEquals(2,reused.rejectedGroups());
        assertEquals("OR",reused.groups().getFirst().operator());
        var interrupted=contract.decode(extraction(left,"{}",right),source,dictionary);
        assertTrue(interrupted.groups().isEmpty());
        assertEquals(3,interrupted.rejectedGroups());
        var partial=contract.decode(extraction(left,right).replace("true","false"),source,dictionary);
        assertFalse(partial.complete());
        assertEquals(0,partial.rejectedGroups());
        assertEquals("OR_RECONSTRUCTED",partial.diagnostics().getFirst().reason());
        assertEquals(2,partial.diagnostics().getFirst().termCount());
    }

    @Test void preciseShapeDiagnosticsAndEmptyExtraction() {
        var source=new SourceDTO("1","rev","Java required. Docker preferred.");
        var decoded=contract.decode(extraction("null","{}","{\"operator\":1,\"terms\":[]}",
            group("X",term("Java","Java required")),group("SINGLE"),group("SINGLE","{}"),
            group("SINGLE",term("Java","Java required").replace("\"cue\":null","\"cue\":null,\"unexpected\":true")),
            group("SINGLE",term("Java","Java required").replace("\"cue\":null","\"cue\":1"))),source,dictionary);
        assertFalse(decoded.complete());assertTrue(decoded.groups().isEmpty());assertEquals(8,decoded.rejectedGroups());
        assertEquals(java.util.List.of("GROUP_NOT_OBJECT","GROUP_FIELD_MISSING","GROUP_VALUE_TYPE","GROUP_OPERATOR_INVALID","GROUP_CARDINALITY",
            "TERM_FIELD_MISSING","TERM_FIELD_UNKNOWN","TERM_VALUE_TYPE"),decoded.diagnostics().stream().map(AdvisoryContract.Diagnostic::reason).toList());
        assertEquals("DOCUMENT_JSON_INVALID",assertThrows(AdvisoryContract.ContractFailure.class,()->contract.decode("{",source,dictionary)).reason);
        assertEquals("DOCUMENT_FIELD_UNKNOWN",assertThrows(AdvisoryContract.ContractFailure.class,()->contract.decode("{\"complete\":true,\"groups\":[],\"extra\":1}",source,dictionary)).reason);
    }
    @Test void ambiguousQuotesAndOverlargeConstraintLeafAreRejectedPrecisely() {
        String longQuote="Java required "+"basic ".repeat(10);var source=new SourceDTO("1","rev","Docker preferred. Docker preferred. "+longQuote);
        var decoded=contract.decode(extraction(group("SINGLE",term("Docker","Docker preferred")),group("SINGLE",term("Java",longQuote))),source,dictionary);
        assertTrue(decoded.groups().isEmpty());assertEquals(java.util.List.of("QUOTE_AMBIGUOUS","VALIDATION_INVALID_LEAF"),decoded.diagnostics().stream().map(AdvisoryContract.Diagnostic::reason).toList());
    }

    private AdvisoryContract.Decoded alternatives(String text,String operator,String... names) {
        return contract.decode(extraction(group(operator,java.util.Arrays.stream(names).map(name->term(name,text)).toArray(String[]::new))),
            new SourceDTO("1","rev",text),dictionary);
    }
    private void assertAcceptedAlternative(String text,String... names) {
        var decoded=alternatives(text,"OR",names);
        assertTrue(decoded.complete(),decoded.diagnostics().toString());
        assertEquals(java.util.List.of(names),decoded.groups().getFirst().terms().stream().map(AdvisoryContract.Term::name).toList());
    }
    private void assertRejectedAlternative(String text,String operator,String reason,String... names) {
        var decoded=alternatives(text,operator,names);
        assertTrue(decoded.groups().isEmpty());assertEquals(reason,decoded.diagnostics().getFirst().reason());
    }
    @Test void slashAndGermanAlternativesCannotBecomeIndependentRequirements() {
        assertRejectedAlternative("Java/Kotlin required","SINGLE","SPLIT_ALTERNATIVE","Java");
        assertRejectedAlternative("Java/Kotlin required","AND","SPLIT_ALTERNATIVE","Java","Kotlin");
        assertAcceptedAlternative("Java/Kotlin required","Java","Kotlin");
        assertRejectedAlternative("Java bzw. Kotlin erforderlich","SINGLE","SPLIT_ALTERNATIVE","Java");
        assertAcceptedAlternative("Java bzw. Kotlin erforderlich","Java","Kotlin");
        assertAcceptedAlternative("Java beziehungsweise Kotlin erforderlich","Java","Kotlin");
        assertAcceptedAlternative("AWS/GCP/Azure","AWS","GCP","Azure");
        assertRejectedAlternative("AWS/GCP/Azure","SINGLE","SPLIT_ALTERNATIVE","AWS");
        assertRejectedAlternative("AWS/GCP/Azure","OR","INCOMPLETE_ALTERNATIVE","AWS","Azure");
        assertRejectedAlternative("AWS/GCP/Azure","OR","INCOMPLETE_ALTERNATIVE","GCP","Azure");
    }
    @Test void serialAlternativesRequireEveryBranchAndMixedConjunctionRemainsUnsupported() {
        assertAcceptedAlternative("Java, Kotlin or Scala required","Java","Kotlin","Scala");
        assertAcceptedAlternative("Java, Kotlin, or Scala","Java","Kotlin","Scala");
        assertRejectedAlternative("Java, Kotlin or Scala required","SINGLE","SPLIT_ALTERNATIVE","Java");
        assertRejectedAlternative("Java, Kotlin or Scala required","OR","INCOMPLETE_ALTERNATIVE","Java","Scala");
        assertRejectedAlternative("Java, Kotlin or Scala required","OR","INCOMPLETE_ALTERNATIVE","Kotlin","Scala");
        assertRejectedAlternative("Java and Kotlin or Scala","OR","CONNECTOR_SCOPE","Java","Kotlin","Scala");
        assertRejectedAlternative("Java and Kotlin or Scala","OR","CONNECTOR_SCOPE","Kotlin","Scala");
        assertRejectedAlternative("Java and Kotlin or Scala","SINGLE","SPLIT_ALTERNATIVE","Java");
        assertRejectedAlternative("Java and Kotlin or Scala","AND","SPLIT_ALTERNATIVE","Kotlin","Scala");
    }
    @Test void slashWithinAnExactSkillNameRemainsValid() {
        for(String name:java.util.List.of("CI/CD","TCP/IP","UI/UX")) {
            var decoded=alternatives(name+" required","SINGLE",name);
            assertTrue(decoded.complete(),decoded.diagnostics().toString());
        }
        assertRejectedAlternative("TCP/IP required","SINGLE","SPLIT_ALTERNATIVE","TCP");
        assertAcceptedAlternative("CI/CD or TCP/IP required","CI/CD","TCP/IP");
        assertTrue(alternatives("UI/UX experience","SINGLE","UI/UX").complete());
    }
    @Test void exactWholeNameWinsAndShortLetterNamesRequireCase() {
        var go=alternatives("Go developers who like to go fast","SINGLE","Go");
        assertTrue(go.complete());assertEquals("Go",go.groups().getFirst().terms().getFirst().name());
        assertRejectedAlternative("ready to go","SINGLE","TERM_NOT_IN_QUOTE","Go");
        assertRejectedAlternative("Go and Go developers","SINGLE","TERM_AMBIGUOUS","Go");
        var folded=alternatives("Kubernetes required","SINGLE","kubernetes");
        assertTrue(folded.complete());assertEquals("Kubernetes",folded.groups().getFirst().terms().getFirst().name());
    }
    @Test void diagnosticsCarryOnlyBoundedSafePositionsAndOperators() {
        var source=new SourceDTO("1","rev","Java required. Docker preferred.");
        var decoded=contract.decode(extraction(group("SINGLE",term("Java","Java required")),
            group("AND",term("Java","Java required"),term("secret_rejected_name","secret_rejected_quote")),
            group("secret_invalid_operator",term("Java","Java required")),group("OR",term("Java","Java required")),
            group("SINGLE",term("Docker","Docker preferred"))),source,dictionary);
        assertEquals(2,decoded.groups().size());assertEquals(3,decoded.rejectedGroups());
        var specific=decoded.diagnostics().get(0);assertEquals(1,specific.groupIndex());assertEquals(1,specific.termIndex());
        assertEquals("QUOTE_NOT_EXACT",specific.reason());assertEquals("AND",specific.operator());assertEquals(2,specific.termCount());
        var operator=decoded.diagnostics().get(1);assertEquals(2,operator.groupIndex());assertNull(operator.operator());assertNull(operator.termIndex());
        assertEquals("GROUP_OPERATOR_INVALID",operator.reason());assertEquals(1,operator.termCount());
        var cardinality=decoded.diagnostics().get(2);assertEquals(3,cardinality.groupIndex());assertNull(cardinality.termIndex());
        assertEquals("OR",cardinality.operator());assertEquals(1,cardinality.termCount());assertEquals("GROUP_CARDINALITY",cardinality.reason());
        String safe=json.writeValueAsString(decoded.diagnostics());assertFalse(safe.contains("secret_"));assertFalse(safe.contains("Java required"));
        var invalid=java.util.Collections.nCopies(64,group("SINGLE",term("secret_rejected_name","secret_rejected_quote")));
        var bounded=contract.decode(extraction(invalid.toArray(String[]::new)),source,dictionary);
        assertEquals(64,bounded.diagnostics().size());assertEquals(63,bounded.diagnostics().getLast().groupIndex());
        assertTrue(bounded.diagnostics().stream().allMatch(d->Integer.valueOf(0).equals(d.termIndex())&&"SINGLE".equals(d.operator())));
    }
}
