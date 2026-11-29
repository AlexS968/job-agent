package com.alexs.jobagent.source.dto;

import java.util.List;

/** Physical returned rows/errors, distinct from normalized inputs and provider-billed credits. */
public record EnrichmentDownloadDTO(List<EnrichmentItemDTO> items, int returnedRecords, int recordErrors) { }
