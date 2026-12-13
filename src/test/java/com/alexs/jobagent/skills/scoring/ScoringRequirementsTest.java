package com.alexs.jobagent.skills.scoring;

import static org.junit.jupiter.api.Assertions.*;
import static com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Importance.*;
import com.alexs.jobagent.evaluation.requirements.model.ProposedSkillDictionary;
import java.util.Map;
import org.junit.jupiter.api.Test;

class ScoringRequirementsTest {
    private final ScoringRequirements extraction = new ScoringRequirements(testDictionary());

    private static com.alexs.jobagent.evaluation.requirements.model.SkillDictionary testDictionary() {
        var original=ProposedSkillDictionary.create();
        var definitions=new java.util.ArrayList<>(original.aliases().values().stream().distinct()
            .map(original::definition).toList());
        definitions.add(new com.alexs.jobagent.evaluation.requirements.model.SkillDictionary.DefinitionDTO(
            com.alexs.jobagent.evaluation.requirements.model.SkillId.parse("aaaaaaaa-aaaa-4aaa-8aaa-000000000060"),
            com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind.TECHNOLOGY,
            java.util.List.of("C#"),"synthetic-only"));
        return new com.alexs.jobagent.evaluation.requirements.model.SkillDictionary("synthetic",definitions,java.util.List.of());
    }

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
    @Test void versionedCppInAboutYouIsRequiredWithoutInventingC() {
        var snapshot=extraction.extract("Senior Software Engineer, C++",
            "About You\n7+ years of C++14 or newer",Map.of());
        assertEquals(1,snapshot.groups().size());
        var group=snapshot.groups().getFirst();
        assertEquals(REQUIRED,group.importance());
        var term=group.alternatives().getFirst();
        assertEquals("C++",term.name());
        assertEquals(4,term.target());
        assertTrue(term.notes().contains("Version: 14"));
        var requirement=new SkillMatchCalculator.Requirement(group.importance(),group.core(),
            java.util.List.of(SkillMatchCalculator.Alternative.numeric(term.id(),0,term.target(),term.floor())));
        assertEquals(SkillMatchCalculator.Section.BLOCKERS,
            new SkillMatchCalculator().calculate(java.util.List.of(requirement)).section());
    }

    @Test void cppVersionsKeepLanguageIdentitiesAndExistingClauseSemantics() {
        for (String cpp : new String[]{"C++", "C++14", "C++17"}) {
            var groups=extraction.extract("","Required skills: C, "+cpp+", C#",Map.of()).groups();
            assertEquals(java.util.Set.of("C","C++","C#"),groups.stream()
                .flatMap(g->g.alternatives().stream()).map(ScoringRequirements.Term::name)
                .collect(java.util.stream.Collectors.toSet()));
            var preferred=extraction.extract("","About You\n"+cpp+" preferred",Map.of()).groups();
            assertEquals(1,preferred.size());
            assertEquals(PREFERRED,preferred.getFirst().importance());
            assertTrue(extraction.extract("","About You\n"+cpp+" not required",Map.of()).groups().isEmpty());
            var alternative=extraction.extract("","About You\nJava or "+cpp,Map.of()).groups().getFirst();
            assertEquals(REQUIRED,alternative.importance());
            assertEquals(2,alternative.alternatives().size());
            var terms=alternative.alternatives().stream().map(t->SkillMatchCalculator.Alternative.numeric(
                t.id(),t.name().equals("Java")?3:0,t.target(),t.floor())).toList();
            assertNotEquals(SkillMatchCalculator.Section.BLOCKERS,new SkillMatchCalculator().calculate(
                java.util.List.of(new SkillMatchCalculator.Requirement(REQUIRED,false,terms))).section());
        }
        assertTrue(extraction.extract("","Required skills: ObjectiveC++14foo",Map.of()).groups().isEmpty());
    }

}
