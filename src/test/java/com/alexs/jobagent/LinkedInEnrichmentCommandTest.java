package com.alexs.jobagent;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;

import com.alexs.jobagent.source.dto.EnrichmentRunDTO;
import com.alexs.jobagent.source.service.LinkedInEnrichmentService;
import java.util.UUID;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.boot.CommandLineRunner;
import org.springframework.context.ApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

class LinkedInEnrichmentCommandTest {
    private final Flyway flyway = mock(Flyway.class);
    private final JdbcTemplate jdbc = mock(JdbcTemplate.class);
    private final ApplicationContext context = mock(ApplicationContext.class);
    private final LinkedInEnrichmentService enrichment = mock(LinkedInEnrichmentService.class);
    private final CommandLineRunner runner = new JobAgentApplication().verifyDatabase(
            flyway, jdbc, null, new JsonMapper(), null, null, null, "", null, "", null,
            null, null, null, null, null, context);

    LinkedInEnrichmentCommandTest() {
        when(jdbc.queryForObject(anyString(), eq(Integer.class))).thenReturn(0);
        when(context.getBean(LinkedInEnrichmentService.class)).thenReturn(enrichment);
    }

    @Test void statusAndReconciliationDoNotSubmitCollection() throws Exception {
        when(enrichment.status()).thenReturn("{}");
        runner.run("--mode=linkedin-enrichment-status");
        UUID batch = UUID.fromString("00000000-0000-0000-0000-000000000001");
        runner.run("--mode=linkedin-enrichment-reconcile", "--batch-id="+batch, "--snapshot-id=sd_synthetic");
        verify(enrichment).status();
        verify(enrichment).reconcile(batch,"sd_synthetic");
        verify(enrichment,never()).runUntil(any());
    }

    @Test void acquisitionIsBoundedAndGateReleaseRequiresExplicitReview() throws Exception {
        when(enrichment.runUntil(any())).thenReturn(EnrichmentRunDTO.disabled());
        runner.run("--mode=linkedin-enrichment-once");
        verify(enrichment).runUntil(any());
        assertThrows(IllegalArgumentException.class, () -> runner.run("--mode=linkedin-enrichment-resume-reviewed"));
        verify(enrichment,never()).resumeReviewedConfiguration();
        runner.run("--mode=linkedin-enrichment-resume-reviewed","--confirm-account-reviewed");
        verify(enrichment).resumeReviewedConfiguration();
        assertThrows(IllegalArgumentException.class, () -> runner.run("--mode=linkedin-enrichment-once","--unbounded"));
    }
    @Test void providerAccountingAndPaidReviewAreExplicitSeparateOperatorActions() throws Exception {
        var budget=mock(com.alexs.jobagent.source.service.LinkedInBudgetService.class);
        when(context.getBean(com.alexs.jobagent.source.service.LinkedInBudgetService.class)).thenReturn(budget);
        when(budget.confirm(false)).thenReturn(UUID.fromString("00000000-0000-0000-0000-000000000001"));
        assertThrows(IllegalArgumentException.class,()->runner.run("--mode=linkedin-enrichment-budget"));
        verifyNoInteractions(budget);
        runner.run("--mode=linkedin-enrichment-budget","--confirm-budget-reviewed");
        verify(budget).confirm(false);
        runner.run("--mode=linkedin-enrichment-budget","--confirm-budget-reviewed","--confirm-paid-budget-reviewed");
        verify(budget).confirm(true);
        verify(enrichment,never()).runUntil(any());
    }

}
