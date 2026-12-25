package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;

class AdvisoryExtractionDiagnosticTest {
    private final JsonMapper json=new JsonMapper();
    private final AdvisoryContract contract=new AdvisoryContract();
    private final com.alexs.jobagent.evaluation.requirements.model.SkillDictionary dictionary=new SkillDictionaryConfiguration().reviewedSkillDictionary();
    private JsonNode term(String name,String kind,String quote,boolean omitCue) {
        var term=json.createObjectNode().put("name",name).put("kind",kind).put("quote",quote);
        if(!omitCue)term.putNull("cue");
        return term;
    }
    private JsonNode skill(String name,String quote){return term(name,"TECHNOLOGY",quote,false);}
    private JsonNode group(String operator,JsonNode... terms) {
        var group=json.createObjectNode().put("operator",operator);var list=group.putArray("terms");
        for(var term:terms)list.add(term);
        return group;
    }
    private record Case(String text,List<JsonNode> groups,Map<String,String> strengths,int acceptedGroups) {}
    private List<Case> fixtures() {
        return List.of(
            new Case("Requirements:\r\nJava required; JavaScript preferred.\nKubernetes preferred.\nFluxSynth required.\nC++17 required.\nRust or Go or Kotlin required.\nJava and Java required.\nPostgreSQL preferred.\nAWS Developer certificate required.\nContact: synthetic@example.invalid",
                List.of(group("SINGLE",skill("Java","Java required; JavaScript preferred")),group("SINGLE",skill("kubernetes","Kubernetes preferred")),
                    group("SINGLE",term("FluxSynth","TECHNOLOGY","FluxSynth required",true)),group("SINGLE",skill("C++17","C++17 required")),
                    group("OR",skill("Rust","Rust or Go or Kotlin required"),skill("Go","Rust or Go or Kotlin required")),
                    group("SINGLE",skill("Go","Rust or Go or Kotlin required")),group("SINGLE",skill("Java","Java and Java required")),
                    json.createObjectNode().put("operator","SINGLE").put("unexpected",true),group("SINGLE",skill("PostgreSQL","PostgreSQL preferred")),
                    group("SINGLE",term("AWS Developer certificate","CERTIFICATION","AWS Developer certificate required",false)),
                    group("SINGLE",skill("synthetic","Contact: synthetic@example.invalid"))),
                Map.of("Java","REQUIRED","Kubernetes","PREFERRED","FluxSynth","REQUIRED","C++17","REQUIRED","PostgreSQL","PREFERRED","AWS Developer certificate","REQUIRED"),6),
            new Case("Anforderungen:\nQuantenwerkzeuge erforderlich.\nKafka oder RabbitMQ erwünscht.\nTeamfähigkeit von Vorteil.\nC# erforderlich.",
                List.of(group("SINGLE",term("Quantenwerkzeuge","TECHNOLOGY","Quantenwerkzeuge erforderlich",true)),
                    group("OR",skill("Kafka","Kafka oder RabbitMQ erwünscht"),skill("RabbitMQ","Kafka oder RabbitMQ erwünscht")),
                    group("SINGLE",term("Teamfähigkeit","COMPETENCY","Teamfähigkeit von Vorteil",false)),group("SINGLE",skill("C#","C# erforderlich"))),
                Map.of("Quantenwerkzeuge","REQUIRED","Kafka","PREFERRED","RabbitMQ","PREFERRED","Teamfähigkeit","PREFERRED","C#","REQUIRED"),4),
            new Case("📌 JavaScript required. C++17 preferred. Building fault-tolerant systems. Java or Kotlin required.",
                List.of(group("SINGLE",skill("JavaScript","JavaScript required")),group("SINGLE",skill("C++17","C++17 preferred")),
                    group("SINGLE",term("fault-tolerant systems","COMPETENCY","Building fault-tolerant systems",true)),
                    group("OR",skill("Java","Java or Kotlin required"),skill("Kotlin","Java or Kotlin required")),
                    group("SINGLE",skill("C++","C++17 preferred")),group("SINGLE",skill("invented","Building fault-tolerant systems"))),
                Map.of("JavaScript","REQUIRED","C++17","PREFERRED","fault-tolerant systems","UNKNOWN","Java","REQUIRED","Kotlin","REQUIRED"),4)
        );
    }
    @Test void syntheticAcceptanceAndImportance() {
        int input=0,accepted=0,terms=0,unknown=0,correct=0,incorrect=0,complete=0,partial=0;
        Map<String,Integer> reasons=new TreeMap<>();List<Integer> counts=new ArrayList<>();
        for(var fixture:fixtures()) {
            var document=json.createObjectNode().put("complete",true);var list=document.putArray("groups");fixture.groups().forEach(list::add);
            var source=new SourceDTO("1","rev",fixture.text());var decoded=contract.decode(document.toString(),source,dictionary);
            input+=fixture.groups().size();accepted+=decoded.groups().size();counts.add(decoded.groups().size());
            if(decoded.complete())complete++;else partial++;
            decoded.diagnostics().forEach(d->reasons.merge(d.reason(),1,Integer::sum));
            var lexicons=new RequirementLexicons(dictionary);
            for(var group:decoded.groups())for(var leaf:group.terms()) {
                terms++;if(dictionary.resolve(leaf.name()).isEmpty())unknown++;
                var parsed=new LeafDTO(Kind.valueOf(leaf.kind()),leaf.name(),leaf.evidence(),leaf.section(),leaf.strengthEvidence(),leaf.constraints(),true);
                String strength=lexicons.advisoryStrength(parsed,source).strength().name();
                if(strength.equals(fixture.strengths().get(leaf.name())))correct++;else incorrect++;
                assertEquals(leaf.evidence().text(),fixture.text().substring(leaf.evidence().start(),leaf.evidence().end()));
            }
        }
        System.out.println("SYNTHETIC_METRICS "+json.writeValueAsString(Map.of("inputGroups",input,"acceptedGroups",accepted,"acceptedTerms",terms,"unknownNames",unknown,
            "correctImportance",correct,"incorrectImportance",incorrect,"completeDocuments",complete,"partialDocuments",partial,"rejections",reasons,"acceptedByDocument",counts)));
        assertEquals(fixtures().stream().map(Case::acceptedGroups).toList(),counts);
        assertEquals(16,terms);assertEquals(0,incorrect);assertTrue(unknown>=3);
    }

