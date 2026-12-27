package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;

import static org.junit.jupiter.api.Assertions.*;
class AdvisoryPrivacyTest {
    private static final String JAVA = "Java";
    private static final String KOTLIN = "Kotlin";
    private static final String KAFKA = "Kafka";
    private static final String OPERATOR = "operator";
    private static final String MESSAGE_CONTENT = "/messages/0/content";
    private static final String QUEUE_LINE = "Message Queue\n";
    private static final String EMAIL = "jobs@example.invalid";
    private static final String CONTACT_NAME = "Max Beispiel";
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
    @Test void productionMaskRetainsTechnicalOffsetsAcrossContactBlocks() {
        var gateway = new AdvisoryGateway(json);
        for (String contact : new String[]{"Alice Example\nExample Avenue 1, 12345 Berlin",
                "Max Beispiel\r\nMusterstraße 3\n10115 Berlin",
                "Max Beispiel\nMusterstraße 3\n10115 Berlin", "Recruiter: Jane Example\nwww.example.invalid"}) {
            String technical = "Requirements:\nJava 21 required\nSQL Server 2022 experience";
            String text = contact + "\n" + technical;
            String publicText = AdvisoryContract.publicDescription(text);
            assertEquals(text.length(), publicText.length());
            assertTrue(publicText.substring(0, contact.length()).isBlank());
            assertEquals(text.indexOf(technical), publicText.indexOf(technical));
            assertEquals(publicText, json.readTree(gateway.prepare(text).bytes()).at(MESSAGE_CONTENT).asString());
            assertTrue(decode(text, group("Java 21 required", JAVA)).complete());
        }
    }

    @Test void enforcesSerializedRequestAndReservationBoundaries() {
        var gateway = new AdvisoryGateway(json);
        int overhead = gateway.prepare("a").bytes().length - 1;
        String text = "a".repeat(AdvisoryConfiguration.MAX_REQUEST_BYTES - overhead);
        var request = gateway.prepare(text);
        assertEquals(AdvisoryConfiguration.MAX_REQUEST_BYTES, request.bytes().length);
        assertTrue(request.reservation() > 0 && request.reservation() <= 50_000);
        assertThrows(IllegalArgumentException.class, () -> gateway.prepare(text + "a"));
    }

    @Test void localPhonesAndRecruitmentProseStayOutsideTheRequest() {
        var gateway = new AdvisoryGateway(json);
        for (String contact : new String[]{"Telefon: 0711 123456", "089 123456-0", "Tel. 0711123456",
                "Fon 089 123456", "Mobil: 0151 12345678", "Phone: +49 711 123456",
                "Bei Fragen wende dich an Max Beispiel", "Kontakt: Max Beispiel", "test@example.invalid"}) {
            String text = "📌 Java 21 required; " + contact + "; Kafka preferred";
            var masked = AdvisoryContract.publicDescription(text);
            assertEquals(text.replace(contact, " ".repeat(contact.length())), masked);
            assertEquals(masked, json.readTree(gateway.prepare(text).bytes()).at(MESSAGE_CONTENT).asString());
            var saved = decode(text, group("Kafka preferred", KAFKA));
            assertEquals(text.indexOf(KAFKA), saved.groups().getFirst().terms().getFirst().evidence().start());
            assertTrue(decode(text, group(contact, contact)).groups().isEmpty());
        }
    }

    @Test void contactNameBeforeTitleDoesNotLeakAcrossTheClause() {
        String line = "Java 21 required; Max Beispiel ist deine Ansprechperson im Team";
        assertEquals("Java 21 required;", AdvisoryContract.publicDescription(line).strip());
    }

    @Test void standaloneContactMasksOnlyThePreviousSignatureAcrossBlankLines() {
        for (String name : new String[]{CONTACT_NAME, "Élodie Ö", "Jörg M.", "Alice Spring", "Zoë Müller"}) {
            assertSignatureMask(name, EMAIL, "\n\n");
        }
        for (String phone : new String[]{"+49 711 123456", "Phone: 0711 123456", "089 123456-0", "0711123456"}) {
            assertSignatureMask("  Léa\tB  ", phone, "\r\n \t\r\n");
        }
    }

    private void assertSignatureMask(String name, String contact, String gap) {
        String prefix = "📌 Java required\r\n";
        String suffix = " \r\nKotlin preferred";
        String source = prefix + name + gap + " " + contact + suffix;
        String expected = prefix + " ".repeat(name.length()) + gap + " " + " ".repeat(contact.length()) + suffix;
        assertPreparedMask(source, expected);
        assertEquals(source.indexOf(KOTLIN), AdvisoryContract.publicDescription(source).indexOf(KOTLIN));
    }

    @Test void contactAdjacentQualificationsAndInlineEmailKeepTechnicalContext() {
        for (String skill : new String[]{"Java Spring", "Spring Boot", "Microsoft Azure", "Amazon Web Services",
                "Java and Kotlin", "Technical Qualifications", "Required Skills", "Java Development", "Java 21 required"}) {
            String prefix = skill + "\n";
            assertPreparedMask(prefix + EMAIL, prefix + " ".repeat(EMAIL.length()));
        }
        String inline = "Message Queue\nMaintain " + EMAIL + " integrations with Kafka";
        assertPreparedMask(inline, inline.replace(EMAIL, " ".repeat(EMAIL.length())));
        String previous = QUEUE_LINE + CONTACT_NAME + "\n";
        assertPreparedMask(previous + EMAIL, QUEUE_LINE + " ".repeat(CONTACT_NAME.length()) + "\n"
            + " ".repeat(EMAIL.length()));
    }

