package com.alexs.jobagent;

import static org.junit.jupiter.api.Assertions.*;

import com.alexs.jobagent.evaluation.dto.LoadedProfileDTO;
import com.alexs.jobagent.evaluation.dto.SearchProfileDTO;
import com.alexs.jobagent.evaluation.service.EvaluationService;
import com.alexs.jobagent.evaluation.service.ExtractionAwareEvaluationPolicy;
import com.alexs.jobagent.evaluation.service.ExtractionInputService;
import com.alexs.jobagent.evaluation.service.ExtractionOutputValidator;
import com.alexs.jobagent.evaluation.service.ExtractionPolicy;
import com.alexs.jobagent.evaluation.service.ProfileFileService;
import com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy;
import com.alexs.jobagent.batch.repository.ScheduledBatchRepository;
import com.alexs.jobagent.batch.service.BatchPipelineService;
import com.alexs.jobagent.batch.service.ScheduledBatchService;
import com.alexs.jobagent.source.service.GmailCutoverService;
import com.alexs.jobagent.outbox.dto.SqsBatchResultDTO;
import com.alexs.jobagent.outbox.dto.SqsQueueBacklogDTO;
import com.alexs.jobagent.outbox.repository.ConsumerDeliveryRepository;
import com.alexs.jobagent.outbox.service.OutboxService;
import com.alexs.jobagent.outbox.service.SqsEvaluationConsumerService;
import com.alexs.jobagent.outbox.mapper.SqsEventMapper;
import com.alexs.jobagent.outbox.service.SqsGateway;
import com.alexs.jobagent.outbox.service.SqsProducerService;
import com.alexs.jobagent.source.dto.ActiveSourceImportResultDTO;
import com.alexs.jobagent.source.service.EmployerMonitoringService;
import com.alexs.jobagent.source.service.SourceRegistryService;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.postgresql.PostgreSQLContainer;
import tools.jackson.databind.json.JsonMapper;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@SpringBootTest
class RuleEvaluationIT {
    private static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17.11-alpine")
            .withDatabaseName("job_agent_rules_test").withUsername("test_user")
            .withPassword("synthetic_test_secret_123");
    private static final String COUNTRY_REMOTE = """
            {"evaluationEvidence":{"arrangement":"REMOTE","remoteScope":"COUNTRY", "eligibleCountries":["DE"]}}
            """;
    private static final String EU_REMOTE = """
            {"evaluationEvidence":{"arrangement":"REMOTE","remoteScope":"EU", "eligibleCountries":["DE"]}}
            """;
    private static final String HYBRID = """
            {"evaluationEvidence":{"arrangement":"HYBRID","hybridLocation":"Berlin"}}
            """;
    static { POSTGRES.start(); }

    @DynamicPropertySource
    static void database(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }

    @Autowired JdbcTemplate jdbc;
    @Autowired JsonMapper json;
    @Autowired SqsEventMapper mapper;
    @Autowired ProfileFileService profiles;
    @Autowired EvaluationService evaluation;
    @Autowired com.alexs.jobagent.source.service.SourceDiscoveryService discovery;
    @Autowired ExtractionInputService extractionInputs;
    @Autowired ExtractionOutputValidator extractionValidator;
    @Autowired PlatformTransactionManager manager;
    @Autowired OutboxService outbox;
    @Autowired ConsumerDeliveryRepository deliveries;
    @TempDir Path directory;

    @BeforeEach
    void clear() {
        jdbc.execute("TRUNCATE vacancy_evaluations, evaluation_profiles, vacancy_sources, source_items, "
                + "vacancies, employers, agent_runs RESTART IDENTITY CASCADE");
    }

    @Test
    void inputProjectionUsesJavaRevisionAndInvalidatesWithoutRewritingHistory() throws Exception {
        long id = insert("Backend Engineer", COUNTRY_REMOTE);
        var profile = profile("v1", "Backend Engineer");
        evaluation.evaluate(profile, 0, 10, RuleEvaluationPolicy.VERSION);
        String revision = jdbc.queryForObject("SELECT vacancy_revision FROM vacancy_evaluations WHERE vacancy_id = ?",
                String.class, id);
        assertEquals(revision, jdbc.queryForObject("SELECT input_fingerprint FROM vacancy_evaluation_inputs WHERE vacancy_id = ?",
                String.class, id));
        assertEquals(1, evaluation.refreshInputs(0, 1).refreshed());
        assertEquals(1, count("vacancy_evaluations"));
        assertEquals(revision, jdbc.queryForObject("SELECT input_fingerprint FROM vacancy_evaluation_inputs WHERE vacancy_id = ?",
                String.class, id));
        jdbc.update("UPDATE vacancies SET title = 'Senior Backend Engineer' WHERE id = ?", id);
        assertEquals(0, count("vacancy_evaluation_inputs"));
        var refreshed = evaluation.refreshInputs(0, 1);
        assertEquals(1, refreshed.refreshed());
        String changed = jdbc.queryForObject("SELECT input_fingerprint FROM vacancy_evaluation_inputs WHERE vacancy_id = ?",
                String.class, id);
        assertNotEquals(revision, changed);
        assertEquals(revision, jdbc.queryForObject("SELECT vacancy_revision FROM vacancy_evaluations WHERE vacancy_id = ?",
                String.class, id));
        evaluation.evaluate(profile, 0, 10, RuleEvaluationPolicy.VERSION);
        assertEquals(2, count("vacancy_evaluations"));
    }

