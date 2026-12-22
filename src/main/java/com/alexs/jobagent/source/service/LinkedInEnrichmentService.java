package com.alexs.jobagent.source.service;

import com.alexs.jobagent.outbox.service.OutboxService;
import com.alexs.jobagent.run.dto.RunResultDTO;
import com.alexs.jobagent.run.service.AgentRunService;
import com.alexs.jobagent.source.config.LinkedInEnrichmentConfig;
import com.alexs.jobagent.source.dto.EnrichmentRunDTO;
import com.alexs.jobagent.source.dto.EnrichmentItemDTO;
import com.alexs.jobagent.source.dto.LinkedInAlertDTO;
import com.alexs.jobagent.source.entity.EnrichmentBatchEntity;
import com.alexs.jobagent.source.entity.EnrichmentBatchEntity.WorkEntity;
import com.alexs.jobagent.source.entity.SourceItemEntity;
import com.alexs.jobagent.source.exception.LinkedInEnrichmentException;
import com.alexs.jobagent.source.repository.LinkedInEnrichmentRepository;
import com.alexs.jobagent.source.repository.SourceItemRepository;
import com.alexs.jobagent.vacancy.service.CandidateAssessmentService;
import com.alexs.jobagent.vacancy.service.CandidateAssessmentPolicy;
import com.alexs.jobagent.vacancy.service.VacancyPersistenceService;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.LinkedHashMap;
import java.util.Set;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.json.JsonMapper;

@Service
public class LinkedInEnrichmentService {
    private static final org.slf4j.Logger LOGGER = org.slf4j.LoggerFactory.getLogger(LinkedInEnrichmentService.class);
    private final LinkedInEnrichmentConfig config;
    private final LinkedInPostingGateway gateway;
    private final LinkedInEnrichmentRepository work;
    private final SourceItemRepository sources;
    private final SourceObservationService observations;
    private final VacancyPersistenceService vacancies;
    private final CandidateAssessmentService candidates;
    private final SourceContentDigest digests;
    private final AgentRunService runs;
    private final OutboxService outbox;
    private final LinkedInSalaryFactsService salaryFacts;
    private final Clock clock;
    private final JsonMapper json;
    private final com.alexs.jobagent.skills.service.SkillCaptureService skills;
    private final TransactionTemplate transaction;

    public LinkedInEnrichmentService(LinkedInEnrichmentConfig config, LinkedInPostingGateway gateway,
            LinkedInEnrichmentRepository work, SourceItemRepository sources, SourceObservationService observations, VacancyPersistenceService vacancies,
            CandidateAssessmentService candidates, SourceContentDigest digests, AgentRunService runs,
            OutboxService outbox, Clock clock, JsonMapper json, PlatformTransactionManager manager, LinkedInSalaryFactsService salaryFacts, com.alexs.jobagent.skills.service.SkillCaptureService skills) {
        this.config=config; this.gateway=gateway; this.work=work; this.sources=sources; this.observations=observations; this.vacancies=vacancies;
        this.candidates=candidates; this.digests=digests; this.runs=runs; this.outbox=outbox;
        this.skills=skills; this.salaryFacts=salaryFacts; this.clock=clock; this.json=json; this.transaction=new TransactionTemplate(manager);
    }

    /** Joins the new-vacancy intake transaction; never scans or enrolls historical vacancies. */
    public void enrollNew(long vacancyId, LinkedInAlertDTO.CardDTO card, Instant emailTime) {
        if (!TransactionSynchronizationManager.isActualTransactionActive()) {
            throw new IllegalStateException("Enrichment enrollment requires the vacancy transaction");
        }
        if (config.enabled() && !emailTime.isBefore(config.since())) {
            work.enroll(vacancyId,card.jobId(),BrightDataLinkedInAdapter.canonicalUrl(card.jobId()),
                    CandidateAssessmentPolicy.clearOtherProfession(card.title()));
        }
    }