    private record ProseCase(String id,String text,String operator,List<String> names,List<String> supportedNames,Map<String,String> strengths) {}

    @Test void realisticProseAcceptanceMeasurement() {
        String version="Java 17 or higher required.";
        String degree="Bachelor's degree in Computer Science or equivalent, and 5+ years of Java.";
        String german="Kenntnisse in Java und Spring, idealerweise Kotlin oder Scala.";
        String serial="Docker, Java or Kotlin.";
        var cases=List.of(
            new ProseCase("A",version,"SINGLE",List.of("Java"),List.of("Java"),Map.of("Java","REQUIRED")),
            new ProseCase("B",degree,"SINGLE",List.of("Java"),List.of("Java"),Map.of("Java","UNKNOWN")),
            new ProseCase("C-Java",german,"SINGLE",List.of("Java"),List.of("Java"),Map.of("Java","UNKNOWN")),
            new ProseCase("C-Spring",german,"SINGLE",List.of("Spring"),List.of("Spring"),Map.of("Spring","UNKNOWN")),
            new ProseCase("C-OR",german,"OR",List.of("Kotlin","Scala"),List.of("Kotlin","Scala"),Map.of("Kotlin","PREFERRED","Scala","PREFERRED")),
            new ProseCase("D-incomplete",serial,"OR",List.of("Java","Kotlin"),List.of("Docker","Java","Kotlin"),Map.of("Docker","UNKNOWN","Java","UNKNOWN","Kotlin","UNKNOWN")),
            new ProseCase("D-complete",serial,"OR",List.of("Docker","Java","Kotlin"),List.of("Docker","Java","Kotlin"),Map.of("Docker","UNKNOWN","Java","UNKNOWN","Kotlin","UNKNOWN")));
        var lexicons=new RequirementLexicons(dictionary);
        List<Map<String,Object>> measurements=new ArrayList<>();
        List<String> safetyFailures=new ArrayList<>();int accepted=0;
        for(var fixture:cases) {
            var document=json.createObjectNode().put("complete",true);
            var submitted=group(fixture.operator(),fixture.names().stream().map(name->skill(name,fixture.text())).toArray(JsonNode[]::new));
            document.putArray("groups").add(submitted);
            var source=new SourceDTO("1","rev",fixture.text());
            var decoded=contract.decode(document.toString(),source,dictionary);
            var row=new java.util.LinkedHashMap<String,Object>();row.put("fixture",fixture.id());row.put("operator",fixture.operator());row.put("submittedNames",fixture.names());
            row.put("accepted",!decoded.groups().isEmpty());row.put("reason",decoded.diagnostics().isEmpty()?null:decoded.diagnostics().getFirst().reason());
            var derived=new java.util.LinkedHashMap<String,String>();int termCount=0;
            if(!decoded.groups().isEmpty()) {
                accepted++;
                for(var group:decoded.groups()) {
                    var names=group.terms().stream().map(AdvisoryContract.Term::name).toList();
                    if(!fixture.supportedNames().equals(names)||!fixture.operator().equals(group.operator()))safetyFailures.add(fixture.id()+": unsupported alternatives");
                    for(var leaf:group.terms()) {
                        termCount++;
                        var parsed=new LeafDTO(Kind.valueOf(leaf.kind()),leaf.name(),leaf.evidence(),leaf.section(),leaf.strengthEvidence(),leaf.constraints(),true);
                        String strength=lexicons.advisoryStrength(parsed,source).strength().name();derived.put(leaf.name(),strength);
                        if(!strength.equals(fixture.strengths().get(leaf.name())))safetyFailures.add(fixture.id()+": incorrect importance");
                        assertEquals(leaf.evidence().text(),fixture.text().substring(leaf.evidence().start(),leaf.evidence().end()));
                    }
                }
            }
            row.put("acceptedTerms",termCount);row.put("derivedImportance",derived);measurements.add(row);
        }
        System.out.println("PROSE_METRICS "+json.writeValueAsString(Map.of("submittedGroups",cases.size(),"acceptedGroups",accepted,
            "rejectedGroups",cases.size()-accepted,"groups",measurements,"semanticSafetyFailures",safetyFailures)));
        assertTrue(safetyFailures.isEmpty(),safetyFailures.toString());
    }

