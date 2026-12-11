package com.alexs.jobagent.evaluation.requirements;

import static org.junit.jupiter.api.Assertions.*;
import static com.alexs.jobagent.evaluation.requirements.ContractFixtures.*;

import com.alexs.jobagent.evaluation.requirements.dto.*;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.*;
import com.alexs.jobagent.evaluation.requirements.service.*;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import java.util.*;
import org.junit.jupiter.api.Test;

/** Additional synthetic controls; the frozen before-fix corpus and annotations are unchanged. */
class RequirementsBaselineCorrectionTest {
    private final SkillDictionary dictionary = new SkillDictionaryConfiguration().reviewedSkillDictionary();
    private final DictionaryRequirementScanner scanner = new DictionaryRequirementScanner(dictionary);
    private final RequirementMatcher matcher = new RequirementMatcher(dictionary, RequirementsPolicy.approvedB());

    private InventoryDTO inventory() {
        var skills = new HashMap<SkillId, CapabilityDTO>();
        dictionary.aliases().values().forEach(id -> skills.put(id, CapabilityDTO.level(Level.GOOD)));
        return new InventoryDTO("synthetic-correction-v1", skills);
    }
    private MatchResultDTO run(String text) {
        var source = source(text);
        var document = scanner.scan(source);
        new RequirementContractValidator().validate(document, source);
        return matcher.match(document, source, inventory());
    }
    private List<LeafDTO> leaves(NodeDTO node) {
        if (node instanceof LeafDTO leaf) return List.of(leaf);
        return ((GroupDTO) node).children().stream().flatMap(child -> leaves(child).stream()).toList();
    }
    @Test void taskBoundariesWithPunctuationNumbersAndSkillsResetScannerAndMatcherScope() {
        for (String heading : List.of("Your tasks (day-to-day)", "Your tasks & responsibilities", "Why join us?",
                "Our Java tech stack", "Deine Aufgaben (im Alltag)", "Unsere Aufgaben / Projekte 2027",
                "Team / Benefits 2027", "Your tasks and responsibilities across our international product teams")) {
            var source = source("Requirements:\n- Java\n" + heading + "\n- Docker");
            var raw = scanner.scan(source);
            assertEquals(2, raw.groups().size(), heading);
            var result = matcher.match(raw, source, inventory());
            assertEquals(Strength.REQUIRED, result.groups().getFirst().strength(), heading);
            var mention = result.groups().get(1);
            assertEquals("SOURCE_MENTION", mention.reason(), heading);
            assertEquals(Strength.UNKNOWN, mention.strength()); assertNull(mention.outcome());
            assertTrue(mention.displayOnly());
            assertEquals(1, result.summary().values().stream().flatMap(counts -> counts.values().stream()).mapToInt(Integer::intValue).sum());
            // Correct annotated input and a falsely retained old section both use actual source boundaries.
            var leaf = (LeafDTO) raw.groups().get(1);
            for (QuoteDTO section : Arrays.asList(null, ((LeafDTO) raw.groups().getFirst()).section())) {
                var attributed = new LeafDTO(leaf.kind(), leaf.name(), leaf.evidence(), section, leaf.strengthEvidence(), leaf.constraints(), true);
                var control = matcher.match(doc(source, attributed), source, inventory()).groups().getFirst();
                assertEquals("SOURCE_MENTION", control.reason(), heading); assertNull(control.outcome());
            }
        }
    }
    @Test void experienceStatementsDoNotTerminateRequirementsButActualHeadingsStillDo() {
        for (String statement : List.of("Experience building backend systems", "Knowledge of distributed services",
                "Erfahrung mit verteilten Systemen", "Kenntnisse in verteilten Systemen")) {
            for (String heading : List.of("Requirements:", "Anforderungen:", "Preferred skills:")) {
                var result = run(heading + "\n" + statement + "\n- Java");
                assertEquals(2, result.groups().size(), statement);
                var experience = result.groups().getFirst();
                assertEquals(Kind.EXPERIENCE, ((LeafDTO) experience.requirement()).kind());
                assertEquals(statement, ((LeafDTO) experience.requirement()).name());
                assertEquals(Outcome.NOT_ASSESSED, experience.outcome());
                var technology = result.groups().get(1);
                assertFalse(technology.displayOnly()); assertEquals(Outcome.COVERED, technology.outcome());
                assertEquals(RequirementLexicons.section(heading), technology.strength());
            }
        }
        assertEquals("SOURCE_MENTION", run("Requirements:\n- Java\nYour tasks:\n- Docker").groups().get(1).reason());
    }
    @Test void unknownNfdNamesRetainOriginalSpellingWithoutDictionaryExpansion() {
        for (String name : List.of("Cafe\u0301", "U\u0308berTech", "Temporal")) {
            var source = source("Required skills: " + name); var output = scanner.scan(source);
            assertEquals(Status.COMPLETE, output.status());
            var leaf = (LeafDTO) output.groups().getFirst();
            assertEquals(name, leaf.name()); assertEquals(Kind.TECHNOLOGY, leaf.kind());
            assertTrue(dictionary.resolve(name).isEmpty());
            assertEquals(source.text().substring(leaf.evidence().start(), leaf.evidence().end()), leaf.evidence().text());
            var result = matcher.match(output, source, inventory()).groups().getFirst();
            assertEquals(Strength.REQUIRED, result.strength()); assertEquals(Outcome.NOT_ASSESSED, result.outcome());
        }
    }
    @Test void overlappingAliasesDoNotStealSectionStrengthButSeparateSkillsRemainAmbiguous() {
        for (String term : List.of("Spring-Boot-Erfahrung", "Spring Boot experience", "Spring-Boot-Kenntnisse")) {
            var result = run("Anforderungen:\n" + term).groups().getFirst();
            assertEquals(Strength.REQUIRED, result.strength(), term); assertEquals(Outcome.COVERED, result.outcome(), term);
        }
        var source = source("Spring required (Spring-Boot experience)");
        var quote = quote(source.text(), source.text());
        var leaf = new LeafDTO(Kind.TECHNOLOGY, "Spring-Boot", quote, null, quote, List.of(), true);
        assertEquals(Strength.UNKNOWN, matcher.match(doc(source, leaf), source, inventory()).groups().getFirst().strength());
    }
    @Test void perOperandCuesKeepBothSkillsAndTheirAndStructure() {
        for (String text : List.of("Java preferred and Go required", "Java wünschenswert und Go erforderlich",
                "Go preferred and Java required")) {
            var result = run(text); assertEquals(1, result.groups().size(), text);
            var group = result.groups().getFirst(); assertEquals(Operator.AND, ((GroupDTO) group.requirement()).operator());
            assertEquals(2, group.children().size()); assertEquals(Strength.UNKNOWN, group.strength());
            assertEquals(Strength.PREFERRED, group.children().getFirst().strength(), text);
            assertEquals(Strength.REQUIRED, group.children().get(1).strength(), text);
            assertEquals(Outcome.COVERED, group.outcome());
            assertEquals(2, leaves(group.requirement()).size());
        }
    }
    @Test void unsupportedModifiersKeepExactEvidenceAndCannotConfirmCoverage() {
        for (String modifier : List.of("fluent", "fließend", "extensive", "umfassende")) {
            var source = source("Java " + modifier + " required"); var raw = scanner.scan(source);
            var leaf = (LeafDTO) raw.groups().getFirst();
            assertEquals(1, leaf.constraints().size(), modifier);
            var constraint = leaf.constraints().getFirst(); assertEquals(modifier, constraint.evidence().text());
            assertEquals(source.text().indexOf(modifier), constraint.evidence().start());
            assertEquals(RequirementLexicons.Check.UNKNOWN, new RequirementLexicons(dictionary).check(constraint, CapabilityDTO.level(Level.GOOD)));
            assertEquals(Outcome.NOT_ASSESSED, matcher.match(raw, source, inventory()).groups().getFirst().outcome());
        }
    }
    @Test void germanPreferredPhrasesRemainAssessableWithoutBecomingMandatory() {
        for (String text : List.of("Java ist wünschenswert", "Java von Vorteil", "Java preferred")) {
            var result = run(text).groups().getFirst();
            assertEquals(Strength.PREFERRED, result.strength(), text); assertEquals(Outcome.COVERED, result.outcome(), text);
        }
    }
    @Test void explicitExperienceWithoutStrengthIsNotConfusedWithBareSourceMention() {
        for (String text : List.of("Skills considered:\n- Java experience", "Technologien:\n- Java Kenntnisse")) {
            var result = run(text).groups().getFirst();
            assertEquals(Strength.UNKNOWN, result.strength()); assertFalse(result.displayOnly());
            assertEquals(Outcome.COVERED, result.outcome());
        }
        assertTrue(run("Tech stack:\n- Java").groups().getFirst().displayOnly());
    }
    @Test void scopedNegationOtherSkillCuesAndIncompleteGroupsStayConservative() {
        for (String text : List.of("Java preferred and Go not required", "Java wünschenswert und Go nicht erforderlich")) {
            var result = run(text).groups().getFirst();
            assertNotEquals(Outcome.COVERED, result.outcome(), text);
            assertTrue(result.children().stream().noneMatch(child -> child.strength() == Strength.REQUIRED), text);
        }
        for (String expression : List.of("Java, Kotlin or Go", "(Java or Go) and Docker or Kotlin")) {
            var result = run("Required skills: " + expression).groups().getFirst();
            assertEquals(Outcome.NOT_ASSESSED, result.outcome()); assertTrue(result.incomplete());
        }
        for (String prose : List.of("We go skiing in spring.", "R is a letter.", "C is a grade.")) {
            var result = run("Requirements:\n" + prose);
            assertTrue(result.groups().stream().noneMatch(group -> group.outcome() == Outcome.COVERED));
        }
    }
}
