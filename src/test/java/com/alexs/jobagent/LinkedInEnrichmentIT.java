package com.alexs.jobagent;

import static org.junit.jupiter.api.Assertions.*;

import com.alexs.jobagent.source.dto.*;
import com.alexs.jobagent.source.entity.EnrichmentBatchEntity.WorkEntity;
import com.alexs.jobagent.source.entity.SourceItemEntity;
import com.alexs.jobagent.source.exception.LinkedInEnrichmentException;
import com.alexs.jobagent.source.repository.LinkedInEnrichmentRepository;
import com.alexs.jobagent.source.repository.SourceItemRepository;
import com.alexs.jobagent.source.service.*;
import com.alexs.jobagent.vacancy.dto.*;
import com.alexs.jobagent.vacancy.service.*;
import java.time.*;
import java.util.*;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.postgresql.PostgreSQLContainer;

@SpringBootTest(properties={"jobagent.linkedin-enrichment.enabled=true",
        "jobagent.linkedin-enrichment.since=2026-11-28T00:00:00Z",
        "jobagent.linkedin-enrichment.billing-reviewed-on=2026-11-28", "BRIGHTDATA_API_TOKEN=synthetic-token"})
class LinkedInEnrichmentIT {
    private static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17.11-alpine")
            .withDatabaseName("enrichment_test").withUsername("test_user").withPassword("synthetic_test_secret_123");
    static { POSTGRES.start(); }
    @DynamicPropertySource static void database(DynamicPropertyRegistry r) {
        r.add("spring.datasource.url",POSTGRES::getJdbcUrl);
        r.add("spring.datasource.username",POSTGRES::getUsername);
        r.add("spring.datasource.password",POSTGRES::getPassword);
    }
    static class TestClock extends Clock {
        Instant value = Instant.parse("2026-11-28T12:00:00Z");
        @Override public ZoneId getZone() { return ZoneOffset.UTC; }
        @Override public Clock withZone(ZoneId zone) { return Clock.fixed(value,zone); }
        @Override public Instant instant() { return value; }
    }
    static class Provider implements LinkedInPostingGateway {
        int submissions, reads;
        String progress = "ready";
        LinkedInEnrichmentException failure;
        LinkedInEnrichmentException retrievalFailure;
        boolean rejectInputs;
        String description="Develop Java backend REST APIs.";
        List<WorkEntity> input = List.of();
        Runnable beforeDownload = () -> { };
        Runnable afterSubmit = () -> { };
        private void outside() { assertFalse(TransactionSynchronizationManager.isActualTransactionActive()); }
        @Override public String submit(List<WorkEntity> items, Duration remaining) {
            outside(); submissions++; input=items;
            assertTrue(remaining.compareTo(Duration.ofSeconds(150))<=0);
            if (failure!=null) throw failure;
            afterSubmit.run();
            return "sd_synthetic_"+submissions;
        }
        @Override public String progress(String id, Duration remaining) { outside(); reads++;
            if (retrievalFailure!=null) { throw retrievalFailure; }
            return progress; }
        @Override public EnrichmentDownloadDTO download(String id,List<WorkEntity> items,Duration remaining) {
            outside(); reads++; beforeDownload.run();
            var result=items.stream().map(i -> new EnrichmentItemDTO(i.jobId(),"ACQUIRED",null,
                    new LinkedInPostingDTO(i.jobId(),"Software Engineer","Synthetic Employer","Berlin (Hybrid)",
                            description,"https://careers.example.org/apply",null,
                            "2026-11-26","2 days ago","RELATIVE_DERIVED","HYBRID",false,"FORMATTED_DESCRIPTION"))).toList();
            return new EnrichmentDownloadDTO(result,result.size(),0);
        }
        @Override public void verifyInputs(String id,List<WorkEntity> items,Duration remaining) {
            outside();reads++;
            if (rejectInputs) { throw new LinkedInEnrichmentException("INPUT_SET_MISMATCH",0); }
            assertEquals(input.stream().map(WorkEntity::url).toList(),items.stream().map(WorkEntity::url).toList());
        }
    }
    @TestConfiguration static class Configuration {
        @Bean @Primary TestClock enrichmentClock() { return new TestClock(); }
        @Bean @Primary Provider postingProvider() { return new Provider(); }
    }
    @Autowired LinkedInEnrichmentService enrichment;
    @Autowired LinkedInEnrichmentRepository ledger;
    @Autowired com.alexs.jobagent.source.repository.LinkedInBudgetRepository budgets;
    @Autowired SourceItemRepository sources;
    @Autowired SourceEvidenceService evidence;
    @Autowired VacancyPersistenceService vacancies;
    @Autowired CandidateAssessmentPolicy candidatePolicy;
    @Autowired SourceContentDigest digests;
    @Autowired tools.jackson.databind.json.JsonMapper json;
    @Autowired com.alexs.jobagent.evaluation.service.EvaluationService evaluation;
    @Autowired JdbcTemplate jdbc;
    @Autowired PlatformTransactionManager manager;
    @Autowired Provider provider;
    @Autowired TestClock clock;
    private TransactionTemplate tx;

