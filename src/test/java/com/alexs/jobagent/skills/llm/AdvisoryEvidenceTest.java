package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;

import static org.junit.jupiter.api.Assertions.*;
class AdvisoryEvidenceTest {
    private static final String JAVA = "Java";
    private static final String OPERATOR = "operator";
    private final JsonMapper json = new JsonMapper();
    private ObjectNode group(String quote, String... names) {
        var node = json.createObjectNode().put("role", "QUALIFICATION").put("importance", "REQUIRED")
            .put(OPERATOR, names.length == 1 ? "SINGLE" : "OR");
        var terms = node.putArray("terms");
        for (String name : names) terms.addObject().put("name", name).put("kind", "TECHNOLOGY").put("quote", quote);
        return node;
    }

    private AdvisoryContract.Decoded decode(String text, ObjectNode... groups) {
        var root = json.createObjectNode().put("complete", true);
        var values = root.putArray("groups");
        for (var group : groups) values.add(group);
        return new AdvisoryContract().decode(root.toString(), new SourceDTO("1", "rev", text));
    }
    @Test void documentTrimmingPreservesTheSerializedStorageLimit() {
        String quote = "Java " + "ü".repeat(1450);
        var groups = new ObjectNode[64];
        for (int i = 0; i < groups.length; i++) groups[i] = group("[" + i + "] " + quote, JAVA);
        var text = java.util.stream.IntStream.range(0, groups.length).mapToObj(i -> "[" + i + "] " + quote)
            .collect(java.util.stream.Collectors.joining("\n"));
        var decoded = decode(text, groups);
        assertFalse(decoded.complete());
        assertTrue(decoded.diagnostics().stream().anyMatch(d -> "DOCUMENT_BOUND".equals(d.reason())));
        assertTrue(json.writeValueAsBytes(decoded.groups()).length <= 140_000);
        assertTrue(json.writeValueAsBytes(decoded).length < 256_000);
    }

    @Test void matchingEquivalentsKeepOriginalUtf16Spans() {
        for (String separator : new String[]{"\u00a0","\u202f","\u2009","‐","‑","‒","–","—","―","−","’","“","\u00ad"}) {
            String name = "Cloud" + separator + "API";
            String key = switch (separator) {
                case "\u00a0","\u202f","\u2009" -> " ";
                case "’" -> "'";
                case "“" -> "\"";
                case "\u00ad" -> "";
                default -> "-";
            };
            String candidate = "Cloud" + key + "API";
            var term = decode("📌 " + name, group(candidate, candidate)).groups().getFirst().terms().getFirst();
            assertEquals(name, term.name());
            assertEquals(name, term.evidence().text());
            assertEquals(3, term.evidence().start());
            assertEquals(3 + name.length(), term.evidence().end());
        }
    }

    @Test void ambiguousCanonicalSpansAndMasksAreRejected() {
        assertTrue(decode("A–B A-B", group("A-B", "A-B")).groups().isEmpty());
        assertTrue(decode("Java and Java", group("Java and Java", JAVA)).groups().isEmpty());
        String text = "Java jobs@example.invalid Spring";
        assertTrue(decode(text, group(AdvisoryContract.publicDescription(text), JAVA)).groups().isEmpty());
        assertTrue(decode(text, group(text, JAVA)).groups().isEmpty());
    }

    @Test void technicalNamesKeepPunctuationAndCase() {
        for (String name : new String[]{"C++","C#",".NET","F#","Node.js","ISO 27001","Java 17+","CI/CD"}) {
            assertTrue(decode(name + ".", group(name, name)).complete(), name);
        }
        for (String text : new String[]{"JavaScript","Java１","Java.NET","Java+","Java#","Java_2","java","Ｊava"}) {
            assertTrue(decode(text, group(text, JAVA)).groups().isEmpty(), text);
        }
    }
}
