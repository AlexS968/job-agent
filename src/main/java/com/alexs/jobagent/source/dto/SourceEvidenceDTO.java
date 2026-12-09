package com.alexs.jobagent.source.dto;

public record SourceEvidenceDTO(long sourceItemId, String originalUrl, String rawPayload,
                                String inputVersion, String normalizationVersion,
                                Long cardSourceItemId, String cardLocation, String sourceFacts) {
    public SourceEvidenceDTO(long sourceItemId, String originalUrl, String rawPayload,
                             String inputVersion, String normalizationVersion) {
        this(sourceItemId, originalUrl, rawPayload, inputVersion, normalizationVersion, null, null, null);
    }
    public SourceEvidenceDTO(long sourceItemId, String originalUrl, String rawPayload,
                             String inputVersion, String normalizationVersion, Long cardSourceItemId, String cardLocation) {
        this(sourceItemId, originalUrl, rawPayload, inputVersion, normalizationVersion, cardSourceItemId, cardLocation, null);
    }
}
