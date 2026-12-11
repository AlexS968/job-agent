package com.alexs.jobagent.skills.dto;

public record SkillComparisonWorkDTO(String namespace, String profileId, long sourceId,
        String sourceRevision, String text, String document) { }
