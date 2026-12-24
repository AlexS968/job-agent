package com.alexs.jobagent.skills.llm;

import java.time.*;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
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
        when(repo.compareNext(projector)).thenAnswer(call->{now.updateAndGet(v->v.plusSeconds(10));return true;});
        var result=new AdvisoryRefreshService(repo,gateway,key,projector,clock).refreshUntil(now.get().plusSeconds(70));
        assertEquals(1,result.attempts());assertTrue(result.comparisons()>0);
        var order=inOrder(gateway,repo);order.verify(gateway).send(any(),anyString());order.verify(repo,atLeastOnce()).compareNext(projector);
    }

    @Test void malformedDocumentAndInternalDecoderFailureRetainUsageAndStopPaidBatch() {
        var now=Instant.parse("2026-12-22T12:00:00Z");var clock=Clock.fixed(now,ZoneOffset.UTC);
        for(boolean internal:new boolean[]{false,true}) {
            var repo=mock(AdvisoryRepository.class);var gateway=mock(AdvisoryGateway.class);var key=mock(AdvisoryCredential.class);
            var projector=mock(AdvisoryComparison.class);String text="Java required";
            var source=new AdvisoryRepository.Source(1,1,"r",AdvisoryContract.sha(text),"title",text,"CANDIDATE","synthetic");
            var claim=new AdvisoryRepository.Claim(source,UUID.randomUUID(),new AdvisoryGateway.Prepared(new byte[0],100,"synthetic"),"d","m");
            when(repo.enabled(any())).thenReturn(true);when(repo.pending()).thenReturn(1L);when(key.availableKey()).thenReturn("synthetic");when(repo.claim(any(),any())).thenReturn(claim);
            if(internal)when(repo.dictionary()).thenThrow(new IllegalStateException("synthetic internal details"));
            var response=new AdvisoryGateway.Result("{",null,7L,20,10,"req_synthetic",1,null);
            when(gateway.send(any(),anyString())).thenReturn(response);
            var result=new AdvisoryRefreshService(repo,gateway,key,projector,clock).refreshUntil(now.plusSeconds(90));
            assertEquals(1,result.attempts());
            var saved=org.mockito.ArgumentCaptor.forClass(AdvisoryGateway.Result.class);
            verify(repo).finish(eq(claim),saved.capture(),isNull());
            assertEquals(internal?"INTERNAL_DECODER_ERROR":"DOCUMENT_JSON_INVALID",saved.getValue().reason());
            assertNull(saved.getValue().content());assertEquals(response.estimatedCost(),saved.getValue().estimatedCost());
            assertEquals(response.inputTokens(),saved.getValue().inputTokens());assertEquals(response.outputTokens(),saved.getValue().outputTokens());
            verify(gateway).send(any(),anyString());
        }
    }
}
