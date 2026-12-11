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

class RequirementsBContractTest {
    private final SkillDictionary dictionary = dictionary();
    private SkillId fresh(int n) { return SkillId.parse("dddddddd-dddd-4ddd-8ddd-" + String.format("%012d", n)); }
    private MatchResultDTO run(SkillDictionary dictionary, SourceDTO source, NodeDTO node, InventoryDTO inventory) {
        return new RequirementMatcher(dictionary, RequirementsPolicy.approvedB()).match(doc(source,node), source, inventory);
    }
    @Test void differentVersionsAreUnassessedAndIdenticalExplicitVersionsCanSatisfy() {
        var source=source("Java version 17 required"); var raw=leaf(source,"Java");
        var node=new LeafDTO(raw.kind(),raw.name(),raw.evidence(),null,null,List.of(new ConstraintDTO(ConstraintKind.VERSION,quote(source.text(),"version 17"))),true);
        for (String version:List.of("21","17")) {
            var inventory=new InventoryDTO("v1",Map.of(dictionary.resolve("Java").orElseThrow(),new CapabilityDTO(Level.GOOD,null,version,null,null)));
            assertEquals(version.equals("17")?Outcome.COVERED:Outcome.NOT_ASSESSED,run(dictionary,source,node,inventory).groups().getFirst().outcome());
        }
        assertEquals("matching-b-v3",RequirementsPolicy.approvedB().version());
    }
    @Test void languageNeedsAnExplicitComparableMinimumAndConfirmedOwnerLevel() {
        var source=source("English C1 required"); var raw=new LeafDTO(Kind.LANGUAGE,"English",quote(source.text(),source.text()),null,null,List.of(new ConstraintDTO(ConstraintKind.LANGUAGE_LEVEL,quote(source.text(),"C1"))),true);
        assertEquals(Outcome.NOT_ASSESSED,run(dictionary,source,raw,inventory(dictionary,"English",Level.EXCELLENT)).groups().getFirst().outcome());
        var inventory=new InventoryDTO("v2",Map.of(dictionary.resolve("English").orElseThrow(),new CapabilityDTO(Level.NOT_ASSESSED,null,null,"C1",null)));
        assertEquals(Outcome.COVERED,run(dictionary,source,raw,inventory).groups().getFirst().outcome());
        var noMinimum=new LeafDTO(raw.kind(),raw.name(),raw.evidence(),null,null,List.of(),true);
        assertEquals(Outcome.NOT_ASSESSED,run(dictionary,source,noMinimum,inventory).groups().getFirst().outcome());
    }
    @Test void bareOutsideBulletsAreMentionsButUncertainRequirementsRemainInCoverage() {
        var source=source("Requirements:\n- Java\nTech stack:\n- Docker");var raw=new DictionaryRequirementScanner(dictionary).scan(source);
        var result=new RequirementMatcher(dictionary,RequirementsPolicy.approvedB()).match(raw,source,inventory(dictionary,"Java",Level.BASIC));
        assertEquals("SOURCE_MENTION",result.groups().get(1).reason());assertTrue(result.groups().get(1).displayOnly());
        assertNull(result.groups().get(1).outcome());assertEquals(1,result.summary().values().stream().flatMap(c->c.values().stream()).mapToInt(Integer::intValue).sum());
        var genuine=source("Requirements:\n- Java");var q=quote(genuine.text(),"- Java");var unknown=new LeafDTO(Kind.TECHNOLOGY,"Java",q,null,null,List.of(),true);
        var evaluated=run(dictionary,genuine,unknown,inventory(dictionary,"Java",Level.BASIC));
        assertFalse(evaluated.groups().getFirst().displayOnly());assertEquals(Strength.UNKNOWN,evaluated.groups().getFirst().strength());
    }
    @Test void mergePreservesConflictingOldAssessmentsUntilExplicitRemapAndHistory() {
        var java=dictionary.resolve("Java").orElseThrow();var go=dictionary.resolve("Go").orElseThrow();var target=fresh(1);
        var merged=dictionary.merge("merge-v2",Set.of(java,go),new SkillDictionary.DefinitionDTO(target,Kind.TECHNOLOGY,List.of("Unified language"),"review-merge"),"review-merge");
        var old=new InventoryDTO("old",Map.of(java,CapabilityDTO.level(Level.BASIC),go,CapabilityDTO.level(Level.EXCELLENT)));
        var source=source("Java");var node=leaf(source,"Java");var waiting=run(merged,source,node,old).groups().getFirst();
        assertEquals(Outcome.NOT_ASSESSED,waiting.outcome());assertEquals("INVENTORY_REMAP_REQUIRED",waiting.reason());assertFalse(waiting.lineage().isEmpty());
        var unconfirmed=new HashMap<>(old.skills());unconfirmed.put(target,CapabilityDTO.level(Level.EXCELLENT));
        assertEquals(Outcome.NOT_ASSESSED,run(merged,source,node,new InventoryDTO("unconfirmed",unconfirmed)).groups().getFirst().outcome());
        var service=new InventoryRemapService();
        assertThrows(IllegalArgumentException.class,()->service.confirm(old,merged,"old","new",Set.of(java),target,CapabilityDTO.level(Level.GOOD),"owner-confirmation"));
        var confirmed=service.confirm(old,merged,"old","new",Set.of(java,go),target,CapabilityDTO.level(Level.GOOD),"owner-confirmation");
        assertEquals(old.skills(),confirmed.event().previousAssessments());assertEquals(3,confirmed.inventory().skills().size());
        assertEquals(Level.BASIC,confirmed.inventory().skills().get(java).level());assertEquals(Level.EXCELLENT,confirmed.inventory().skills().get(go).level());
        assertEquals(Outcome.COVERED,run(merged,source,node,confirmed.inventory()).groups().getFirst().outcome());
    }
    @Test void splitRemapDoesNotCloneAnAssessmentOntoEveryTargetOrRedirectAnAmbiguousAlias() {
        var java=dictionary.resolve("Java").orElseThrow();var named=dictionary.alias("alias-v2",java,"Java runtime","review-alias");
        var a=fresh(2);var b=fresh(3);var split=named.split("split-v3",java,List.of(new SkillDictionary.DefinitionDTO(a,Kind.TECHNOLOGY,List.of("Java runtime"),"review"),new SkillDictionary.DefinitionDTO(b,Kind.TECHNOLOGY,List.of("Java build"),"review")),"review");
        var old=new InventoryDTO("old",Map.of(java,CapabilityDTO.level(Level.EXCELLENT)));
        var source=source("Java runtime");var node=leaf(source,source.text());
        assertEquals(Outcome.COVERED,run(named,source,node,old).groups().getFirst().outcome());
        assertEquals(Outcome.NOT_ASSESSED,run(split,source,node,old).groups().getFirst().outcome());
        var confirmed=new InventoryRemapService().confirm(old,split,"old","new",Set.of(java),a,CapabilityDTO.level(Level.GOOD),"confirm-target-A");
        assertEquals(Outcome.COVERED,run(split,source,node,confirmed.inventory()).groups().getFirst().outcome());
        assertFalse(confirmed.inventory().skills().containsKey(b));assertTrue(confirmed.inventory().skills().containsKey(java));
        var sibling=source("Java build");assertEquals("INVENTORY_REMAP_REQUIRED",run(split,sibling,leaf(sibling,sibling.text()),confirmed.inventory()).groups().getFirst().reason());
        var ambiguous=source("Java");assertEquals("PUBLIC_ALIAS_REMAP_REQUIRED",run(split,ambiguous,leaf(ambiguous,"Java"),confirmed.inventory()).groups().getFirst().reason());
    }
    @Test void scopedNegationsNeverCreateFalseRequiredClaimsInConstructedV4Output() {
        for(String wording:List.of("Java isn't required","Java not strictly required","Java nicht unbedingt erforderlich","Java no longer required","Java not a must","Java isn’t required")) {
            var source=source(wording);var node=leaf(source,"Java");var result=run(dictionary,source,node,inventory(dictionary,"Java",Level.NONE));
            assertEquals(Strength.UNKNOWN,result.groups().getFirst().strength(),wording);assertEquals(Outcome.NOT_ASSESSED,result.groups().getFirst().outcome(),wording);
        }
    }
    @Test void aRequiredCueForAnotherSkillCannotAuthorizeThisSkill() {
        var lexicon=new RequirementLexicons(dictionary);
        for(String text:List.of("Java experience; Go required","Java experience and Go required","Go required whereas Java experience","Java experience (Go required)")) {
            var source=source(text);var node=leaf(source,"Java");assertEquals(Strength.UNKNOWN,lexicon.strength(node,source).strength(),text);
        }
        var source=source("Java preferred and Go required");
        assertEquals(Strength.PREFERRED,lexicon.strength(leaf(source,"Java"),source).strength());
        assertEquals(Strength.REQUIRED,lexicon.strength(leaf(source,"Go"),source).strength());
        var wrong=new LeafDTO(Kind.TECHNOLOGY,"Java",quote(source.text(),source.text()),null,quote(source.text(),"required"),List.of(),true);
        assertEquals(Strength.UNKNOWN,lexicon.strength(wrong,source).strength());
    }
}