    public EnrichmentRunDTO runUntil(Instant outerDeadline) {
        noAmbient();
        if (!config.enabled()) { return EnrichmentRunDTO.disabled(); }
        interrupted();
        if (config.reviewedOn().isAfter(LocalDate.now(clock.withZone(ZoneOffset.UTC)))) {
            return new EnrichmentRunDTO(true,0,0,0,0,1,"ACCOUNT_REVIEW_REQUIRED");
        }
        // Validate the private handoff before reserving a potentially billable submission.
        try { config.token(); } catch (IllegalStateException unavailable) {
            return new EnrichmentRunDTO(true,0,0,0,0,1,"CREDENTIAL_UNAVAILABLE");
        }
        Instant end = clock.instant().plusSeconds(LinkedInEnrichmentConfig.MAX_SECONDS);
        if (outerDeadline.isBefore(end)) { end=outerDeadline; }
        if (!clock.instant().isBefore(end)) { return new EnrichmentRunDTO(true,0,0,0,0,0,"DEADLINE"); }
        UUID token=UUID.randomUUID();
        if (!Boolean.TRUE.equals(transaction.execute(s->work.acquire(token,clock.instant())))) {
            return new EnrichmentRunDTO(true,0,0,0,0,0,"BUSY_PAUSED_OR_REVIEW");
        }
        Budget budget=new Budget(end);
        try {
            return process(token, budget);
        } finally {
            transaction.executeWithoutResult(s -> work.release(token));
        }
    }

    private EnrichmentRunDTO process(UUID token, Budget budget) {
        int batches=0;
        int submitted=0;
        int acquired=0;
        int unavailable=0;
        int failures=0;
        String reason="NO_DUE_WORK_OR_BUDGET";
        while (budget.available() && batches<LinkedInEnrichmentConfig.MAX_BATCHES
                && submitted<LinkedInEnrichmentConfig.MAX_INPUTS) {
            EnrichmentBatchEntity batch=work.active();
            int submittedNow=0;
            if (batch==null) {
                int slots=LinkedInEnrichmentConfig.MAX_INPUTS-submitted;
                var reservation=reserveNext(token,slots);
                if (reservation.isEmpty()) {
                    return new EnrichmentRunDTO(true,budget.requests,submitted,acquired,unavailable,failures,reason);
                }
                batch=reservation.orElseThrow();
                EnrichmentRunDTO stopped=submit(token,batch,budget);
                if (stopped!=null) {
                    return new EnrichmentRunDTO(true,budget.requests,submitted,acquired,unavailable,failures+stopped.failures(),stopped.reason());
                }
                submittedNow=batch.items().size();
                batch=work.batch(batch.id());
            }
            batches++;
            var result=retrieve(token,batch,submittedNow,budget);
            submitted+=result.submitted(); acquired+=result.acquired();
            unavailable+=result.unavailable(); failures+=result.failures(); reason=result.reason();
            // Only a completed snapshot frees the single active collection slot.
            // No immediate retry after provider failure, pending deadline or ambiguity.
            if (!"COMPLETE".equals(reason) || result.failures()>0) { break; }
        }
        return new EnrichmentRunDTO(true,budget.requests,submitted,acquired,unavailable,failures,reason);
    }

    private java.util.Optional<EnrichmentBatchEntity> reserveNext(UUID token,int slots) {
        // The repository deliberately returns null for no due work or insufficient budget.
        // The callback always returns an Optional, making that outcome explicit to callers/analyzers.
        return java.util.Objects.requireNonNull(transaction.execute(s ->
                java.util.Optional.ofNullable(work.reserve(token,clock.instant(),month(),slots))));
    }

