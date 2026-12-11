package com.alexs.jobagent.evaluation.requirements;

import static org.junit.jupiter.api.Assertions.*;
import static com.alexs.jobagent.evaluation.requirements.ContractFixtures.*;
import com.alexs.jobagent.evaluation.requirements.dto.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.*;
import com.alexs.jobagent.evaluation.requirements.service.*;
import java.util.*;
import org.junit.jupiter.api.Test;


import java.math.BigDecimal;

class RequirementMatcherTest {
    private final SkillDictionary dictionary=dictionary();
    @Test void finiteTruthTablesArePinnedForBothOperators() {
        Outcome C=Outcome.COVERED,G=Outcome.GAP,N=Outcome.NOT_ASSESSED,R=Outcome.RELATED_ONLY;
        Outcome[][] or={{C,C,C,C},{C,G,N,R},{C,N,N,N},{C,R,N,R}};
        Outcome[][] and={{C,G,N,R},{G,G,G,G},{N,G,N,N},{R,G,N,R}};
        var values=Outcome.values();assertEquals(4,values.length);
        for(int i=0;i<4;i++) for(int j=0;j<4;j++) {
            assertEquals(or[i][j],RequirementMatcher.combine(Operator.OR,values[i],values[j]));
            assertEquals(and[i][j],RequirementMatcher.combine(Operator.AND,values[i],values[j]));
        }
    }
    @Test void eachOperatorObeysItsOwnFiniteAlgebraWithoutASharedLatticeAssumption() {
        for(var operator:Operator.values()) {
            var order=operator==Operator.OR?List.of(Outcome.GAP,Outcome.RELATED_ONLY,Outcome.NOT_ASSESSED,Outcome.COVERED)
                    :List.of(Outcome.GAP,Outcome.NOT_ASSESSED,Outcome.RELATED_ONLY,Outcome.COVERED);
            for(var a:Outcome.values()) {
                assertEquals(a,RequirementMatcher.combine(operator,a,a));
                for(var b:Outcome.values()) {
                    assertEquals(RequirementMatcher.combine(operator,a,b),RequirementMatcher.combine(operator,b,a));
                    for(var c:Outcome.values()) {
                        assertEquals(RequirementMatcher.combine(operator,a,RequirementMatcher.combine(operator,b,c)),
                                RequirementMatcher.combine(operator,RequirementMatcher.combine(operator,a,b),c));
                        if(order.indexOf(a)<=order.indexOf(b)) assertTrue(order.indexOf(RequirementMatcher.combine(operator,a,c))
                                <=order.indexOf(RequirementMatcher.combine(operator,b,c)));
                    }
                }
            }
        }
    }
    @Test void proposedThresholdHasActualLevelsAndDoesNotMeanExpertise() {
        var source=source("Java");var doc=doc(source,leaf(source,"Java"));
        for(Level level:Level.values()) {
            var result=match(doc,source,inventory(dictionary,"Java",level)).groups().getFirst();
            assertEquals(level==Level.NONE?Outcome.GAP:level==Level.NOT_ASSESSED?Outcome.NOT_ASSESSED:Outcome.COVERED,result.outcome());
            assertEquals(level,result.actualLevel());
        }
        var stricter=new RequirementMatcher(dictionary,new RequirementsPolicy("matching-reviewed-test-v2",Level.GOOD,Set.of(Kind.COMPETENCY)));
        assertEquals(Outcome.GAP,stricter.match(doc,source,inventory(dictionary,"Java",Level.BASIC)).groups().getFirst().outcome());
    }
    @Test void expertAndYearsConstraintsCannotBeSatisfiedByAnUnqualifiedBasicLevel() {
        var expert=source("Java expert required"); var node=leaf(expert,"Java");
        var constrained=new LeafDTO(node.kind(),node.name(),node.evidence(),null,null,
                List.of(new ConstraintDTO(ConstraintKind.LEVEL,quote(expert.text(),"expert"))),true);
        assertEquals(Outcome.GAP,match(doc(expert,constrained),expert,inventory(dictionary,"Java",Level.BASIC)).groups().getFirst().outcome());
        var years=source("Java 5 years required"); var leaf=leaf(years,"Java");
        var five=new LeafDTO(leaf.kind(),leaf.name(),leaf.evidence(),null,null,List.of(new ConstraintDTO(ConstraintKind.YEARS,quote(years.text(),"5 years"))),true);
        assertEquals(Outcome.NOT_ASSESSED,match(doc(years,five),years,inventory(dictionary,"Java",Level.EXCELLENT)).groups().getFirst().outcome());
        var owned=new InventoryDTO("years-confirmed",Map.of(dictionary.resolve("Java").orElseThrow(),new CapabilityDTO(Level.GOOD,new BigDecimal("3"),null,null,null)));
        assertEquals(Outcome.GAP,match(doc(years,five),years,owned).groups().getFirst().outcome());
        owned=new InventoryDTO("years-confirmed-2",Map.of(dictionary.resolve("Java").orElseThrow(),new CapabilityDTO(Level.GOOD,new BigDecimal("5"),null,null,null)));
        assertEquals(Outcome.COVERED,match(doc(years,five),years,owned).groups().getFirst().outcome());
    }
    @Test void explicitEnDeLexiconPhrasesAndUnmappedConstraintsAreTested() {
        var lexicon=new RequirementLexicons();
        for(String wording:List.of("expert","profound knowledge","fundierte Kenntnisse","sehr gute Kenntnisse")) {
            var source=source("Java "+wording);var node=leaf(source,"Java");
            var leaf=new LeafDTO(node.kind(),node.name(),node.evidence(),null,null,List.of(new ConstraintDTO(ConstraintKind.LEVEL,quote(source.text(),wording))),true);
            assertEquals(Outcome.GAP,match(doc(source,leaf),source,inventory(dictionary,"Java",Level.BASIC)).groups().getFirst().outcome(),wording);
        }
        for(String wording:List.of("world-class mastery","3–5 years","17+")) {
            var source=source("Java "+wording);var node=leaf(source,"Java");
            var kind=wording.contains("years")?ConstraintKind.YEARS:wording.contains("17")?ConstraintKind.VERSION:ConstraintKind.LEVEL;
            var leaf=new LeafDTO(node.kind(),node.name(),node.evidence(),null,null,List.of(new ConstraintDTO(kind,quote(source.text(),wording))),true);
            assertEquals(Outcome.NOT_ASSESSED,match(doc(source,leaf),source,inventory(dictionary,"Java",Level.EXCELLENT)).groups().getFirst().outcome());
            assertEquals(RequirementLexicons.Check.UNKNOWN,lexicon.check(leaf.constraints().getFirst(),CapabilityDTO.level(Level.EXCELLENT)));
        }
    }
    @Test void relatedExperienceRequiresAnExplicitCuratedRelationAndNeverCountsAsCovered() {
        var definitions=dictionary.aliases().values().stream().distinct().map(dictionary::definition).toList();
        var related=new SkillDictionary("related-reviewed-v1",definitions,List.of(new SkillDictionary.RelationDTO(dictionary.resolve("Java").orElseThrow(),dictionary.resolve("Go").orElseThrow(),"synthetic-owner-relation")));
        var source=source("Java");var document=doc(source,leaf(source,"Java"));var owned=inventory(dictionary,"Go",Level.GOOD);
        assertEquals(Outcome.NOT_ASSESSED,match(document,source,owned).groups().getFirst().outcome());
        assertEquals(Outcome.RELATED_ONLY,new RequirementMatcher(related,RequirementsPolicy.proposed()).match(document,source,owned).groups().getFirst().outcome());
    }
    @Test void completeAndIncompleteGroupsKeepMissingAlternativesHonest() {
        var source=source("Java Temporal");var java=leaf(source,"Java");var temporal=leaf(source,"Temporal");
        var owned=inventory(dictionary,"Java",Level.NONE);var or=new GroupDTO(Operator.OR,List.of(java,temporal),true);
        assertEquals(Outcome.NOT_ASSESSED,match(doc(source,or),source,owned).groups().getFirst().outcome());
        var partial=new GroupDTO(Operator.OR,List.of(java),false);
        var document=new RequirementDocumentDTO(RequirementsPolicy.SCHEMA,"synthetic-v1",source.sourceItem(),source.revision(),source.digest(),Status.TRUNCATED,List.of(partial));
        var result=match(document,source,inventory(dictionary,"Java",Level.EXCELLENT));
        assertEquals(Outcome.NOT_ASSESSED,result.groups().getFirst().outcome());
        assertEquals(1,result.observedIncompleteGroups());assertTrue(result.additionalRequirementsUnknown());
        assertEquals(1,result.summary().get(Strength.UNKNOWN).get(Outcome.NOT_ASSESSED));
        var recovered=new RequirementDocumentDTO(RequirementsPolicy.SCHEMA,"synthetic-v1",source.sourceItem(),source.revision(),source.digest(),Status.PARTIAL,List.of(java));
        assertEquals(Outcome.COVERED,match(recovered,source,inventory(dictionary,"Java",Level.BASIC)).groups().getFirst().outcome());
    }
    @Test void unknownStrengthIsASummaryPartitionAndCompetenciesAreDisplayOnly() {
        var source=source("Java Teamwork");var java=leaf(source,"Java");
        var soft=new LeafDTO(Kind.COMPETENCY,"Teamwork",quote(source.text(),"Teamwork"),null,null,List.of(),true);
        var result=match(doc(source,java,soft),source,inventory(dictionary,"Java",Level.BASIC));
        assertEquals(1,result.summary().get(Strength.UNKNOWN).get(Outcome.COVERED));
        assertTrue(result.groups().get(1).displayOnly());assertNull(result.groups().get(1).outcome());
        assertEquals(1,result.summary().values().stream().flatMap(m->m.values().stream()).mapToInt(Integer::intValue).sum());
        assertFalse(Arrays.stream(Outcome.values()).anyMatch(v->v.name().equals("STRENGTH_UNKNOWN")));
    }
    @Test void sourceStateAndInventoryRevisionAreRetainedWithoutAnExtractionCall() {
        var source=source("Java");var doc=doc(source,leaf(source,"Java"));
        var first=match(doc,source,inventory(dictionary,"Java",Level.NONE));
        var next=new InventoryDTO("inventory-2",Map.of(dictionary.resolve("Java").orElseThrow(),CapabilityDTO.level(Level.GOOD)));
        var second=match(doc,source,next);
        assertEquals(Outcome.GAP,first.groups().getFirst().outcome());assertEquals(Outcome.COVERED,second.groups().getFirst().outcome());
        assertEquals("inventory-2",second.inventoryRevision());assertEquals(first.sourceDigest(),second.sourceDigest());
        assertEquals(doc.extractionVersion(),second.extractionVersion());
        var missing=source(null);var noSource=new DictionaryRequirementScanner(dictionary).scan(missing);var result=match(noSource,missing,next);
        assertEquals(Status.NO_SOURCE_TEXT,result.status());assertTrue(result.groups().isEmpty());assertTrue(result.additionalRequirementsUnknown());
    }
    @Test void languageAndCertificationEvidenceAreNotGenericProficiencyClaims() {
        var source=source("English C1"); var requirement=new LeafDTO(Kind.LANGUAGE,"English",quote(source.text(),source.text()),null,null,List.of(new ConstraintDTO(ConstraintKind.LANGUAGE_LEVEL,quote(source.text(),"C1"))),true);
        assertEquals(Outcome.NOT_ASSESSED,match(doc(source,requirement),source,inventory(dictionary,"English",Level.BASIC)).groups().getFirst().outcome());
        var certified=source("AWS Developer certificate");var certificate=new LeafDTO(Kind.CERTIFICATION,certified.text(),quote(certified.text(),certified.text()),null,null,List.of(),true);
        assertEquals(Outcome.NOT_ASSESSED,match(doc(certified,certificate),certified,inventory(dictionary,certified.text(),Level.EXCELLENT)).groups().getFirst().outcome());
    }
    @Test void aWrongKindCannotHideAKnownTechnologyInDisplayOnlyCounts() {
        var source=source("Java");var raw=new LeafDTO(Kind.COMPETENCY,"Java",quote(source.text(),"Java"),null,null,List.of(),true);
        var result=match(doc(source,raw),source,inventory(dictionary,"Java",Level.BASIC)).groups().getFirst();
        assertFalse(result.displayOnly());assertEquals(Outcome.NOT_ASSESSED,result.outcome());
    }

    @Test void negationIsPreservedWithoutInventingAMandatoryGap() {
        var source=source("Java is not required");var raw=new DictionaryRequirementScanner(dictionary).scan(source);
        var result=match(raw,source,inventory(dictionary,"Java",Level.NONE));
        assertEquals(Strength.UNKNOWN,result.groups().getFirst().strength());
        assertEquals(Outcome.NOT_ASSESSED,result.groups().getFirst().outcome());
        assertTrue(result.groups().getFirst().displayOnly());
        assertEquals("NEGATED_REQUIREMENT",result.groups().getFirst().reason());
        assertEquals(0,result.summary().get(Strength.REQUIRED).values().stream().mapToInt(Integer::intValue).sum());
    }

}
