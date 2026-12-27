package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.skills.llm.AdvisoryRefreshProgress.Stage;
import java.sql.SQLException;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.UUID;
import java.util.concurrent.CancellationException;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.dao.QueryTimeoutException;
import org.springframework.transaction.TransactionSystemException;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class AdvisoryRefreshServiceTest {
    @Test void paidWindowPrecedesStaleComparisonDrain() {
        var now=new AtomicReference<>(Instant.parse("2026-12-21T12:00:00Z"));
        var clock=new Clock(){public ZoneId getZone(){return ZoneOffset.UTC;}public Clock withZone(ZoneId zone){return Clock.fixed(now.get(),zone);}public Instant instant(){return now.get();}};
        var repo=mock(AdvisoryRepository.class);var gateway=mock(AdvisoryGateway.class);var key=mock(AdvisoryCredential.class);var projector=mock(AdvisoryComparison.class);
        var prepared=new AdvisoryGateway.Prepared(new byte[0],100,"synthetic");
        var claim=new AdvisoryRepository.Claim(new AdvisoryRepository.Source(1,1,"r","d","title","Java required","CANDIDATE","synthetic"),UUID.randomUUID(),prepared,"d","m");
        when(repo.enabled(any())).thenReturn(true);when(repo.pending()).thenReturn(1L);when(key.availableKey()).thenReturn("synthetic");when(repo.claim(any(),any())).thenReturn(claim);
        when(gateway.send(any(),anyString())).thenAnswer(call->{now.updateAndGet(v->v.plusSeconds(5));return new AdvisoryGateway.Result(null,"HTTP_UNCONFIRMED",null,null,null,null,1,null);});
        when(repo.compareNext(eq(projector), any())).thenAnswer(call->{now.updateAndGet(v->v.plusSeconds(10));return true;});
        var result=new AdvisoryRefreshService(repo,gateway,key,projector,clock).refreshUntil(now.get().plusSeconds(70));
        assertEquals(1,result.attempts());assertTrue(result.comparisons()>0);
        assertTrue(result.deadlineReached());
        assertNull(result.pending());
        var order=inOrder(gateway,repo);order.verify(gateway).send(any(),anyString());order.verify(repo,atLeastOnce()).compareNext(eq(projector), any());
    }

    @Test void malformedDocumentAndInternalDecoderFailureRetainUsageAndStopPaidBatch() {
        var now=Instant.parse("2026-12-22T12:00:00Z");var clock=Clock.fixed(now,ZoneOffset.UTC);
        for(boolean internal:new boolean[]{false,true}) {
            var repo=mock(AdvisoryRepository.class);var gateway=mock(AdvisoryGateway.class);var key=mock(AdvisoryCredential.class);
            var projector=mock(AdvisoryComparison.class);String text="Java required";
            var source=spy(new AdvisoryRepository.Source(1,1,"r",AdvisoryContract.sha(text),"title",text,"CANDIDATE","synthetic"));
            var claim=new AdvisoryRepository.Claim(source,UUID.randomUUID(),new AdvisoryGateway.Prepared(new byte[0],100,"synthetic"),"d","m");
            when(repo.enabled(any())).thenReturn(true);when(repo.pending()).thenReturn(1L);when(key.availableKey()).thenReturn("synthetic");when(repo.claim(any(),any())).thenReturn(claim);
            if(internal)when(source.digest()).thenThrow(new IllegalStateException("synthetic internal details"));
            var response=new AdvisoryGateway.Result("{",null,7L,20,10,"req_synthetic",1,null);
            when(gateway.send(any(),anyString())).thenReturn(response);
            var result=new AdvisoryRefreshService(repo,gateway,key,projector,clock).refreshUntil(now.plusSeconds(90));
            assertEquals(1,result.attempts());
            var saved=ArgumentCaptor.forClass(AdvisoryGateway.Result.class);
            verify(repo).finish(eq(claim),saved.capture(),isNull());
            assertEquals(internal?"INTERNAL_DECODER_ERROR":"DOCUMENT_JSON_INVALID",saved.getValue().reason());
            assertNull(saved.getValue().content());assertEquals(response.estimatedCost(),saved.getValue().estimatedCost());
            assertEquals(response.inputTokens(),saved.getValue().inputTokens());assertEquals(response.outputTokens(),saved.getValue().outputTokens());
            verify(gateway).send(any(),anyString());
        }
    }

    private final Instant start = Instant.parse("2026-12-25T18:00:00Z");
    private final AdvisoryRepository storage = mock(AdvisoryRepository.class);
    private final AdvisoryRefreshService refresh = new AdvisoryRefreshService(storage, mock(AdvisoryGateway.class),
        mock(AdvisoryCredential.class), mock(AdvisoryComparison.class), Clock.fixed(start, ZoneOffset.UTC));

    @Test void noWorkStartsAtDeadlineOrOnInterruption() {
        var summary = refresh.refreshUntil(start.plusSeconds(5));
        assertTrue(summary.deadlineReached());
        assertNull(summary.pending());
        Instant end = start.plusSeconds(90);
        Thread.currentThread().interrupt();
        try {
            assertThrows(CancellationException.class, () -> refresh.refreshUntil(end));
            assertTrue(Thread.currentThread().isInterrupted());
        } finally {
            Thread.interrupted();
        }
        verifyNoInteractions(storage);
    }

    @Test void systemicFailureStopsDrainAndRetainsSafeProgress() {
        var failure = new DataAccessResourceFailureException("private title",
            new SQLException("private SQL", "42501"));
        var progress = new AtomicReference<AdvisoryRefreshProgress>();
        when(storage.compareNext(any(), any())).thenAnswer(call -> {
            progress.set(call.getArgument(1));
            return true;
        }).thenThrow(failure);
        Instant end = start.plusSeconds(90);
        assertSame(failure, assertThrows(DataAccessResourceFailureException.class,
            () -> refresh.refreshUntil(end)));
        var diagnostic = progress.get().diagnostic(failure);
        assertTrue(diagnostic.contains("category=ACCESS_DENIED sqlState=42501 completed=1 failed=0"));
        assertTrue(diagnostic.contains("comparisonsPending=UNKNOWN"));
        assertFalse(diagnostic.contains("private"));
        verify(storage, times(2)).compareNext(any(), any());
        verify(storage, never()).pending();
    }

    @Test void unsupportedHistoricalAnchorDoesNotHideTheNextCommit() {
        var progress = new AtomicReference<AdvisoryRefreshProgress>();
        when(storage.compareNext(any(), any())).thenAnswer(call -> {
            progress.set(call.getArgument(1));
            progress.get().stage = Stage.PROJECT;
            throw new AdvisoryContract.ContractFailure("TERM_NOT_IN_QUOTE");
        }).thenReturn(true, false);
        var summary = refresh.refreshUntil(start.plusSeconds(90));
        assertTrue(progress.get().diagnostic(null).contains("lastRejected=PROJECT invalidDocuments=0 invalidAnchors=1"));
        assertEquals(1, summary.failed());
        assertEquals(1, summary.comparisons());
        assertEquals(0, summary.attempts());
        verify(storage, times(3)).compareNext(any(), any());
    }

    @Test void finalCountFailureIsDistinctFromFailedProjection() {
        var failure = new QueryTimeoutException("private",
            new SQLException("private", "invalid private state"));
        var progress = new AtomicReference<AdvisoryRefreshProgress>();
        when(storage.compareNext(any(), any())).thenAnswer(call -> {
            progress.set(call.getArgument(1));
            return true;
        }).thenReturn(false);
        when(storage.pending()).thenThrow(failure);
        Instant end = start.plusSeconds(90);
        assertSame(failure, assertThrows(QueryTimeoutException.class, () -> refresh.refreshUntil(end)));
        var diagnostic = progress.get().diagnostic(failure);
        assertTrue(diagnostic.contains("stage=PENDING category=TIMEOUT sqlState=UNKNOWN completed=1 failed=0"));
        assertTrue(diagnostic.contains("comparisonsPending=NO providerPending=UNKNOWN"));
        assertFalse(diagnostic.contains("private"));
    }

    @Test void cancellationAfterCommitReportsDrainAndKeepsTheCompletedCount() {
        var progress = new AtomicReference<AdvisoryRefreshProgress>();
        when(storage.compareNext(any(), any())).thenAnswer(call -> {
            progress.set(call.getArgument(1));
            progress.get().stage = Stage.COMMIT;
            Thread.currentThread().interrupt();
            return true;
        });
        Instant end = start.plusSeconds(90);
        try {
            var failure = assertThrows(CancellationException.class, () -> refresh.refreshUntil(end));
            assertTrue(progress.get().diagnostic(failure).contains("stage=DRAIN category=CANCELLED sqlState=UNKNOWN completed=1"));
        } finally {
            Thread.interrupted();
        }
        verify(storage).compareNext(any(), any());
        verify(storage, never()).pending();
    }

    @Test void failedCommitCannotCountAsSavedOrPermitAnotherSelection() {
        var failure = new TransactionSystemException("uncertain");
        var progress = new AtomicReference<AdvisoryRefreshProgress>();
        when(storage.compareNext(any(), any())).thenAnswer(call -> {
            progress.set(call.getArgument(1));
            progress.get().stage = Stage.COMMIT;
            throw failure;
        });
        Instant end = start.plusSeconds(90);
        assertSame(failure, assertThrows(TransactionSystemException.class,
            () -> refresh.refreshUntil(end)));
        assertTrue(progress.get().diagnostic(failure).contains("stage=COMMIT category=TRANSACTION sqlState=UNKNOWN completed=0"));
        verify(storage).compareNext(any(), any());
    }
}