    private AdvisoryContract.Decoded decode(String text, String operator, String... names) {
        var document=json.createObjectNode().put("complete",true);
        document.putArray("groups").add(group(operator,java.util.Arrays.stream(names).map(name->skill(name,text)).toArray(JsonNode[]::new)));
        return contract.decode(document.toString(),new SourceDTO("1","rev",text),dictionary);
    }

    private void assertStrength(String text, AdvisoryContract.Decoded decoded, String expected) {
        assertTrue(decoded.complete(),decoded.diagnostics().toString());
        var lexicons=new RequirementLexicons(dictionary);
        var source=new SourceDTO("1","rev",text);
        for(var term:decoded.groups().getFirst().terms()) {
            var parsed=new LeafDTO(Kind.valueOf(term.kind()),term.name(),term.evidence(),term.section(),term.strengthEvidence(),term.constraints(),true);
            assertEquals(expected,lexicons.advisoryStrength(parsed,source).strength().name(),term.name());
            assertEquals(term.evidence().text(),text.substring(term.evidence().start(),term.evidence().end()));
        }
    }

    @Test void numericVersionRangesAreEvidenceNotTechnologyAlternatives() {
        for(String suffix:List.of("or higher","or later","or newer","or above","oder höher","oder neuer")) {
            String text="Java 17 "+suffix+(suffix.startsWith("oder")?" erforderlich.":" required.");
            var decoded=decode(text,"SINGLE","Java");
            assertStrength(text,decoded,"REQUIRED");
            var version=decoded.groups().getFirst().terms().getFirst().constraints().stream()
                .filter(c->c.kind()==ConstraintKind.VERSION).findFirst().orElseThrow().evidence();
            assertEquals("17 "+suffix,version.text());
            assertEquals(version.text(),text.substring(version.start(),version.end()));
            String bare="Java 17 "+suffix;
            assertStrength(bare,decode(bare,"SINGLE","Java"),"UNKNOWN");
            String fragment=suffix.substring(suffix.indexOf(' ')+1);
            for(String name:List.of("17",fragment)) {
                var invalid=decode(text,"SINGLE",name);
                assertFalse(invalid.complete());
                assertEquals("VERSION_FRAGMENT",invalid.diagnostics().getFirst().reason());
            }
        }
        String text="Java 17 or higher or Kotlin required.";
        assertStrength(text,decode(text,"OR","Java","Kotlin"),"REQUIRED");
        assertFalse(decode(text,"SINGLE","Java").complete());
        for(String actualAlternative:List.of("Java 17 or Kotlin required.","Java 17 or Higher required.","Java 17 or higher-level Kotlin required.","Java 17 or higher and Kotlin or Scala required.","Java or equivalent required.")) {
            assertFalse(decode(actualAlternative,"SINGLE","Java").complete(),actualAlternative);
        }
    }

