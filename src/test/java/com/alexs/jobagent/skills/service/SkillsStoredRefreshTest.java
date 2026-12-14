package com.alexs.jobagent.skills.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import com.alexs.jobagent.skills.repository.*;
import com.alexs.jobagent.evaluation.requirements.model.ProposedSkillDictionary;
import java.time.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import tools.jackson.databind.json.JsonMapper;

class SkillsStoredRefreshTest {
    private final SkillEvidenceRepository evidence=mock(SkillEvidenceRepository.class);
    private final SkillComparisonRepository comparisons=mock(SkillComparisonRepository.class);
    private final SkillScoreRefresh scoring=mock(SkillScoreRefresh.class);
    private final Clock clock=Clock.fixed(Instant.parse("2026-12-14T10:00:00Z"),ZoneOffset.UTC);
    private SkillsRefreshService service() {
        var dictionary=ProposedSkillDictionary.create();
        when(evidence.configuredDictionary()).thenReturn(dictionary.version());
        return new SkillsRefreshService(evidence,comparisons,dictionary,clock,new JsonMapper(),mock(PlatformTransactionManager.class),scoring);
    }
    @Test void exhaustedSelectionCompletesNormallyWithoutCaptureOrProgressWrites() {
        var service=service();
        var result=service.refreshStoredUntil("owner","alex-de",Set.of(7L),clock.instant().plusSeconds(30));
        assertEquals(0,result.comparisonsSaved());assertEquals(0,result.failed());assertFalse(result.budgetReached());
        verify(scoring,times(1)).nextStored(eq("owner"),eq("alex-de"),any(),any(),eq(Set.of(7L)));
        verifyNoMoreInteractions(scoring);verifyNoInteractions(comparisons);
        verify(evidence).configuredDictionary();verifyNoMoreInteractions(evidence);
    }
    @Test void onlyRequestedSourcesAreAttemptedAndSavedCountIsTruthful() {
        var service=service();
        when(scoring.nextStored(anyString(),anyString(),any(),any(),any())).thenAnswer(call->{
            Set<Long> attempted=call.getArgument(3);attempted.add(7L);
            return new SkillScoreRefresh.Step(7L,true);
        });
        var result=service.refreshStoredUntil("owner","alex-de",Set.of(7L),clock.instant().plusSeconds(30));
        assertEquals(1,result.comparisonsSaved());assertEquals(0,result.publicReady());
        verify(scoring,times(1)).nextStored(eq("owner"),eq("alex-de"),any(),any(),eq(Set.of(7L)));
        verifyNoMoreInteractions(scoring);verifyNoInteractions(comparisons);
    }
    @Test void lostWriteFenceDoesNotClaimASave() {
        var service=service();
        when(scoring.nextStored(anyString(),anyString(),any(),any(),any())).thenAnswer(call->{
            call.<Set<Long>>getArgument(3).add(7L);return new SkillScoreRefresh.Step(7L,false);
        });
        assertEquals(0,service.refreshStoredUntil("owner","alex-de",Set.of(7L),clock.instant().plusSeconds(30)).comparisonsSaved());
    }
    @Test void expiredBudgetDoesNotStartWork() {
        var service=service();
        assertTrue(service.refreshStoredUntil("owner","alex-de",Set.of(7L),clock.instant()).budgetReached());
        verifyNoInteractions(scoring,comparisons);
    }
    @Test void invalidBoundsAndDictionaryFailBeforeScoring() {
        var service=service();Instant deadline=clock.instant().plusSeconds(30);
        List<Set<Long>> invalid=List.of(Set.of(),Set.of(0L),Set.of(-1L),new HashSet<>(java.util.stream.LongStream.rangeClosed(1,201).boxed().toList()));
        for (var sources:invalid) {
            assertThrows(IllegalArgumentException.class,()->service.refreshStoredUntil("owner","alex-de",sources,deadline));
        }
        Set<Long> one=Set.of(7L);Instant excessive=clock.instant().plusSeconds(61);
        assertThrows(IllegalArgumentException.class,()->service.refreshStoredUntil("owner","alex-de",one,excessive));
        when(evidence.configuredDictionary()).thenReturn("mismatch");
        assertThrows(IllegalStateException.class,()->service.refreshStoredUntil("owner","alex-de",one,deadline));
        verifyNoInteractions(scoring,comparisons);
    }
    @Test void ambientTransactionAndCancellationDoNotStartWork() {
        var service=service();Set<Long> sources=Set.of(7L);Instant deadline=clock.instant().plusSeconds(30);
        TransactionSynchronizationManager.setActualTransactionActive(true);
        try {assertThrows(IllegalStateException.class,()->service.refreshStoredUntil("owner","alex-de",sources,deadline));}
        finally {TransactionSynchronizationManager.setActualTransactionActive(false);}
        Thread.currentThread().interrupt();
        try {assertThrows(java.util.concurrent.CancellationException.class,()->service.refreshStoredUntil("owner","alex-de",sources,deadline));}
        finally {Thread.interrupted();}
        verifyNoInteractions(scoring,comparisons);
    }
}
