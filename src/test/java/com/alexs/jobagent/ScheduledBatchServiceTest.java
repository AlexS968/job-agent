package com.alexs.jobagent;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.alexs.jobagent.batch.dto.BatchPipelineResultDTO;
import com.alexs.jobagent.batch.repository.ScheduledBatchRepository;
import com.alexs.jobagent.batch.service.BatchPipelineService;
import com.alexs.jobagent.batch.service.ScheduledBatchService;
import com.alexs.jobagent.evaluation.dto.EvaluationBatchResultDTO;
import com.alexs.jobagent.evaluation.dto.LoadedProfileDTO;
import com.alexs.jobagent.evaluation.dto.SearchProfileDTO;
import com.alexs.jobagent.evaluation.service.EvaluationService;
import com.alexs.jobagent.outbox.dto.BacklogDTO;
import com.alexs.jobagent.outbox.dto.SqsQueueBacklogDTO;
import com.alexs.jobagent.source.dto.ActiveSourceImportResultDTO;
import com.alexs.jobagent.evaluation.dto.ShortlistDTO;
import com.alexs.jobagent.source.exception.GmailAccessException;
import com.alexs.jobagent.source.service.GmailCutoverService;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.transaction.support.TransactionSynchronizationManager;

class ScheduledBatchServiceTest {
    private static final Instant START = Instant.parse("2026-11-23T18:00:00Z");
    private static final LocalDate DATE = LocalDate.of(2026, 11, 23);
    private static final Instant GMAIL_DEADLINE = START.plusSeconds(180);
    private final ScheduledBatchRepository repository = mock(ScheduledBatchRepository.class);
    private final BatchPipelineService pipeline = mock(BatchPipelineService.class);
    private final EvaluationService evaluations = mock(EvaluationService.class);
    private final GmailCutoverService gmail = mock(GmailCutoverService.class);
    private final com.alexs.jobagent.source.service.LinkedInEnrichmentService enrichment =
            mock(com.alexs.jobagent.source.service.LinkedInEnrichmentService.class);
    private final com.alexs.jobagent.skills.service.SkillsRefreshService skills = mock(com.alexs.jobagent.skills.service.SkillsRefreshService.class);
    private final com.alexs.jobagent.skills.service.SkillsDigestService digest=mock(com.alexs.jobagent.skills.service.SkillsDigestService.class);
    private final LoadedProfileDTO de = profile("alex-de", "DE");
    private final LoadedProfileDTO at = profile("alex-at", "AT");
    private final ScheduledBatchService service = new ScheduledBatchService(
            repository, pipeline, evaluations, gmail, Clock.fixed(START, ZoneOffset.UTC), enrichment, skills, digest, mock(com.alexs.jobagent.skills.llm.AdvisoryRefreshService.class));

    private static LoadedProfileDTO profile(String id, String country) {
        return new LoadedProfileDTO(new SearchProfileDTO(id, "v1", country,
                List.of("Java"), List.of(), List.of(), List.of(), List.of(), false, null),
                ("DE".equals(country) ? "a" : "b").repeat(64));
    }

    @BeforeEach
    void setUp() {
        when(repository.startInvocation(DATE)).thenReturn(true);
        when(gmail.runUntil(GMAIL_DEADLINE)).thenReturn(
                new GmailCutoverService.Result(true, false, false, 1, 0, 1, 0));
        when(pipeline.runWithoutShortlist(eq(de), eq(50), any(), eq(20))).thenReturn(emptyRun("NO_NEW_VACANCIES"));
        when(evaluations.evaluate(any(), eq(0L), eq(500), eq("rules-v3")))
                .thenReturn(new EvaluationBatchResultDTO(0, 0, 0, 0, false));
    }

    @Test
    void gmailPrecedesCollectionAndBothEvaluationSweeps() {
        service.run(List.of(de, at));
        var order = inOrder(gmail, enrichment, pipeline, evaluations, skills, repository);
        order.verify(gmail).runUntil(GMAIL_DEADLINE);
        order.verify(enrichment).runUntil(START.plusSeconds(330));
        order.verify(pipeline).runWithoutShortlist(eq(de), eq(50), any(), eq(20));
        order.verify(evaluations).evaluate(de, 0, 500, "rules-v3");
        order.verify(evaluations).evaluate(at, 0, 500, "rules-v3");
        order.verify(repository).finishInvocation(DATE, "COMPLETE");
        order.verify(skills).refreshUntil(START.plusSeconds(24 * 60));
    }