    @Test
    void inputRefreshIsBoundedAndNewSourceLinksFenceTheProjection() {
        long first = insert("Backend Engineer", COUNTRY_REMOTE);
        long second = insert("Java Engineer", COUNTRY_REMOTE);
        var firstBatch = evaluation.refreshInputs(0, 1);
        assertEquals(1, firstBatch.examined());
        assertTrue(firstBatch.moreAvailable());
        assertEquals(first, firstBatch.lastVacancyId());
        var secondBatch = evaluation.refreshInputs(firstBatch.lastVacancyId(), 1);
        assertEquals(second, secondBatch.lastVacancyId());
        assertFalse(secondBatch.moreAvailable());
        assertEquals(0, count("vacancy_evaluations"));
        // Invalidate a raw-input revision even when its normalized vacancy digest is null.
        jdbc.update("UPDATE source_items SET original_url = 'https://jobs.example/changed' WHERE id = "
                + "(SELECT source_item_id FROM vacancy_sources WHERE vacancy_id = ?)", first);
        assertEquals(1, count("vacancy_evaluation_inputs"));
        evaluation.refreshInputs(0, 1);
        Long replacement = jdbc.queryForObject("INSERT INTO source_items(source_namespace, source_item_id, "
                + "listing_namespace, listing_id, original_url, fetched_at, raw_payload, input_version, "
                + "normalization_version, input_digest) SELECT source_namespace, 'replacement-' || id, "
                + "listing_namespace, listing_id, original_url, now(), raw_payload, input_version, "
                + "normalization_version, input_digest FROM source_items WHERE id = "
                + "(SELECT source_item_id FROM vacancy_sources WHERE vacancy_id = ?) RETURNING id", Long.class, first);
        jdbc.update("INSERT INTO vacancy_sources(vacancy_id, source_item_id) VALUES (?, ?)", first, replacement);
        assertEquals(1, count("vacancy_evaluation_inputs"));
        evaluation.refreshInputs(0, 1);
        assertEquals(jdbc.queryForObject("SELECT max(source_item_id) FROM vacancy_sources WHERE vacancy_id = ?", Long.class, first),
                jdbc.queryForObject("SELECT source_item_id FROM vacancy_evaluation_inputs WHERE vacancy_id = ?", Long.class, first));
        assertThrows(IllegalArgumentException.class, () -> evaluation.refreshInputs(0, 501));
    }

    @Test
    void missingProvenanceIsCountedUnavailableWithoutInventingAnInputOrEvaluation() {
        long id = insert("Backend Engineer", COUNTRY_REMOTE);
        evaluation.refreshInputs(0, 1);
        jdbc.update("DELETE FROM vacancy_sources WHERE vacancy_id = ?", id);
        assertEquals(0, count("vacancy_evaluation_inputs"));
        var result = evaluation.refreshInputs(0, 1);
        assertEquals(1, result.examined());
        assertEquals(0, result.refreshed());
        assertEquals(1, result.unavailable());
        assertEquals(0, count("vacancy_evaluations"));
    }

    @Test
    void inputRefreshWaitsForConcurrentVacancyUpdate() throws Exception {
        long id = insert("Backend Engineer", COUNTRY_REMOTE);
        evaluation.refreshInputs(0, 1);
        CountDownLatch started = new CountDownLatch(1);
        var transaction = new org.springframework.transaction.support.TransactionTemplate(manager);
        CompletableFuture<?> future = transaction.execute(status -> {
            jdbc.queryForObject("SELECT id FROM vacancies WHERE id = ? FOR UPDATE", Long.class, id);
            var waiting = CompletableFuture.runAsync(() -> {
                started.countDown();
                evaluation.refreshInputs(0, 1);
            });
            try {
                assertTrue(started.await(5, TimeUnit.SECONDS));
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                throw new IllegalStateException(interrupted);
            }
            jdbc.update("UPDATE vacancies SET title = 'Senior Backend Engineer' WHERE id = ?", id);
            return waiting;
        });
        future.get(10, TimeUnit.SECONDS);
        String input = jdbc.queryForObject("SELECT input_fingerprint FROM vacancy_evaluation_inputs WHERE vacancy_id = ?", String.class, id);
        evaluation.refreshInputs(0, 1);
        assertEquals(input, jdbc.queryForObject("SELECT input_fingerprint FROM vacancy_evaluation_inputs WHERE vacancy_id = ?", String.class, id));
    }

    @Test
    void migrationReplayVersionsAndStaleEvaluations() throws Exception {
        assertEquals(62, jdbc.queryForObject("SELECT count(*) FROM flyway_schema_history", Integer.class));
        long vacancy = insert("Backend Engineer", COUNTRY_REMOTE);
        LoadedProfileDTO v1 = profile("v1", "Backend Engineer");
        assertEquals(1, evaluation.evaluate(v1, 0, 100, RuleEvaluationPolicy.VERSION).created());
        assertEquals(0, evaluation.evaluate(v1, 0, 100, RuleEvaluationPolicy.VERSION).created());
        assertEquals(1, count("vacancy_evaluations"));
        LoadedProfileDTO conflictingProfile = profile("v1", "Senior Java");
        assertThrows(IllegalArgumentException.class,
                () -> evaluation.evaluate(conflictingProfile, 0, 100, RuleEvaluationPolicy.VERSION));
        assertEquals(1, count("vacancy_evaluations"));
        assertEquals(1, evaluation.evaluate(profile("v2", "Backend Engineer"), 0, 100,
                RuleEvaluationPolicy.VERSION).created());
        assertEquals(1, evaluation.evaluate(v1, 0, 100, RuleEvaluationPolicy.LEGACY_VERSION).created());
        assertEquals(3, count("vacancy_evaluations"));
        jdbc.update("UPDATE vacancies SET title = ? WHERE id = ?", "Office Coordinator", vacancy);
        assertTrue(evaluation.shortlist(v1, 10, RuleEvaluationPolicy.VERSION).suitable().isEmpty());
        assertTrue(evaluation.shortlist(v1, 10, RuleEvaluationPolicy.VERSION).needsReview().isEmpty());
        assertEquals(1, evaluation.evaluate(v1, 0, 100, RuleEvaluationPolicy.VERSION).created());
        assertEquals(4, count("vacancy_evaluations"));
        assertEquals(vacancy, evaluation.shortlist(v1, 10, RuleEvaluationPolicy.VERSION)
                .needsReview().getFirst().vacancyId());
    }

