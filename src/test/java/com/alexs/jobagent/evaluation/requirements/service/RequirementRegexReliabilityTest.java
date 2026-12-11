package com.alexs.jobagent.evaluation.requirements.service;

import static org.junit.jupiter.api.Assertions.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.Strength;
import com.alexs.jobagent.evaluation.requirements.model.ProposedSkillDictionary;
import java.time.Duration;
import java.util.List;
import org.junit.jupiter.api.Test;

class RequirementRegexReliabilityTest {
    private final RequirementLexicons lexicons = new RequirementLexicons();
    private final DictionaryRequirementScanner scanner = new DictionaryRequirementScanner(ProposedSkillDictionary.create());

    @Test void finiteHeadingsPreserveAcceptedPrefixesAndRejectedTails() {
        for (String line : List.of("Your tasks (day-to-day)", "Our responsibilities include Java",
                "Deine Aufgaben", "IHRE Aufgaben (Docker)", "Tech stack / Java", "Technology stack", "TECH STAC\u212A",
                "our backend tech stack (Docker)", "OUR backend TECHNOLOGY STACK - Java",
                "our   tech stack", "What we offer / benefits", "Was wir bieten (Java)", "Why join us!")) {
            assertTrue(RequirementLexicons.otherHeading(line), line);
        }
        for (String line : List.of("our tech stack", "our  tech stack", "tech stack!", "what we offer?",
                "why join us!!", "your tasksExtra", "Unsere Aufgabengebiete", "our x tech stack!",
                "our x\u2028tech stack", "your tasks\u0085")) {
            assertFalse(RequirementLexicons.otherHeading(line), line);
        }
    }

    @Test void suffixRemovalPreservesAsciiSpacesCaseAndTerminalLineBoundaries() {
        for (String ending : List.of("", "\n", "\r", "\r\n", "\u0085", "\u2028", "\u2029")) {
            assertEquals("Java" + ending, RequirementLexicons.stripSpacedSuffix(
                    "Java     ReQuIrEd" + ending, "required", "preferred"));
            assertEquals("Docker" + ending, RequirementLexicons.stripSpacedSuffix(
                    "Docker WÜNSCHENSWERT" + ending, "wünschenswert"));
        }
        assertEquals("Java", RequirementLexicons.stripSpacedSuffix("Java requ\u0131red", "required"));
        assertEquals("Docker wu\u0308nschenswert", RequirementLexicons.stripSpacedSuffix("Docker wu\u0308nschenswert", "wünschenswert"));
        for (String text : List.of("Java required ", "Java\tRequired", "Java\u00a0required", "required", "Java requiredX")) {
            assertEquals(text, RequirementLexicons.stripSpacedSuffix(text, "required"));
        }

    }

    @Test void scannerRetainsEvidenceOffsetsAndPerOperandStrength() {
        String text = "Requirements:\n- Java     REQUIRED\nPreferred skills: Docker WÜNSCHENSWERT";
        var source = new SourceDTO("synthetic-reliability", "r1", text);
        var document = scanner.scan(source);
        assertEquals(Status.COMPLETE, document.status());
        assertEquals(2, document.groups().size());
        LeafDTO required = (LeafDTO) document.groups().get(0);
        LeafDTO preferred = (LeafDTO) document.groups().get(1);
        assertEquals("Java", required.name()); assertEquals("Docker", preferred.name());
        assertEquals(Strength.REQUIRED, lexicons.strength(required, source).strength());
        assertEquals(Strength.PREFERRED, lexicons.strength(preferred, source).strength());
        for (var leaf : List.of(required, preferred)) {
            assertEquals(leaf.evidence().text(), text.substring(leaf.evidence().start(), leaf.evidence().end()));
            assertEquals(text.indexOf(leaf.evidence().text()), leaf.evidence().start());
        }
    }