    @Test
    void digestFailureDoesNotInvalidateCompletedBatchAndUsesItsAbsoluteDeadline() {
        when(digest.afterBatch(START.plusSeconds(24*60))).thenThrow(new IllegalStateException("synthetic"));
        service.run(List.of(de,at));
        verify(repository).finishInvocation(DATE,"COMPLETE");
        verify(repository,never()).finishInvocation(DATE,"FAILED");
        verify(digest).afterBatch(START.plusSeconds(24*60));
        verify(pipeline).runWithoutShortlist(eq(de),eq(50),eq(java.time.Duration.ofMinutes(10)),eq(20));
    }

    @Test void supplementaryFailureCannotRepeatPrimaryAcquisition() {
        when(skills.refreshUntil(any())).thenThrow(new IllegalStateException("synthetic private text must not be logged"));
        service.run(List.of(de,at));
        when(repository.invocationStatus(DATE)).thenReturn("COMPLETE");
        service.run(List.of(de,at));
        verify(enrichment,org.mockito.Mockito.times(1)).runUntil(START.plusSeconds(330));
        verify(repository,never()).finishInvocation(DATE,"FAILED");
    }
    @Test void supplementaryCancellationPropagatesAfterPrimaryCompletion() {
        when(skills.refreshUntil(any())).thenThrow(new java.util.concurrent.CancellationException("synthetic"));
        assertThrows(java.util.concurrent.CancellationException.class,()->service.run(List.of(de,at)));
        verify(repository).finishInvocation(DATE,"COMPLETE");
        verify(repository,never()).finishInvocation(DATE,"FAILED");
    }

    @Test
    void recoverableGmailFailureDoesNotBlockOtherSourcesOrEvaluation() {
        when(gmail.runUntil(GMAIL_DEADLINE)).thenThrow(new GmailAccessException("Gmail request failed with HTTP 503"));
        service.run(List.of(de, at));
        verify(pipeline).runWithoutShortlist(eq(de), eq(50), any(), eq(20));
        verify(evaluations).evaluate(at, 0, 500, "rules-v3");
        verify(repository).finishInvocation(DATE, "COMPLETE");
    }

    @Test
    void gmailDatabaseFailureStopsAndMarksInvocationFailed() {
        when(gmail.runUntil(GMAIL_DEADLINE)).thenThrow(new DataAccessResourceFailureException("test"));
        var profiles = List.of(de, at);
        assertThrows(DataAccessResourceFailureException.class, () -> service.run(profiles));
        verifyNoInteractions(pipeline, evaluations);
        verify(repository).finishInvocation(DATE, "FAILED");
    }

    @Test
    void interruptionStopsAndPreservesInterruptFlag() {
        when(gmail.runUntil(GMAIL_DEADLINE)).thenAnswer(call -> {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Gmail interrupted");
        });
        var profiles = List.of(de, at);
        try {
            assertThrows(IllegalStateException.class, () -> service.run(profiles));
            org.junit.jupiter.api.Assertions.assertTrue(Thread.currentThread().isInterrupted());
            verifyNoInteractions(pipeline, evaluations);
            verify(repository).finishInvocation(DATE, "FAILED");
        } finally {
            Thread.interrupted();
        }
    }

    @Test
    void completedDateSkipsAllWork() {
        when(repository.invocationStatus(DATE)).thenReturn("COMPLETE");
        service.run(List.of(de, at));
        verifyNoInteractions(gmail, pipeline, evaluations);
        verify(repository, never()).startInvocation(DATE);
    }

    @Test
    void invalidProfilesAndAmbientTransactionStopBeforeWork() {
        var reversedProfiles = List.of(at, de);
        var profiles = List.of(de, at);
        assertThrows(IllegalArgumentException.class, () -> service.run(reversedProfiles));
        TransactionSynchronizationManager.setActualTransactionActive(true);
        try {
            assertThrows(IllegalStateException.class, () -> service.run(profiles));
        } finally {
            TransactionSynchronizationManager.setActualTransactionActive(false);
        }
        verify(repository, never()).startInvocation(any());
    }

    private static BatchPipelineResultDTO emptyRun(String outcome) {
        return new BatchPipelineResultDTO(outcome, new ActiveSourceImportResultDTO(0, 0, 0, 0, 0),
                0, 0, 0, 0, 0, new BacklogDTO(0, 0, 0, 0, 0), new SqsQueueBacklogDTO(0, 0, 0),
                new ShortlistDTO(List.of(), List.of()));
    }
    @Test void refreshFailureDoesNotOverridePrimaryCompletion() {
        when(skills.refreshUntil(START.plusSeconds(24 * 60))).thenThrow(new IllegalStateException("synthetic refresh failure"));
        service.run(List.of(de,at));
        verify(repository).finishInvocation(DATE,"COMPLETE");
        verify(repository,never()).finishInvocation(DATE,"FAILED");
    }

}
