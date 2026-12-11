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


class SkillDictionaryTest {
    private SkillDictionary.DefinitionDTO definition(SkillId id,String alias) { return new SkillDictionary.DefinitionDTO(id,Kind.TECHNOLOGY,List.of(alias),"synthetic-review"); }
    private SkillId fresh(int n) { return SkillId.parse("aaaaaaaa-aaaa-4aaa-8aaa-"+String.format("%012d",n)); }
    @Test void idsAreOpaqueImmutableAndAliasesAreExplicitNotRelatedNames() {
        var dictionary=dictionary();assertNotEquals(dictionary.resolve("Java"),dictionary.resolve("JavaScript"));
        var id=dictionary.resolve("Java").orElseThrow();
        var next=dictionary.alias("dictionary-reviewed-v2",id,"Java language","review-alias-1");
        assertTrue(dictionary.resolve("Java language").isEmpty());assertEquals(Optional.of(id),next.resolve("Java language"));
        assertEquals("ALIAS",next.history().getFirst().action());
        assertEquals(dictionary.definition(id).reviewReference(),next.definition(id).reviewReference());
        assertEquals("review-alias-1",next.history().getFirst().reviewReference());
        assertThrows(IllegalArgumentException.class,()->dictionary.alias(dictionary.version(),id,"JVM","review"));
        assertThrows(IllegalArgumentException.class,()->dictionary.alias("v2",id,"Go","review"));
    }
    @Test void reviewedMergeKeepsHistoricalIdsAndRejectsIdReuse() {
        var dictionary=dictionary();var java=dictionary.resolve("Java").orElseThrow();var go=dictionary.resolve("Go").orElseThrow();
        var target=definition(fresh(1),"Synthetic merged language");
        var next=dictionary.merge("v2",Set.of(java,go),target,"reviewed-merge");
        assertEquals(Optional.of(target.id()),next.resolve("Java"));assertEquals(Optional.of(target.id()),next.canonical(go));
        assertEquals(dictionary.definition(java),next.definition(java));assertEquals(Optional.of(java),dictionary.resolve("Java"));
        assertThrows(IllegalArgumentException.class,()->next.merge("v3",Set.of(java,go),target,"reviewed"));
        assertThrows(IllegalArgumentException.class,()->dictionary.merge("v2",Set.of(java,go),definition(java,"Reused"),"reviewed"));
    }
    @Test void splitRequiresExplicitRemappingAndDoesNotArbitrarilyRedirectTheOldId() {
        var dictionary=dictionary();var java=dictionary.resolve("Java").orElseThrow();
        var a=definition(fresh(2),"Synthetic branch A");var b=definition(fresh(3),"Synthetic branch B");
        var next=dictionary.split("v2",java,List.of(a,b),"reviewed-split");
        assertTrue(next.canonical(java).isEmpty());assertTrue(next.resolve("Java").isEmpty());
        assertEquals(dictionary.definition(java),next.definition(java));assertEquals(Optional.of(a.id()),next.resolve("Synthetic branch A"));
        assertEquals("SPLIT",next.history().getFirst().action());
        assertThrows(UnsupportedOperationException.class,()->next.history().clear());
    }
    @Test void duplicateOrAmbiguousIdsAliasesAndUnreviewedRelationsAreRejected() {
        var id=fresh(4);var same=definition(id,"One");
        assertThrows(IllegalArgumentException.class,()->new SkillDictionary("v1",List.of(same,same),List.of()));
        var another=definition(fresh(5),"ONE");
        assertThrows(IllegalArgumentException.class,()->new SkillDictionary("v1",List.of(same,another),List.of()));
        assertThrows(IllegalArgumentException.class,()->new SkillDictionary.RelationDTO(id,fresh(6),""));
    }
}
