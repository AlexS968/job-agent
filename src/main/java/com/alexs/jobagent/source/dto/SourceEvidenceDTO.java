package com.alexs.jobagent.source.dto;

public record SourceEvidenceDTO(long sourceItemId, String originalUrl, String rawPayload,
                                String inputVersion, String normalizationVersion,
                                Long cardSourceItemId, String cardLocation) {
    public SourceEvidenceDTO(long sourceItemId, String originalUrl, String rawPayload,
                             String inputVersion, String normalizationVersion) {
        this(sourceItemId, originalUrl, rawPayload, inputVersion, normalizationVersion, null, null);
    }
}
