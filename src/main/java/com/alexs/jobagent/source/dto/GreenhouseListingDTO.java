package com.alexs.jobagent.source.dto;

import java.time.Instant;
import tools.jackson.databind.JsonNode;

public record GreenhouseListingDTO(String id, String title, String location, String description,
                                   String originalUrl, Instant updatedAt, JsonNode rawPayload, SkillsCaptureInputDTO skillsCaptureInput) {
    /**
     * Compatibility constructor: supplementary input is description-only;
     * it does not decode Greenhouse provider content. Production adapters must use
     * the full constructor with an explicit provider-specific skillsCaptureInput.
     */
    public GreenhouseListingDTO(String id,String title,String location,String description,String originalUrl,Instant updatedAt,JsonNode rawPayload) {
        this(id,title,location,description,originalUrl,updatedAt,rawPayload,SkillsCaptureInputDTO.content(description));
    }
}