    private EnrichmentRunDTO submit(UUID token, EnrichmentBatchEntity batch, Budget budget) {
        if (!reserveRequest(token, batch, false, budget)) {
            transaction.executeWithoutResult(s -> work.notSubmitted(batch.id(), clock.instant()));
            return new EnrichmentRunDTO(true, 0, 0, 0, 0, 1, "REQUEST_BUDGET");
        }
        try {
            String snapshot = gateway.submit(batch.items(), budget.remaining());
            LOGGER.info("LinkedIn enrichment snapshot received: batch={}, snapshot={}", batch.id(), snapshot);
            transaction.executeWithoutResult(s -> {
                work.requireOwner(token, clock.instant());
                work.attach(batch.id(), snapshot);
            });
            return null;
        } catch (LinkedInEnrichmentException failure) {
            transaction.executeWithoutResult(s -> {
                work.requireOwner(token, clock.instant());
                if (Set.of(400, 401, 404, 429).contains(failure.httpStatus())) {
                    work.rejected(batch.id(), failure.getMessage(), failure.httpStatus(), clock.instant());
                } else {
                    work.finish(batch.id(), "UNCERTAIN", "SUBMISSION_OUTCOME_UNKNOWN", failure.httpStatus(), clock.instant());
                }
            });
            interrupted();
            return new EnrichmentRunDTO(true, budget.requests, 0, 0, 0, 1, "SUBMISSION_REQUIRES_REVIEW_OR_BACKOFF");
        }
    }

    private EnrichmentRunDTO retrieve(UUID token, EnrichmentBatchEntity initial, int submitted, Budget budget) {
        EnrichmentBatchEntity batch=initial;
        while (budget.available()) {
            interrupted();
            if (clock.instant().isBefore(batch.nextReadAt())) {
                if (!budget.pause()) { return pending(submitted,budget); }
                continue;
            }
            if (!reserveRequest(token,batch,true,budget)) { return pending(submitted,budget); }
            try {
                String status=gateway.progress(batch.snapshotId(),budget.remaining());
                if ("failed".equals(status) || "canceled".equals(status)) {
                    EnrichmentBatchEntity failed=batch;
                    transaction.executeWithoutResult(s->{work.requireOwner(token,clock.instant());
                        work.finish(failed.id(),"EXHAUSTED","PROVIDER_COLLECTION_FAILED",0,clock.instant());});
                    return new EnrichmentRunDTO(true,budget.requests,submitted,0,0,1,"PROVIDER_COLLECTION_FAILED");
                }
                if ("ready".equals(status)) { return download(token,batch,submitted,budget); }
                EnrichmentBatchEntity pending=batch;
                transaction.executeWithoutResult(s->{work.requireOwner(token,clock.instant());
                    work.defer(pending.id(),clock.instant().plusSeconds(10),"PROVIDER_RUNNING");});
                batch=work.batch(batch.id());
            } catch (LinkedInEnrichmentException failure) {
                readFailure(token,batch,failure);
                return new EnrichmentRunDTO(true,budget.requests,submitted,0,0,1,"RETRIEVAL_DEFERRED_OR_REVIEW");
            }
        }
        return pending(submitted,budget);
    }

    private static EnrichmentRunDTO pending(int submitted,Budget budget) {
        return new EnrichmentRunDTO(true,budget.requests,submitted,0,0,0,"PENDING_DEADLINE_OR_READ_BUDGET");
    }

    private EnrichmentRunDTO download(UUID token, EnrichmentBatchEntity batch, int submitted, Budget budget) {
        if (!reserveRequest(token,batch,true,budget)) {
            return new EnrichmentRunDTO(true,budget.requests,submitted,0,0,0,"READ_BUDGET");
        }
        var receipt=gateway.download(batch.snapshotId(),batch.items(),budget.remaining());
        transaction.executeWithoutResult(s -> { work.requireOwner(token,clock.instant());
            work.downloadReceipt(batch.id(),receipt.returnedRecords(),receipt.recordErrors()); });
        var results=receipt.items();
        int acquired=0;
        int unavailable=0;
        int failures=0;
        for (var result:results) {
            interrupted();
            if (!budget.availableTime()) { return new EnrichmentRunDTO(true,budget.requests,submitted,acquired,unavailable,failures,"PARTIAL_APPLY_DEADLINE"); }
            WorkEntity item=batch.items().stream().filter(i->i.jobId().equals(result.jobId())).findFirst().orElseThrow();
            if ("ACQUIRED".equals(result.status())) { if (apply(token,batch,item,result)) { acquired++; } }
            else {
                recordOutcome(token,batch,item,result);
                if ("UNAVAILABLE".equals(result.status())) { unavailable++; } else { failures++; }
            }
        }
        transaction.executeWithoutResult(s->{work.requireOwner(token,clock.instant());
            work.finish(batch.id(),"APPLIED",null,0,clock.instant());});
        return new EnrichmentRunDTO(true,budget.requests,submitted,acquired,unavailable,failures,"COMPLETE");
    }

