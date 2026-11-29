package com.alexs.jobagent;

import static org.junit.jupiter.api.Assertions.*;

import com.alexs.jobagent.evaluation.dto.LoadedProfileDTO;
import com.alexs.jobagent.evaluation.dto.SearchProfileDTO;
import com.alexs.jobagent.evaluation.service.EvaluationService;
import com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy;
import com.alexs.jobagent.source.service.SourceEvidenceService;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.postgresql.PostgreSQLContainer;

@SpringBootTest
class LinkedInCountryEvidenceIT {
    private static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17.11-alpine")
            .withDatabaseName("linkedin_country").withUsername("test_user").withPassword("synthetic_test_secret_123");
    static { POSTGRES.start(); }
    @DynamicPropertySource
    static void database(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }
    @Autowired JdbcTemplate jdbc;
    @Autowired EvaluationService evaluations;
    @Autowired SourceEvidenceService sources;
    @Autowired RuleEvaluationPolicy rules;
    @Autowired PlatformTransactionManager manager;
    @Autowired com.alexs.jobagent.outbox.service.OutboxService outbox;
    @Autowired com.alexs.jobagent.outbox.mapper.SqsEventMapper mapper;
    @Autowired tools.jackson.databind.json.JsonMapper json;
    @Autowired java.time.Clock clock;

    @BeforeEach
    void fixture() {
        jdbc.execute("TRUNCATE vacancies, employers, source_items, evaluation_profiles, agent_runs, "
                + "gmail_alert_messages RESTART IDENTITY CASCADE");
        jdbc.update("INSERT INTO employers(source_namespace,external_id,name) VALUES ('synthetic','one','Synthetic')");
        jdbc.update("INSERT INTO vacancies(employer_id,source_namespace,listing_id,title,content_digest) "
                + "VALUES (1,'linkedin','7001','Java Backend Engineer',repeat('a',64))");
        source(1, "linkedin-alert-v1", "2026-11-01T10:00:00Z", "{}", "a");
    }

    @Test
    void cardInsertUpdateReplayRemovalAndHistoricalEvaluationIdentity() {
        evaluate("DE");
        String before = fingerprint();
        assertEquals("UNKNOWN", eligibility("DE"));
        card(1, "Berlin, Germany");
        assertNull(fingerprint());
        evaluate("DE");
        String berlin = fingerprint();
        assertNotEquals(before, berlin);
        assertEquals("CONFIRMED", eligibility("DE"));
        assertEquals(1, evaluations.reportShortlist(profile("DE"), 20, RuleEvaluationPolicy.VERSION).totalNeedsReview());
        evaluate("AT");
        assertEquals("UNKNOWN", eligibility("AT"));
        assertEquals(0, evaluations.reportShortlist(profile("AT"), 20, RuleEvaluationPolicy.VERSION).totalNeedsReview());
        // Exact replay / unrelated metadata changes must not require another refresh.
        jdbc.update("UPDATE gmail_alert_cards SET advertised_location=advertised_location, advertised_title='Improved title'");
        assertEquals(berlin, fingerprint());
        jdbc.update("UPDATE gmail_alert_cards SET advertised_location='Vienna, Austria'");
        assertNull(fingerprint());
        evaluate("AT");
        assertEquals("CONFIRMED", eligibility("AT"));
        assertEquals(4, jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations", Integer.class));
        assertEquals(1, jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations WHERE vacancy_revision=? "
                + "AND country_eligibility='CONFIRMED'", Integer.class, berlin));
        jdbc.update("DELETE FROM gmail_alert_cards");
        assertNull(fingerprint());
        evaluate("AT");
        assertEquals("UNKNOWN", eligibility("AT"));
    }