    @Test void constraintEvidenceKeepsOriginalSpellingOffsetsAndUnknownFallbacks() {
        String text = "Java mindestens 3,5 Jahre, version 21; Deutsch B2";
        var quote = new QuoteDTO(7, 7 + text.length(), text);
        var technology = lexicons.scanConstraints(quote, Kind.TECHNOLOGY, "Java");
        assertEquals(List.of("mindestens 3,5 Jahre", "version 21"), technology.stream().map(c -> c.evidence().text()).toList());
        for (var c : technology) {
            assertEquals(c.evidence().text(), text.substring(c.evidence().start() - 7, c.evidence().end() - 7));
        }
        assertTrue(lexicons.scanConstraints(quote, Kind.LANGUAGE, "Deutsch").stream().anyMatch(c -> c.evidence().text().equals("B2")));
        String unsupported = "Java needs several years on the latest version";
        var fallback = lexicons.scanConstraints(new QuoteDTO(0, unsupported.length(), unsupported), Kind.TECHNOLOGY, "Java");
        assertEquals(2, fallback.size());
        assertTrue(fallback.stream().allMatch(c -> c.evidence().text().equals(unsupported)));
        assertFalse(RequirementLexicons.containsOnSingleLine("Java\u2028latest", "latest"));
    }

    @Test void unknownNamesWithConstraintsAreNotPromotedAndShortAliasesKeepTheirContextGuard() {
        for (String term : List.of("Temporal-Kenntnissen", "Temporal-Erfahrung", "Temporal 3", "Temporal B2")) {
            var source = new SourceDTO("synthetic-terms", "r1", "Required skills: " + term);
            var document = scanner.scan(source);
            assertEquals(Status.PARTIAL, document.status(), term);
            assertTrue(document.groups().stream().allMatch(n -> n instanceof LeafDTO leaf
                    && leaf.kind() == Kind.UNKNOWN), term);
        }
        var technical = scanner.scan(new SourceDTO("synthetic-terms", "r1", "Required skills: Temporal"));
        assertEquals(Status.COMPLETE, technical.status());
        assertEquals(Kind.TECHNOLOGY, ((LeafDTO) technical.groups().getFirst()).kind());
        for (String text : List.of("Requirements:\nGo programming language required",
                "Anforderungen:\nGo Kenntnisse erforderlich")) {
            var document = scanner.scan(new SourceDTO("synthetic-terms", "r2", text));
            assertTrue(document.groups().stream().anyMatch(n -> n instanceof LeafDTO leaf
                    && leaf.name().equals("Go") && leaf.kind() == Kind.TECHNOLOGY), text);
        }
        var ordinary = scanner.scan(new SourceDTO("synthetic-terms", "r3", "Requirements:\nWe go to Berlin"));
        assertTrue(ordinary.groups().stream().noneMatch(n -> n instanceof LeafDTO leaf
                && leaf.kind() == Kind.TECHNOLOGY));
    }

    @Test void adversarialInputsRemainBoundedWithoutClippingOrTimingClaims() {
        // A broad timeout detects runaway algorithms; it is not an R4 latency benchmark.
        assertTimeoutPreemptively(Duration.ofSeconds(10), () -> {
            String heading = "our " + "word ".repeat(19_000) + "technology stack";
            assertTrue(heading.length() <= RequirementsPolicy.MAX_INPUT_CHARACTERS);
            assertTrue(RequirementLexicons.otherHeading(heading));
            assertFalse(RequirementLexicons.otherHeading(heading + "!"));
            assertEquals(Status.PARTIAL, scanner.scan(new SourceDTO("synthetic-long", "r1", heading)).status());
            String spaces = "Java" + " ".repeat(RequirementsPolicy.MAX_INPUT_CHARACTERS - 5) + "x";
            assertEquals(spaces, RequirementLexicons.stripSpacedSuffix(spaces, "required", "preferred"));
            String noMatch = "x".repeat(RequirementsPolicy.MAX_INPUT_CHARACTERS);
            assertFalse(RequirementLexicons.containsOnSingleLine(noMatch, "year", "jahre", "latest"));
            assertTrue(RequirementLexicons.containsOnSingleLine(noMatch.substring(6) + "latest", "latest"));
            var truncated = scanner.scan(new SourceDTO("synthetic-long", "r2", "Required skills: " + " ".repeat(1900) + "Temporal 99"));
            assertNotEquals(Status.COMPLETE, truncated.status());
        });
    }
}