    @Test
    void sameStoredVacancyIsEvaluatedIndependentlyForDeAndAtProfiles() {
        long vacancy = insert("Backend Engineer", COUNTRY_REMOTE);
        var de = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-de", "v1", "DE",
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), false, null)));
        var at = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-at", "v1", "AT",
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), false, null)));
        assertEquals(1, evaluation.evaluate(de, 0, 500, RuleEvaluationPolicy.VERSION).created());
        assertEquals(1, evaluation.evaluate(at, 0, 500, RuleEvaluationPolicy.VERSION).created());
        assertEquals(0, evaluation.evaluate(de, 0, 500, RuleEvaluationPolicy.VERSION).created());
        assertEquals(0, evaluation.evaluate(at, 0, 500, RuleEvaluationPolicy.VERSION).created());
        assertEquals(2, jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations WHERE vacancy_id = ?",
                Integer.class, vacancy));
        assertEquals(1, jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations "
                + "WHERE vacancy_id = ? AND profile_id = 'alex-de' AND profile_version = 'v1'",
                Integer.class, vacancy));
        assertEquals(1, jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations "
                + "WHERE vacancy_id = ? AND profile_id = 'alex-at' AND profile_version = 'v1'",
                Integer.class, vacancy));
        assertEquals(1, jdbc.queryForObject("SELECT count(DISTINCT source_item_id) FROM vacancy_evaluations "
                + "WHERE vacancy_id = ?", Integer.class, vacancy));
        assertEquals(1, jdbc.queryForObject("SELECT count(DISTINCT vacancy_revision) FROM vacancy_evaluations "
                + "WHERE vacancy_id = ?", Integer.class, vacancy));
    }

    @Test
    void emptyQueueStillEvaluatesBothProfilesAndAllowsNewProfileVersion() {
        long vacancy = insert("Backend Engineer", COUNTRY_REMOTE);
        var de = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-de", "v1", "DE",
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), false, null)));
        var at = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-at", "v1", "AT",
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), false, null)));
        assertEquals(0, count("evaluation_profiles"));
        var sources = mock(SourceRegistryService.class);
        var producer = mock(SqsProducerService.class);
        var queue = mock(SqsGateway.class);
        var gmail = mock(GmailCutoverService.class);
        when(gmail.runUntil(org.mockito.ArgumentMatchers.any())).thenReturn(
                new GmailCutoverService.Result(true, false, false, 0, 0, 0, 0));
        var clock = Clock.fixed(Instant.parse("2026-11-05T18:00:00Z"), ZoneOffset.UTC);
        when(sources.importActive()).thenReturn(new ActiveSourceImportResultDTO(0, 0, 0, 0, 0));
        when(producer.publish(10)).thenReturn(new SqsBatchResultDTO(0, 0, 0, 0));
        when(queue.receive()).thenReturn(List.of());
        when(queue.backlog()).thenReturn(new SqsQueueBacklogDTO(0, 0, 0));
        var consumer = new SqsEvaluationConsumerService(queue, outbox, deliveries, evaluation, json, clock, manager, mapper);
        var himalayas = mock(com.alexs.jobagent.source.service.HimalayasIntakeService.class);
        when(himalayas.runUntil(org.mockito.ArgumentMatchers.any())).thenReturn(
                new com.alexs.jobagent.source.dto.HimalayasImportResultDTO(3, 0, 0, 0, 0, 0, 0, 0, java.util.Map.of()));
        var pipeline = new BatchPipelineService(sources, discovery, outbox, producer, consumer, queue,
                evaluation, himalayas, mock(EmployerMonitoringService.class), clock);
        var scheduledRepository = new ScheduledBatchRepository(jdbc);
        var scheduled = new ScheduledBatchService(scheduledRepository, pipeline, evaluation, gmail, clock, mock(com.alexs.jobagent.source.service.LinkedInEnrichmentService.class), mock(com.alexs.jobagent.skills.service.SkillsRefreshService.class), mock(com.alexs.jobagent.skills.service.SkillsDigestService.class), mock(com.alexs.jobagent.skills.llm.AdvisoryRefreshService.class));
        scheduled.run(List.of(de, at));
        assertEquals(2, jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations WHERE vacancy_id = ?",
                Integer.class, vacancy));
        assertEquals(0, count("scheduled_result_reports"));
        assertEquals(0, count("scheduled_result_items"));
        assertEquals("COMPLETE", scheduledRepository.invocationStatus(LocalDate.of(2026, 11, 5)));
        verify(sources).importActive();
        verify(queue).receive();
        var changed = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-de", "v1", "DE",
                List.of("Senior Java"), List.of(), List.of(), List.of(), List.of(), false, null)));
        assertThrows(IllegalArgumentException.class,
                () -> evaluation.evaluate(changed, 0, 500, RuleEvaluationPolicy.VERSION));
        var nextVersion = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-de", "v2", "DE",
                List.of("Senior Java"), List.of(), List.of(), List.of(), List.of(), false, null)));
        assertEquals(1, evaluation.evaluate(nextVersion, 0, 500, RuleEvaluationPolicy.VERSION).created());
    }

    @Test
    void currentPartialEvidenceSupersedesNoEvidenceAndPreservesHistory() throws Exception {
        long vacancy = insert("Backend Engineer", "{\"workplaceType\":\"remote\"}");
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        String version = ExtractionAwareEvaluationPolicy.VERSION;
        assertEquals(1, evaluation.evaluate(profile, 0, 100, version).created());
        var unavailable = evaluation.shortlist(profile, 10, version).needsReview().getFirst();
        assertEquals("NONE", unavailable.extractionStatus());
        assertTrue(unavailable.unknowns().contains("EXTRACTION_EVIDENCE_UNAVAILABLE"));
        long work = insertExtraction(vacancy, "PARTIAL", ExtractionPolicy.POLICY_VERSION, """
                {"claims":[{"fact":"SKILL","value":"Java or Go","sourceField":"description",
                "quote":"Java or Go","uncertainty":"CONFLICTING",
                "skillEvidence":{"kind":"TECHNOLOGY","requirementStrength":"UNKNOWN",
                "sectionQuote":"","strengthQuote":""}},
                {"fact":"COUNTRY_PERMISSION","value":"DE","sourceField":"description",
                "quote":"Work in DE","uncertainty":"UNCERTAIN"}]}
                """, 1);
        assertTrue(evaluation.shortlist(profile, 10, version).needsReview().isEmpty());
        assertEquals(1, evaluation.evaluate(profile, 0, 100, version).created());
        assertEquals(0, evaluation.evaluate(profile, 0, 100, version).created());
        var current = evaluation.shortlist(profile, 10, version).needsReview().getFirst();
        assertEquals(work, current.extractionWorkId());
        assertEquals("PARTIAL", current.extractionStatus());
        assertEquals(1, current.rejectedCount());
        assertTrue(current.evidence().stream().anyMatch(e -> e.contains("Java or Go [UNKNOWN]")));
        assertTrue(current.unknowns().contains("COUNTRY_PERMISSION_NOT_INDEPENDENTLY_VERIFIED"));
        assertTrue(current.unknowns().contains("EXTRACTION_SKILL_CONFLICTING"));
        assertTrue(current.unknowns().contains("EXTRACTION_REJECTION_INVALID_FACT_VALUE"));
        assertEquals(2, count("vacancy_evaluations"));
        assertEquals(1, evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION).created());
    }

    @Test
    void incompatibleAndStaleExtractionNeverBecomesCurrent() throws Exception {
        long vacancy = insert("Backend Engineer", "{}");
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        insertExtraction(vacancy, "SUCCEEDED", "pilot-v5", "{\"claims\":[]}", 0);
        assertEquals(1, evaluation.evaluate(profile, 0, 100, ExtractionAwareEvaluationPolicy.VERSION).created());
        assertEquals("NONE", evaluation.shortlist(profile, 10, ExtractionAwareEvaluationPolicy.VERSION)
                .needsReview().getFirst().extractionStatus());
        insertExtraction(vacancy, "SUCCEEDED", ExtractionPolicy.POLICY_VERSION,
                "{\"claims\":[{\"fact\":\"SENIORITY\",\"value\":\"Senior\",\"sourceField\":\"title\","
                        + "\"quote\":\"Senior\",\"uncertainty\":\"STATED\"}]}", 0);
        assertEquals(1, evaluation.evaluate(profile, 0, 100, ExtractionAwareEvaluationPolicy.VERSION).created());
        jdbc.update("UPDATE vacancies SET title = 'Office Coordinator' WHERE id = ?", vacancy);
        assertTrue(evaluation.shortlist(profile, 10, ExtractionAwareEvaluationPolicy.VERSION).needsReview().isEmpty());
    }

    @Test
    void syntheticValidatedExtractionEvaluationAndShortlistReplay() throws Exception {
        long vacancy = insert("Senior Backend Engineer", COUNTRY_REMOTE);
        jdbc.update("UPDATE vacancies SET description = 'Java or Go experience' WHERE id = ?", vacancy);
        var input = extractionInputs.load(vacancy);
        var validated = extractionValidator.validate("""
                {"truncated":false,"claims":[{"fact":"SENIORITY","value":"Senior",
                "sourceField":"title","quote":"Senior Backend Engineer","uncertainty":"STATED"}]}
                """, input);
        long work = insertExtraction(vacancy, "SUCCEEDED", ExtractionPolicy.POLICY_VERSION,
                json.writeValueAsString(validated), 0);
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        String version = ExtractionAwareEvaluationPolicy.VERSION;
        assertEquals(1, evaluation.evaluate(profile, 0, 100, version).created());
        var report = evaluation.shortlist(profile, 1, version);
        assertEquals(1, report.suitable().size());
        assertEquals("Senior Backend Engineer", report.suitable().getFirst().title());
        assertEquals(work, report.suitable().getFirst().extractionWorkId());
        assertTrue(report.suitable().getFirst().evidence().stream()
                .anyMatch(value -> value.contains("extracted SENIORITY")));
        assertEquals(0, evaluation.evaluate(profile, 0, 100, version).created());
        assertEquals(1, count("vacancy_evaluations"));
    }

    @Test
    void extractionAwareConcurrentReplayAndFailedInsertAreAtomic() throws Exception {
        long vacancy = insert("Backend Engineer", COUNTRY_REMOTE);
        insertExtraction(vacancy, "SUCCEEDED", ExtractionPolicy.POLICY_VERSION,
                "{\"claims\":[{\"fact\":\"FAMILY\",\"value\":\"Backend\","
                        + "\"sourceField\":\"title\",\"quote\":\"Backend Engineer\","
                        + "\"uncertainty\":\"STATED\"}]}", 0);
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        jdbc.execute("CREATE FUNCTION reject_extraction_evaluation() RETURNS trigger LANGUAGE plpgsql AS $$ "
                + "BEGIN RAISE EXCEPTION 'synthetic insert failure'; END $$");
        jdbc.execute("CREATE TRIGGER reject_extraction_evaluation BEFORE INSERT ON vacancy_evaluations "
                + "FOR EACH ROW EXECUTE FUNCTION reject_extraction_evaluation()");
        assertThrows(RuntimeException.class, () -> evaluation.evaluate(profile, 0, 100,
                ExtractionAwareEvaluationPolicy.VERSION));
        assertEquals(0, count("vacancy_evaluations"));
        jdbc.execute("DROP TRIGGER reject_extraction_evaluation ON vacancy_evaluations");
        jdbc.execute("DROP FUNCTION reject_extraction_evaluation()");
        CountDownLatch start = new CountDownLatch(1);
        var first = CompletableFuture.supplyAsync(() -> awaitAndEvaluate(start, profile,
                ExtractionAwareEvaluationPolicy.VERSION));
        var second = CompletableFuture.supplyAsync(() -> awaitAndEvaluate(start, profile,
                ExtractionAwareEvaluationPolicy.VERSION));
        start.countDown();
        assertEquals(1, first.get(10, TimeUnit.SECONDS) + second.get(10, TimeUnit.SECONDS));
        assertEquals(1, count("vacancy_evaluations"));
    }

    private long insertExtraction(long vacancy, String status, String policyVersion, String result, int rejected) {
        var input = extractionInputs.load(vacancy);
        return jdbc.queryForObject("INSERT INTO extraction_work(vacancy_id, source_item_id, vacancy_revision, "
                + "provider, model, prompt_version, schema_version, policy_version, input_json, kind, status, "
                + "result_json, accepted_count, rejected_count, rejection_diagnostics) "
                + "VALUES (?, ?, ?, 'ANTHROPIC', ?, ?, ?, ?, '{}'::jsonb, 'PRIMARY', ?, ?::jsonb, ?, ?, "
                + "?::jsonb) RETURNING id", Long.class,
                vacancy, input.sourceItemId(), input.revision(), ExtractionPolicy.PRIMARY_MODEL,
                ExtractionPolicy.PROMPT_VERSION, ExtractionPolicy.SCHEMA_VERSION, policyVersion,
                status, result, result.contains("\"fact\"") ? 1 : 0, rejected,
                rejected == 0 ? "[]" : "[{\"index\":3,\"category\":\"INVALID_FACT_VALUE\"}]");
    }

    @Test
    void concurrentReplayIsDatabaseDeduplicated() throws Exception {
        insert("Backend Engineer", COUNTRY_REMOTE);
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        CountDownLatch start = new CountDownLatch(1);
        var first = CompletableFuture.supplyAsync(() -> awaitAndEvaluate(start, profile));
        var second = CompletableFuture.supplyAsync(() -> awaitAndEvaluate(start, profile));
        start.countDown();
        assertEquals(1, first.get(10, TimeUnit.SECONDS) + second.get(10, TimeUnit.SECONDS));
        assertEquals(1, count("vacancy_evaluations"));
    }

    @Test
    void newerSourceSnapshotInvalidatesOlderEvaluationProvenance() throws Exception {
        long vacancy = insert("Backend Engineer", COUNTRY_REMOTE);
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        assertEquals(1, evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION).created());
        long previousSource = evaluation.shortlist(profile, 10, RuleEvaluationPolicy.VERSION)
                .suitable().getFirst().sourceItemId();
        long latestSource = jdbc.queryForObject("INSERT INTO source_items(source_namespace, source_item_id, "
                + "listing_namespace, listing_id, original_url, fetched_at, raw_payload, input_version, "
                + "normalization_version, input_digest) VALUES ('synthetic-board', 'snapshot-later', "
                + "'synthetic-board', 'listing-1', 'https://jobs.example/1', CURRENT_TIMESTAMP, ?::jsonb, "
                + "'synthetic-v1', 'rules-v1', repeat('b',64)) RETURNING id", Long.class, COUNTRY_REMOTE);
        jdbc.update("INSERT INTO vacancy_sources(vacancy_id, source_item_id) VALUES (?, ?)", vacancy, latestSource);
        assertNotEquals(previousSource, latestSource);
        assertTrue(evaluation.shortlist(profile, 10, RuleEvaluationPolicy.VERSION).suitable().isEmpty());
        assertEquals(1, evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION).created());
        assertEquals(2, count("vacancy_evaluations"));
        assertEquals(latestSource, evaluation.shortlist(profile, 10, RuleEvaluationPolicy.VERSION)
                .suitable().getFirst().sourceItemId());
    }

    @Test
    void rejectedOlderSnapshotCannotBecomeCurrentEvidence() throws Exception {
        long vacancy = insert("Backend Engineer", COUNTRY_REMOTE);
        jdbc.update("UPDATE vacancies SET content_digest = repeat('c',64) WHERE id = ?", vacancy);
        jdbc.update("UPDATE source_items SET content_digest = repeat('c',64) WHERE source_item_id = 'snapshot-1'");
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        assertEquals(1, evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION).created());
        long acceptedSource = evaluation.shortlist(profile, 10, RuleEvaluationPolicy.VERSION)
                .suitable().getFirst().sourceItemId();
        long rejectedSource = jdbc.queryForObject("INSERT INTO source_items(source_namespace, source_item_id, "
                + "listing_namespace, listing_id, original_url, fetched_at, raw_payload, input_version, "
                + "normalization_version, input_digest, content_digest) VALUES ('synthetic-board', 'snapshot-stale', "
                + "'synthetic-board', 'listing-1', 'https://jobs.example/stale', CURRENT_TIMESTAMP, ?::jsonb, "
                + "'synthetic-v1', 'rules-v1', repeat('d',64), repeat('d',64)) RETURNING id",
                Long.class, COUNTRY_REMOTE);
        jdbc.update("INSERT INTO vacancy_sources(vacancy_id, source_item_id) VALUES (?, ?)", vacancy, rejectedSource);
        assertTrue(rejectedSource > acceptedSource);
        assertEquals(0, evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION).created());
        var item = evaluation.shortlist(profile, 10, RuleEvaluationPolicy.VERSION).suitable().getFirst();
        assertEquals(acceptedSource, item.sourceItemId());
        assertEquals("https://jobs.example/1", item.originalUrl());
    }

    @Test
    void failedInsertRollsBackEvaluationAndCanRetry() throws Exception {
        insert("Backend Engineer", COUNTRY_REMOTE);
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        jdbc.execute("CREATE FUNCTION reject_evaluation() RETURNS trigger LANGUAGE plpgsql AS $$ "
                + "BEGIN RAISE EXCEPTION 'synthetic evaluation failure'; END $$");
        jdbc.execute("CREATE TRIGGER reject_evaluation BEFORE INSERT ON vacancy_evaluations "
                + "FOR EACH ROW EXECUTE FUNCTION reject_evaluation()");
        assertThrows(RuntimeException.class, () -> evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION));
        assertEquals(0, count("vacancy_evaluations"));
        jdbc.execute("DROP TRIGGER reject_evaluation ON vacancy_evaluations");
        jdbc.execute("DROP FUNCTION reject_evaluation()");
        assertEquals(1, evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION).created());
    }

    @Test
    void shortlistSeparatesReviewOrdersStableRanksAndLimitsOutput() throws Exception {
        long review = insert("Backend Engineer", "{\"workplaceType\":\"remote\"}");
        long hybrid = insert("Backend Engineer", HYBRID);
        long eu = insert("Backend Engineer", EU_REMOTE);
        long country = insert("Backend Engineer", COUNTRY_REMOTE);
        long countryTie = insert("Backend Engineer", COUNTRY_REMOTE);
        insert("Backend Engineer Intern", COUNTRY_REMOTE);
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        assertEquals(6, evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION).created());
        var top = evaluation.shortlist(profile, 2, RuleEvaluationPolicy.VERSION);
        assertEquals(List.of(country, countryTie), top.suitable().stream().map(item -> item.vacancyId()).toList());
        assertTrue(top.needsReview().isEmpty());
        var all = evaluation.shortlist(profile, 5, RuleEvaluationPolicy.VERSION);
        assertEquals(List.of(country, countryTie, eu, hybrid),
                all.suitable().stream().map(item -> item.vacancyId()).toList());
        assertEquals(review, all.needsReview().getFirst().vacancyId());
        assertEquals("https://jobs.example/1", all.suitable().getFirst().originalUrl());
        assertTrue(all.suitable().getFirst().reasons().contains("CONFIRMED_COUNTRY_REMOTE"));
        assertTrue(all.needsReview().getFirst().unknowns().contains("WORK_ELIGIBILITY_UNCONFIRMED"));
        assertThrows(IllegalArgumentException.class, () -> evaluation.shortlist(profile, 51, RuleEvaluationPolicy.VERSION));
        LoadedProfileDTO unevaluatedProfile = profile("v2", "Backend Engineer");
        assertThrows(IllegalArgumentException.class,
                () -> evaluation.shortlist(unevaluatedProfile, 10, RuleEvaluationPolicy.VERSION));
    }

    @Test
    void preferredRolePrecedesEarlierReserveRoleAtSameWorkRank() throws Exception {
        long reserve = insert("Application Manager", COUNTRY_REMOTE);
        long preferred = insert("Backend Engineer", COUNTRY_REMOTE);
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        assertTrue(reserve < preferred);
        assertEquals(2, evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION).created());
        assertEquals("RESERVE", jdbc.queryForObject("SELECT role_classification FROM vacancy_evaluations "
                + "WHERE vacancy_id = ?", String.class, reserve));
        assertEquals("PREFERRED", jdbc.queryForObject("SELECT role_classification FROM vacancy_evaluations "
                + "WHERE vacancy_id = ?", String.class, preferred));
        var first = evaluation.shortlist(profile, 1, RuleEvaluationPolicy.VERSION);
        assertEquals(1, first.suitable().size());
        assertEquals(preferred, first.suitable().getFirst().vacancyId());
        assertEquals("PREFERRED", first.suitable().getFirst().roleClassification());
    }

    @Test
    void boundedCursorAndAmbientTransactionContract() throws Exception {
        for (int i = 0; i < 103; i++) {
            insert("Backend Engineer", COUNTRY_REMOTE);
        }
        LoadedProfileDTO profile = profile("v1", "Backend Engineer");
        assertThrows(IllegalStateException.class, () -> evaluateInAmbientTransaction(profile));
        assertEquals(0, count("vacancy_evaluations"));
        var first = evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION);
        assertEquals(100, first.created());
        assertTrue(first.moreAvailable());
        var second = evaluation.evaluate(profile, first.lastVacancyId(), 100, RuleEvaluationPolicy.VERSION);
        assertEquals(3, second.created());
        assertFalse(second.moreAvailable());
        assertEquals(103, count("vacancy_evaluations"));
    }

    @Test
    void boundedStoredReplayRefreshesInputsAndPreservesEvaluationAndFeedbackHistory() throws Exception {
        long id = insert("Backend Engineer", COUNTRY_REMOTE);
        var de = storedProfile("alex-de", "DE");
        var at = storedProfile("alex-at", "AT");
        Instant deadline = Instant.now().plusSeconds(60);
        assertEquals(1, evaluation.evaluateBounded(de, 0, 10, RuleEvaluationPolicy.VERSION, deadline).created());
        Long original = jdbc.queryForObject("SELECT id FROM vacancy_evaluations WHERE vacancy_id=?", Long.class, id);
        jdbc.update("INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,"
                + "vacancy_revision,owner_decision) SELECT ?::uuid,vacancy_id,id,profile_id,profile_version,"
                + "vacancy_revision,'INTERESTED' FROM vacancy_evaluations WHERE id=?",
                "00000000-0000-4000-8000-000000000001", original);
        String feedback = jdbc.queryForObject("SELECT row_to_json(f)::text FROM review_feedback f", String.class);
        int events = count("outbox_events");
        jdbc.update("UPDATE vacancies SET title='Senior Backend Engineer' WHERE id=?", id);
        assertEquals(1, evaluation.evaluateBounded(de, 0, 10, RuleEvaluationPolicy.VERSION, deadline).created());
        assertEquals(1, evaluation.evaluateBounded(at, 0, 10, RuleEvaluationPolicy.VERSION, deadline).created());
        var replay = evaluation.evaluateBounded(de, 0, 10, RuleEvaluationPolicy.VERSION, deadline);
        assertEquals(0, replay.created());
        assertEquals(1, replay.alreadyCurrent());
        assertEquals(3, count("vacancy_evaluations"));
        assertEquals(feedback, jdbc.queryForObject("SELECT row_to_json(f)::text FROM review_feedback f", String.class));
        assertEquals(original, jdbc.queryForObject("SELECT evaluation_id FROM review_feedback", Long.class));
        assertEquals(1, count("vacancy_evaluation_inputs"));
        assertEquals(events, count("outbox_events"));
        assertEquals(0, count("linkedin_enrichment_work"));
    }

    @Test
    void boundedDeadlineAndInterruptionStopBeforeRegistration() throws Exception {
        var profile = storedProfile("alex-de", "DE");
        Instant expired = Instant.now().minusSeconds(1);
        assertThrows(com.alexs.jobagent.evaluation.exception.StoredReassessmentDeadlineException.class,
                () -> evaluation.evaluateBounded(profile, 0, 10, RuleEvaluationPolicy.VERSION, expired));
        Instant deadline = Instant.now().plusSeconds(60);
        try {
            Thread.currentThread().interrupt();
            assertThrows(IllegalStateException.class,
                    () -> evaluation.evaluateBounded(profile, 0, 10, RuleEvaluationPolicy.VERSION, deadline));
            assertTrue(Thread.currentThread().isInterrupted());
        } finally {
            Thread.interrupted();
        }
        assertEquals(0, count("evaluation_profiles"));
        assertEquals(0, count("vacancy_evaluations"));
    }

    @Test
    void boundedTransactionDoesNotWaitIndefinitelyForVacancyLock() throws Exception {
        long id = insert("Backend Engineer", COUNTRY_REMOTE);
        var profile = storedProfile("alex-de", "DE");
        CountDownLatch locked = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);
        var holder = CompletableFuture.runAsync(() -> new TransactionTemplate(manager).executeWithoutResult(status -> {
            jdbc.queryForObject("SELECT id FROM vacancies WHERE id=? FOR UPDATE", Long.class, id);
            locked.countDown();
            try {
                if (!release.await(5, TimeUnit.SECONDS)) throw new IllegalStateException("Fixture lock timeout");
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                throw new IllegalStateException(interrupted);
            }
        }));
        try {
            assertTrue(locked.await(2, TimeUnit.SECONDS));
            Instant deadline = Instant.now().plusMillis(200);
            assertThrows(RuntimeException.class,
                    () -> evaluation.evaluateBounded(profile, 0, 10, RuleEvaluationPolicy.VERSION, deadline));
            assertEquals(0, count("vacancy_evaluations"));
        } finally {
            release.countDown();
            holder.get(5, TimeUnit.SECONDS);
        }
    }

    private LoadedProfileDTO storedProfile(String id, String country) {
        return profiles.loadJson(json.writeValueAsString(new SearchProfileDTO(id, "v1", country,
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), true, null)));
    }

    private int awaitAndEvaluate(CountDownLatch start, LoadedProfileDTO profile) {
        return awaitAndEvaluate(start, profile, RuleEvaluationPolicy.VERSION);
    }

    private int awaitAndEvaluate(CountDownLatch start, LoadedProfileDTO profile, String version) {
        try {
            assertTrue(start.await(5, TimeUnit.SECONDS));
            return evaluation.evaluate(profile, 0, 100, version).created();
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(interrupted);
        }
    }

    private void evaluateInAmbientTransaction(LoadedProfileDTO profile) {
        new TransactionTemplate(manager).execute(status ->
                evaluation.evaluate(profile, 0, 100, RuleEvaluationPolicy.VERSION));
    }

    private LoadedProfileDTO profile(String version, String role) throws Exception {
        Path file = directory.resolve("profile-" + version + "-" + role.replace(' ', '-') + ".json");
        Files.writeString(file, json.writeValueAsString(new SearchProfileDTO("fictional", version, "DE",
                List.of(role), List.of("Application Manager"), List.of("Intern"), List.of("ONSITE"),
                List.of("Berlin"), true, new SearchProfileDTO.SalaryPreferenceDTO(60000, "EUR", "YEAR"))));
        return profiles.load(file.toString());
    }

    @Test
    void reportShortlistSkipsUnmatchedAndSyntheticBeforeLimitButKeepsTheirEvaluations() throws Exception {
        var de = profile("v1", "Backend Engineer");
        for (int i = 0; i < 21; i++) {
            live(insert("Audit Specialist " + i, "{}"));
        }
        long synthetic = insert("Backend Engineer synthetic", "{}");
        long relevant = live(insert("Backend Engineer", "{}"));
        jdbc.update("UPDATE vacancies SET description = 'Build Java backend services' WHERE id = ?", relevant);
        assertEquals(23, evaluation.evaluate(de, 0, 100, RuleEvaluationPolicy.VERSION).created());
        var report = evaluation.reportShortlist(de, 20, RuleEvaluationPolicy.VERSION);
        assertEquals(0, report.totalSuitable());
        assertEquals(1, report.totalNeedsReview());
        assertEquals(relevant, report.needsReview().getFirst().vacancyId());
        assertEquals(23, count("vacancy_evaluations"));
        assertTrue(evaluation.shortlist(de, 20, RuleEvaluationPolicy.VERSION).needsReview().stream()
                .anyMatch(item -> item.vacancyId() == synthetic));
    }

    @Test
    void countryReportsUsePersistedSourceLocationEvidenceRatherThanUnknownPermission() {
        long berlin = live(insert("Backend Engineer Berlin", "{}"));
        jdbc.update("UPDATE vacancies SET description = 'Build Java backend services' WHERE id = ?", berlin);
        jdbc.update("UPDATE source_items SET raw_payload = "
                + "'{\"location\":{\"name\":\"Berlin\"},\"content\":\"Work from Austria "
                + "for 12 weeks per year\"}'::jsonb WHERE id = "
                + "(SELECT source_item_id FROM vacancy_sources WHERE vacancy_id = ?)", berlin);
        long vienna = live(insert("Backend Engineer Vienna", "{}"));
        jdbc.update("UPDATE vacancies SET description = 'Build Java backend services' WHERE id = ?", vienna);
        jdbc.update("UPDATE vacancies SET location = 'Vienna, Austria' WHERE id = ?", vienna);
        jdbc.update("UPDATE source_items SET raw_payload = "
                + "'{\"location\":{\"name\":\"Vienna, Austria\"}}'::jsonb WHERE id = "
                + "(SELECT source_item_id FROM vacancy_sources WHERE vacancy_id = ?)", vienna);
        var de = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-de", "v1", "DE",
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), false, null)));
        var at = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-at", "v1", "AT",
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), false, null)));
        assertEquals(2, evaluation.evaluate(de, 0, 100, RuleEvaluationPolicy.VERSION).created());
        assertEquals(2, evaluation.evaluate(at, 0, 100, RuleEvaluationPolicy.VERSION).created());
        assertEquals(List.of(berlin), evaluation.reportShortlist(de, 20, RuleEvaluationPolicy.VERSION)
                .needsReview().stream().map(item -> item.vacancyId()).toList());
        assertEquals(List.of(vienna), evaluation.reportShortlist(at, 20, RuleEvaluationPolicy.VERSION)
                .needsReview().stream().map(item -> item.vacancyId()).toList());
        assertEquals("UNKNOWN", jdbc.queryForObject("SELECT country_eligibility FROM vacancy_evaluations "
                + "WHERE vacancy_id = ? AND profile_id = 'alex-at'", String.class, berlin));
        assertEquals("CONFIRMED", jdbc.queryForObject("SELECT country_eligibility FROM vacancy_evaluations "
                + "WHERE vacancy_id = ? AND profile_id = 'alex-at'", String.class, vienna));
    }

    @Test
    void liveGenericTitleUsesStoredDescriptionCandidateBeforeCountryShortlist() {
        long generic = live(insert("Software Engineer", "{}"));
        jdbc.update("UPDATE vacancies SET description = 'Build Java backend services and REST APIs' WHERE id = ?",
                generic);
        long unrelated = live(insert("Credit Risk Analyst", "{}"));
        jdbc.update("UPDATE vacancies SET description = 'Work with Java developers on backend systems' WHERE id = ?",
                unrelated);
        var de = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-de", "v1", "DE",
                List.of("Senior Java"), List.of("Backend Engineer"), List.of(), List.of(), List.of(), false, null)));
        var at = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-at", "v1", "AT",
                List.of("Senior Java"), List.of("Backend Engineer"), List.of(), List.of(), List.of(), false, null)));
        assertEquals(2, evaluation.evaluate(de, 0, 100, RuleEvaluationPolicy.VERSION).created());
        assertEquals(2, evaluation.evaluate(at, 0, 100, RuleEvaluationPolicy.VERSION).created());
        assertEquals("CANDIDATE", jdbc.queryForObject("SELECT decision FROM vacancy_candidate_assessments "
                + "WHERE vacancy_id = ?", String.class, generic));
        assertEquals("NOT_CANDIDATE", jdbc.queryForObject("SELECT decision FROM vacancy_candidate_assessments "
                + "WHERE vacancy_id = ?", String.class, unrelated));
        assertEquals("RESERVE", jdbc.queryForObject("SELECT role_classification FROM vacancy_evaluations "
                + "WHERE vacancy_id = ? AND profile_id = 'alex-de'", String.class, generic));
        assertEquals("EXCLUDED", jdbc.queryForObject("SELECT decision FROM vacancy_evaluations "
                + "WHERE vacancy_id = ? AND profile_id = 'alex-de'", String.class, unrelated));
        assertEquals(List.of(generic), evaluation.reportShortlist(de, 20, RuleEvaluationPolicy.VERSION)
                .needsReview().stream().map(item -> item.vacancyId()).toList());
        assertTrue(evaluation.reportShortlist(at, 20, RuleEvaluationPolicy.VERSION).needsReview().isEmpty());
    }

    private long live(long vacancy) {
        jdbc.update("UPDATE vacancies SET source_namespace = 'greenhouse:fictional', location = 'Berlin' "
                + "WHERE id = ?", vacancy);
        jdbc.update("UPDATE source_items SET source_namespace = 'greenhouse:fictional', "
                + "listing_namespace = 'greenhouse:fictional', input_version = 'greenhouse-board-v1', "
                + "raw_payload = '{\"location\":{\"name\":\"Berlin\"}}'::jsonb WHERE id = "
                + "(SELECT source_item_id FROM vacancy_sources WHERE vacancy_id = ?)", vacancy);
        return vacancy;
    }

    private long insert(String title, String raw) {
        long sequence = count("vacancies") + 1;
        long employer = jdbc.queryForObject("INSERT INTO employers(source_namespace, external_id, name) "
                + "VALUES ('synthetic-board', ?, 'Fictional Works') RETURNING id", Long.class, "employer-" + sequence);
        long vacancy = jdbc.queryForObject("INSERT INTO vacancies(employer_id, source_namespace, listing_id, title, "
                + "location) VALUES (?, 'synthetic-board', ?, ?, 'Remote') RETURNING id", Long.class,
                employer, "listing-" + sequence, title);
        long source = jdbc.queryForObject("INSERT INTO source_items(source_namespace, source_item_id, "
                + "listing_namespace, listing_id, original_url, fetched_at, raw_payload, input_version, "
                + "normalization_version, input_digest) VALUES ('synthetic-board', ?, 'synthetic-board', ?, "
                + "'https://jobs.example/1', CURRENT_TIMESTAMP, ?::jsonb, 'synthetic-v1', 'rules-v1', "
                + "repeat('a',64)) RETURNING id", Long.class, "snapshot-" + sequence, "listing-" + sequence, raw);
        jdbc.update("INSERT INTO vacancy_sources(vacancy_id, source_item_id) VALUES (?, ?)", vacancy, source);
        return vacancy;
    }

    private int count(String table) {
        return jdbc.queryForObject("SELECT count(*) FROM " + table, Integer.class);
    }
}
