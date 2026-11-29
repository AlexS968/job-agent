package com.alexs.jobagent.source.dto;

public record EnrichmentItemDTO(String jobId, String status, String reason, LinkedInPostingDTO posting) { }