    @BeforeEach void reset() {
        tx=new TransactionTemplate(manager);
        jdbc.execute("TRUNCATE linkedin_enrichment_control,linkedin_enrichment_months,linkedin_enrichment_batches,"
                +"linkedin_enrichment_work,linkedin_enrichment_inputs,linkedin_enrichment_evidence,"
                +"gmail_alert_cards,gmail_alert_messages,vacancy_sources,source_items,vacancies,employers,agent_runs,"
                +"evaluation_profiles,linkedin_enrichment_budget_checkpoints,linkedin_enrichment_paid_approvals,linkedin_enrichment_owner_notices RESTART IDENTITY CASCADE");
        jdbc.update("INSERT INTO linkedin_enrichment_control(singleton) VALUES(true)");
        clock.value=Instant.parse("2026-11-28T12:00:00Z");
        jdbc.execute("TRUNCATE public.telegram_intake_boundary");
        provider.description="Develop Java backend REST APIs.";
        provider.submissions=0;provider.reads=0;provider.progress="ready";provider.failure=null;
        provider.retrievalFailure=null;provider.rejectInputs=false;
        provider.beforeDownload=()->{};provider.afterSubmit=()->{};
        checkpoint(5000,0,5000,0,true,java.util.List.of(),null);

    }
    private void checkpoint(int included,int used,int left,int other,boolean reconciled,
            java.util.List<LinkedInBudgetCheckpointDTO.SettlementDTO> settlements,
            LinkedInBudgetCheckpointDTO.PaidApprovalDTO paid) {
        UUID token=UUID.randomUUID();
        tx.executeWithoutResult(s -> {
            assertEquals(Boolean.TRUE,ledger.acquireAccounting(token,clock.instant()));
            budgets.confirm(new LinkedInBudgetCheckpointDTO(UUID.randomUUID(),"a".repeat(64),clock.instant(),
                    clock.instant().plusSeconds(7200),clock.instant().plusSeconds(9000),included,used,left,other,reconciled,
                    "CONTROL_PANEL",settlements,paid),clock.instant());
            ledger.release(token);
        });
    }

    private long observation(String id,String title,Instant emailTime) {
        return tx.execute(s->{
            var raw="{\"jobId\":\""+id+"\",\"title\":\""+title+"\"}";
            String digest=digests.digest(json.readTree(raw),Set.of());
            long source=sources.insertOrFindObservedSnapshot(new SourceItemEntity("linkedin:gmail",
                    "synthetic-message:"+id+":"+emailTime,"linkedin",id,BrightDataLinkedInAdapter.canonicalUrl(id),
                    emailTime,raw,"linkedin-alert-v1","linkedin-normalization-v1",digest),null,digest);
            var vacancy=new VacancyDTO("linkedin",id,title,null,
                    new EmployerDTO("linkedin-unverified-job",id,"Employer unknown"));
            var stored=vacancies.persistObserved(vacancy,source,null,emailTime,digest,!title.startsWith("LinkedIn job "));
            if (stored.change()==VacancyChangeDTO.CREATED) {
                enrichment.enrollNew(stored.vacancyId(),
                        new LinkedInAlertDTO.CardDTO(id,title,BrightDataLinkedInAdapter.canonicalUrl(id),"UNKNOWN",null,null),emailTime);
                // The isolated database uses wall time; align fixture readiness with the controlled application clock.
                jdbc.update("UPDATE linkedin_enrichment_work SET next_attempt=? WHERE vacancy_id=?",
                        java.sql.Timestamp.from(clock.instant()), stored.vacancyId());
            }
            return stored.vacancyId();
        });
    }
    private EnrichmentRunDTO run() { return enrichment.runUntil(clock.instant().plusSeconds(150)); }
    private int count(String table) { return jdbc.queryForObject("SELECT count(*) FROM "+table,Integer.class); }

    @Test void acquiredEvidenceSurvivesTeasersAndReplaysWithoutAnotherPurchase() {
        long id=observation("10001","Software Engineer",clock.instant());
        Instant original=jdbc.queryForObject("SELECT observation_started_at FROM vacancies WHERE id=?",java.sql.Timestamp.class,id).toInstant();
        assertEquals(1,run().acquired());
        assertEquals(1,provider.submissions);
        assertEquals(1,count("linkedin_enrichment_evidence"));
        assertEquals(1,count("outbox_events"));
        long contentSource=evidence.latestForVacancy(id).sourceItemId();
        assertEquals("linkedin-posting-content-v2",evidence.latestForVacancy(id).inputVersion());
        assertEquals("RELATIVE_DERIVED",jdbc.queryForObject("SELECT date_precision FROM linkedin_enrichment_evidence",String.class));
        assertEquals("UNVERIFIED",jdbc.queryForObject("SELECT availability_status FROM linkedin_enrichment_evidence",String.class));
        observation("10001","LinkedIn job 10001",clock.instant().plusSeconds(100));
        observation("10001","Software Engineer teaser",clock.instant().plusSeconds(200));
        assertEquals("Develop Java backend REST APIs.",jdbc.queryForObject("SELECT description FROM vacancies WHERE id=?",String.class,id));
        assertEquals(1,count("skill_public_requirements"));
        assertEquals("linkedin:brightdata",jdbc.queryForObject("SELECT s.source_namespace FROM skill_public_requirements w JOIN source_items s ON s.id=w.source_id",String.class));
        assertEquals(original,jdbc.queryForObject("SELECT observation_started_at FROM vacancies WHERE id=?",java.sql.Timestamp.class,id).toInstant());
        assertEquals(contentSource,evidence.latestForVacancy(id).sourceItemId());
        run();
        assertEquals(1,provider.submissions);
        assertEquals(4,count("source_items")); // original, acquired, and two retained teaser snapshots
        assertEquals(1,count("outbox_events"));
    }

