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
        var root=json.createObjectNode().put("complete",true);var group=root.putArray("groups").addObject().put("operator",operator);
        var termArray=group.putArray("terms");terms.forEach(termArray::add);
        var identity=new SourceDTO("1","rev",text);
        var decoded=new AdvisoryContract().decode(root.toString(),identity,dictionary);
        assertTrue(decoded.complete(),decoded.diagnostics().toString());
        var source=new AdvisoryRepository.Source(1,1,"rev",identity.digest(),"Software engineer",text,"CANDIDATE","synthetic");
        var item=new AdvisoryRepository.Comparison(source,"synthetic","alex-de",UUID.randomUUID(),UUID.randomUUID(),json.writeValueAsString(decoded));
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
    @Test void andPreservesMandatoryBlockerAndDifferentStrengths() {
        String text="Java required. C++ preferred.";var terms=List.of(term("Java","TECHNOLOGY","Java required"),term("C++","TECHNOLOGY","C++ preferred"));
        var result=project(text,"AND",terms,Map.of(id("Java"),level(0),id("C++"),level(4)));
        assertEquals("BLOCKER",result.at("/items/0/matchState").asString());assertEquals("UNKNOWN",result.at("/items/0/importance").asString());
        assertEquals("REQUIRED",result.at("/items/0/alternatives/0/strength").asString());
        assertEquals("PREFERRED",result.at("/items/0/alternatives/1/strength").asString());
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

    @Test void germanLocalPreferredAndNegatedCueOverrideHeadingOnlyInAdvisory() {
        String quote="Kafka oder RabbitMQ erwünscht",text="Anforderungen:\n"+quote;
        var terms=List.of(term("Kafka","TECHNOLOGY",quote),term("RabbitMQ","TECHNOLOGY",quote));
        var result=project(text,"OR",terms,Map.of());
        assertEquals("PREFERRED",result.at("/items/0/importance").asString());
        var evidence=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO(15,text.length(),quote);
        var heading=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO(0,14,"Anforderungen:");
        var leaf=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.LeafDTO(
            com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind.TECHNOLOGY,"Kafka",evidence,heading,null,List.of(),true);
        var lexicons=new com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons(dictionary);
        assertEquals("REQUIRED",lexicons.strength(leaf,new SourceDTO("1","rev",text)).strength().name());
        var negated=project("Anforderungen:\nJava nicht erwünscht","SINGLE",List.of(term("Java","TECHNOLOGY","Java nicht erwünscht")),Map.of(id("Java"),level(4)));
        assertEquals("UNKNOWN",negated.at("/items/0/importance").asString());
        assertTrue(negated.at("/items/0/alternatives/0/negated").asBoolean());
        assertEquals("UNKNOWN",negated.at("/items/0/matchState").asString());
        var unwanted=project("Anforderungen:\nJava unerwünscht","SINGLE",List.of(term("Java","TECHNOLOGY","Java unerwünscht")),Map.of(id("Java"),level(4)));
        assertEquals("UNKNOWN",unwanted.at("/items/0/importance").asString());
        assertTrue(unwanted.at("/items/0/alternatives/0/negated").asBoolean());
        var preferred=project("Anforderungen:\nJava erwünscht","SINGLE",List.of(term("Java","TECHNOLOGY","Java erwünscht")),Map.of());
        assertEquals("PREFERRED",preferred.at("/items/0/importance").asString());
        assertEquals("UNKNOWN",com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons.section("Erwünschte Kenntnisse:").name());
    }

    @Test void malformedStoredJsonDoesNotRetainParserDetails() {
        String marker = "PRIVATE_SYNTHETIC_725";
        var source = new AdvisoryRepository.Source(1,1,"rev","digest","title","Java","CANDIDATE","synthetic");
        var item = new AdvisoryRepository.Comparison(source, "synthetic", "alex-de", UUID.randomUUID(),
            UUID.randomUUID(), "{\"groups\":[" + marker + "]}");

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
            var item = new AdvisoryRepository.Comparison(source,"synthetic","alex-de",UUID.randomUUID(),UUID.randomUUID(),document);
            assertThrows(AdvisoryComparison.InvalidDocument.class, () -> comparison.read(item));
        }
    }
}
