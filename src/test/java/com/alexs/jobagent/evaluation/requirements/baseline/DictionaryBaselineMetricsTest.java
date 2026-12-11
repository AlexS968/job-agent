package com.alexs.jobagent.evaluation.requirements.baseline;

import static org.junit.jupiter.api.Assertions.*;
import com.alexs.jobagent.evaluation.requirements.baseline.DictionaryBaselineHarness.*;
import java.nio.file.Path;
import java.util.*;
import org.junit.jupiter.api.Test;

/** Deliberately wrong observations test the scorer, not substitutes for the production baseline. */
class DictionaryBaselineMetricsTest {
    private static LeafDTO leaf(String key,String strength,String outcome,List<ConstraintDTO> constraints) {
        return new LeafDTO(key,key,"TECHNOLOGY",0,20,strength,"REQUIREMENT",outcome,constraints);
    }
    private static RootDTO root(String key,String outcome) { return new RootDTO(key,key,0,20,"REQUIRED",outcome,true); }
    private static ObservationDTO observation(List<LeafDTO> leaves,List<RootDTO> roots) { return new ObservationDTO("COMPLETE",false,leaves,roots); }
    private static long n(MeasurementDTO value,String key){return value.counts().get(key);}
    @Test void perfectObservationHasExplicitDetectionAndOutcomeDenominators() {
        var gold=observation(List.of(leaf("java","REQUIRED","COVERED",List.of())),List.of(root("java","COVERED")));
        var result=DictionaryBaselineHarness.measure(gold,gold);
        assertEquals(1,n(result,"skillTP"));assertEquals(1,n(result,"groupTP"));assertEquals(1,n(result,"correctOutcomes"));assertEquals(1,n(result,"strictCorrect"));assertTrue(result.differences().isEmpty());
    }
    @Test void wrongStrengthAndCoverageCannotDisappearBehindSuccessfulDetection() {
        var gold=observation(List.of(leaf("java","PREFERRED","NOT_ASSESSED",List.of())),List.of(root("java","NOT_ASSESSED")));
        var wrong=observation(List.of(leaf("java","REQUIRED","COVERED",List.of())),List.of(root("java","COVERED")));
        var result=DictionaryBaselineHarness.measure(gold,wrong);
        assertEquals(1,n(result,"skillTP"));assertEquals(0,n(result,"strengthCorrect"));assertEquals(1,n(result,"falseRequiredLeaves"));assertEquals(1,n(result,"falseCoveredGroups"));assertEquals(0,n(result,"correctOutcomes"));
    }
    @Test void missingExtraAndRepeatedOccurrencesAreNotCollapsedToSets() {
        var gold=observation(List.of(leaf("java","REQUIRED","COVERED",List.of()),leaf("java","REQUIRED","COVERED",List.of())),List.of(root("java|java","COVERED")));
        var wrong=observation(List.of(leaf("java","REQUIRED","COVERED",List.of()),leaf("docker","REQUIRED","COVERED",List.of())),List.of(root("java|docker","COVERED")));
        var result=DictionaryBaselineHarness.measure(gold,wrong);
        assertEquals(1,n(result,"skillTP"));assertEquals(1,n(result,"skillFN"));assertEquals(1,n(result,"skillFP"));assertEquals(1,n(result,"unsupportedRequiredLeaves"));
        assertEquals(1,n(result,"correctOutcomes"));assertEquals(0,n(result,"strictCorrect"));assertEquals(1,n(result,"completeDespiteOmissionCases"));
    }
    @Test void omittedAndChildCannotHideFalseCoverageWithMembershipAlignment() {
        var gold=observation(List.of(leaf("java","REQUIRED","COVERED",List.of()),leaf("docker","REQUIRED","NOT_ASSESSED",List.of())),List.of(new RootDTO("docker|java","AND(java,docker)",0,20,"REQUIRED","NOT_ASSESSED",true)));
        var wrong=observation(List.of(leaf("java","REQUIRED","COVERED",List.of())),List.of(root("java","COVERED")));
        var result=DictionaryBaselineHarness.measure(gold,wrong);
        assertEquals(1,n(result,"groupFN"));assertEquals(1,n(result,"groupFP"));assertEquals(1,n(result,"falseCoveredGroups"));
    }
    @Test void absentConstraintsAndWrongInterpretationRemainSeparate() {
        var expected=new ConstraintDTO("YEARS:0:7","YEARS","3 years","SATISFIED");
        var gold=observation(List.of(leaf("java","REQUIRED","COVERED",List.of(expected))),List.of(root("java","COVERED")));
        var missing=DictionaryBaselineHarness.measure(gold,observation(List.of(leaf("java","REQUIRED","COVERED",List.of())),List.of(root("java","COVERED"))));
        assertEquals(1,n(missing,"constraintFN"));assertNull(((RatioDTO)missing.metrics().get("constraintInterpretationOnExactEvidencePairs")).value());
        var wrong=DictionaryBaselineHarness.measure(gold,observation(List.of(leaf("java","REQUIRED","COVERED",List.of(new ConstraintDTO(expected.key(),expected.kind(),expected.quote(),"FAILED")))),List.of(root("java","COVERED"))));
        assertEquals(1,n(wrong,"constraintTP"));assertEquals(0,n(wrong,"constraintInterpretationCorrect"));assertEquals(1,n(wrong,"interpretableConstraintPairs"));
    }
    @Test void undefinedRatesAndAmbiguousTopologyAreNotZeroErrorClaims() {
        var empty=observation(List.of(),List.of());var result=DictionaryBaselineHarness.measure(empty,empty);
        var detection=(DetectionDTO)result.metrics().get("skillDetection");assertNull(detection.precision().value());assertNull(detection.recall().value());
        var gold=observation(List.of(leaf("java","REQUIRED","NOT_ASSESSED",List.of())),List.of(new RootDTO("java","UNDEFINED",0,20,"REQUIRED","NOT_ASSESSED",false)));
        var scored=DictionaryBaselineHarness.measure(gold,gold);assertEquals(1,n(scored,"undefinedTopologyLabels"));assertEquals(0,n(scored,"topologyPairs"));
        assertNull(((RatioDTO)scored.metrics().get("definedTopologyAccuracyOnMembershipMatches")).value());
    }
    @Test void everyFrozenCorpusAnnotationPassesTheActualV4ValidatorBeforeMeasurement() throws Exception {
        var fixtures=new DictionaryBaselineHarness().load(Path.of(""));
        assertEquals(32,fixtures.size());assertEquals(32,fixtures.stream().map(f->f.labels().path("id").asText()).distinct().count());
    }
}