    @Test void historicalAndExplicitOtherProfessionAreNotSubmittedButUncertainTitlesAre() {
        observation("10001","Software Engineer",Instant.parse("2026-11-27T12:00:00Z"));
        observation("10002","Nurse",clock.instant());
        observation("10003","LinkedIn job 10003",clock.instant());
        assertEquals("REVIEW",candidatePolicy.assess("LinkedIn job 10003",null).decision());
        assertEquals(1,run().submitted());
        assertEquals(List.of("10003"),provider.input.stream().map(WorkEntity::jobId).toList());
        assertEquals("SKIPPED",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work WHERE job_id='10002'",String.class));
    }

    @Test void multipleSmallBatchesShareInvocationLimitsWithoutTheOldThousandAttemptCeiling() {
        for(int i=10000;i<10060;i++) observation(String.valueOf(i),"Backend Engineer",clock.instant());
        var result=run();
        assertEquals(50,result.submitted());assertEquals(15,result.requests());
        assertEquals(5,provider.submissions);
        assertEquals(50,jdbc.queryForObject("SELECT input_attempts FROM linkedin_enrichment_months",Integer.class));
        assertEquals(50,jdbc.queryForObject("SELECT sum(returned_records) FROM linkedin_enrichment_batches",Integer.class));
        assertEquals(10,jdbc.queryForObject("SELECT count(*) FROM linkedin_enrichment_work WHERE status='PENDING'",Integer.class));
        jdbc.update("UPDATE linkedin_enrichment_months SET input_attempts=1000");
        assertEquals(10,run().submitted());
        assertEquals(1010,jdbc.queryForObject("SELECT input_attempts FROM linkedin_enrichment_months",Integer.class));
    }

    @Test void ambiguousSubmissionIsNotAutomaticallyRepeatedAndCanBeReconciledBySnapshot() {
        observation("10001","Backend Engineer",clock.instant());
        provider.failure=new LinkedInEnrichmentException("PROVIDER_TRANSPORT_FAILURE",0);
        assertEquals(1,run().failures());run();assertEquals(1,provider.submissions);
        UUID batch=jdbc.queryForObject("SELECT id FROM linkedin_enrichment_batches",UUID.class);
        assertEquals("UNCERTAIN",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work",String.class));
        enrichment.reconcile(batch,"sd_recovered");
        provider.failure=null;
        assertEquals(1,run().acquired());assertEquals(1,provider.submissions);
        assertTrue(enrichment.status().contains("sd_recovered"));
    }

    @Test void throttledSubmissionBacksOffAndHasAtMostTwoAttempts() {
        observation("10001","Backend Engineer",clock.instant());
        provider.failure=new LinkedInEnrichmentException("PROVIDER_HTTP_FAILURE",429);
        run();run();assertEquals(1,provider.submissions);
        clock.value=clock.value.plusSeconds(3601);run();
        assertEquals(2,provider.submissions);
        assertEquals("EXHAUSTED",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work",String.class));
        clock.value=clock.value.plusSeconds(3601);run();assertEquals(2,provider.submissions);
    }

    @Test void competingClaimsAreFencedAndInterruptedSubmissionRequiresReview() throws Exception {
        observation("10001","Backend Engineer",clock.instant());
        UUID first=UUID.randomUUID(),second=UUID.randomUUID();
        assertEquals(Boolean.TRUE,tx.execute(s->ledger.acquire(first,clock.instant())));
        assertNotEquals(Boolean.TRUE,tx.execute(s->ledger.acquire(second,clock.instant())));
        var batch=tx.execute(s->ledger.reserve(first,clock.instant(),LocalDate.of(2026,11,1),1000));
        clock.value=clock.value.plusSeconds(181);
        assertNotEquals(Boolean.TRUE,tx.execute(s->ledger.acquire(second,clock.instant())));
        assertEquals("UNCERTAIN",ledger.batch(batch.id()).status());
        assertEquals(0,provider.submissions);
    }

    @Test void applyFailureRollsBackNormalizedContentEvidenceAndEvent() {
        long id=observation("10001","Software Engineer",clock.instant());
        // A real SQL failure at the evidence boundary rolls back every domain mutation in that transaction.
        jdbc.execute("ALTER TABLE linkedin_enrichment_evidence ADD CONSTRAINT synthetic_reject CHECK(false)");
        try {
            assertThrows(org.springframework.dao.DataIntegrityViolationException.class,this::run);
            assertNull(jdbc.queryForObject("SELECT description FROM vacancies WHERE id=?",String.class,id));
            assertEquals(0,count("linkedin_enrichment_evidence"));assertEquals(0,count("outbox_events"));
            assertEquals("RUNNING",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work",String.class));
        } finally { jdbc.execute("ALTER TABLE linkedin_enrichment_evidence DROP CONSTRAINT synthetic_reject"); }
        assertEquals(1,run().acquired());assertEquals(1,provider.submissions);
    }
    @Test void enrollmentAloneAuthorizesFactsEvenWithoutTelegramBoundary() {
        assertEquals(0,count("telegram_intake_boundary"));
        long id=observation("10001","Software Engineer",clock.instant());
        provider.description="Salary: USD 210000–300000 annually";
        assertEquals(1,run().acquired());
        assertEquals("STATED",json.readTree(evidence.latestForVacancy(id).sourceFacts()).path("salaryStatus").asText());
    }

    @Test void factsWriteFailureCommitsAcquisitionAndNeverPurchasesAgain() {
        long id=observation("10001","Software Engineer",clock.instant());
        provider.description="Salary: USD 210000–300000 annually";
        jdbc.execute("CREATE FUNCTION synthetic_reject_salary() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic salary rejection'; END $$");
        jdbc.execute("CREATE TRIGGER synthetic_reject_salary BEFORE INSERT ON source_item_facts FOR EACH ROW EXECUTE FUNCTION synthetic_reject_salary()");
        try {
            assertEquals(1,run().acquired());
            assertEquals("ACQUIRED",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work WHERE vacancy_id=?",String.class,id));
            assertEquals("APPLIED",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_batches",String.class));
            assertNull(evidence.latestForVacancy(id).sourceFacts());
            assertTrue(evidence.latestForVacancy(id).rawPayload().contains("210000"));
            assertEquals(0,run().acquired());
            assertEquals(1,provider.submissions);
            var profile=new com.alexs.jobagent.evaluation.dto.LoadedProfileDTO(
                    new com.alexs.jobagent.evaluation.dto.SearchProfileDTO("synthetic-de","v1","DE",List.of("Java"),
                    List.of("Software Engineer"),List.of(),List.of(),List.of(),false,
                    new com.alexs.jobagent.evaluation.dto.SearchProfileDTO.SalaryPreferenceDTO(60000,"EUR","YEAR")),"a".repeat(64));
            evaluation.evaluate(profile,0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
            String unknowns=jdbc.queryForObject("SELECT unknowns::text FROM vacancy_evaluations WHERE vacancy_id=?",String.class,id);
            assertTrue(unknowns.contains("SALARY_FACTS_UNAVAILABLE"));assertFalse(unknowns.contains("SALARY_UNKNOWN"));
        } finally {
            jdbc.execute("DROP TRIGGER synthetic_reject_salary ON source_item_facts");
            jdbc.execute("DROP FUNCTION synthetic_reject_salary()");
        }
    }

    @Test void newAcquisitionPersistsSalaryEvaluatesAndReplayDoesNotRewriteHistory() {
        long historical=observation("10000","Software Engineer",clock.instant());
        jdbc.update("UPDATE linkedin_enrichment_work SET salary_facts_eligible=false WHERE vacancy_id=?",historical);
        jdbc.execute("SELECT public.telegram_start_corrected_intake()");
        long fresh=observation("10001","Software Engineer",clock.instant());
        provider.description="Develop Java backend REST APIs.\nSalary: USD 210,000–300,000 annually";
        assertEquals(2,run().acquired());
        assertEquals("linkedin-posting-content-v1",evidence.latestForVacancy(historical).inputVersion());
        assertEquals("linkedin-posting-content-v2",evidence.latestForVacancy(fresh).inputVersion());
        assertEquals(0,jdbc.queryForObject("SELECT count(*) FROM source_item_facts f JOIN vacancy_sources s ON s.source_item_id=f.source_item_id WHERE s.vacancy_id=?",Integer.class,historical));
        String facts=jdbc.queryForObject("SELECT f.facts::text FROM source_item_facts f JOIN vacancy_sources s ON s.source_item_id=f.source_item_id WHERE s.vacancy_id=?",String.class,fresh);
        assertEquals(210000,json.readTree(facts).path("salary").path("minSalary").asInt());
        var profile=new com.alexs.jobagent.evaluation.dto.LoadedProfileDTO(
                new com.alexs.jobagent.evaluation.dto.SearchProfileDTO("synthetic-de","v1","DE",List.of("Java"),
                        List.of("Software Engineer"),List.of(),List.of(),List.of(),false,
                        new com.alexs.jobagent.evaluation.dto.SearchProfileDTO.SalaryPreferenceDTO(60000,"EUR","YEAR")),"a".repeat(64));
        evaluation.evaluate(profile,0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        assertTrue(jdbc.queryForObject("SELECT unknowns::text FROM vacancy_evaluations WHERE vacancy_id=?",String.class,fresh).contains("SALARY_NOT_COMPARABLE"));
        assertFalse(jdbc.queryForObject("SELECT unknowns::text FROM vacancy_evaluations WHERE vacancy_id=?",String.class,fresh).contains("SALARY_UNKNOWN"));
        assertEquals("rules-linkedin-salary-v2",jdbc.queryForObject("SELECT policy_version FROM vacancy_evaluations WHERE vacancy_id=?",String.class,fresh));
        int events=count("outbox_events");
        assertEquals(0,run().acquired());
        assertEquals(events,count("outbox_events"));
        assertEquals(facts,jdbc.queryForObject("SELECT f.facts::text FROM source_item_facts f JOIN vacancy_sources s ON s.source_item_id=f.source_item_id WHERE s.vacancy_id=?",String.class,fresh));
        assertEquals(0,jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations WHERE vacancy_id=?",Integer.class,historical));
    }

    @Test void enrichmentCreatesANewInputAndKeepsHistoricalCountryEvidence() {
        long id=observation("10001","Software Engineer",clock.instant());
        var profile=new com.alexs.jobagent.evaluation.dto.LoadedProfileDTO(
                new com.alexs.jobagent.evaluation.dto.SearchProfileDTO("synthetic-de","v1","DE",List.of("Java"),
                        List.of("Software Engineer"),List.of(),List.of(),List.of(),false,null),"a".repeat(64));
        var version=com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION;
        evaluation.evaluate(profile,0,100,version);
        String before=jdbc.queryForObject("SELECT input_fingerprint FROM vacancy_evaluation_inputs WHERE vacancy_id=?",String.class,id);
        run();
        assertEquals(0,count("vacancy_evaluation_inputs"));
        evaluation.evaluate(profile,0,100,version);
        assertEquals(2,count("vacancy_evaluations"));
        assertEquals(2,jdbc.queryForObject("SELECT count(DISTINCT id) FROM vacancy_evaluations WHERE vacancy_id=?",Integer.class,id));
        assertEquals(List.of("rules-linkedin-location-v1","rules-linkedin-salary-v2"),jdbc.queryForList("SELECT policy_version FROM vacancy_evaluations WHERE vacancy_id=? ORDER BY id",String.class,id));
        assertEquals(2,jdbc.queryForObject("SELECT count(DISTINCT vacancy_revision) FROM vacancy_evaluations WHERE vacancy_id=?",Integer.class,id));
        assertNotEquals(before,jdbc.queryForObject("SELECT input_fingerprint FROM vacancy_evaluation_inputs WHERE vacancy_id=?",String.class,id));
        assertEquals("UNKNOWN",jdbc.queryForObject("SELECT country_eligibility FROM vacancy_evaluations WHERE vacancy_revision=?",String.class,before));
        assertEquals("CONFIRMED",jdbc.queryForObject("SELECT country_eligibility FROM vacancy_evaluations ORDER BY id DESC LIMIT 1",String.class));
        assertEquals("country-linkedin-v1",jdbc.queryForObject("SELECT country_evidence_policy FROM vacancy_evaluations ORDER BY id DESC LIMIT 1",String.class));
        assertEquals("CANDIDATE",jdbc.queryForObject("SELECT decision FROM vacancy_candidate_assessments ORDER BY id DESC LIMIT 1",String.class));
        assertEquals("https://careers.example.org/apply",jdbc.queryForObject("SELECT application_url FROM vacancy_evaluation_inputs",String.class));
        assertEquals(1,evaluation.reportShortlist(profile,20,version).totalSuitable() + evaluation.reportShortlist(profile,20,version).totalNeedsReview());
    }

    @Test void concurrentInvocationsHaveOnlyOneOwnedClaim() throws Exception {
        var start = new java.util.concurrent.CountDownLatch(1);
        var executor = java.util.concurrent.Executors.newFixedThreadPool(2);
        try {
            var first=executor.submit(() -> {start.await(); return tx.execute(s->ledger.acquire(UUID.randomUUID(),clock.instant()));});
            var second=executor.submit(() -> {start.await(); return tx.execute(s->ledger.acquire(UUID.randomUUID(),clock.instant()));});
            start.countDown();
            assertNotEquals(first.get(5,java.util.concurrent.TimeUnit.SECONDS),second.get(5,java.util.concurrent.TimeUnit.SECONDS));
        } finally { executor.shutdownNow(); }
    }

    @Test void elapsedInvocationResumesSnapshotInsteadOfSubmittingAgain() {
        observation("10001","Backend Engineer",clock.instant());
        provider.afterSubmit=()->clock.value=clock.value.plusSeconds(151);
        var first=run();
        assertEquals(1,first.submitted());assertEquals(0,provider.reads);
        assertEquals(1,run().acquired());assertEquals(1,provider.submissions);
        assertEquals(2,provider.reads);
    }

    @Test void monthlyHttpAndPerSnapshotReadCapsStopWithoutRepeatedSubmissions() {
        observation("10001","Backend Engineer",clock.instant());
        provider.afterSubmit=()->clock.value=clock.value.plusSeconds(151);
        run();
        jdbc.update("UPDATE linkedin_enrichment_months SET http_requests=12000");
        assertEquals(0,run().requests());assertEquals(0,provider.reads);
        jdbc.update("UPDATE linkedin_enrichment_months SET http_requests=1");
        jdbc.update("UPDATE linkedin_enrichment_batches SET read_requests=20");
        assertEquals(0,run().requests());
        assertEquals("EXHAUSTED",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work",String.class));
        assertEquals(1,provider.submissions);
    }

    @Test void interruptionDoesNotSubmitOrConsumeAReservation() {
        observation("10001","Backend Engineer",clock.instant());
        Thread.currentThread().interrupt();
        try {
            assertThrows(IllegalStateException.class, this::run);
            assertTrue(Thread.currentThread().isInterrupted());
        } finally { Thread.interrupted(); }
        assertEquals(0,provider.submissions);
        assertEquals(0,count("linkedin_enrichment_months"));
        assertEquals("PENDING",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work",String.class));
    }

    @Test void migrationRetainsApplicationWritesButProtectsEvidenceAndSubmittedIdentities() throws Exception {
        observation("10001","Backend Engineer",clock.instant());
        run();
        jdbc.execute("DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_app') THEN "
                + "CREATE ROLE job_agent_app; END IF; END $$");
        // Simulate the migrator's existing default table privileges before V30 tightens the new tables.
        jdbc.execute("GRANT SELECT,INSERT,UPDATE,DELETE,TRUNCATE ON linkedin_enrichment_evidence,"
                + "linkedin_enrichment_inputs,linkedin_enrichment_work,linkedin_enrichment_batches,"
                + "linkedin_enrichment_months,linkedin_enrichment_month_jobs,linkedin_enrichment_control TO job_agent_app");
        try (var resource=getClass().getResourceAsStream("/db/migration/V30__linkedin_enrichment.sql")) {
            assertNotNull(resource);
            String migration=new String(resource.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);
            jdbc.execute(migration.substring(migration.lastIndexOf("DO $$")));
        }
        assertFalse(jdbc.queryForObject("SELECT has_table_privilege('job_agent_app','linkedin_enrichment_evidence','UPDATE')",Boolean.class));
        assertFalse(jdbc.queryForObject("SELECT has_table_privilege('job_agent_app','linkedin_enrichment_work','TRUNCATE')",Boolean.class));
        assertFalse(jdbc.queryForObject("SELECT has_column_privilege('job_agent_app','linkedin_enrichment_inputs','canonical_url','UPDATE')",Boolean.class));
        assertTrue(jdbc.queryForObject("SELECT has_column_privilege('job_agent_app','linkedin_enrichment_inputs','outcome','UPDATE')",Boolean.class));
        assertTrue(jdbc.queryForObject("SELECT has_table_privilege('job_agent_app','linkedin_enrichment_months','UPDATE')",Boolean.class));
        assertThrows(org.springframework.dao.DataAccessException.class, () -> tx.executeWithoutResult(s -> {
            jdbc.execute("SET LOCAL ROLE job_agent_app");
            jdbc.update("UPDATE linkedin_enrichment_evidence SET description_excerpt='changed'");
        }));
        assertEquals("Develop Java backend REST APIs.",jdbc.queryForObject("SELECT description_excerpt FROM linkedin_enrichment_evidence",String.class));
    }

    @Test void exhaustedCheckpointNotifiesOnceAndRetainsPendingWork() {
        checkpoint(5000,4978,22,0,true,List.of(),null); // 20 available after rounding safety margin.
        for(int i=10000;i<10030;i++) observation(String.valueOf(i),"Backend Engineer",clock.instant());
        assertEquals(20,run().submitted());
        assertEquals(0,run().submitted());
        assertEquals(10,jdbc.queryForObject("SELECT count(*) FROM linkedin_enrichment_work WHERE status='PENDING'",Integer.class));
        assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM linkedin_enrichment_owner_notices WHERE reason='BUDGET_EXHAUSTED' AND resolved_at IS NULL",Integer.class));
        long notice=jdbc.queryForObject("SELECT id FROM linkedin_enrichment_owner_notices WHERE reason='BUDGET_EXHAUSTED' AND resolved_at IS NULL",Long.class);
        checkpoint(5000,4978,22,0,true,List.of(),null);
        assertEquals(notice,jdbc.queryForObject("SELECT id FROM linkedin_enrichment_owner_notices WHERE reason='BUDGET_EXHAUSTED' AND resolved_at IS NULL",Long.class).longValue());
        String view=jdbc.queryForObject("SELECT status::text FROM linkedin_enrichment_owner_status",String.class);
        assertTrue(view.contains("oldestPendingAt"));assertTrue(view.contains("BUDGET_EXHAUSTED"));
    }

    @Test void actualProviderCheckpointReconcilesClosedSnapshotsWithoutResettingOutstandingHolds() {
        long id=observation("10001","Backend Engineer",clock.instant());
        run();
        UUID batch=jdbc.queryForObject("SELECT id FROM linkedin_enrichment_batches",UUID.class);
        String snapshot=jdbc.queryForObject("SELECT snapshot_id FROM linkedin_enrichment_batches",String.class);
        checkpoint(5000,1,4999,10,true,List.of(new LinkedInBudgetCheckpointDTO.SettlementDTO(batch,snapshot,1,0,0,true,true)),null);
        assertEquals("RECONCILED",jdbc.queryForObject("SELECT state FROM linkedin_enrichment_budget_reservations",String.class));
        observation("10002","Backend Engineer",clock.instant());
        provider.afterSubmit=()->clock.value=clock.value.plusSeconds(151);
        run();
        checkpoint(5000,1,4999,10,true,List.of(),null);
        assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM linkedin_enrichment_budget_reservations WHERE state='HELD'",Integer.class));
        assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM vacancies WHERE id=?",Integer.class,id));
    }

    @Test void expiredOrUnaccountedCheckpointStopsOnlyNewSubmissionsAndAccountingReplayIsIdempotent() {
        observation("10001","Backend Engineer",clock.instant());
        checkpoint(5000,0,5000,0,false,List.of(),null);
        assertEquals(0,run().submitted());
        assertEquals(0,provider.submissions);
        assertEquals("PENDING",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work",String.class));
        checkpoint(5000,0,5000,0,true,List.of(),null);
        clock.value=clock.value.plusSeconds(7201);
        assertEquals(0,run().submitted());
        assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM linkedin_enrichment_owner_notices WHERE reason='CHECKPOINT_EXPIRED' AND resolved_at IS NULL",Integer.class));
    }

    @Test void paidAllowanceIsSeparatelyBoundedByMoneyRecordsAndExistingHeldExposure() {
        var paid=new LinkedInBudgetCheckpointDTO.PaidApprovalDTO(UUID.randomUUID(),clock.instant(),clock.instant().plusSeconds(3600),10,3000,1500);
        checkpoint(5000,5000,0,0,true,List.of(),paid);
        for(int i=10000;i<10005;i++) observation(String.valueOf(i),"Backend Engineer",clock.instant());
        assertEquals(2,run().submitted()); // Money permits 2, despite the larger 10-record limit.
        assertEquals(0,run().submitted());
        assertEquals(3000,jdbc.queryForObject("SELECT sum(paid_micro_usd) FROM linkedin_enrichment_budget_reservations",Integer.class));
        var replacement=new LinkedInBudgetCheckpointDTO.PaidApprovalDTO(UUID.randomUUID(),clock.instant().plusSeconds(1),clock.instant().plusSeconds(3600),10,3000,1500);
        clock.value=clock.value.plusSeconds(1);
        checkpoint(5000,5000,0,0,true,List.of(),replacement);
        assertEquals(0,run().submitted()); // Prior unsettled monetary exposure still consumes the cap.
        assertEquals(3,jdbc.queryForObject("SELECT count(*) FROM linkedin_enrichment_work WHERE status='PENDING'",Integer.class));
    }

    @Test void accountingDiscrepancyCreatesDurableNoticeInsteadOfTrustingAnExceededReservation() {
        observation("10001","Backend Engineer",clock.instant());run();
        UUID batch=jdbc.queryForObject("SELECT id FROM linkedin_enrichment_batches",UUID.class);
        String snapshot=jdbc.queryForObject("SELECT snapshot_id FROM linkedin_enrichment_batches",String.class);
        checkpoint(5000,2,4998,0,true,List.of(new LinkedInBudgetCheckpointDTO.SettlementDTO(batch,snapshot,2,0,0,true,true)),null);
        observation("10002","Backend Engineer",clock.instant());
        assertEquals(0,run().submitted());
        assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM linkedin_enrichment_owner_notices WHERE reason='ACCOUNTING_MISMATCH' AND resolved_at IS NULL",Integer.class));
    }

    @Test void repeatedCheckpointCannotChangeItsContentsAndUncertainReservationsCannotBeReleased() {
        UUID id=UUID.randomUUID();
        var statement=new LinkedInBudgetCheckpointDTO(id,"b".repeat(64),clock.instant(),clock.instant().plusSeconds(7200),
                clock.instant().plusSeconds(9000),5000,0,5000,0,true,"CONTROL_PANEL",List.of(),null);
        tx.executeWithoutResult(s->budgets.confirm(statement,clock.instant()));
        int before=count("linkedin_enrichment_budget_checkpoints");
        tx.executeWithoutResult(s->budgets.confirm(statement,clock.instant()));
        assertEquals(before,count("linkedin_enrichment_budget_checkpoints"));
        var changed=new LinkedInBudgetCheckpointDTO(id,"c".repeat(64),clock.instant(),clock.instant().plusSeconds(7200),
                clock.instant().plusSeconds(9000),5000,1,4999,0,true,"CONTROL_PANEL",List.of(),null);
        assertThrows(IllegalArgumentException.class,()->tx.executeWithoutResult(s->budgets.confirm(changed,clock.instant())));
        observation("10001","Backend Engineer",clock.instant());
        provider.failure=new LinkedInEnrichmentException("PROVIDER_TRANSPORT_FAILURE",0);run();
        UUID batch=jdbc.queryForObject("SELECT id FROM linkedin_enrichment_batches",UUID.class);
        var uncertainSettlement=List.of(new LinkedInBudgetCheckpointDTO.SettlementDTO(batch,null,0,0,0,true,true));
        assertThrows(IllegalArgumentException.class,()->checkpoint(5000,0,5000,0,true,uncertainSettlement,null));
        assertEquals("HELD",jdbc.queryForObject("SELECT state FROM linkedin_enrichment_budget_reservations",String.class));
    }

    @Test void missingProviderConfirmationPreservesWorkAndCreatesOnlyOneOwnerRequest() {
        jdbc.execute("TRUNCATE linkedin_enrichment_budget_checkpoints CASCADE");
        observation("10001","Backend Engineer",clock.instant());
        assertEquals(0,run().submitted());assertEquals(0,run().submitted());
        assertEquals(0,provider.submissions);
        assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM linkedin_enrichment_owner_notices WHERE reason='CHECKPOINT_REQUIRED' AND resolved_at IS NULL",Integer.class));
        assertEquals("PENDING",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work",String.class));
    }

    @Test void applicationRoleCanConfirmReserveAndSettleFreeAndPaidBudgetsWithoutEvidenceUpdateGrants() throws Exception {
        observation("10001","Backend Engineer",clock.instant());
        observation("10002","Backend Engineer",clock.instant());
        jdbc.execute("DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_app') THEN "
                + "CREATE ROLE job_agent_app; END IF; END $$");
        jdbc.execute("GRANT USAGE ON SCHEMA public TO job_agent_app");
        try (var resource=getClass().getResourceAsStream("/db/migration/V30__linkedin_enrichment.sql")) {
            assertNotNull(resource);
            String migration=new String(resource.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);
            jdbc.execute(migration.substring(migration.lastIndexOf("DO $$")));
        }
        for (boolean paid: new boolean[]{false,true}) {
            var approval=paid ? new LinkedInBudgetCheckpointDTO.PaidApprovalDTO(UUID.randomUUID(),clock.instant(),
                    clock.instant().plusSeconds(3600),1,1500,1500) : null;
            UUID batch=tx.execute(s -> {
                jdbc.execute("SET LOCAL ROLE job_agent_app");
                assertEquals("job_agent_app",jdbc.queryForObject("SELECT current_user",String.class));
                UUID token=UUID.randomUUID();
                assertEquals(Boolean.TRUE,ledger.acquireAccounting(token,clock.instant()));
                ledger.requireOwner(token,clock.instant());
                budgets.confirm(new LinkedInBudgetCheckpointDTO(UUID.randomUUID(),"d".repeat(64),clock.instant(),
                        clock.instant().plusSeconds(7200),clock.instant().plusSeconds(9000),5000,paid?5000:0,
                        paid?0:5000,0,true,"CONTROL_PANEL",List.of(),approval),clock.instant());
                var reserved=ledger.reserve(token,clock.instant(),LocalDate.of(2026,11,1),1);
                assertNotNull(reserved);
                ledger.attach(reserved.id(),paid?"sd_runtime_paid":"sd_runtime_free");
                // Synthetic completed provider outcome; no provider request or domain import is executed here.
                ledger.finish(reserved.id(),"APPLIED",null,0,clock.instant());
                ledger.release(token);
                return reserved.id();
            });
            tx.executeWithoutResult(s -> {
                jdbc.execute("SET LOCAL ROLE job_agent_app");
                UUID token=UUID.randomUUID();
                assertEquals(Boolean.TRUE,ledger.acquireAccounting(token,clock.instant()));
                ledger.requireOwner(token,clock.instant());
                var settlement=new LinkedInBudgetCheckpointDTO.SettlementDTO(batch,
                        paid?"sd_runtime_paid":"sd_runtime_free",1,paid?1:0,paid?1500:0,true,true);
                budgets.confirm(new LinkedInBudgetCheckpointDTO(UUID.randomUUID(),"e".repeat(64),clock.instant(),
                        clock.instant().plusSeconds(7200),clock.instant().plusSeconds(9000),5000,paid?5000:1,
                        paid?0:4999,0,true,"CONTROL_PANEL",List.of(settlement),null),clock.instant());
                assertEquals("RECONCILED",jdbc.queryForObject("SELECT state FROM linkedin_enrichment_budget_reservations WHERE batch_id=?",String.class,batch));
                assertEquals(paid?1:0,jdbc.queryForObject("SELECT accounted_paid_records FROM linkedin_enrichment_budget_reservations WHERE batch_id=?",Integer.class,batch));
                assertEquals(paid?1500:0,jdbc.queryForObject("SELECT accounted_micro_usd FROM linkedin_enrichment_budget_reservations WHERE batch_id=?",Integer.class,batch));
                assertFalse(jdbc.queryForObject("SELECT has_table_privilege(current_user,'linkedin_enrichment_budget_checkpoints','UPDATE')",Boolean.class));
                assertFalse(jdbc.queryForObject("SELECT has_table_privilege(current_user,'linkedin_enrichment_paid_approvals','UPDATE')",Boolean.class));
                ledger.release(token);
            });
        }
    }

    @Test void failedProviderSnapshotRetainsReservationsAndDoesNotApplyContent() {
        observation("10001","Backend Engineer",clock.instant());
        provider.progress="failed";
        var result=run();
        assertEquals(1,result.failures());assertEquals(1,provider.submissions);
        assertEquals("EXHAUSTED",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work",String.class));
        assertEquals("HELD",jdbc.queryForObject("SELECT state FROM linkedin_enrichment_budget_reservations",String.class));
        assertEquals(0,count("linkedin_enrichment_evidence"));
    }

    @Test void retrievalThrottleBacksOffWithoutAnotherPurchaseThenResumes() {
        observation("10001","Backend Engineer",clock.instant());
        provider.retrievalFailure=new LinkedInEnrichmentException("PROVIDER_HTTP_FAILURE",429);
        assertEquals(1,run().failures());
        assertEquals(0,run().requests());
        assertEquals(1,provider.submissions);
        provider.retrievalFailure=null;clock.value=clock.value.plusSeconds(3601);
        assertEquals(1,run().acquired());assertEquals(1,provider.submissions);
    }

    @Test void reconciliationMismatchAndBusyClaimsCannotReleaseUncertainSubmissions() {
        observation("10001","Backend Engineer",clock.instant());
        provider.failure=new LinkedInEnrichmentException("PROVIDER_TRANSPORT_FAILURE",0);run();
        UUID batch=jdbc.queryForObject("SELECT id FROM linkedin_enrichment_batches",UUID.class);
        assertThrows(IllegalStateException.class,enrichment::resumeReviewedConfiguration);
        provider.rejectInputs=true;
        assertThrows(LinkedInEnrichmentException.class,()->enrichment.reconcile(batch,"sd_mismatched"));
        assertEquals("UNCERTAIN",ledger.batch(batch).status());assertNull(ledger.batch(batch).snapshotId());
        UUID owner=UUID.randomUUID();
        assertEquals(Boolean.TRUE,tx.execute(s->ledger.acquireReview(owner,clock.instant())));
        try { assertThrows(IllegalStateException.class,()->enrichment.reconcile(batch,"sd_mismatched")); }
        finally { tx.executeWithoutResult(s->ledger.release(owner)); }
        assertEquals(1,provider.submissions);
    }

    @Test void boundSnapshotCannotBeReconciledAgainAndReviewedConfigurationDoesNotRequeueIt() {
        observation("10001","Backend Engineer",clock.instant());run();
        UUID batch=jdbc.queryForObject("SELECT id FROM linkedin_enrichment_batches",UUID.class);
        int reads=provider.reads;
        assertThrows(IllegalStateException.class,()->enrichment.reconcile(batch,"sd_unrelated"));
        enrichment.resumeReviewedConfiguration();
        assertEquals(reads,provider.reads);assertEquals(1,provider.submissions);
        assertEquals("ACQUIRED",jdbc.queryForObject("SELECT status FROM linkedin_enrichment_work",String.class));
    }

    @Test void operatorBudgetServiceConfirmsIdempotentlyAndRefusesBusyOrAmbientExecution() {
        UUID checkpoint=UUID.randomUUID();
        String raw="""
            {"id":"%s","confirmed_at":"2026-11-28T12:00:00Z","valid_until":"2026-11-29T12:00:00Z",
             "renewal_at":"2026-12-01T00:00:00Z","included_credits":5000,"used_credits":7,"left_credits":4993,
             "other_reserved":100,"other_use_reconciled":true,"evidence_source":"CONTROL_PANEL","settlements":[]}
            """.formatted(checkpoint);
        var env=new org.springframework.mock.env.MockEnvironment().withProperty("JOBAGENT_BRIGHTDATA_BUDGET_JSON",raw);
        var operator=new LinkedInBudgetService(env,json,digests,clock,budgets,ledger,manager);
        assertEquals(checkpoint,operator.confirm(false));
        int checkpoints=count("linkedin_enrichment_budget_checkpoints");
        assertEquals(checkpoint,operator.confirm(false));
        assertEquals(checkpoints,count("linkedin_enrichment_budget_checkpoints"));
        UUID owner=UUID.randomUUID();
        assertEquals(Boolean.TRUE,tx.execute(s->ledger.acquireAccounting(owner,clock.instant())));
        try { assertThrows(IllegalStateException.class,()->operator.confirm(false)); }
        finally { tx.executeWithoutResult(s->ledger.release(owner)); }
        TransactionSynchronizationManager.setActualTransactionActive(true);
        try { assertThrows(IllegalStateException.class,()->operator.confirm(false)); }
        finally { TransactionSynchronizationManager.setActualTransactionActive(false); }
        assertEquals(0,provider.submissions);
    }

}
