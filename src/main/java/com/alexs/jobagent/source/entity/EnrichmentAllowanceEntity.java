package com.alexs.jobagent.source.entity;

import java.util.UUID;

/** A locked accounting allocation, not a live provider balance. */
public record EnrichmentAllowanceEntity(UUID checkpointId, int freeRecords, UUID approvalId,
                                        int paidRecords, long priceCeilingMicroUsd) {
    public int maximumInputs() { return Math.min(10, freeRecords + paidRecords); }
}
