package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.Strength;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.model.SkillId;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import com.alexs.jobagent.skills.service.SkillScoreRefresh;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.mock;

class AdvisoryQualityTest {
    private final JsonMapper json = new JsonMapper();
    private final SkillDictionary pinned = new SkillDictionaryConfiguration().reviewedSkillDictionary();
    private final AdvisoryComparison comparison = new AdvisoryComparison(
        new SkillScoreRefresh(mock(JdbcTemplate.class),json,pinned,Clock.systemUTC()),json);

    private SkillDictionary expanded() throws Exception {
        String sql=Files.readString(Path.of("src/main/resources/db/migration/V63__advisory_dictionary_candidate_02.sql"));
        var definitions=new ArrayList<SkillDictionary.DefinitionDTO>();
        for(var item:json.readTree(sql.split("\\$dictionary\\$")[1])) {
            var aliases=new ArrayList<String>();
            item.path("aliases").forEach(a->aliases.add(a.asString()));
            definitions.add(new SkillDictionary.DefinitionDTO(SkillId.parse(item.path("id").asString()),
                Kind.valueOf(item.path("kind").asString()),aliases,"synthetic-v63"));
        }
        var result=new SkillDictionary("v63",definitions,List.of());
        assertEquals(245,result.aliases().size());
        return result;
    }

    private record Outcome(List<String> operators,List<String> names,List<String> strengths,List<String> groups,
                           int rejected,boolean complete,List<String> reasons,int unresolved) {}

    private Outcome evaluate(JsonNode fixture,SkillDictionary dictionary) {
        String text=fixture.path("text").asString();
        var source=new SourceDTO("1","rev",text);
        var decoded=new AdvisoryContract().decode(fixture.path("document").toString(),source,dictionary);
        var resolved=new LinkedHashMap<String,AdvisoryRepository.Resolved>();
        for(var g:decoded.groups()) for(var term:g.terms()) {
            var quote=term.evidence();
            assertEquals(quote.text(),text.substring(quote.start(),quote.end()));
            assertTrue(quote.text().contains(term.name()));
            for(var c:term.constraints()) {
                var e=c.evidence();
                assertEquals(e.text(),text.substring(e.start(),e.end()));
                assertTrue(e.start()>=quote.start() && e.end()<=quote.end());
            }
            resolved.put(term.name(),new AdvisoryRepository.Resolved(SkillDictionary.normalize(term.name()),
                dictionary.resolve(term.name()).map(s->s.value().toString()).orElse(null)));
        }
        var input=new AdvisoryRepository.Source(1,1,"rev",source.digest(),"Engineer",text,"CANDIDATE","synthetic");
        var item=new AdvisoryRepository.Comparison(input,"synthetic","alex-de",UUID.randomUUID(),UUID.randomUUID(),
            json.writeValueAsString(decoded));
        var result=json.valueToTree(comparison.project(item,dictionary,Map.of(),Map.of(),resolved));
        var operators=new ArrayList<String>();
        var names=new ArrayList<String>();
        var strengths=new ArrayList<String>();
        var groups=new ArrayList<String>();
        int unresolved=0;
        for(var group:result.path("items")) {
            operators.add(group.path("operator").asString());
            groups.add(group.path("importance").asString()+"/"+group.path("importanceOrigin").asString("-"));
            for(var term:group.path("alternatives")) {
                names.add(term.path("name").asString());
                String label=term.path("strength").asString();
                String origin=term.path("strengthOrigin").asString(term.path("interpretation").asString("-"));
                if(term.path("negated").asBoolean()) {
                    assertEquals("UNKNOWN",label);
                    origin="NEGATED";
                }
                strengths.add(label+"/"+origin);
                if(term.path("skillId").isNull())unresolved++;
            }
        }
        assertEquals(decoded.rejectedGroups(),result.path("rejectedGroups").asInt());
        return new Outcome(operators,names,strengths,groups,decoded.rejectedGroups(),decoded.complete(),
            decoded.diagnostics().stream().map(AdvisoryContract.Diagnostic::reason).toList(),unresolved);
    }

    private static List<String> strings(JsonNode list) {
        var result=new ArrayList<String>();
        list.forEach(s->result.add(s.asString()));
        return result;
    }

    private record Measurement(int inputs,int outputs,int terms,int rejected,int unresolved,
                               Map<String,Integer> labels,Map<String,Integer> diagnostics,Map<String,Outcome> cases) {}

