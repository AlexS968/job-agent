package com.alexs.jobagent.source.dto;

public record EnrichmentRunDTO(boolean enabled, int requests, int submitted, int acquired,
                               int unavailable, int failures, String reason) {
    public static EnrichmentRunDTO disabled() { return new EnrichmentRunDTO(false,0,0,0,0,0,"DISABLED"); }
}