    private void recordOutcome(UUID token,EnrichmentBatchEntity batch,WorkEntity item,EnrichmentItemDTO result) {
        transaction.executeWithoutResult(s -> {
            work.requireOwner(token,clock.instant());
            if (work.lockWork(batch.id(),item.vacancyId())) {
                work.outcome(batch.id(),item.vacancyId(),result.status(),result.reason(),clock.instant());
            }
        });
    }

    private boolean apply(UUID token, EnrichmentBatchEntity batch, WorkEntity item, EnrichmentItemDTO result) {
        long runId=runs.start();
        try {
            return Boolean.TRUE.equals(transaction.execute(s->{
                work.requireOwner(token,clock.instant());
                if (!work.lockWork(batch.id(),item.vacancyId())) { runs.succeedLive(runId,RunResultDTO.UNCHANGED); return false; }
                boolean salaryEligible=work.salaryFactsEligible(item.vacancyId());
                var p=result.posting();
                var raw=new LinkedHashMap<String,Object>();
                raw.put("jobId",p.jobId());raw.put("title",p.title());raw.put("description",p.description());
                raw.put("location",p.location());raw.put("workplaceType",p.arrangement());
                raw.put("applicationLink",p.applicationUrl());raw.put("companyName",p.company());
                raw.put("providerTimestamp",p.providerTimestamp());raw.put("postedDate",p.postedDate());
                raw.put("postedRelative",p.postedRelative());raw.put("datePrecision",p.datePrecision());
                raw.put("applicationAvailability",p.applicationAvailability());
                raw.put("descriptionSource",p.descriptionSource());
                var node=json.readTree(json.writeValueAsString(raw));
                String digest=digests.digest(node,Set.of());
                Instant acquiredAt=clock.instant();
                var snapshot=new SourceItemEntity("linkedin:brightdata",batch.snapshotId()+":"+p.jobId(),"linkedin",p.jobId(),
                        item.url(),acquiredAt,node.toString(),(salaryEligible ? LinkedInSalaryFactsExtractor.INPUT_VERSION : BrightDataLinkedInAdapter.INPUT_VERSION),"linkedin-content-normalization-v1",digest);
                long sourceId=sources.insertOrFindObservedSnapshot(snapshot,p.applicationUrl(),digest);
                observations.recordObservation(snapshot);
                vacancies.enrichLinkedIn(item.vacancyId(),p.jobId(),sourceId,p.title(),p.location(),p.description(),digest);
                if (salaryEligible) salaryFacts.storeNew(sourceId,node.toString());
                skills.captureInput(sourceId,p.skillsCaptureInput());
                candidates.assessObservation(sourceId,item.vacancyId(),p.title(),p.description());
                work.evidence(batch.id(),item.vacancyId(),sourceId,p,acquiredAt);
                work.outcome(batch.id(),item.vacancyId(),"ACQUIRED",null,acquiredAt);
                outbox.vacancyUpdated(item.vacancyId(),runId);
                runs.succeedLive(runId,RunResultDTO.UPDATED);
                return true;
            }));
        } catch (RuntimeException failure) {
            try { runs.fail(runId,"ENRICHMENT_APPLY_FAILED"); } catch (RuntimeException tracking) { failure.addSuppressed(tracking); }
            throw failure;
        }
    }