    private Measurement measure(SkillDictionary dictionary,boolean verify) throws Exception {
        int inputs=0,outputs=0,terms=0,rejected=0,unresolved=0;
        var labels=new TreeMap<String,Integer>();
        var reasons=new TreeMap<String,Integer>();
        var cases=new LinkedHashMap<String,Outcome>();
        var fixtures=json.readTree(Files.readString(Path.of("src/test/resources/skills/advisory-quality.json")));
        for(var fixture:fixtures) {
            String id=fixture.path("id").asString();
            var outcome=evaluate(fixture,dictionary);
            cases.put(id,outcome);
            inputs+=fixture.at("/document/groups").size();
            outputs+=outcome.operators().size();
            terms+=outcome.names().size();
            rejected+=outcome.rejected();
            unresolved+=outcome.unresolved();
            outcome.strengths().forEach(s->labels.merge(s,1,Integer::sum));
            outcome.reasons().forEach(s->reasons.merge(s,1,Integer::sum));
            if(verify) {
                int recovered=outcome.reasons().contains("OR_RECONSTRUCTED")?fixture.at("/document/groups").size()-1:0;
                assertEquals(fixture.at("/document/groups").size(),outcome.operators().size()+outcome.rejected()+recovered,id);
                assertEquals(strings(fixture.path("operators")),outcome.operators(),id);
                assertEquals(strings(fixture.path("expected")),outcome.strengths(),id);
                assertEquals(fixture.at("/document/complete").asBoolean()&&!outcome.operators().isEmpty(),outcome.complete(),id);
            }
        }
        assertEquals(128,cases.size());
        assertEquals(148,inputs);
        return new Measurement(inputs,outputs,terms,rejected,unresolved,labels,reasons,cases);
    }

    @Test void measureFrozenInputs() throws Exception {
        var results=Map.of("pinned",measure(pinned,false),"expanded",measure(expanded(),false));
        System.out.println("QUALITY_METRICS "+json.writeValueAsString(results));
    }

    @Test void sharedStrengthRetainsItsOriginalInterpretation() {
        var lexicons=new com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons(pinned);
        var gold=Map.of("Java required with Kafka","REQUIRED","Java required, Kotlin optional","REQUIRED",
            "No Java experience required","REQUIRED","Experience with Java","UNKNOWN");
        for(var entry:gold.entrySet()) {
            var source=new SourceDTO("1","rev",entry.getKey());
            var evidence=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO(
                0,entry.getKey().length(),entry.getKey());
            var leaf=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.LeafDTO(
                Kind.TECHNOLOGY,"Java",evidence,null,null,List.of(),true);
            assertEquals(entry.getValue(),lexicons.strength(leaf,source).strength().name(),entry.getKey());
        }
    }

    @Test void requireFrozenOutcomesAndVocabularyInvariance() throws Exception {
        var before=measure(pinned,true);
        var after=measure(expanded(),true);
        for(var id:before.cases().keySet()) {
            var a=before.cases().get(id);
            var b=after.cases().get(id);
            assertEquals(a.strengths(),b.strengths(),id);
            assertEquals(a.groups(),b.groups(),id);
            assertEquals(a.names(),b.names(),id);
        }
        assertEquals(5,after.diagnostics().get("WARNING_CUE_DROPPED"));
        assertEquals(4,after.diagnostics().get("OR_RECONSTRUCTED"));
        assertEquals(7,after.diagnostics().entrySet().stream().filter(e->e.getKey().startsWith("TERM_RECOVERED_"))
            .mapToInt(Map.Entry::getValue).sum());
        assertEquals(List.of("Spring–Boot"),after.cases().get("recover-2").names());
        assertEquals(List.of("Spring Boot"),after.cases().get("recover-0").names());
        assertEquals(List.of("Java","Kotlin","Scala"),after.cases().get("split-serial").names());
        assertEquals(List.of("PREFERRED/DEFAULT"),after.cases().get("defaults").groups());
        assertEquals(List.of("UNKNOWN/-"),after.cases().get("boundaries").groups());
    }

