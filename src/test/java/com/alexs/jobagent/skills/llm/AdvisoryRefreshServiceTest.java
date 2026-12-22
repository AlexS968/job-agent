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
}
