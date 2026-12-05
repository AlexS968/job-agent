package com.alexs.jobagent.source.service;

import static org.junit.jupiter.api.Assertions.*;

import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

class HimalayasFactsExtractorTest {
    private final JsonMapper json = new JsonMapper();
    private final HimalayasFactsExtractor extractor = new HimalayasFactsExtractor(json);

    @Test
    void storedPublicExamplesRetainFactsAndEvidence() throws Exception {
        var rows = json.readTree(getClass().getResourceAsStream("/himalayas/card-examples.json"));
        var generated = json.createArrayNode();
        for (var row : rows) {
            var facts = json.readTree(extractor.extract(row.path("raw").toString()));
            assertEquals(row.path("raw").path("companyName").asText(), facts.path("employer").asText());
            assertEquals("UNVERIFIED", facts.path("employerVerification").asText());
            assertFalse(facts.path("summary").asText().isBlank());
            assertTrue(facts.path("skills").size() > 0);
            for (var skill : facts.path("skills")) {
                assertFalse(skill.path("key").asText().isBlank());
                assertTrue(skill.path("evidence").asText().toLowerCase().contains(skill.path("name").asText().toLowerCase()));
            }
            generated.add(json.createObjectNode().set("raw", row.path("raw")).set("dateFacts", row.path("dateFacts")).set("facts", facts));
        }
        var micro = generated.get(0).path("facts");
        assertEquals(80, micro.path("salary").path("minSalary").asInt());
        assertEquals(120, micro.path("salary").path("maxSalary").asInt());
        assertEquals("hourly", micro.path("salary").path("period").asText());
        assertEquals("USD", micro.path("salary").path("currency").asText());
        assertEquals("WORLDWIDE", micro.path("remoteScope").asText());
        assertTrue(micro.path("workload").asText().contains("15"));
        assertTrue(micro.path("conditions").toString().contains("paid per task"));
        assertTrue(micro.path("skills").toString().contains("REQUIRED"));
        var austria = generated.get(1).path("facts");
        assertEquals("monthly", austria.path("salary").path("period").asText());
        assertEquals("AT_LEAST", austria.path("salary").path("qualifier").asText());
        assertEquals("Austria", austria.path("locationRestrictions").get(0).asText());
        assertEquals("38,5 Stunden pro Woche", austria.path("workload").asText());
        assertTrue(austria.path("skills").toString().contains("Vaadin"));
        assertTrue(austria.path("skills").toString().contains("PREFERRED"));
        var rock = generated.get(2).path("facts");
        assertFalse(rock.has("salary"));
        assertTrue(rock.path("conditions").toString().contains("Kundentermine"));
        assertTrue(rock.path("conditions").toString().contains("Frankfurt am Main"));
        assertTrue(rock.path("conditions").toString().contains("alle paar Wochen"));
        assertFalse(rock.path("conditions").toString().contains("Du arbeitest in Kundenprojekten"));
        assertEquals("überwiegend remote", rock.path("remoteEvidence").asText());
        assertTrue(rock.path("skills").toString().contains("Java oder Kotlin"));
        Path output = Path.of("target/generated-card-examples.json");
        Files.createDirectories(output.getParent());
        Files.writeString(output, generated.toPrettyString());
    }

