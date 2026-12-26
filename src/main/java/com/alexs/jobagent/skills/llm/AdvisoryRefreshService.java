package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import com.alexs.jobagent.skills.llm.AdvisoryRefreshProgress.Stage;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.concurrent.CancellationException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionSynchronizationManager;

@Service
public class AdvisoryRefreshService {
    private static final Logger LOG = LoggerFactory.getLogger(AdvisoryRefreshService.class);

    private final AdvisoryRepository repository;
    private final AdvisoryGateway gateway;
    private final AdvisoryCredential credential;
    private final AdvisoryComparison projector;
    private final AdvisoryContract contract;
    private final Clock clock;
    public AdvisoryRefreshService(AdvisoryRepository repository,AdvisoryGateway gateway,AdvisoryCredential credential,
                                  AdvisoryComparison projector,Clock clock) {
        this.repository=repository;this.gateway=gateway;this.credential=credential;this.projector=projector;this.contract=new AdvisoryContract();this.clock=clock;
    }

    public record Summary(int attempts, int comparisons, Long pending, boolean credentialAvailable,
                          int failed, boolean deadlineReached) {}

    public Summary refreshUntil(Instant deadline) {
        var progress = new AdvisoryRefreshProgress();
        RuntimeException failure = null;
        try {
            Instant cap = clock.instant().plusSeconds(120);
            return refresh(deadline.isBefore(cap) ? deadline : cap, progress);
        } catch (RuntimeException error) {
            failure = error;
            throw error;
        } finally {
            if (failure != null || progress.failed > 0 || progress.deadline) {
                reportDeferral(progress, failure);
            }
        }
    }

    private static void reportDeferral(AdvisoryRefreshProgress progress, RuntimeException failure) {
        if (LOG.isWarnEnabled()) {
            LOG.warn("ADVISORY_REFRESH_DEFERRED {}", progress.diagnostic(failure));
        }
    }

    private Summary refresh(Instant end, AdvisoryRefreshProgress progress) {
        if (TransactionSynchronizationManager.isActualTransactionActive()) throw new IllegalStateException("LLM_AMBIENT_TRANSACTION");
        if (!hasTime(end, 5)) {
            progress.deadline = true;
            return new Summary(0, 0, null, false, 0, true);
        }
        progress.stage = Stage.EXPIRE;
        repository.expire();
        progress.stage = Stage.SCREEN;
        Instant screeningEnd = clock.instant().plusSeconds(15);
        if (end.minusSeconds(45).isBefore(screeningEnd)) screeningEnd = end.minusSeconds(45);
        while (hasTime(screeningEnd, 0) && repository.screenNext()) { /* drain bounded free screening */ }
        progress.stage = Stage.ADMISSION;
        var today = LocalDate.now(clock.withZone(ZoneId.of("Europe/Berlin")));
        String key = null;
        if (hasTime(end, 35) && repository.enabled(today) && repository.pending() > 0) key = credential.availableKey();
        progress.stage = Stage.PROVIDER;
        int attempts = key == null ? 0 : processClaims(end, key);
        refreshComparisons(end, progress);
        if (hasTime(end, 5)) {
            progress.stage = Stage.PENDING;
            progress.providerPending = repository.pending();
            checkCancellation();
        } else {
            progress.deadline = true;
        }
        return new Summary(attempts, progress.completed, progress.providerPending, key != null, progress.failed, progress.deadline);
    }

    private boolean hasTime(Instant end, int margin) {
        checkCancellation();
        return clock.instant().plusSeconds(margin).isBefore(end);
    }

    private static void checkCancellation() {
        if (Thread.currentThread().isInterrupted()) throw new CancellationException();
    }

    private int processClaims(Instant end, String key) {
        int attempts = 0;
        while (hasTime(end, 30)) {
            var claim = repository.claim(LocalDate.now(clock.withZone(ZoneId.of("Europe/Berlin"))), gateway);
            if (claim == null) return attempts;
            attempts++;
            if (stopAfterClaim(claim, key)) break;
        }
        return attempts;
    }

    private boolean stopAfterClaim(AdvisoryRepository.Claim claim, String key) {
        var response = gateway.send(claim.request(), key);
        AdvisoryContract.Decoded decoded = null;
        if (response.content() != null) {
            try {
                var source = claim.source();
                var identity = new SourceDTO(Long.toString(source.sourceId()), source.revision(), source.text());
                if (identity.digest().equals(source.digest())) {
                    decoded = contract.decode(response.content(), identity, repository.dictionary());
                } else {
                    response = response.decodeFailure("SOURCE_DIGEST_MISMATCH");
                }
            } catch (AdvisoryContract.ContractFailure invalid) {
                response = response.decodeFailure(invalid.reason);
            } catch (RuntimeException internal) {
                response = response.decodeFailure("INTERNAL_DECODER_ERROR");
            }
        }
        repository.finish(claim, response, decoded);
        return response.providerFailure() || response.estimatedCost() == null
            || response.estimatedCost() > claim.request().reservation() || decoded == null;
    }

    private void refreshComparisons(Instant end, AdvisoryRefreshProgress progress) {
        progress.stage = Stage.DRAIN;
        while (hasTime(end, 5)) {
            try {
                if (!repository.compareNext(projector, progress)) {
                    progress.drained = true;
                    return;
                }
                progress.completed++;
            } catch (AdvisoryComparison.InvalidDocument invalid) {
                // TransactionTemplate has rolled back. Only this invocation skips the selected key.
                progress.rejected(true);
            } catch (AdvisoryContract.ContractFailure invalidAnchor) {
                progress.rejected(false);
            }
            progress.stage = Stage.DRAIN;
        }
        progress.deadline = true;
    }
}
