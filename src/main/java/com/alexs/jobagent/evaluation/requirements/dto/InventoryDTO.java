package com.alexs.jobagent.evaluation.requirements.dto;

import com.alexs.jobagent.evaluation.requirements.model.SkillId;
import java.math.BigDecimal;
import java.util.Map;

/** Caller must supply the authorized inventory; this pure contract performs no authentication. */
public record InventoryDTO(String revision, Map<SkillId, CapabilityDTO> skills, Map<SkillId, java.util.Set<SkillId>> confirmedRemaps) {
    public InventoryDTO {
        if (revision == null || revision.isBlank()) throw new IllegalArgumentException("INVENTORY_REVISION_REQUIRED");
        skills = Map.copyOf(skills);
        confirmedRemaps = confirmedRemaps.entrySet().stream().collect(java.util.stream.Collectors.toUnmodifiableMap(
                Map.Entry::getKey, entry -> java.util.Set.copyOf(entry.getValue())));
    }
    public InventoryDTO(String revision, Map<SkillId, CapabilityDTO> skills) { this(revision, skills, Map.of()); }
    public enum Level { NOT_ASSESSED, NONE, BASIC, GOOD, EXCELLENT }
    public record CapabilityDTO(Level level, BigDecimal years, String version,
            String languageLevel, Boolean qualificationConfirmed) {
        public CapabilityDTO {
            if (level == null || years != null && years.signum() < 0) throw new IllegalArgumentException("INVALID_CAPABILITY");
        }
        public static CapabilityDTO level(Level level) { return new CapabilityDTO(level, null, null, null, null); }
    }
}