    private void assertPreparedMask(String source, String expected) {
        String masked = AdvisoryContract.publicDescription(source);
        assertEquals(source.length(), masked.length());
        assertEquals(expected, masked);
        var prepared = new AdvisoryGateway(json).prepare(source);
        assertEquals(masked, json.readTree(prepared.bytes()).at(MESSAGE_CONTENT).asString());
    }

    @Test void recruitmentTitlesMaskNamesWithoutHidingTechnicalWork() {
        for (String title : new String[]{"HR Business Partner", "People Partner", "Personalreferentin", "Personalreferent/in"}) {
            assertTrue(AdvisoryContract.publicDescription(CONTACT_NAME + "\n" + title).isBlank());
        }
        for (String work : new String[]{"Du bist Ansprechpartner für Java und Kafka.",
                "People analytics and HR systems", "2024 hours of Java experience", "Java 21.0.4 and 5 years of SQL"}) {
            assertEquals(work, AdvisoryContract.publicDescription(work));
        }
    }

    @Test void standaloneHeadingEndsPublicContentButInlineContactDoesNot() {
        String prefix = "📌 Java required\r\n";
        for (String heading : new String[]{"Ansprechpartner:", "Contact person:", "Kontakt", "Recruiter"}) {
            String tail = heading + "\r\nAlice Example\n\nRequirements:\nKotlin";
            assertPreparedMask(prefix + tail, prefix + tail.replaceAll("[^\\r\\n]", " "));
        }
        String inline = "Du bist Ansprechpartner für Java.\nSpring preferred";
        assertPreparedMask(inline, inline);
        String clause = "Für fachliche Fragen steht Alice Example unter +43 1 2345678 zur Verfügung";
        assertPreparedMask(clause + "; Java", " ".repeat(clause.length()) + "; Java");
        String technical = "ISO 27001, IEC 61508, Java 17/21, 2019-2026, EUR 65 000 - 90 000";
        assertPreparedMask(technical, technical);
    }

    @Test void nationalPlansAndInternationalNumbersDoNotNeedRegionMetadata() {
        for (String number : new String[]{"030 12345678", "01 2345 67 890", "+43 1 2345678", "+44 20 7946 0958"}) {
            String prefix = "📌 Office ";
            assertPreparedMask(prefix + number + "; Java", prefix + " ".repeat(number.length()) + "; Java");
        }
    }

    @Test void germanContactFormsPreserveOriginalEvidenceOffsets() {
        String prefix = "📌 Java; ";
        String suffix = "; Kotlin";
        for (String cue : new String[]{"für", "FÜR", "fu\u0308r", "FU\u0308R"}) {
            String contact = cue + " Fragen " + CONTACT_NAME;
            String source = prefix + contact + suffix;
            assertPreparedMask(source, prefix + " ".repeat(contact.length()) + suffix);
            var evidence = decode(source, group(KOTLIN, KOTLIN)).groups().getFirst().terms().getFirst().evidence();
            assertEquals(source.indexOf(KOTLIN), evidence.start());
            assertEquals(source.length(), evidence.end());
            assertEquals(KOTLIN, source.substring(evidence.start(), evidence.end()));
        }
    }

    @Test void germanPreferenceProtectsTechnicalPrefixBeforeContactLabel() {
        for (String word : new String[]{"erwünscht", "ERWÜNSCHT", "erwu\u0308nscht", "ERWU\u0308NSCHT"}) {
            String prefix = "Spring Boot " + word + " ";
            String contact = "Kontakt: " + CONTACT_NAME;
            assertPreparedMask(prefix + contact, prefix + " ".repeat(contact.length()));
        }
    }

    @Test void postalFormatsKeepTheirCaseRulesAndSectionExceptions() {
        for (String address : new String[]{"A-1010 Wien", "DE-12345 Berlin", "1010 Wien",
                "Example 7, 1010 Wien", "15 Sample RoAd NY 12345", "8 Example LANE CA 12345-1234"}) {
            assertPreparedMask(address, " ".repeat(address.length()));
        }
        for (String technical : new String[]{"de-12345 Berlin", "12345 berlin", "Example 7, 1010 wien",
                "2024 Java Experience", "Requirements, 12345 Berlin", "Optional Drive CA 12345"}) {
            assertPreparedMask(technical, technical);
        }
    }

    @Test void longGermanNearMissPreservesTechnicalTextBeforeDecomposedContact() {
        String prefix = "FU\u0308R FRAGENX ".repeat(1200) + "; Spring Boot ERWU\u0308NSCHT; ";
        String contact = "FU\u0308R FRAGEN " + CONTACT_NAME;
        assertPreparedMask(prefix + contact, prefix + " ".repeat(contact.length()));
    }

    @Test void longPostalNearMissKeepsBlankLinesAndHeadingBoundary() {
        String prefix = "Example Street " + "Road, ".repeat(2500) + "1234X\r\n  \r\n";
        String tail = "Kontakt:\n📌 " + CONTACT_NAME;
        assertPreparedMask(prefix + tail, prefix + " ".repeat("Kontakt:".length()) + "\n"
            + " ".repeat(tail.length() - "Kontakt:\n".length()));
    }
}
