package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import com.alexs.jobagent.skills.service.SkillScoreRefresh;
import java.time.Clock;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class AdvisoryComparisonTest {
    private final JsonMapper json=new JsonMapper();
    private final SkillDictionary dictionary=new SkillDictionaryConfiguration().reviewedSkillDictionary();
    private final JdbcTemplate jdbc=mock(JdbcTemplate.class);
    private final AdvisoryComparison comparison=new AdvisoryComparison(new SkillScoreRefresh(jdbc,json,dictionary,Clock.systemUTC()),json);

    private String id(String name){return dictionary.resolve(name).orElseThrow().value().toString();}
    private JsonNode level(int level){return json.createObjectNode().put("level",level);}
    private JsonNode term(String name,String kind,String quote){
        return json.createObjectNode().put("name",name).put("kind",kind).put("quote",quote).putNull("cue");
    }
    private JsonNode project(String text,String operator,List<JsonNode> terms,Map<String,JsonNode> owner){
        var root=json.createObjectNode().put("complete",true);var group=root.putArray("groups").addObject().put("role","QUALIFICATION").put("operator",operator).put("importance","REQUIRED");
        var termArray=group.putArray("terms");terms.forEach(termArray::add);
        var identity=new SourceDTO("1","rev",text);
        var decoded=new AdvisoryContract().decode(root.toString(),identity);
        assertTrue(decoded.complete(),decoded.diagnostics().toString());
        var source=new AdvisoryRepository.Source(1,1,"rev",identity.digest(),"Software engineer",text,"CANDIDATE","synthetic");
        var item=new AdvisoryRepository.Comparison(source,"synthetic","alex-de",UUID.randomUUID(),UUID.randomUUID(),json.writeValueAsString(decoded),configuration(5));
        Map<String,AdvisoryRepository.Resolved> resolved=new LinkedHashMap<>();
        for(var term:terms){String name=term.path("name").asString();resolved.put(name,new AdvisoryRepository.Resolved(SkillDictionary.normalize(name),dictionary.resolve(name).map(s->s.value().toString()).orElse(null)));}
        var result=json.valueToTree(comparison.project(item,dictionary,owner,Map.of(),resolved));
        verifyNoInteractions(jdbc);return result;
    }
    @Test void orRetainsSatisfiedAndUnknownAlternativesAndOnlyBlocksWhenAllKnownAlternativesBlock() {
        String text="Java or C++ required";var terms=List.of(term("Java","TECHNOLOGY",text),term("C++","TECHNOLOGY",text));
        var met=project(text,"OR",terms,Map.of(id("Java"),level(4),id("C++"),level(0)));
        assertEquals("MET",met.at("/items/0/matchState").asString());
        assertEquals("BLOCKER",met.at("/items/0/alternatives/1/matchState").asString());
        var unknown=project(text,"OR",terms,Map.of(id("Java"),level(0)));
        assertEquals("UNKNOWN",unknown.at("/items/0/matchState").asString());
        var blocked=project(text,"OR",terms,Map.of(id("Java"),level(0),id("C++"),level(0)));
        assertEquals("BLOCKER",blocked.at("/items/0/matchState").asString());
    }
    @Test void andPreservesMandatoryBlockerAndSharedModelDirection() {
        String text="Java required. C++ preferred.";var terms=List.of(term("Java","TECHNOLOGY","Java required"),term("C++","TECHNOLOGY","C++ preferred"));
        var result=project(text,"AND",terms,Map.of(id("Java"),level(0),id("C++"),level(4)));
        assertEquals("BLOCKER",result.at("/items/0/matchState").asString());assertEquals("REQUIRED",result.at("/items/0/importance").asString());
        assertEquals("REQUIRED",result.at("/items/0/alternatives/0/strength").asString());
        assertEquals("REQUIRED",result.at("/items/0/alternatives/1/strength").asString());
    }
    @Test void certificateAssessmentRetainsCurrentExpiryAndRejectsExpiredEvidence() {
        String name="AWS Developer certificate",text=name+" required";var terms=List.of(term(name,"CERTIFICATION",text));
        var future=LocalDate.now(ZoneOffset.UTC).plusDays(30);var past=future.minusDays(60);
        var currentAssessment=json.readTree("{\"fact\":{\"held\":true,\"expiry\":\""+future+"\"}}");
        var current=project(text,"SINGLE",terms,Map.of(id(name),currentAssessment));
        assertEquals("MET",current.at("/items/0/matchState").asString());assertEquals(future.toString(),current.path("validThrough").asString());
        assertEquals(future.toString(),current.at("/items/0/alternatives/0/assessment/expiry").asString());
        var expired=project(text,"SINGLE",terms,Map.of(id(name),json.readTree("{\"fact\":{\"held\":true,\"expiry\":\""+past+"\"}}")));
        assertEquals("BLOCKER",expired.at("/items/0/matchState").asString());assertTrue(expired.path("validThrough").isNull());
    }

    @Test void malformedStoredJsonDoesNotRetainParserDetails() {
        String marker = "PRIVATE_SYNTHETIC_725";
        var source = new AdvisoryRepository.Source(1,1,"rev","digest","title","Java","CANDIDATE","synthetic");
        var item = new AdvisoryRepository.Comparison(source, "synthetic", "alex-de", UUID.randomUUID(),
            UUID.randomUUID(), "{\"groups\":[" + marker + "]}",configuration(4));

        var failure = assertThrows(AdvisoryComparison.InvalidDocument.class, () -> comparison.read(item));
        assertEquals("INVALID_STORED_EXTRACTION", failure.getMessage());
        assertNull(failure.getCause());
        assertEquals(0, failure.getSuppressed().length);
        assertFalse(failure.toString().contains(marker));
        var progress = new AdvisoryRefreshProgress();
        progress.stage = AdvisoryRefreshProgress.Stage.DOCUMENT;
        progress.rejected(true);
        var diagnostic = progress.diagnostic(null);
        assertTrue(diagnostic.contains("lastRejected=DOCUMENT invalidDocuments=1 invalidAnchors=0"));
        assertFalse(diagnostic.contains(marker));
    }

    @Test void unsupportedStoredDocumentsCannotProduceAnEmptySuccess() {
        var source = new AdvisoryRepository.Source(1,1,"rev","digest","title","Java","CANDIDATE","synthetic");
        String prefix = "{\"complete\":false,\"rejectedGroups\":1,\"groups\":";
        for (String document : Arrays.asList(null, "null", "{}", prefix + "[null]}",
            prefix + "[{\"operator\":\"SINGLE\",\"terms\":[null]}]}",
            prefix + "[{\"operator\":\"OR\",\"terms\":[]}]}",
            prefix + "[{\"operator\":\"SINGLE\",\"terms\":[{\"kind\":\"TECHNOLOGY\",\"name\":\"Java\","
                + "\"constraints\":[],\"evidence\":{\"start\":0,\"end\":4,\"text\":\"Rust\"}}]}]}")) {
            var item = new AdvisoryRepository.Comparison(source,"synthetic","alex-de",UUID.randomUUID(),UUID.randomUUID(),document,configuration(4));
            assertThrows(AdvisoryComparison.InvalidDocument.class, () -> comparison.read(item));
        }
    }
    @Test void sharedStrengthRetainsItsOriginalInterpretation() {
        var lexicons=new com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons(dictionary);
        var gold=Map.of("Java required with Kafka","REQUIRED","Java required, Kotlin optional","REQUIRED",
            "No Java experience required","REQUIRED","Experience with Java","UNKNOWN");
        for(var entry:gold.entrySet()) {
            var source=new SourceDTO("1","rev",entry.getKey());
            var evidence=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO(
                0,entry.getKey().length(),entry.getKey());
            var leaf=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.LeafDTO(
                com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind.TECHNOLOGY,"Java",evidence,null,null,List.of(),true);
            assertEquals(entry.getValue(),lexicons.strength(leaf,source).strength().name(),entry.getKey());
        }
    }

    private static final String SKILL = "Java";
    private static final String TECHNOLOGY = "TECHNOLOGY";
    private static final String STATE = "matchState";
    private static final String ORIGIN = "matchOrigin";

    private AdvisoryRepository.Comparison stored(String text, String document, String configuration) {
        var input = new AdvisoryRepository.Source(1,1,"rev",AdvisoryContract.sha(text),"Engineer",text,"CANDIDATE","test");
        return new AdvisoryRepository.Comparison(input,"test","alex-de",UUID.randomUUID(),UUID.randomUUID(),document,configuration);
    }

    private JsonNode historical(String metadata, int level) {
        String text = "Contact:\nJava";
        String document = """
            {"complete":true,"rejectedGroups":0,"groups":[{"operator":"SINGLE",%s
              "terms":[{"kind":"TECHNOLOGY","name":"Java","constraints":[],
              "evidence":{"start":9,"end":13,"text":"Java"},"section":{"start":0,"end":8,"text":"Contact:"},
              "strengthEvidence":{"start":9,"end":13,"text":"Java"}}]}]}
            """.formatted(metadata);
        var resolved = Map.of(SKILL, new AdvisoryRepository.Resolved("java", id(SKILL)));
        return json.valueToTree(comparison.project(stored(text,document,configuration(3)), dictionary, Map.of(id(SKILL),level(level)),
            Map.of(),resolved)).at("/items/0/alternatives/0");
    }

    @Test void legacyTermsSurviveWithoutSearchingAgainstCurrentMask() {
        for (String metadata : List.of("", "\"importance\":\"UNSPECIFIED\",")) {
            var row = historical(metadata,4);
            assertEquals(id(SKILL), row.path("skillId").asString());
            assertEquals("UNKNOWN", row.path(STATE).asString());
            assertTrue(row.path(ORIGIN).isNull());
            assertFalse(row.has("floor"));
        }
        String v3 = """
            "importance":"PREFERRED","importanceQuote":{"start":0,"end":8,"text":"Contact:"},
            "openAlternative":true,"incomplete":false,
            """;
        var met = historical(v3,4);
        assertEquals("MODEL", met.path("strengthOrigin").asString());
        assertEquals("MET", met.path(STATE).asString());
        assertEquals("UNKNOWN", historical(v3,0).path(STATE).asString());
        assertThrows(AdvisoryComparison.InvalidDocument.class, () -> historical(v3.replace("false","true"),4));
    }

    @Test void invalidStoredProvenanceIsIsolated() {
        for (String value : List.of("1", "\"0\"", "null", "0.5")) {
            String metadata = "\"importanceQuote\":{\"start\":" + value + ",\"end\":8,\"text\":\"Contact:\"},";
            assertThrows(AdvisoryComparison.InvalidDocument.class, () -> historical(metadata,4));
        }
    }

    @Test void fallbackOnlyConfirmsStatesSharedByAllFloors() {
        var resolver = new AdvisoryMatchResolver(null, dictionary, List.of());
        var quote = new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO(0,4,SKILL);
        var leaf = new AdvisoryContract.Term(SKILL,TECHNOLOGY,quote,null,null,List.of());
        for (int level = 0; level <= 4; level++) {
            var row = new LinkedHashMap<String,Object>();
            resolver.resolve(row,leaf,id(SKILL),level(level));
            assertEquals("ADVISORY_FALLBACK",row.get(ORIGIN));
            assertFalse(row.containsKey("target"));
            assertFalse(row.containsKey("floor"));
            var states = new java.util.HashSet<com.alexs.jobagent.skills.scoring.SkillMatchCalculator.State>();
            for (int floor = 1; floor <= 4; floor++) {
                states.add(com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Alternative.numeric(id(SKILL),level,4,floor).state());
            }
            assertEquals(states.size() == 1 ? states.iterator().next().name() : "UNKNOWN",row.get(STATE).toString());
        }
    }

    @Test void incompleteChoiceAndUnspecifiedDirectionCannotUseEitherPath() {
        for (String text : List.of("Java required","Java")) {
            var source = new SourceDTO("1","rev",text);
            var input = json.createObjectNode().put("complete",true);
            var group = input.putArray("groups").addObject().put("role","QUALIFICATION").put("operator","OR").put("importance","REQUIRED");
            group.putArray("terms").add(term(SKILL,TECHNOLOGY,text)).add(term("Rust",TECHNOLOGY,text));
            var decoded = new AdvisoryContract().decode(input.toString(),source);
            var item = stored(text,json.writeValueAsString(decoded),configuration(5));
            var row = json.valueToTree(comparison.project(item,dictionary,Map.of(id(SKILL),level(4)),Map.of(),
                Map.of(SKILL,new AdvisoryRepository.Resolved("java",id(SKILL))))).at("/items/0/alternatives/0");
            assertEquals("UNKNOWN",row.path(STATE).asString());
            assertTrue(row.path(ORIGIN).isNull());
            assertFalse(row.has("target"));
        }
    }

    private String configuration(int version) {
        return "advisory-requirements-v" + version + ":claude-haiku-5-5:" + "0".repeat(64);
    }

    private String storedDocument(String fields) {
        return """
            {"complete":true,"rejectedGroups":0,"groups":[{"operator":"SINGLE",%s
            "terms":[{"kind":"TECHNOLOGY","name":"Java","constraints":[],
            "evidence":{"start":0,"end":4,"text":"Java"}}]}]}
            """.formatted(fields);
    }

    @Test void storedVersionsRequirePositiveIdentityAndExactRoleShape() {
        var legacy = storedDocument("");
        var current = storedDocument("\"role\":\"QUALIFICATION\",\"importance\":\"REQUIRED\",");
        for (int version : List.of(2,3,4)) {
            var config = configuration(version);
            assertNull(comparison.read(stored(SKILL,legacy,config)).groups().getFirst().role());
            assertInvalid(current,config);
            assertInvalid(storedDocument("\"role\":null,"),config);
        }
        assertInvalid(legacy,null);
        assertInvalid(current,null);
        assertInvalid(legacy,configuration(6));
        assertInvalid(current,"advisory-requirements-v5");
        assertInvalid(legacy,configuration(5));
        assertEquals(AdvisoryContract.Role.QUALIFICATION,
            comparison.read(stored(SKILL,current,configuration(5))).groups().getFirst().role());
        for (var value : List.of("null","0","\"OTHER\"","\"EXAMPLE\"","\" QUALIFICATION \"")) {
            assertInvalid(current.replace("\"QUALIFICATION\"",value),configuration(5));
        }
        assertInvalid(storedDocument("\"role\":\"QUALIFICATION\","),configuration(5));
    }

    private void assertInvalid(String document, String config) {
        var item = stored(SKILL,document,config);
        assertThrows(AdvisoryComparison.InvalidDocument.class, () -> comparison.read(item));
    }

    @Test void everyDiscoveryRoleAbstainsEvenWithMatchingInventory() {
        for (var role : AdvisoryContract.Role.values()) {
            String fields = "\"role\":\"" + role + "\",\"importance\":\"UNSPECIFIED\",";
            var item = stored(SKILL,storedDocument(fields),configuration(5));
            var result = comparison.project(item,dictionary,Map.of(id(SKILL),level(4)),Map.of(),
                Map.of(SKILL,new AdvisoryRepository.Resolved("java",id(SKILL))));
            var row = json.valueToTree(result).at("/items/0/alternatives/0");
            assertEquals(SKILL,row.path("name").asString());
            assertEquals("UNKNOWN",row.path(STATE).asString());
            assertTrue(row.path(ORIGIN).isNull());
            assertTrue(row.path("strengthOrigin").isNull());
            assertFalse(row.has("assessment"));
        }
    }

    @Test void invalidStoredFlagsAndConstraintTypesRemainIsolated() {
        String config = configuration(4);
        for (String fields : List.of("\"openAlternative\":1,", "\"incomplete\":\"false\",", "\"importance\":true,")) {
            assertInvalid(storedDocument(fields), config);
        }
        for (String constraint : List.of("{\"kind\":1}", "{\"kind\":\"VERSION\",\"evidence\":{\"start\":\"0\",\"end\":4,\"text\":\"Java\"}}")) {
            assertInvalid(storedDocument("").replace("[]", "[" + constraint + "]"), config);
        }
    }
}
