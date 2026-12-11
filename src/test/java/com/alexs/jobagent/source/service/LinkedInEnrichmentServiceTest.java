package com.alexs.jobagent.source.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import com.alexs.jobagent.source.config.LinkedInEnrichmentConfig;
import com.alexs.jobagent.source.repository.LinkedInEnrichmentRepository;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import tools.jackson.databind.json.JsonMapper;

class LinkedInEnrichmentServiceTest {
    private static final Instant NOW=Instant.parse("2026-11-28T12:00:00Z");
    private final LinkedInPostingGateway gateway=mock(LinkedInPostingGateway.class);
    private final LinkedInEnrichmentRepository ledger=mock(LinkedInEnrichmentRepository.class);
    private LinkedInEnrichmentService service(MockEnvironment env) {
        return new LinkedInEnrichmentService(new LinkedInEnrichmentConfig(env),gateway,ledger,null,null,null,null,null,null,null,
                Clock.fixed(NOW,ZoneOffset.UTC),new JsonMapper(),mock(PlatformTransactionManager.class),null,mock(com.alexs.jobagent.skills.service.SkillCaptureService.class));
    }
    private static MockEnvironment enabled() {
        return new MockEnvironment().withProperty("jobagent.linkedin-enrichment.enabled","true")
                .withProperty("jobagent.linkedin-enrichment.since","2026-11-28T00:00:00Z")
                .withProperty("jobagent.linkedin-enrichment.billing-reviewed-on","2026-11-28");
    }
    @Test void disabledAcquisitionAndRecoveryNeverResolveProviderOrLedgerWork() {
        var worker=service(new MockEnvironment());
        assertFalse(worker.runUntil(NOW.plusSeconds(150)).enabled());
        UUID id=UUID.randomUUID();
        assertThrows(IllegalStateException.class,()->worker.reconcile(id,"sd_synthetic"));
        assertThrows(IllegalStateException.class,worker::resumeReviewedConfiguration);
        verifyNoInteractions(gateway,ledger);
    }
    @Test void futureAccountReviewMissingCredentialAndExpiredDeadlineCannotReserveInputs() {
        var future=enabled().withProperty("jobagent.linkedin-enrichment.billing-reviewed-on","2026-11-29");
        assertEquals("ACCOUNT_REVIEW_REQUIRED",service(future).runUntil(NOW.plusSeconds(150)).reason());
        assertEquals("CREDENTIAL_UNAVAILABLE",service(enabled()).runUntil(NOW.plusSeconds(150)).reason());
        var reviewed=enabled().withProperty("BRIGHTDATA_API_TOKEN","synthetic-token");
        assertEquals("DEADLINE",service(reviewed).runUntil(NOW.minusSeconds(1)).reason());
        verifyNoInteractions(gateway,ledger);
    }
    @Test void ambientTransactionIsRejectedBeforeHttpOrDatabaseWork() {
        var worker=service(new MockEnvironment());
        TransactionSynchronizationManager.setActualTransactionActive(true);
        try {
            assertThrows(IllegalStateException.class,()->worker.runUntil(NOW));
            assertThrows(IllegalStateException.class,worker::status);
        } finally { TransactionSynchronizationManager.setActualTransactionActive(false); }
        verifyNoInteractions(gateway,ledger);
    }
}
