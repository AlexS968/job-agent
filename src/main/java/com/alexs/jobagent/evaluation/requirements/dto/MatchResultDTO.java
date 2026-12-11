package com.alexs.jobagent.evaluation.requirements.dto;

import java.util.List;
import java.util.Map;

public record MatchResultDTO(String sourceDigest, String extractionVersion, String inventoryRevision, String dictionaryVersion,
        String strengthVersion, String constraintVersion, String matchingVersion,
        List<GroupResultDTO> groups, Map<Strength, Map<Outcome, Integer>> summary,
        int observedIncompleteGroups, boolean additionalRequirementsUnknown, RequirementDocumentDTO.Status status) {
    public MatchResultDTO {
        groups = List.copyOf(groups);
        summary = summary.entrySet().stream().collect(java.util.stream.Collectors.toUnmodifiableMap(
                Map.Entry::getKey, e -> Map.copyOf(e.getValue())));
    }
    public enum Outcome { COVERED, GAP, NOT_ASSESSED, RELATED_ONLY }
    public enum Strength { REQUIRED, PREFERRED, UNKNOWN }
    public record GroupResultDTO(RequirementDocumentDTO.NodeDTO requirement, Strength strength,
            Outcome outcome, boolean displayOnly, boolean incomplete, List<GroupResultDTO> children,
            String reason, InventoryDTO.Level actualLevel, List<com.alexs.jobagent.evaluation.requirements.model.SkillDictionary.LineageDTO> lineage) {
        public GroupResultDTO { children = List.copyOf(children); lineage = List.copyOf(lineage); }
    }
}
