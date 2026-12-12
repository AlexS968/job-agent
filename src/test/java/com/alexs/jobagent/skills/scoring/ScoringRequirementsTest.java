package com.alexs.jobagent.skills.scoring;

import static org.junit.jupiter.api.Assertions.*;
import static com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Importance.*;
import com.alexs.jobagent.evaluation.requirements.model.ProposedSkillDictionary;
import java.util.Map;
import org.junit.jupiter.api.Test;

class ScoringRequirementsTest {
    private final ScoringRequirements extraction = new ScoringRequirements(ProposedSkillDictionary.create());

    @Test void clauseNegationAndPreferredStrengthKeepExactRetainedOffsets() {
        String source="Header\nRequired skills: Java not required, Kotlin preferred";
        var snapshot=extraction.extract("",source,Map.of());
        assertEquals(1,snapshot.groups().size());
        var group=snapshot.groups().getFirst();assertEquals(PREFERRED,group.importance());
        var term=group.alternatives().getFirst();assertEquals("Kotlin",term.name());
        var quote=term.evidence().getFirst();assertEquals(7,quote.start());assertEquals(source.length(),quote.end());
        assertEquals(source.substring(quote.start(),quote.end()),quote.text());
    }

    @Test void duplicateWordedEvidencePreservesTheStrongestFloorInBothOrders() {
        for (String source : new String[]{"Requirements: Java good\nDuties: Java expert",
                                         "Requirements: Java expert\nDuties: Java good"}) {
            var group=extraction.extract("Java",source,Map.of()).groups().getFirst();
            assertEquals(REQUIRED,group.importance());assertTrue(group.core());
            var term=group.alternatives().getFirst();assertEquals(4,term.floor());assertEquals(4,term.target());
            assertEquals(2,term.evidence().size());assertEquals("explicit",term.floorSource());
        }
    }

    @Test void yearsAndVersionsAreSeparateNotesAndDoNotReplaceLanguageEvidence() {
        var groups=extraction.extract("","Requirements: English C1; Docker 24.0; Java 1 year",Map.of()).groups();
        var language=groups.get(0).alternatives().getFirst();assertEquals(4,language.target());assertEquals(4,language.floor());
        assertEquals("Version: 24.0",groups.get(1).alternatives().getFirst().notes().getFirst());
        var java=groups.get(2).alternatives().getFirst();assertEquals(2,java.target());assertEquals(2,java.floor());
        assertEquals("years",java.targetSource());assertEquals("default",java.floorSource());
        assertTrue(java.notes().getFirst().contains("owner years are untracked"));
        var expert=extraction.extract("","Java expert 1 year required",Map.of()).groups().getFirst().alternatives().getFirst();
        assertEquals(4,expert.target());assertEquals("explicit",expert.targetSource());
    }

    @Test void ordinaryWordsAreNotSkillsButExplicitListsKeepShortNames() {
        assertTrue(extraction.extract("","We go to work in spring",Map.of()).groups().isEmpty());
        assertEquals(3,extraction.extract("","Required skills: Go, R, C",Map.of()).groups().size());
        assertEquals(1,extraction.extract("","GO",Map.of()).groups().size());
    }

    @Test void observableSoftCriteriaAndOwnerClassificationHaveDistinctEffects() {
        var unknown=extraction.extract("","Teamwork required",Map.of()).groups().getFirst();
        assertEquals(PREFERRED,unknown.importance());assertFalse(unknown.alternatives().getFirst().mandatoryAllowed());
        String id=unknown.alternatives().getFirst().id();
        assertEquals(REQUIRED,extraction.extract("","Teamwork required",Map.of(id,"HARD")).groups().getFirst().importance());
        assertEquals(REQUIRED,extraction.extract("","Teamwork required to facilitate retrospectives",Map.of()).groups().getFirst().importance());
    }

    @Test void alternativesAndUnresolvedTopologyKeepAllDependencyIdentities() {
        var choices=extraction.extract("","one of Java/Kotlin required",Map.of());
        assertEquals(2,choices.groups().getFirst().alternatives().size());assertTrue(choices.unresolved().isEmpty());
        String source="Java and Kotlin or Docker required";
        var mixed=extraction.extract("",source,Map.of());assertTrue(mixed.groups().isEmpty());
        assertEquals(source,mixed.unresolved().getFirst().text());assertEquals(3,extraction.canonicalIds(source).size());
    }
    @Test void digitShorthandPreservesAsciiYearsVersionsAndUnicodeCase() {
        for (String year : new String[]{"2 years", "2 Jahre", "2 JAHREN"}) {
            var term=extraction.extract("", "Java " + year + " required", Map.of()).groups().getFirst().alternatives().getFirst();
            assertEquals(2,term.target());
            assertEquals("years",term.targetSource());
        }
        for (String digits : new String[]{"٢", "２"}) {
            var term=extraction.extract("", "Java " + digits + " years required", Map.of()).groups().getFirst().alternatives().getFirst();
            assertEquals(3,term.target());
            assertEquals("default",term.targetSource());
            assertTrue(term.notes().isEmpty());
            var version=extraction.extract("", "Java " + digits + ".0 required", Map.of()).groups().getFirst().alternatives().getFirst();
            assertTrue(version.notes().isEmpty());
        }
        var ascii=extraction.extract("", "Java 24.0 required", Map.of()).groups().getFirst().alternatives().getFirst();
        assertEquals("Version: 24.0",ascii.notes().getFirst());
    }
}
