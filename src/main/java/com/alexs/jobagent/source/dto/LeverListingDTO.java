package com.alexs.jobagent.source.dto;

import tools.jackson.databind.JsonNode;

public record LeverListingDTO(String id, String title, String location, String workplaceType,
                              String description, String hostedUrl, String applyUrl, JsonNode rawPayload, SkillsCaptureInputDTO skillsCaptureInput) {
    /**
     * Compatibility constructor: supplementary input is description-only;
     * it does not assemble Lever lists/closing content. Production adapters must use
     * the full constructor with an explicit provider-specific skillsCaptureInput.
     */
    public LeverListingDTO(String id,String title,String location,String workplaceType,String description,String hostedUrl,String applyUrl,JsonNode rawPayload) {
        this(id,title,location,workplaceType,description,hostedUrl,applyUrl,rawPayload,SkillsCaptureInputDTO.content(description));
    }
}