    @Test
    void acquiredObservationUsesOnlySameJobCardAtOrBeforeAcquisition() {
        card(1, "Berlin, Germany");
        source(2, "linkedin-posting-content-v1", "2026-11-02T10:00:00Z", "{\"location\":\"Berlin, Germany\"}", "b");
        jdbc.update("UPDATE vacancies SET location='Berlin, Germany', description='Java backend', content_digest=repeat('b',64)");
        evaluate("DE");
        String current = fingerprint();
        assertEquals(1L, sources.latestForVacancy(1).cardSourceItemId());
        source(4, "linkedin-alert-v1", "2026-10-31T10:00:00Z", "{}", "d");
        evaluate("DE"); // V29 still invalidates source-link changes, even for older observations.
        assertEquals(current, fingerprint());
        card(4, "France");
        assertEquals(current, fingerprint());
        jdbc.update("DELETE FROM gmail_alert_cards WHERE source_item_id=4");
        assertEquals(current, fingerprint());
        source(3, "linkedin-alert-v1", "2026-11-03T10:00:00Z", "{}", "c");
        evaluate("DE");
        assertEquals(current, fingerprint());
        card(3, "Vienna, Austria");
        assertEquals(current, fingerprint()); // Later email cannot amend an older acquired observation.
        assertEquals("CONFIRMED", eligibility("DE"));
        jdbc.update("UPDATE gmail_alert_cards SET advertised_location='Vienna, Austria' WHERE source_item_id=1");
        assertNull(fingerprint());
        evaluate("DE");
        assertEquals("UNKNOWN", eligibility("DE"));
        assertTrue(jdbc.queryForObject("SELECT country_evidence FROM vacancy_evaluations WHERE vacancy_revision=?",
                String.class, fingerprint()).contains("Conflicting"));
        // A different job's card is never usable evidence, even if accidentally linked to this vacancy.
        jdbc.update("UPDATE gmail_alert_cards SET linkedin_job_id='9001' WHERE source_item_id=1");
        assertNull(fingerprint());
        assertNull(sources.latestForVacancy(1).cardSourceItemId());
    }