    @Test
    void missingOrMalformedFactsAreNotInventedAndMarkupIsNotExecutable() {
        var facts = json.readTree(extractor.extract("{\"companyName\":null,\"minSalary\":\"80\",\"locationRestrictions\":[],\"description\":\"<script>Java</script><p>JavaScript development; Java is a plus.</p>\"}"));
        assertFalse(facts.has("employer"));
        assertFalse(facts.has("salary"));
        assertFalse(facts.has("remoteScope"));
        assertEquals(1, facts.path("skills").size());
        assertEquals("Java", facts.path("skills").get(0).path("name").asText());
        assertEquals("MENTIONED", facts.path("skills").get(0).path("requirement").asText());
        assertFalse(facts.path("description").asText().contains("<script>"));
        assertEquals(extractor.extract("{}"), extractor.extract("{}"));
        var late = json.readTree(extractor.extract(json.writeValueAsString(java.util.Map.of("description",
                "<p>" + "Context ".repeat(90) + "Java or Kotlin required here.</p>"))));
        assertTrue(late.path("skills").get(0).path("evidence").asText().contains("Java or Kotlin"));
    }
    @Test
    void explicitPriorityNegationAndEvidenceBoundaries() {
        String raw = json.writeValueAsString(java.util.Map.of("description",
                "<h3>Not required</h3><p>Java and rest after work.</p><h3>Required skills</h3>"
                + "<p>Java or Kotlin with REST APIs.</p><p>Java or Kotlin with REST APIs.</p>"
                + "<h3>Preferred qualifications</h3><p>Python and PostgreSQL</p>"));
        var facts = json.readTree(extractor.extract(raw));
        assertEquals("REQUIRED", facts.path("skills").get(0).path("requirement").asText());
        long javaCount = 0;
        for (var skill : facts.path("skills")) {
            if (skill.path("key").asText().equals("java")) {
                javaCount++;
                assertEquals("REQUIRED", skill.path("requirement").asText());
            }
            if (skill.path("key").asText().equals("rest")) assertTrue(skill.path("evidence").asText().contains("REST APIs"));
        }
        assertEquals(1, javaCount);
        assertEquals(1, facts.path("description").asText().split("Java or Kotlin with REST APIs.", -1).length-1);
        var negative = json.readTree(extractor.extract("{\"description\":\"<h3>Not required</h3><p>Java; take a rest afterwards.</p>\"}"));
        assertEquals("MENTIONED", negative.path("skills").get(0).path("requirement").asText());
        assertEquals(1, negative.path("skills").size());
        var negatedParagraph = json.readTree(extractor.extract("{\"description\":\"<h3>Required skills</h3><p>Java is not required.</p>\"}"));
        assertEquals("MENTIONED", negatedParagraph.path("skills").get(0).path("requirement").asText());
        var unicode = json.readTree(extractor.extract(json.writeValueAsString(java.util.Map.of("description",
                "<h3>Required</h3><p>"+"技術背景 ".repeat(80)+"Java or Kotlin with a complete closing phrase.</p>"))));
        assertTrue(unicode.path("skills").get(0).path("evidence").asText().contains("Java or Kotlin"));

    }

    @Test
    void explicitListCollectsKnownJavaAndUnknownTemporal() throws Exception {
        var facts = extractDescription("<p>Required skills: Java, Temporal</p>"
                + "<h3>Required skills</h3><ul><li>Design reliable workflows across multiple distributed systems</li></ul>");
        assertEquals("Java", facts.path("skills").get(0).path("name").asText());
        assertEquals("REQUIRED", facts.path("skills").get(0).path("requirement").asText());
        var candidate = facts.path("skillCandidates").get(0);
        assertEquals("Temporal", candidate.path("name").asText());
        assertEquals("temporal", candidate.path("key").asText());
        assertEquals("REQUIRED", candidate.path("requirement").asText());
        assertEquals("UNRECOGNIZED", candidate.path("status").asText());
        assertEquals("Required skills: Java, Temporal", candidate.path("evidence").asText());
        Files.writeString(Path.of("target/generated-skill-candidate-example.json"), facts.toPrettyString());
    }

    @Test
    void candidateRequirementsFollowExplicitSectionsAndInlinePrefixes() {
        var facts = extractDescription("<h3>Required skills</h3><ul><li>Temporal</li></ul>"
                + "<p>Preferred technologies: Cadence</p><h3>Technologies</h3><p>Dapr</p>");
        assertEquals("REQUIRED", facts.path("skillCandidates").get(0).path("requirement").asText());
        assertEquals("PREFERRED", facts.path("skillCandidates").get(1).path("requirement").asText());
        assertEquals("MENTIONED", facts.path("skillCandidates").get(2).path("requirement").asText());
    }

    @Test
    void identicalCandidateIsStoredOnceWithStrongestExplicitContext() {
        var facts = extractDescription("<p>Preferred skills: Temporal, Temporal</p>"
                + "<p>Required skills: Temporal</p><p>Required skills: Temporal</p>");
        assertEquals(1, facts.path("skillCandidates").size());
        assertEquals("REQUIRED", facts.path("skillCandidates").get(0).path("requirement").asText());
        assertEquals("Required skills: Temporal", facts.path("skillCandidates").get(0).path("evidence").asText());
    }

    @Test
    void ordinaryProseDoesNotBecomeUnknownTechnologyNames() {
        var facts = extractDescription("<p>We use Java and Temporal to coordinate reliable workflows.</p>");
        assertEquals(0, facts.path("skillCandidates").size());
        assertEquals(0, facts.path("unparsedRequirements").size());
        assertEquals("Java", facts.path("skills").get(0).path("name").asText());
        var underHeading = extractDescription("<h3>Technologies</h3><p>We use Temporal</p>");
        assertEquals(0, underHeading.path("skillCandidates").size());
        assertEquals("We use Temporal", underHeading.path("unparsedRequirements").get(0).path("text").asText());
    }

