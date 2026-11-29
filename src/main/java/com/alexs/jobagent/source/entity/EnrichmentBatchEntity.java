package com.alexs.jobagent.source.entity;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public record EnrichmentBatchEntity(UUID id, String status, String snapshotId, Instant startedAt,
                                    Instant nextReadAt, int readRequests, List<WorkEntity> items) {
    public record WorkEntity(long vacancyId, String jobId, String url, String status, int attempts) { }
}