    @Test void versionRangesPreserveOriginalGermanOffsetsAndLocalStrength() {
        String range = "17.0.2\tODER ho\u0308her";
        String text = "📌 Java V" + range + " ERWU\u0308NSCHT.";
        var decoded = decode(text, "SINGLE", "Java");
        assertTrue(decoded.complete());
        var java = decoded.groups().getFirst().terms().getFirst();
        var evidence = java.constraints().stream().filter(c -> c.kind() == ConstraintKind.VERSION)
            .findFirst().orElseThrow().evidence();
        assertEquals(range, evidence.text());
        assertEquals(text.indexOf(range), evidence.start());
        assertEquals(text.substring(evidence.start(), evidence.end()), evidence.text());
        var result = new AdvisoryImportance(text, decoded.groups()).interpret(java);
        assertEquals("PREFERRED", result.strength().name());
        assertEquals("EXPLICIT", result.origin());
        assertEquals("VERSION_FRAGMENT", decode(text, "SINGLE", "ho\u0308her").diagnostics().getFirst().reason());
    }

    @Test void rangeRecognitionRequiresExactContinuationAndPreservesRealAlternatives() {
        for (String gap : List.of("1234 or higher", "1.2.3.4 or later", "١٧ or higher", "17 or Higher",
                "17 oder Höher", "17 or neuer", "17 oder later", "17 or higherrequired", "17 or higher requiredX",
                "17 or higher-level", "17 or higher\nrequired", "x17 or above")) {
            assertEquals(gap, AdvisoryContract.withoutVersionRanges(gap), gap);
        }
        assertEquals(" .", AdvisoryContract.withoutVersionRanges("17 or higher."));
        assertEquals("  required.", AdvisoryContract.withoutVersionRanges("17 OR later required."));
        assertEquals("  und  .", AdvisoryContract.withoutVersionRanges("17 oder höher und v21 oder neuer."));
        for (String text : List.of("Java or Kotlin.", "Java 17 or Kotlin.", "Java 17 oder höher oder Kotlin.")) {
            assertTrue(decode(text, "OR", "Java", "Kotlin").complete(), text);
            assertFalse(decode(text, "SINGLE", "Java").complete(), text);
        }
    }

    @Test void educationAlternativeDoesNotConsumeAnIndependentExperienceClause() {
        String text="Bachelor's degree in Computer Science or equivalent, and 5+ years of Java.";
        var decoded=decode(text,"SINGLE","Java");
        assertStrength(text,decoded,"UNKNOWN");
        assertTrue(decoded.groups().getFirst().terms().getFirst().constraints().stream().anyMatch(c->c.kind()==ConstraintKind.YEARS&&c.evidence().text().contains("5+ years")));
        text="Mandatory Bachelor's degree in Computer Science or equivalent, and 5+ years of Java.";
        assertStrength(text,decode(text,"SINGLE","Java"),"UNKNOWN");
        assertFalse(decode("Java or equivalent, and 5+ years of Spring.","SINGLE","Java").complete());
        String alternative="Bachelor's degree in Computer Science or equivalent, and 5+ years of Java or Kotlin.";
        assertFalse(decode(alternative,"SINGLE","Java").complete());
        assertStrength(alternative,decode(alternative,"OR","Java","Kotlin"),"UNKNOWN");
    }

