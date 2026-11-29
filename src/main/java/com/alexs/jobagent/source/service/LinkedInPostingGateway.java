package com.alexs.jobagent.source.service;

import com.alexs.jobagent.source.dto.EnrichmentItemDTO;
import com.alexs.jobagent.source.entity.EnrichmentBatchEntity.WorkEntity;
import java.time.Duration;
import java.util.List;

public interface LinkedInPostingGateway {
    String submit(List<WorkEntity> items, Duration remaining);
    String progress(String snapshotId, Duration remaining);
    com.alexs.jobagent.source.dto.EnrichmentDownloadDTO download(String snapshotId, List<WorkEntity> items, Duration remaining);
    void verifyInputs(String snapshotId, List<WorkEntity> items, Duration remaining);
}
