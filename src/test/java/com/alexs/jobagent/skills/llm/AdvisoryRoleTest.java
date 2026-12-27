package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import com.alexs.jobagent.skills.llm.AdvisoryContract.Role;
import java.util.List;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.node.ObjectNode;

import static com.alexs.jobagent.skills.llm.AdvisoryContract.*;
import static org.junit.jupiter.api.Assertions.*;

class AdvisoryRoleTest {
    private static final String TEXT = "Java or Kotlin";
    private static final String JAVA = "Java";
    private static final String KOTLIN = "Kotlin";
    private static final String REQUIRED = "REQUIRED";
    private static final String PREFERRED = "PREFERRED";

    private ObjectNode group(Role role, String direction, String... names) {
        var node = JSON.createObjectNode().put(ROLE, role.name()).put(FIELD, direction).put("operator", SINGLE);
        var terms = node.putArray(TERMS);
        for (String name : names) terms.addObject().put("name", name).put("kind", "TECHNOLOGY").put("quote", TEXT);
        return node;
    }

    private Decoded decode(ObjectNode... groups) {
        var root = JSON.createObjectNode().put("complete", true);
        var array = root.putArray("groups");
        for (var group : groups) array.add(group);
        return new AdvisoryContract().decode(root.toString(), new SourceDTO("1", "rev", TEXT));
    }

    @Test void roleDirectionMatrixPreservesEvidence() {
        for (Role role : Role.values()) {
            for (String direction : List.of(REQUIRED, PREFERRED, UNSPECIFIED)) {
                var result = decode(group(role, direction, JAVA));
                boolean conflict = role != Role.QUALIFICATION && !UNSPECIFIED.equals(direction);
                var value = result.groups().getFirst();
                assertEquals(role, value.role());
                assertEquals(TEXT, value.terms().getFirst().evidence().text());
                assertEquals(conflict ? UNSPECIFIED : direction, value.importance());
                assertEquals(!conflict, result.complete());
                if (conflict) assertEquals("ROLE_IMPORTANCE_CONFLICT", result.diagnostics().getFirst().reason());
            }
        }
    }

    @Test void malformedMetadataRetainsGroundedDiscoveryOnly() {
        for (String key : List.of(ROLE, FIELD)) {
            var node = group(Role.QUALIFICATION, REQUIRED, JAVA);
            node.remove(key);
            assertDiscovery(node);
            assertDiscovery(node.putNull(key));
            assertDiscovery(node.put(key, 1));
            assertDiscovery(node.put(key, "private_marker"));
            node.putArray(key);
            assertDiscovery(node);
        }
    }

    private void assertDiscovery(ObjectNode node) {
        var value = decode(node);
        assertFalse(value.complete());
        assertFalse(value.diagnostics().isEmpty());
        assertFalse(JSON.writeValueAsString(value.diagnostics()).contains("private_marker"));
        var result = value.groups().getFirst();
        assertEquals(UNSPECIFIED, result.importance());
        assertEquals(JAVA, result.terms().getFirst().name());
    }

    @Test void ordinarySplitAbstainsButCompleteOpenChoiceKeepsDirection() {
        var node = group(Role.QUALIFICATION, PREFERRED, JAVA, KOTLIN);
        var split = decode(node);
        assertFalse(split.complete());
        assertEquals(2, split.groups().size());
        assertTrue(split.groups().stream().allMatch(g -> g.unresolved() && UNSPECIFIED.equals(g.importance())));
        var result = decode(node.put(OPEN, true));
        assertTrue(result.complete());
        assertEquals(1, result.groups().size());
        var choice = result.groups().getFirst();
        assertTrue(choice.open());
        assertEquals("OR", choice.operator());
        assertEquals(PREFERRED, choice.importance());
        assertEquals("OPEN_SINGLE_NORMALIZED", result.diagnostics().getFirst().reason());
        var damaged = decode(group(Role.QUALIFICATION, REQUIRED, JAVA, "Rust").put(OPEN, true));
        var survivor = damaged.groups().getFirst();
        assertTrue(survivor.unresolved());
        assertTrue(survivor.open());
        assertEquals(UNSPECIFIED, survivor.importance());
    }

    @Test void conflictsAbstainInEitherOrderAndDoNotTaintIndependentSiblings() {
        var first = group(Role.QUALIFICATION, REQUIRED, JAVA);
        var sibling = group(Role.QUALIFICATION, PREFERRED, KOTLIN);
        for (var other : List.of(group(Role.QUALIFICATION, PREFERRED, JAVA), group(Role.EXAMPLE, REQUIRED, JAVA))) {
            for (var result : List.of(decode(first, other, sibling), decode(other, first, sibling))) {
                assertFalse(result.complete());
                assertEquals(2, result.groups().size());
                assertEquals(Role.UNKNOWN, result.groups().getFirst().role());
                assertEquals(UNSPECIFIED, result.groups().getFirst().importance());
                assertEquals(PREFERRED, result.groups().getLast().importance());
                assertTrue(result.diagnostics().stream().anyMatch(d -> "OCCURRENCE_CONFLICT".equals(d.reason())));
            }
        }
    }

    @Test void competingStandaloneClaimCannotConfirmEitherBranch() {
        var single = group(Role.QUALIFICATION, REQUIRED, JAVA);
        var choice = group(Role.QUALIFICATION, REQUIRED, JAVA, KOTLIN).put("operator", "OR");
        for (var result : List.of(decode(single, choice), decode(choice, single))) {
            assertEquals(1, result.groups().size());
            assertEquals("OR", result.groups().getFirst().operator());
            assertEquals(2, result.groups().getFirst().terms().size());
            assertTrue(result.groups().stream().allMatch(Group::unresolved));
            assertTrue(result.groups().stream().allMatch(g -> UNSPECIFIED.equals(g.importance())));
        }
    }
}