    /** Owner-reviewed reconciliation only; GETs validate dataset and exact original input set before attachment. */
    public void reconcile(UUID id, String snapshotId) {
        noAmbient();
        if (!config.enabled()) { throw new IllegalStateException("Enrichment is disabled"); }
        UUID token=UUID.randomUUID();
        if (!Boolean.TRUE.equals(transaction.execute(s->work.acquireReview(token,clock.instant())))) {
            throw new IllegalStateException("Enrichment recovery is busy or paused");
        }
        try {
            var batch=work.batch(id);
            if (!Set.of("UNCERTAIN","SUBMITTING").contains(batch.status()) || batch.snapshotId()!=null) {
                throw new IllegalStateException("Only an uncertain unbound submission can be reconciled");
            }
            Budget budget=new Budget(clock.instant().plusSeconds(30));
            if (!reserveRequest(token,batch,true,budget)) { throw new IllegalStateException("Reconciliation read limit reached"); }
            gateway.progress(snapshotId,budget.remaining());
            if (!reserveRequest(token,batch,true,budget)) { throw new IllegalStateException("Reconciliation read limit reached"); }
            gateway.verifyInputs(snapshotId,batch.items(),budget.remaining());
            transaction.executeWithoutResult(s->{work.requireOwner(token,clock.instant());work.attach(id,snapshotId);work.clearHalt();});
        } finally { transaction.executeWithoutResult(s->work.release(token)); }
    }

    public String status() { noAmbient(); return work.status(month()); }

    /** Explicit operator action after fixing credentials/billing; never releases uncertain submissions. */
    public void resumeReviewedConfiguration() {
        noAmbient();
        if (!config.enabled()) { throw new IllegalStateException("Enrichment is disabled"); }
        UUID token = UUID.randomUUID();
        if (!Boolean.TRUE.equals(transaction.execute(s -> work.acquireReview(token, clock.instant())))) {
            throw new IllegalStateException("Enrichment recovery is busy or paused");
        }
        try {
            transaction.executeWithoutResult(s -> { work.requireOwner(token, clock.instant()); work.clearHalt(); });
        } finally { transaction.executeWithoutResult(s -> work.release(token)); }
    }


    private void readFailure(UUID token, EnrichmentBatchEntity batch, LinkedInEnrichmentException failure) {
        transaction.executeWithoutResult(s->{work.requireOwner(token,clock.instant());
            work.readFailure(batch.id(),failure.getMessage(),failure.httpStatus(),clock.instant());});
        interrupted();
    }

    private boolean reserveRequest(UUID token, EnrichmentBatchEntity batch, boolean read, Budget budget) {
        interrupted();
        if (!budget.available()) { return false; }
        boolean reserved=Boolean.TRUE.equals(transaction.execute(s->work.request(token,batch.id(),clock.instant(),month(),read)));
        if (reserved) { budget.requests++; }
        return reserved;
    }

    private LocalDate month() { return LocalDate.now(clock.withZone(ZoneOffset.UTC)).withDayOfMonth(1); }
    private static void noAmbient() {
        if (TransactionSynchronizationManager.isActualTransactionActive()) { throw new IllegalStateException("Enrichment HTTP requires no ambient transaction"); }
    }
    private static void interrupted() {
        if (Thread.currentThread().isInterrupted()) { throw new IllegalStateException("LinkedIn enrichment interrupted"); }
    }

    private final class Budget {
        private final Instant end;
        private final long wallEnd;
        private int requests;
        Budget(Instant end) { this.end=end;wallEnd=System.nanoTime()+Math.max(0,Duration.between(clock.instant(),end).toNanos()); }
        boolean availableTime() { return clock.instant().isBefore(end) && System.nanoTime()<wallEnd; }
        boolean available() { return requests<LinkedInEnrichmentConfig.MAX_REQUESTS && availableTime(); }
        Duration remaining() {
            long wallRemaining=wallEnd-System.nanoTime();
            long upper=wallRemaining<1?1:wallRemaining;
            return Duration.ofNanos(Math.clamp(Duration.between(clock.instant(),end).toNanos(),1,upper));
        }
        boolean pause() {
            if (!available()) { return false; }
            try { Thread.sleep(Math.clamp(remaining().toMillis(),1,250)); }
            catch (InterruptedException stopped) { Thread.currentThread().interrupt();interrupted(); }
            return available();
        }
    }
}
