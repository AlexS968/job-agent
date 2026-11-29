package com.alexs.jobagent.source.dto;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

/** Explicit owner-confirmed accounting metadata; never contains an API credential. */
public record LinkedInBudgetCheckpointDTO(UUID id, String digest, Instant confirmedAt, Instant validUntil,
        Instant renewalAt, int included, int used, int left, int otherReserved, boolean otherUseReconciled,
        String evidenceSource, List<SettlementDTO> settlements, PaidApprovalDTO paidApproval) {
    public record SettlementDTO(UUID batchId, String snapshotId, int records, int paidRecords, long paidMicroUsd,
                                boolean providerFinal, boolean accountingFinal) { }
    public record PaidApprovalDTO(UUID id, Instant approvedAt, Instant validUntil, int records,
                                   long moneyMicroUsd, long priceMicroUsd) { }
}