    @Test
    void sourceSpecificVersionsPreserveLegacyHistoryAndOtherSources() {
        card(1, "Germany (Remote)");
        evaluate("DE");
        String current = fingerprint();
        jdbc.update("INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,"
                + "criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url) "
                + "SELECT vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,'rules-v3',decision,"
                + "preference_rank,role_classification,reasons,unknowns,evidence,original_url FROM vacancy_evaluations");
        evaluate("DE");
        assertEquals(2, jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations", Integer.class));
        assertEquals("country-v1", jdbc.queryForObject("SELECT country_evidence_policy FROM vacancy_evaluations WHERE policy_version='rules-v3'", String.class));
        var effect = new TransactionTemplate(manager).execute(status ->
                evaluations.evaluateEventInTransaction(1, 1, current, profile("DE")));
        assertFalse(effect.stale());
        assertEquals(RuleEvaluationPolicy.LINKEDIN_VERSION, evaluations.evaluationStatus(effect.evaluationId()).policyVersion());
        jdbc.update("UPDATE gmail_alert_cards SET advertised_location='Austria'");
        var stale = new TransactionTemplate(manager).execute(status ->
                evaluations.evaluateEventInTransaction(1, 1, current, profile("DE")));
        assertTrue(stale.stale());
        var vacancy = new com.alexs.jobagent.vacancy.dto.VacancyReadDTO(2, "lever:global:test", "Java Engineer", "Berlin", "Java", "b".repeat(64));
        var source = new com.alexs.jobagent.source.dto.SourceEvidenceDTO(2,"https://example.test/2","{}","lever-postings-v1","v1");
        var withUnrelatedCard = new com.alexs.jobagent.source.dto.SourceEvidenceDTO(2, source.originalUrl(),"{}","lever-postings-v1","v1",99L,"Austria");
        assertEquals(rules.revision(vacancy, source), rules.revision(vacancy, withUnrelatedCard));
        assertEquals("rules-v3", RuleEvaluationPolicy.versionFor("rules-v3", vacancy.sourceNamespace()));
    }

    @Test
    void currentCardRevisionAndScopedSqsReceiptCommitOnce() {
        card(1, "Germany (Remote)");
        long run = jdbc.queryForObject("INSERT INTO agent_runs(status) VALUES ('RUNNING') RETURNING id", Long.class);
        new TransactionTemplate(manager).executeWithoutResult(status -> outbox.vacancyDiscovered(1, run));
        var queue = new LocalQueue();
        var producer = new com.alexs.jobagent.outbox.service.SqsProducerService(outbox, queue, json, mapper);
        assertEquals(1, producer.publish(1).processed());
        String sent = queue.body;
        var consumer = new com.alexs.jobagent.outbox.service.SqsEvaluationConsumerService(queue, outbox,
                new com.alexs.jobagent.outbox.repository.ConsumerDeliveryRepository(jdbc), evaluations, json, clock, manager, mapper);
        assertEquals(1, consumer.consume(1, profile("DE")).evaluated());
        var eventId = jdbc.queryForObject("SELECT event_id FROM outbox_events", java.util.UUID.class);
        assertEquals(RuleEvaluationPolicy.LINKEDIN_VERSION, consumer.status(eventId, profile("DE")).evaluation().policyVersion());
        queue.body = sent;
        assertEquals(1, consumer.consume(1, profile("DE")).duplicates());
        assertEquals(1, jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations", Integer.class));
        assertNull(queue.body);
    }

    private static class LocalQueue implements com.alexs.jobagent.outbox.service.SqsGateway {
        String body;
        @Override public void send(String value) { body = value; }
        @Override public List<com.alexs.jobagent.outbox.dto.SqsMessageDTO> receive() {
            return body == null ? List.of() : List.of(new com.alexs.jobagent.outbox.dto.SqsMessageDTO(body, "synthetic-receipt"));
        }
        @Override public void delete(String receipt) { body = null; }
        @Override public com.alexs.jobagent.outbox.dto.SqsQueueBacklogDTO backlog() {
            return new com.alexs.jobagent.outbox.dto.SqsQueueBacklogDTO(body == null ? 0 : 1, 0, 0);
        }
    }

    private void source(long id, String version, String time, String raw, String digest) {
        jdbc.update("INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,"
                + "fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest) OVERRIDING SYSTEM VALUE "
                + "VALUES (?,'linkedin:gmail',?,'linkedin','7001','https://www.linkedin.com/jobs/view/7001/',?::timestamptz,?::jsonb,?,'v1',repeat(?,64),repeat(?,64))",
                id, "synthetic-" + id, time, raw, version, digest, digest);
        jdbc.update("INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES (1,?)", id);
    }
    private void card(long id, String location) {
        jdbc.update("INSERT INTO gmail_alert_messages(message_id,observed_at,recognized_cards,unsupported_links,status,completed_at) "
                + "VALUES (?,now(),1,0,'COMPLETE',now())", "synthetic-" + id);
        jdbc.update("INSERT INTO gmail_alert_cards(message_id,linkedin_job_id,source_item_id,vacancy_id,outcome,advertised_direction,advertised_location) "
                + "VALUES (?,'7001',?,1,'UNCHANGED','UNKNOWN',?)", "synthetic-" + id, id, location);
    }
    private LoadedProfileDTO profile(String country) {
        return new LoadedProfileDTO(new SearchProfileDTO("alex-" + country.toLowerCase(java.util.Locale.ROOT), "v1", country,
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of("Berlin"), true, null),
                ("DE".equals(country) ? "d" : "e").repeat(64));
    }
    private void evaluate(String country) { evaluations.evaluate(profile(country), 0, 20, RuleEvaluationPolicy.VERSION); }
    private String fingerprint() { return jdbc.query("SELECT input_fingerprint FROM vacancy_evaluation_inputs WHERE vacancy_id=1", rs -> rs.next() ? rs.getString(1) : null); }
    private String eligibility(String country) { return jdbc.queryForObject("SELECT country_eligibility FROM vacancy_evaluations WHERE vacancy_revision=? AND profile_id=? AND policy_version=?", String.class, fingerprint(), profile(country).profile().profileId(), RuleEvaluationPolicy.LINKEDIN_VERSION); }
}
