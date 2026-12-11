package com.alexs.jobagent.evaluation.requirements.service;

import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.CapabilityDTO;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.model.SkillId;
import java.util.*;

/** Pure explicit owner confirmation; authentication, CAS and exact retry are persisted by B's writer. */
public final class InventoryRemapService {
    public record RemapDTO(String previousRevision, String revision, SkillId target,
            Map<SkillId, CapabilityDTO> previousAssessments, CapabilityDTO confirmed, String reference) {
        public RemapDTO { previousAssessments = Map.copyOf(previousAssessments); }
    }
    public record ResultDTO(InventoryDTO inventory, RemapDTO event) { }
    public ResultDTO confirm(InventoryDTO inventory, SkillDictionary dictionary, String expectedRevision,
            String newRevision, Set<SkillId> from, SkillId target, CapabilityDTO confirmed, String reference) {
        if (!inventory.revision().equals(expectedRevision)) throw new IllegalArgumentException("INVENTORY_CONFLICT");
        if (newRevision == null || newRevision.isBlank() || newRevision.equals(expectedRevision) || confirmed == null
                || reference == null || reference.isBlank() || !dictionary.canonical(target).filter(target::equals).isPresent()) {
            throw new IllegalArgumentException("EXPLICIT_REMAP_REQUIRED");
        }
        var required = new HashSet<>(dictionary.predecessors(target)); required.retainAll(inventory.skills().keySet());
        if (required.isEmpty() || !required.equals(from)) throw new IllegalArgumentException("ALL_PRIOR_ASSESSMENTS_REQUIRED");
        var prior = new HashMap<SkillId, CapabilityDTO>();
        for (var old : from) prior.put(old, inventory.skills().get(old));
        var skills = new HashMap<>(inventory.skills()); skills.put(target, confirmed);
        var remaps = new HashMap<>(inventory.confirmedRemaps()); remaps.put(target, Set.copyOf(from));
        return new ResultDTO(new InventoryDTO(newRevision, skills, remaps), new RemapDTO(expectedRevision, newRevision,
                target, prior, confirmed, reference));
    }
}