    @Test void reviewRegressionsAndSafetyControls() throws Exception {
        var fixtures=json.readTree(Files.readString(Path.of("src/test/resources/skills/advisory-review.json")));
        var vocabulary=expanded();
        var counts=new TreeMap<String,Integer>();
        for(var fixture:fixtures) {
            String id=fixture.path("id").asString();
            var first=evaluate(fixture,pinned);
            var second=evaluate(fixture,vocabulary);
            assertTrue(first.complete()&&second.complete(),id);
            assertEquals(strings(fixture.path("expected")),first.strengths(),id);
            assertEquals(first.strengths(),second.strengths(),id);
            assertEquals(first.groups(),second.groups(),id);
            counts.merge(id.split("-")[0],1,Integer::sum);
        }
        assertEquals(Map.of("B1",6,"B2",9,"N1",8,"control",14),counts);
        System.out.println("REVIEW_METRICS "+json.writeValueAsString(counts));
    }

    private AdvisoryImportance.Result interpretJava(String text) {
        var term = Map.of("name", "Java", "kind", "TECHNOLOGY", "quote", text);
        var group = Map.of("operator", "SINGLE", "terms", List.of(term));
        String document = json.writeValueAsString(Map.of("complete", true, "groups", List.of(group)));
        var source = new SourceDTO("1", "rev", "📌\n" + text);
        var decoded = new AdvisoryContract().decode(document, source, pinned);
        assertTrue(decoded.complete());
        var extracted = decoded.groups().getFirst().terms().getFirst();
        assertEquals(3, extracted.evidence().start());
        assertEquals(source.text().length(), extracted.evidence().end());
        assertEquals(text, extracted.evidence().text());
        return new AdvisoryImportance(source.text(), decoded.groups()).interpret(extracted);
    }

    @Test void canonicalGermanCuesKeepOriginalEvidenceAndConsumeNegatedPhrases() {
        var preferred = interpretJava("Java ERWÜNSCHT");
        assertEquals(Strength.PREFERRED, preferred.strength());
        assertEquals("EXPLICIT", preferred.origin());
        assertEquals(preferred, interpretJava("Java ERWU\u0308NSCHT"));
        assertEquals(preferred, interpretJava("Erwu\u0308nscht: Java"));
        assertTrue(interpretJava("Java nicht erwu\u0308nscht").negated());
        assertTrue(interpretJava("Java nicht zwingend erforderlich").negated());
        assertTrue(interpretJava("Java not necessarily required").negated());
    }

    @Test void versionGapsRequireBoundedAsciiComponentsAndWholeWords() {
        assertEquals(Strength.REQUIRED, interpretJava("Java V17.0.12 is required").strength());
        for (String gap : List.of("1234", "v1.2.3.4", "١٧", "17beta", "experienceX")) {
            assertEquals("SCOPE_UNRESOLVED", interpretJava("Java " + gap + " required").interpretation(), gap);
        }
    }

    @Test void descriptiveHeadingsBlockDefaultPreferenceOnlyOnWholeLines() {
        assertEquals("DESCRIPTIVE", interpretJava("U\u0308BER UNS  :\nExperience with Java").interpretation());
        assertEquals("DESCRIPTIVE", interpretJava("Tech stack\nExperience with Java").interpretation());
        assertEquals("DEFAULT", interpretJava("our tech stack evolves\nExperience with Java").origin());
    }

    @Test void compactRecoveryMapsUtf16BoundariesAcrossUnicodeRuns() {
        String spelling = "Spring\u00a0  Boot–Cloud";
        var anchor = AdvisoryContract.anchor("📌 " + spelling + " required", "Spring Boot Cloud");
        assertEquals(new AdvisoryContract.Position(3, 3 + spelling.length()), anchor.span());
        assertEquals("TERM_RECOVERED_DASH", anchor.rule());
    }

    @Test void boundedCommaListKeepsLocalModifier() {
        String suffix="Java required, Kotlin optional";
        String text="Item, ".repeat(3500)+suffix;
        assertTrue(new AdvisoryGateway(json).prepare(text).bytes().length<=AdvisoryContract.MAX_REQUEST_BYTES);
        var evidence=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO(
            text.length()-suffix.length(),text.length(),suffix);
        var term=new AdvisoryContract.Term("Kotlin","TECHNOLOGY",evidence,null,null,List.of());
        var interpreter=new AdvisoryImportance(text,List.of(new AdvisoryContract.Group("SINGLE",List.of(term))));
        var result=interpreter.interpret(term);
        assertEquals("PREFERRED",result.strength().name());
        assertEquals("EXPLICIT",result.origin());
        System.out.println("LONG_LIST_METRICS characters="+text.length()+" commas=3501 preferred=1");
    }
}