    @Test
    void complexRequirementIsPreservedAsTextInsteadOfAName() {
        String line = "Design reliable workflows across multiple distributed systems";
        var facts = extractDescription("<h3>Required skills</h3><ul><li>"+line+"</li></ul>");
        assertEquals(0, facts.path("skillCandidates").size());
        assertEquals(line, facts.path("unparsedRequirements").get(0).path("text").asText());
        assertEquals("REQUIRED", facts.path("unparsedRequirements").get(0).path("requirement").asText());
        assertFalse(facts.path("unparsedRequirements").get(0).path("truncated").asBoolean());
    }

    @Test
    void candidateExtractionIsStableAndDoesNotMergeAmbiguousLabels() {
        String raw = json.writeValueAsString(java.util.Map.of("description",
                "<p>Required technologies: Temporal, Node.js, NodeJS</p>"));
        String first = extractor.extract(raw);
        assertEquals(first, extractor.extract(raw));
        var facts = json.readTree(first);
        assertEquals(3, facts.path("skillCandidates").size());
        assertEquals("node.js", facts.path("skillCandidates").get(1).path("key").asText());
        assertEquals("nodejs", facts.path("skillCandidates").get(2).path("key").asText());
    }

    private tools.jackson.databind.JsonNode extractDescription(String html) {
        return json.readTree(extractor.extract(json.writeValueAsString(java.util.Map.of("description", html))));
    }

    @Test
    void micro1SentencesAreWholeRequirementsNotTechnologyFragments() throws Exception {
        var rows = json.readTree(getClass().getResourceAsStream("/himalayas/card-examples.json"));
        var facts = json.readTree(extractor.extract(rows.get(0).path("raw").toString()));
        assertEquals(0, facts.path("skillCandidates").size());
        var texts = new java.util.ArrayList<String>();
        for (var item : facts.path("unparsedRequirements")) texts.add(item.path("text").asText());
        assertTrue(texts.contains("Deep understanding of algorithms, data structures, and performance tuning."));
        assertTrue(texts.contains("Track record of success in collaborative, cross-functional teams, ideally in remote settings."));
        assertTrue(facts.path("skills").toString().contains("JAVA"));
        var explicit = extractDescription("<p>Required skills: Java, Temporal</p>");
        assertEquals("Java", explicit.path("skills").get(0).path("name").asText());
        assertEquals("Temporal", explicit.path("skillCandidates").get(0).path("name").asText());
    }

    @Test
    void additionalCollectionsAreBoundedForLargeNonAsciiDescription() {
        StringBuilder html = new StringBuilder("<h3>Required skills</h3>");
        for (int i=0;i<150;i++) {
            html.append("<p>Required skills: Java, Temporal").append(i).append("</p>");
            html.append("<p>Design reliable workflows ").append(i).append(" ")
                    .append("技術設計 😀 ".repeat(180)).append("</p>");
        }
        var facts = extractDescription(html.toString());
        assertTrue(facts.path("skillCandidates").size() <= 32);
        assertTrue(facts.path("unparsedRequirements").size() <= 16);
        assertTrue(facts.path("skillCandidatesTruncated").asBoolean());
        assertTrue(facts.path("unparsedRequirementsTruncated").asBoolean());
        for (var candidate : facts.path("skillCandidates")) {
            assertTrue(candidate.path("name").asText().length()<=80);
            assertTrue(candidate.path("key").asText().getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=320);
            assertTrue(candidate.path("evidence").asText().getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=512);
        }
        for (var text : facts.path("unparsedRequirements")) {
            assertTrue(text.path("text").asText().getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=1024);
            assertTrue(text.path("truncated").asBoolean());
        }
        assertTrue(facts.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=64000);
        assertTrue(HimalayasFactsSize.storageBytes(facts,json)<=64000);
    }

    @Test
    void finalUtf8JsonBudgetPreservesTruncationFlags() {
        var map = new java.util.LinkedHashMap<String,Object>();
        map.put("version", "himalayas-facts-v1");
        map.put("description", "技術設計 😀 ".repeat(16000));
        String output = HimalayasFactsSize.serialize(map,json);
        var facts = json.readTree(output);
        assertTrue(output.getBytes(java.nio.charset.StandardCharsets.UTF_8).length<=64000);
        assertTrue(facts.path("factsTruncated").asBoolean());
        assertTrue(facts.path("descriptionTruncated").asBoolean());
        assertFalse(facts.path("description").asText().isEmpty());
    }

}
