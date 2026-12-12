package com.alexs.jobagent.skills.scoring;

import static org.junit.jupiter.api.Assertions.*;
import java.util.List;
import org.junit.jupiter.api.Test;

class SkillMatchPolicyTest {
    @Test void wordedTargetsAndCefrUseTheVersionedVocabulary() {
        assertEquals(List.of(1,1,1,2,2,2,2,3,3,3,3,4,4,4,4),
            List.of("familiarity","awareness","understanding of","basic","beginner","basics","grundkenntnisse",
                "intermediate","good","confident","solid","advanced","expert","deep knowledge","expertenkenntnisse")
                .stream().map(SkillMatchPolicy::wordTarget).toList());
        assertEquals(3, SkillMatchPolicy.wordTarget("SOLID"));
        assertEquals(List.of(0,1,1,2,3,4,4,4), List.of("NONE","a1","A2","b1","B2","c1","C2","NATIVE")
            .stream().map(SkillMatchPolicy::languageLevel).toList());
        assertThrows(IllegalArgumentException.class, () -> SkillMatchPolicy.languageLevel("fluent"));
        assertThrows(IllegalArgumentException.class, () -> SkillMatchPolicy.wordTarget("excellent personality"));
    }

    @Test void classificationDefaultsDoNotGuessAmbiguousCompetencies() {
        assertEquals("HARD", SkillMatchPolicy.classification("TECHNOLOGY","Java"));
        assertEquals("HARD", SkillMatchPolicy.classification("LANGUAGE","English"));
        for (String name : List.of("TEAMWORK","Teamfähigkeit","communication","leadership","collaboration")) {
            assertEquals("SOFT", SkillMatchPolicy.classification("COMPETENCY",name));
        }
        assertEquals("UNCLASSIFIED", SkillMatchPolicy.classification("COMPETENCY","Problem solving"));
        assertEquals("UNCLASSIFIED", SkillMatchPolicy.classification("CERTIFICATION","leadership"));
    }

    @Test void invalidYearsCannotCreateAnInferredTarget() {
        for (double years : List.of(-1d, Double.NaN, Double.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY)) {
            assertThrows(IllegalArgumentException.class, () -> SkillMatchPolicy.yearsTarget(years));
        }
        assertEquals(1,SkillMatchPolicy.yearsTarget(0));
        assertEquals(4,SkillMatchPolicy.yearsTarget(99));
    }
}