    @Test void explicitPreferenceSeparatesConjoinedRequirementsWithoutSplittingSerialAlternatives() {
        for(String prefix:List.of("ideally","preferably","nice to have","idealerweise","vorzugsweise","wünschenswert")) {
            boolean german=List.of("idealerweise","vorzugsweise","wünschenswert").contains(prefix);
            String text=(german?"Kenntnisse in Java und Spring, ":"Knowledge of Java and Spring, ")+prefix+" Kotlin "+(german?"oder":"or")+" Scala.";
            assertStrength(text,decode(text,"SINGLE","Java"),"UNKNOWN");
            assertStrength(text,decode(text,"SINGLE","Spring"),"UNKNOWN");
            assertStrength(text,decode(text,"OR","Kotlin","Scala"),"PREFERRED");
            assertFalse(decode(text,"SINGLE","Kotlin").complete());
            assertFalse(decode(text,"OR","Spring","Kotlin","Scala").complete());
        }
        for(String name:List.of("Docker","Java","Kotlin"))assertFalse(decode("Docker, Java or Kotlin.","SINGLE",name).complete());
        assertFalse(decode("Docker, Java or Kotlin.","OR","Java","Kotlin").complete());
        assertStrength("Docker, Java or Kotlin.",decode("Docker, Java or Kotlin.","OR","Docker","Java","Kotlin"),"UNKNOWN");
        assertFalse(decode("Docker, ideally Java or Kotlin.","OR","Java","Kotlin").complete());
        assertFalse(decode("Java and Spring or Kotlin.","SINGLE","Java").complete());
        assertFalse(decode("Java or Kotlin.","OR","Java","Java").complete());
        assertFalse(decode("Docker, Java or Kotlin.","OR","Docker","Java").complete());
        assertFalse(decode("Docker, Java or Kotlin.","OR","Docker","Kotlin").complete());
    }

    @Test void versionNearMissWithLongWhitespaceRemainsBounded() {
        String text="Java 17"+" ".repeat(12_000)+"or higher-level Kotlin required.";
        var document=json.createObjectNode().put("complete",true);
        document.putArray("groups").add(group("SINGLE",skill("Java","Java 17")));
        assertTimeout(java.time.Duration.ofSeconds(2),()-> {
            var decoded=contract.decode(document.toString(),new SourceDTO("1","rev",text),dictionary);
            assertFalse(decoded.complete());
            assertEquals("SPLIT_ALTERNATIVE",decoded.diagnostics().getFirst().reason());
        });
    }

    @Test void clippedPreferenceDoesNotBecomeMandatoryAndLegacyStrengthIsUnchanged() {
        String text="Requirements:\nideally Java or Kotlin.";
        var source=new SourceDTO("1","rev",text);
        var document=json.createObjectNode().put("complete",true);
        document.putArray("groups").add(group("OR",skill("Java","Java or Kotlin"),skill("Kotlin","Java or Kotlin")));
        var decoded=contract.decode(document.toString(),source,dictionary);
        assertStrength(text,decoded,"UNKNOWN");
        var java=decoded.groups().getFirst().terms().getFirst();
        var leaf=new LeafDTO(Kind.TECHNOLOGY,java.name(),java.evidence(),java.section(),java.strengthEvidence(),java.constraints(),true);
        assertEquals("REQUIRED",new RequirementLexicons(dictionary).strength(leaf,source).strength().name());
        String negated="Java not ideally required.";
        assertStrength(negated,decode(negated,"SINGLE","Java"),"UNKNOWN");
    }

}
