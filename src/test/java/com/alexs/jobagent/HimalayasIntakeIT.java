package com.alexs.jobagent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.alexs.jobagent.evaluation.dto.SearchProfileDTO;
import com.alexs.jobagent.evaluation.service.EvaluationService;
import com.alexs.jobagent.evaluation.service.ProfileFileService;
import com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy;
import com.alexs.jobagent.source.dto.HimalayasImportResultDTO;
import com.alexs.jobagent.source.dto.DiscoveryBatchDTO;
import com.alexs.jobagent.source.dto.SearchResponseDTO;
import com.alexs.jobagent.source.dto.SearchResultDTO;
import com.alexs.jobagent.source.exception.SearchFailureException;
import com.alexs.jobagent.source.exception.VerificationFetchException;
import com.alexs.jobagent.source.service.EmployerMonitoringService;
import com.alexs.jobagent.source.service.SafeHtmlFetcher;
import com.alexs.jobagent.source.service.SearchGateway;
import com.alexs.jobagent.source.service.SourceRegistryService;
import com.alexs.jobagent.source.service.BoundedSourceHttpTransport;
import com.alexs.jobagent.source.service.HimalayasIntakeService;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.CommandLineRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.testcontainers.postgresql.PostgreSQLContainer;
import tools.jackson.databind.json.JsonMapper;

@SpringBootTest
class HimalayasIntakeIT {
    private static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17.11-alpine")
            .withDatabaseName("himalayas_test").withUsername("test_user").withPassword("synthetic_test_secret_123");
    private static final String POSTING_URL = "https://himalayas.app/companies/example/jobs/platform";
    private static final Instant OBSERVED = Instant.parse("2026-11-21T12:00:00Z");

    static {
        POSTGRES.start();
    }

    @DynamicPropertySource
    static void database(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }

    @Autowired HimalayasIntakeService intake;
    @Autowired EmployerMonitoringService monitoring;
    @Autowired SourceRegistryService registry;
    @MockitoBean SearchGateway gateway;
    @MockitoBean SafeHtmlFetcher pages;
    @Autowired EvaluationService evaluation;
    @Autowired com.alexs.jobagent.vacancy.service.CandidateAssessmentService candidateAssessments;
    @Autowired ProfileFileService profiles;
    @Autowired JdbcTemplate jdbc;
    @Autowired JsonMapper json;
    @Autowired CommandLineRunner runner;
    @MockitoBean BoundedSourceHttpTransport transport;
    @MockitoBean Clock clock;

    @Autowired com.alexs.jobagent.source.service.HimalayasFactsService factsService;

    @Test
    void factsBackfillIsIdempotentAndDoesNotMutateSourceOrFeedback() {
        jdbc.update("INSERT INTO source_items(source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest) VALUES('himalayas','facts-test','himalayas','facts-test','https://example.test/facts',now(),?::jsonb,'himalayas-search-v1','v1','facts-test')",
                "{\"companyName\":\"Synthetic employer\",\"description\":\"<p>Required skills: Java, Temporal</p>\"}");
        // A pre-upgrade cache must be augmented from the same immutable stored raw payload.
        long sourceId = jdbc.queryForObject("SELECT id FROM source_items WHERE source_item_id='facts-test'", Long.class);
        String rawBefore = jdbc.queryForObject("SELECT raw_payload::text FROM source_items WHERE id=?",String.class,sourceId);
        jdbc.update("INSERT INTO source_item_facts(source_item_id,facts) VALUES (?,?::jsonb)", sourceId,
                "{\"version\":\"himalayas-facts-v1\",\"employer\":\"Synthetic employer\"}");
        long before = jdbc.queryForObject("SELECT count(*) FROM review_feedback", Long.class);
        assertEquals(1, factsService.backfill(0, 100).examined());
        String first = jdbc.queryForObject("SELECT facts::text FROM source_item_facts", String.class);
        var augmented = json.readTree(first);
        assertEquals("Temporal",augmented.path("skillCandidates").get(0).path("name").asText());
        assertEquals("UNRECOGNIZED",augmented.path("skillCandidates").get(0).path("status").asText());
        assertEquals(sourceId,jdbc.queryForObject("SELECT source_item_id FROM source_item_facts",Long.class));
        assertEquals(rawBefore,jdbc.queryForObject("SELECT raw_payload::text FROM source_items WHERE id=?",String.class,sourceId));
        assertEquals(1, factsService.backfill(0, 100).examined());
        assertEquals(first, jdbc.queryForObject("SELECT facts::text FROM source_item_facts", String.class));
        assertEquals(before, jdbc.queryForObject("SELECT count(*) FROM review_feedback", Long.class));
        assertEquals(0, factsService.backfill(Long.MAX_VALUE,100).examined());
        org.mockito.Mockito.verifyNoInteractions(transport);
        assertThrows(IllegalArgumentException.class, () -> factsService.backfill(-1,100));
    }

    @Test
    void factsWriteFailureDoesNotRollbackVacancyOrStopNextPosting() throws Exception {
        var first = job(POSTING_URL,"Java facts failure","Java backend development",List.of("Germany"));
        StringBuilder large = new StringBuilder("<h3>Required skills</h3>");
        for (int i=0;i<120;i++) large.append("<p>Required skills: Java, Temporal").append(i)
                .append("</p><p>Design reliable workflows ").append(i).append(" ")
                .append("技術設計 😀 ".repeat(130)).append("</p>");
        var next = job("https://himalayas.app/companies/example/jobs/facts-next","Java next posting",large.toString(),List.of("Germany"));
        respond(page(first,next),page(),page());
        try (var diagnostics = new FactsDiagnostics()) {
            try {
                installFactsFailure();
                var result=intake.run();
                assertEquals(2,result.created());assertEquals(0,result.failed());
                assertEquals(2,count("vacancies"));assertEquals(2,count("source_items"));
                assertEquals(2,count("skill_public_requirements"));
                assertEquals(1,count("source_item_facts"));
                assertEquals(1,count("vacancies WHERE title='Java next posting'"));
                assertTrue(jdbc.queryForObject("SELECT octet_length(facts::text) FROM source_item_facts",Integer.class)<=64000);
                assertEquals(true,jdbc.queryForObject("SELECT (facts->>'skillCandidatesTruncated')::boolean FROM source_item_facts",Boolean.class));
                assertEquals(true,jdbc.queryForObject("SELECT (facts->>'unparsedRequirementsTruncated')::boolean FROM source_item_facts",Boolean.class));
                diagnostics.assertOneRedactedFailure();
            } finally { removeFactsFailure(); }
        }
    }

    @Test
    void factsBackfillContinuesAfterWriteFailure() {
        for (String id : List.of("backfill-facts-first","backfill-facts-fail","backfill-facts-last")) {
            jdbc.update("INSERT INTO source_items(source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest) VALUES('himalayas',?,'himalayas',?,'https://example.test/facts',now(),?::jsonb,'himalayas-search-v1','v1','facts-test')",
                    id,id,"{\"description\":\"<p>Required skills: Java, Temporal</p>\"}");
        }
        jdbc.update("INSERT INTO source_item_facts(source_item_id,facts) SELECT id,'{\"version\":\"himalayas-facts-v1\",\"legacy\":true}'::jsonb FROM source_items WHERE source_item_id='backfill-facts-fail'");
        try (var diagnostics = new FactsDiagnostics()) {
            try {
                installFactsFailure();
                var result=factsService.backfill(0,100);
                assertEquals(3,result.examined());assertEquals(1,result.failed());
                assertEquals(3,count("source_items"));assertEquals(3,count("source_item_facts"));
                assertEquals(2,count("source_item_facts WHERE jsonb_exists(facts,'skillCandidates')"));
                assertEquals(1,count("source_item_facts WHERE facts->>'legacy'='true'"));
                assertEquals(jdbc.queryForObject("SELECT max(id) FROM source_items",Long.class),result.lastSourceItemId());
                diagnostics.assertOneRedactedFailure();
                removeFactsFailure();
                assertEquals(0,factsService.backfill(0,100).failed());
                assertEquals(3,count("source_item_facts WHERE jsonb_exists(facts,'skillCandidates')"));
            } finally { removeFactsFailure(); }
        }
        org.mockito.Mockito.verifyNoInteractions(transport);
    }

    private void installFactsFailure() {
        jdbc.execute("""
CREATE FUNCTION public.synthetic_reject_facts() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF EXISTS(SELECT FROM public.source_items WHERE id=NEW.source_item_id
  AND (raw_payload->>'title'='Java facts failure' OR source_item_id='backfill-facts-fail')) THEN
  RAISE EXCEPTION 'synthetic-confidential-detail' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER synthetic_reject_facts BEFORE INSERT OR UPDATE ON public.source_item_facts
 FOR EACH ROW EXECUTE FUNCTION public.synthetic_reject_facts();
""");
    }

    private void removeFactsFailure() {
        jdbc.execute("DROP TRIGGER IF EXISTS synthetic_reject_facts ON public.source_item_facts; DROP FUNCTION IF EXISTS public.synthetic_reject_facts();");
    }

    private static final class FactsDiagnostics implements AutoCloseable {
        private final ch.qos.logback.classic.Logger logger = (ch.qos.logback.classic.Logger)
                org.slf4j.LoggerFactory.getLogger(com.alexs.jobagent.source.service.HimalayasFactsService.class);
        private final ch.qos.logback.core.read.ListAppender<ch.qos.logback.classic.spi.ILoggingEvent> appender =
                new ch.qos.logback.core.read.ListAppender<>();
        FactsDiagnostics() { appender.start();logger.addAppender(appender); }
        void assertOneRedactedFailure() {
            assertEquals(1,appender.list.size());
            assertEquals("HIMALAYAS_FACTS_STORE_FAILED",appender.list.getFirst().getFormattedMessage());
            assertEquals(null,appender.list.getFirst().getThrowableProxy());
        }
        @Override public void close() { logger.detachAppender(appender);appender.stop(); }
    }

    @BeforeEach
    void clearDomain() {
        jdbc.execute("TRUNCATE verified_source_registry, source_verification_decisions, source_verification_attempts, "
                + "search_pilot_attempts, search_monthly_budget, source_items, vacancies, employers, agent_runs "
                + "RESTART IDENTITY CASCADE");
        jdbc.execute("TRUNCATE public.telegram_intake_boundary");
        jdbc.execute("SELECT public.telegram_start_corrected_intake()");
        when(clock.instant()).thenReturn(OBSERVED);
    }

    @Test
    void newIntakeEvaluationAndTelegramSelectionPreserveHistoricalBoundary() throws Exception {
        jdbc.execute("TRUNCATE public.telegram_intake_boundary");
        var old=job(POSTING_URL,"Java old vacancy","Java backend",List.of("Germany"));
        respond(page(old),page(),page());assertEquals(1,intake.run().created());
        long oldId=jdbc.queryForObject("SELECT id FROM vacancies",Long.class);
        assertFalse(jdbc.queryForObject("SELECT public.telegram_new_arrival(?)",Boolean.class,oldId));
        assertEquals("rules-v3",evaluation.eventPolicyVersion(oldId));
        String boundary=jdbc.queryForObject("SELECT public.telegram_start_corrected_intake()::text",String.class);
        var global=new HashMap<>(job(POSTING_URL+"-new","Java Backend Entwickler (m/w/d)","<p>Remote (Globally)</p><p>Java backend</p>",List.of()));
        global.put("pubDate",946684800L);
        var austria=job(POSTING_URL+"-austria","Java Backend Engineer","100% Remote",List.of("Austria"));
        var unknown=job(POSTING_URL+"-unknown","Software Engineer","Office: Austria. Distributed systems",List.of());
        var refreshed=job(POSTING_URL,"Java old vacancy updated","100% Remote. Java backend",List.of("Germany"));
        when(clock.instant()).thenReturn(OBSERVED.plusSeconds(60));
        respond(page(refreshed,global,austria,unknown),page(),page());
        assertEquals(3,intake.run().created());
        long fresh=jdbc.queryForObject("SELECT id FROM vacancies WHERE title='Java Backend Entwickler (m/w/d)'",Long.class);
        long at=jdbc.queryForObject("SELECT id FROM vacancies WHERE title='Java Backend Engineer'",Long.class);
        long uncertain=jdbc.queryForObject("SELECT id FROM vacancies WHERE title='Software Engineer'",Long.class);
        for (String country:List.of("DE","AT")) {
            var profile=profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-"+country.toLowerCase(),"selection-test",country,
                    List.of("Java"),List.of("Backend"),List.of(),List.of(),List.of(),true,null)));
            assertEquals(3,evaluation.evaluate(profile,0,100,RuleEvaluationPolicy.VERSION).created());
        }
        assertEquals(0,count("vacancy_evaluations WHERE vacancy_id="+oldId));
        assertEquals(0,count("vacancy_candidate_assessments WHERE vacancy_id="+oldId));
        assertEquals(0,candidateAssessments.assessPending().observed());
        assertFalse(jdbc.queryForObject("SELECT public.telegram_new_arrival(?)",Boolean.class,oldId));
        assertTrue(jdbc.queryForObject("SELECT public.telegram_new_arrival(?)",Boolean.class,fresh));
        assertEquals("rules-v3",evaluation.eventPolicyVersion(oldId));
        assertEquals("rules-himalayas-facts-v1",evaluation.eventPolicyVersion(fresh));
        for (long id:List.of(fresh,at,uncertain)) {
            String context=jdbc.queryForObject("SELECT public.telegram_review_card('alex-de','synthetic-owner',9223372036854775807,NULL,?,'ALL')::text",String.class,id);
            var card=json.readTree(context);
            assertEquals("CURRENT",card.path("evaluationState").asText());
            assertEquals("rules-himalayas-facts-v1",card.path("reviewContext").path("policyVersion").asText());
            assertEquals("review-v1",card.path("reviewContext").path("version").asText());
            assertEquals(card.path("reviewContext").path("source").asLong(),jdbc.queryForObject("SELECT source_item_id FROM vacancy_evaluation_inputs WHERE vacancy_id=?",Long.class,id));
        }
        assertEquals(fresh,jdbc.queryForObject("SELECT (public.telegram_review_card('alex-de','synthetic-owner',9223372036854775807,NULL,NULL,'NORMAL')->>'vacancyId')::bigint",Long.class));
        assertEquals(at,jdbc.queryForObject("SELECT (public.telegram_review_card('alex-at','synthetic-owner',9223372036854775807,NULL,NULL,'NORMAL')->>'vacancyId')::bigint",Long.class));
        assertEquals(uncertain,jdbc.queryForObject("SELECT (public.telegram_review_card('alex-de','synthetic-owner',9223372036854775807,NULL,NULL,'ASSESSMENT')->>'vacancyId')::bigint",Long.class));
        assertEquals(boundary,jdbc.queryForObject("SELECT public.telegram_start_corrected_intake()::text",String.class));
        assertEquals(0,intake.run().created());
        assertEquals(4,count("vacancies"));assertEquals(6,count("vacancy_evaluations"));
        assertFalse(jdbc.queryForObject("SELECT public.telegram_new_arrival(?)",Boolean.class,oldId));
        var profile=profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("alex-de","selection-test","DE",List.of("Java"),List.of("Backend"),List.of(),List.of(),List.of(),true,null)));
        assertEquals(0,evaluation.evaluate(profile,0,100,RuleEvaluationPolicy.VERSION).created());
    }

    @Test
    void importsOverlappingPagesOnlyOnceAndRevisionsUnderTheSameIdentity() throws Exception {
        var platform = job(POSTING_URL, "Software Engineer", "Develop Java backend services.",
                List.of("Germany", "Austria"));
        var other = job("https://himalayas.app/companies/example/jobs/recruiter", "Recruiter",
                "Hire Java engineers", List.of());
        respond(page(platform, other), page(platform), page());

        assertEquals(new HimalayasImportResultDTO(3, 3, 2, 1, 2, 0, 0, 0, Map.of()), intake.run());
        var requests = ArgumentCaptor.forClass(URI.class);
        verify(transport, times(3)).get(requests.capture(), eq(Duration.between(OBSERVED, Instant.MAX)));
        assertEquals(List.of("q=Java&sort=recent&page=1&country=DE&exclude_worldwide=true",
                "q=Java&sort=recent&page=1&country=AT&exclude_worldwide=true",
                "q=Java&sort=recent&page=1&worldwide=true"),
                requests.getAllValues().stream().map(URI::getRawQuery).toList());
        assertTrue(requests.getAllValues().stream().allMatch(uri -> "https".equals(uri.getScheme())
                && "himalayas.app".equals(uri.getHost()) && "/jobs/api/search".equals(uri.getPath())));
        assertEquals(2, count("vacancies WHERE source_namespace='himalayas'"));
        assertEquals(2, count("vacancy_candidate_assessments"));
        assertEquals(1, count("source_items WHERE original_url = ? AND source_namespace = 'himalayas' "
                + "AND raw_payload->'locationRestrictions' = '[\"Germany\",\"Austria\"]'::jsonb", POSTING_URL));
        assertEquals(2, count("outbox_events"));
        long vacancyId = jdbc.queryForObject("SELECT id FROM vacancies WHERE title='Software Engineer'", Long.class);

        respond(page(platform, other), page(platform), page());
        assertEquals(new HimalayasImportResultDTO(3, 3, 2, 1, 0, 0, 2, 0, Map.of()), intake.run());
        assertEquals(2, count("source_items"));
        assertEquals(2, count("outbox_events"));
        var changed = job(POSTING_URL, "Senior Software Engineer", "Develop Java backend services.",
                List.of("Germany", "Austria"));
        when(clock.instant()).thenReturn(OBSERVED.plusSeconds(10));
        respond(page(changed), page(changed), page());
        assertEquals(new HimalayasImportResultDTO(3, 2, 1, 1, 0, 1, 0, 0, Map.of()), intake.run());
        assertEquals(1, count("vacancies WHERE id=? AND title='Senior Software Engineer'", vacancyId));
        assertEquals(3, count("source_items"));
        assertEquals(3, count("outbox_events"));
    }

    @Test
    void failedFilterDoesNotDropSuccessfulPagesOrBroadenCountryPermission() throws Exception {
        var platform = job(POSTING_URL, "Software Engineer", "Develop Java backend services.", List.of("Germany"));
        respond(page(platform), new BoundedSourceHttpTransport.Response(503, new byte[0], Map.of()),
                page(platform, job("https://example.test/companies/example/jobs/invalid", "Engineer", "Java", List.of())));

        assertEquals(new HimalayasImportResultDTO(3, 3, 1, 1, 1, 0, 0, 1, Map.of("AT", "HTTP_503")), intake.run());
        verify(transport, times(3)).get(any(URI.class), any(Duration.class));
        assertEquals(1, count("source_items"));
        for (String country : List.of("DE", "AT")) {
            var profile = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("sample-" + country, "v1", country,
                    List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), false, null)));
            assertEquals(1, evaluation.evaluate(profile, 0, 10, RuleEvaluationPolicy.VERSION).created());
            var list = evaluation.shortlist(profile, 5, RuleEvaluationPolicy.VERSION);
            if ("DE".equals(country)) {
                var review = list.needsReview().getFirst();
                assertEquals(POSTING_URL, review.originalUrl());
                assertEquals("RESERVE", review.roleClassification());
                assertFalse(review.unknowns().contains("SOURCE_COUNTRY_UNRESOLVED"));
            } else {
                assertTrue(list.needsReview().isEmpty());assertTrue(list.suitable().isEmpty());
                assertEquals(1,count("vacancy_evaluations WHERE decision='EXCLUDED' AND country_eligibility='INCOMPATIBLE'"));
            }
            assertTrue(evaluation.reportCandidates(profile, RuleEvaluationPolicy.VERSION).isEmpty());
        }
        assertEquals(0, count("vacancy_evaluations WHERE country_eligibility='UNKNOWN'"));
        assertEquals(1, count("vacancy_evaluations WHERE country_eligibility='CONFIRMED'"));
    }

    @Test
    void manualCommandFailsOnAnOversizedPageAndDoesNotImportIt() throws Exception {
        var posting = job(POSTING_URL, "Software Engineer", "Develop Java backend services.", List.of());
        var oversized = new BoundedSourceHttpTransport.Response(200,
                json.writeValueAsBytes(Map.of("jobs", java.util.Collections.nCopies(21, posting))), Map.of());
        respond(page(), oversized, page());

        assertEquals("Himalayas intake completed with failures", assertThrows(IllegalStateException.class,
                () -> runner.run("--mode=himalayas-intake")).getMessage());
        verify(transport, times(3)).get(any(URI.class), any(Duration.class));
        assertEquals(0, count("vacancies"));
        assertEquals(0, count("outbox_events"));
    }

    @Test
    void doesNotStartPersistenceAfterTheBatchDeadline() throws Exception {
        Instant deadline = OBSERVED.plusSeconds(2);
        var response = page(job(POSTING_URL, "Java Engineer", "Develop backend services.", List.of()));
        doAnswer(call -> {
            when(clock.instant()).thenReturn(deadline);
            return response;
        }).when(transport).get(any(URI.class), eq(Duration.ofSeconds(2)));

        var result = intake.runUntil(deadline);

        assertEquals(1, result.requests());
        assertEquals(1, result.distinct());
        assertEquals(0, result.created());
        assertEquals(Map.of("AT", "DEADLINE_REACHED", "WORLDWIDE", "DEADLINE_REACHED"), result.failedFilters());
        assertEquals(0, count("agent_runs"));
        assertEquals(0, count("outbox_events"));
        verify(transport).get(any(URI.class), any(Duration.class));
    }

    @Test
    void storedPostingDropsOutOfActiveReviewAtExpiryWithoutReimport() throws Exception {
        Instant expiry = OBSERVED.plusSeconds(60);
        String applicationLink = POSTING_URL + "?source=synthetic-apply";
        var posting = new HashMap<>(job(POSTING_URL, "Software Engineer", "Develop Java backend services.",
                List.of("Germany")));
        posting.put("expiryDate", expiry.getEpochSecond());
        posting.put("applicationLink", applicationLink);
        respond(page(posting), page(), page());
        assertEquals(1, intake.run().created());
        assertEquals(1, count("source_items WHERE original_url = ? AND apply_url = ? "
                + "AND (raw_payload->>'expiryDate')::bigint = ?", POSTING_URL, applicationLink, expiry.getEpochSecond()));

        var profile = profiles.loadJson(json.writeValueAsString(new SearchProfileDTO("sample-de", "v1", "DE",
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), false, null)));
        assertEquals(1, evaluation.evaluate(profile, 0, 10, RuleEvaluationPolicy.VERSION).created());
        var review = evaluation.shortlist(profile, 5, RuleEvaluationPolicy.VERSION).needsReview().getFirst();
        assertEquals("Himalayas", review.sourceAttribution());
        assertEquals(POSTING_URL, review.originalUrl());
        assertEquals(applicationLink, review.applicationLink());

        when(clock.instant()).thenReturn(expiry);
        var expired = evaluation.shortlist(profile, 5, RuleEvaluationPolicy.VERSION);
        assertTrue(expired.needsReview().isEmpty());
        assertTrue(expired.suitable().isEmpty());
        assertEquals(1, count("vacancy_evaluations"));
        assertEquals(1, count("vacancies"));
        verify(transport, times(3)).get(any(URI.class), any(Duration.class));
    }

    @Test
    void storedPostingVerifiesEmbeddedBoardAndNextRegistryPassImportsWithoutDuplicates() throws Exception {
        storeNamedPosting("https://publisher.example/apply");
        assertEquals(0, registry.importActive().sources());
        String careers = "https://publisher.example/careers";
        String embed = "https://job-boards.eu.greenhouse.io/embed/job_board/js?for=exampleboard";
        namedSite("publisher.example", "<script src='" + embed + "'></script>");
        discover(false, 0);
        assertEquals(1, count("vacancy_employer_leads WHERE status='VERIFIED' AND advertised_name='Example'"
                + " AND posting_url=? AND official_page_url=? AND registry_id IS NOT NULL", POSTING_URL, careers));
        assertEquals(1, count("verified_source_registry WHERE active AND source_id='exampleboard' AND evidence_url=?", embed));
        var boardApi = URI.create("https://boards-api.greenhouse.io/v1/boards/exampleboard/jobs?content=true");
        when(transport.get(boardApi)).thenReturn(page(Map.of("id", "42", "title", "Java Engineer",
                "absolute_url", "https://job-boards.greenhouse.io/exampleboard/jobs/42",
                "updated_at", "2026-11-20T12:00:00Z")));
        assertEquals(1, registry.importActive().created());
        assertEquals(1, intake.run().unchanged());
        discover(false, 0);
        assertEquals(1, registry.importActive().unchanged());
        assertEquals(1, count("vacancy_employer_leads"));
        assertEquals(1, count("verified_source_registry"));
        assertEquals(2, count("vacancies"));
        assertEquals(2, count("outbox_events"));
        verify(pages, times(1)).fetch(careers);
        org.mockito.Mockito.verifyNoInteractions(gateway);
    }

    @Test
    void renewalOfStoredCareersPageKeepsSameBoardPollableAfterOriginalExpiry() throws Exception {
        storeNamedPosting("https://publisher.example/apply");
        String careers = "https://publisher.example/careers";
        String board = "https://job-boards.eu.greenhouse.io/embed/job_board/js?for=exampleboard";
        namedSite("publisher.example", "<script src='" + board + "'></script>");
        discover(false, 0);
        long id = jdbc.queryForObject("SELECT registry_id FROM vacancy_employer_leads", Long.class);

        when(clock.instant()).thenReturn(OBSERVED.plus(Duration.ofDays(20)));
        discover(false, 0);
        verify(pages, times(1)).fetch(careers);
        Instant renewedAt = OBSERVED.plus(Duration.ofDays(24));
        when(clock.instant()).thenReturn(renewedAt);
        discover(false, 0);
        discover(false, 0);
        verify(pages, times(2)).fetch(careers);
        verify(pages, times(1)).fetch("https://publisher.example/");
        assertEquals(1, count("verified_source_registry WHERE id=? AND active AND verified_at=?",
                id, java.sql.Timestamp.from(renewedAt)));

        when(clock.instant()).thenReturn(OBSERVED.plus(Duration.ofDays(31)));
        var api = URI.create("https://boards-api.greenhouse.io/v1/boards/exampleboard/jobs?content=true");
        when(transport.get(api)).thenReturn(page(Map.of("id", "42", "title", "Java Engineer",
                "absolute_url", "https://job-boards.greenhouse.io/exampleboard/jobs/42")));
        assertEquals(1, registry.importActive().created());
        assertEquals(1, count("verified_source_registry"));
        org.mockito.Mockito.verifyNoInteractions(gateway);
    }

    @Test
    void unavailableRenewalBacksOffAndDoesNotExtendPollingPastExpiry() throws Exception {
        storeNamedPosting("https://publisher.example/apply");
        String careers = "https://publisher.example/careers";
        namedSite("publisher.example", "<a href='https://jobs.lever.co/exampleboard'>Jobs</a>");
        discover(false, 0);
        when(clock.instant()).thenReturn(OBSERVED.plus(Duration.ofDays(29)));
        when(pages.fetch(careers)).thenThrow(new VerificationFetchException(
                "HTTP_SERVER_ERROR", 1, 503, 0));
        discover(false, 0);
        discover(false, 0);
        verify(pages, times(2)).fetch(careers);
        assertEquals(1, count("verified_source_registry WHERE active AND verified_at=?", java.sql.Timestamp.from(OBSERVED)));
        when(clock.instant()).thenReturn(OBSERVED.plus(Duration.ofDays(31)));
        var imported = registry.importActive();
        assertEquals(1, imported.unavailableSources());
        assertEquals(0, imported.blockingFailures());
        assertEquals(1, count("verified_source_registry WHERE NOT active AND status='STALE'"));
    }

    @Test
    void renewalCannotReactivateABoardDisabledDuringFetch() throws Exception {
        storeNamedPosting("https://publisher.example/apply");
        String careers = "https://publisher.example/careers";
        String body = "<a href='https://jobs.lever.co/exampleboard'>Jobs</a>";
        namedSite("publisher.example", body);
        discover(false, 0);
        when(clock.instant()).thenReturn(OBSERVED.plus(Duration.ofDays(23)));
        when(pages.fetch(careers)).thenAnswer(call -> {
            assertFalse(TransactionSynchronizationManager.isActualTransactionActive());
            jdbc.update("UPDATE verified_source_registry SET active=false");
            return html(careers, body);
        });
        discover(false, 0);
        assertEquals(1, count("verified_source_registry WHERE NOT active AND verified_at=?",
                java.sql.Timestamp.from(OBSERVED)));
    }

    @Test
    void changedBoardOnRenewalStopsPollingAndDoesNotActivateReplacement() throws Exception {
        storeNamedPosting("https://publisher.example/apply");
        namedSite("publisher.example", "<a href='https://jobs.lever.co/original'>Jobs</a>");
        discover(false, 0);
        when(clock.instant()).thenReturn(OBSERVED.plus(Duration.ofDays(23)));
        String careers = "https://publisher.example/careers";
        when(pages.fetch(careers)).thenReturn(html(careers, "<a href='https://jobs.lever.co/other'>Jobs</a>"));
        discover(false, 0);
        assertEquals(1, count("verified_source_registry WHERE NOT active AND status='MANUAL_REVIEW' AND source_id='original'"));
        assertEquals(0, count("verified_source_registry WHERE source_id='other'"));
    }

    @Test
    void unrelatedForbiddenSearchHostDoesNotMaskConfirmedEmployer() throws Exception {
        storeNamedPosting(null);
        searchHosts("unrelated.example", "publisher.example");
        when(pages.fetch("https://unrelated.example/")).thenThrow(
                new VerificationFetchException("HTTP_PERMANENT", 1, 403, 0));
        namedSite("publisher.example", "<a href='https://jobs.lever.co/exampleboard'>Jobs</a>");
        discover(true, 4);
        var order = org.mockito.Mockito.inOrder(pages);
        order.verify(pages).fetch("https://unrelated.example/");
        order.verify(pages).fetch("https://publisher.example/");
        assertEquals(1, count("verified_source_registry WHERE active AND employer_domain='publisher.example'"));
        assertEquals(1, count("vacancy_employer_leads WHERE status='VERIFIED'"));
    }

    @Test
    void boardHintWaitsForBudgetAndRequiresIndependentNamedSite() throws Exception {
        String board = "https://jobs.lever.co/exampleboard/synthetic-role";
        storeNamedPosting(board);
        discover(true, 12);
        assertEquals(1, count("vacancy_employer_leads WHERE status='WAITING_FOR_SEARCH' AND attempts=0"));
        org.mockito.Mockito.verifyNoInteractions(gateway);
        jdbc.update("UPDATE vacancy_employer_leads SET due_at=now()");
        namedSite("publisher.example", "<a href='" + board + "'>Java Engineer</a>");
        searchHosts("publisher.example");
        discover(true, 11);
        assertEquals(1, count("verified_source_registry WHERE platform='LEVER' AND source_id='exampleboard' AND active"));
        assertEquals(1, count("search_monthly_budget WHERE reserved_attempts=1"));
        assertEquals(1, count("vacancy_employer_leads WHERE status='VERIFIED' AND attempts=1"));
    }

    @Test
    void twoSelfIdentifiedEmployersRequireReviewWithoutActivatingEither() throws Exception {
        storeNamedPosting(null);
        namedSite("first.example", "<a href='https://jobs.lever.co/first'>Jobs</a>");
        namedSite("second.example", "<a href='https://jobs.lever.co/second'>Jobs</a>");
        searchHosts("first.example", "second.example");
        discover(true, 4);
        assertEquals(1, count("vacancy_employer_leads WHERE status='MANUAL_REVIEW' AND reason='CONFLICTING_EMPLOYER_EVIDENCE'"));
        assertEquals(0, count("verified_source_registry"));
        assertEquals(1, count("vacancies"));
    }

    @Test
    void transientFailureBacksOffAndUnsupportedCareersPageRemainsInspectable() throws Exception {
        storeNamedPosting("https://publisher.example/apply");
        String careers = "https://publisher.example/careers";
        namedSite("publisher.example", "<p>Send an application by post.</p>");
        when(pages.fetch(careers)).thenThrow(new VerificationFetchException(
                "HTTP_SERVER_ERROR", 1, 503, 0)).thenReturn(html(careers, "<p>Send an application by post.</p>"));
        discover(false, 0);
        discover(false, 0);
        assertEquals(1, count("vacancy_employer_leads WHERE status='RETRYABLE_FAILURE' AND attempts=1 AND reason='HTTP_SERVER_ERROR'"));
        jdbc.update("UPDATE vacancy_employer_leads SET due_at=now()");
        discover(false, 0);
        assertEquals(1, count("vacancy_employer_leads WHERE status='MANUAL_REVIEW' AND attempts=2"
                + " AND reason='NO_SUPPORTED_LINK' AND official_page_url=?", careers));
        assertEquals(0, count("verified_source_registry"));
        assertEquals(1, count("vacancies"));
    }

    @Test
    void unconfirmedWebsiteHintFallsBackToSearchForTheSameLead() throws Exception {
        storeNamedPosting("https://unrelated.example/apply");
        when(pages.fetch("https://unrelated.example/")).thenReturn(html(
                "https://unrelated.example/", "<title>Unrelated</title><a href='/careers'>Careers</a>"));
        discover(false, 0);
        assertEquals(1, count("vacancy_employer_leads WHERE status='WAITING_FOR_SEARCH'"
                + " AND reason='SITE_HINT_UNCONFIRMED' AND needs_search AND attempts=0"));
        verify(pages, org.mockito.Mockito.never()).fetch("https://unrelated.example/careers");
        org.mockito.Mockito.verifyNoInteractions(gateway);

        jdbc.update("UPDATE vacancy_employer_leads SET due_at=now()");
        searchHosts("linkedin.com", "publisher.example");
        when(pages.fetch("https://publisher.example/")).thenReturn(html("https://publisher.example/",
                "<title>Example</title><a href='https://jobs.lever.co/exampleboard'>Careers</a>"));
        discover(true, 4);
        assertEquals(1, count("vacancy_employer_leads WHERE status='VERIFIED' AND attempts=1"));
        assertEquals(1, count("verified_source_registry WHERE active AND official_page_url='https://publisher.example/'"));
        verify(pages, org.mockito.Mockito.never()).fetch("https://linkedin.com/");
    }

    @Test
    void exhaustedMonthlyBudgetLeavesEmployerWaitingWithoutProviderRequest() throws Exception {
        storeNamedPosting(null);
        searchHosts("publisher.example");
        jdbc.update("INSERT INTO search_monthly_budget(period_start,reserved_attempts) VALUES (DATE '2026-11-01',120)");
        discover(true, 4);
        assertEquals(1, count("vacancy_employer_leads WHERE status='WAITING_FOR_SEARCH'"
                + " AND reason='MONTHLY_SEARCH_LIMIT' AND attempts=0"));
        assertEquals(0, count("search_pilot_attempts"));
        org.mockito.Mockito.verifyNoInteractions(gateway, pages);
    }

    @Test
    void failedEmployerSearchIsChargedOnceAndRetryRemainsDeferred() throws Exception {
        storeNamedPosting(null);
        when(clock.withZone(java.time.ZoneOffset.UTC)).thenReturn(Clock.fixed(OBSERVED, java.time.ZoneOffset.UTC));
        when(gateway.search(any())).thenThrow(new SearchFailureException(SearchFailureException.Kind.TRANSIENT, null, null));
        discover(true, 4);
        discover(true, 4);
        assertEquals(1, count("vacancy_employer_leads WHERE status='RETRYABLE_FAILURE'"
                + " AND reason='EMPLOYER_SEARCH_FAILED' AND attempts=1"));
        assertEquals(1, count("search_monthly_budget WHERE reserved_attempts=1"));
        verify(gateway, times(1)).search(any());
        org.mockito.Mockito.verifyNoInteractions(pages);
    }

    @Test
    void conflictingPostingBoardHintsGoToReviewBeforeNetworkWork() throws Exception {
        var posting = new HashMap<>(job(POSTING_URL, "Software Engineer", "Develop Java backend services.", List.of()));
        posting.put("companyWebsite", "https://jobs.lever.co/first");
        posting.put("applicationLink", "https://jobs.lever.co/second");
        respond(page(posting), page(), page());
        assertEquals(1, intake.run().created());
        discover(true, 4);
        assertEquals(1, count("vacancy_employer_leads WHERE status='MANUAL_REVIEW'"
                + " AND reason='CONFLICTING_BOARD_HINTS'"));
        org.mockito.Mockito.verifyNoInteractions(gateway, pages);
    }

    @Test
    void conflictingCareersEvidenceOverridesAnEarlierConfirmedHost() throws Exception {
        storeNamedPosting(null);
        searchHosts("first.example", "second.example");
        namedSite("first.example", "<a href='https://jobs.lever.co/first'>Jobs</a>");
        namedSite("second.example", "<a href='https://jobs.lever.co/second'>Jobs</a>"
                + "<a href='https://jobs.ashbyhq.com/second'>Other jobs</a>");
        discover(true, 4);
        assertEquals(1, count("vacancy_employer_leads WHERE status='MANUAL_REVIEW' AND reason='MIXED_PLATFORM_LINKS'"));
        assertEquals(0, count("verified_source_registry"));
    }

    @Test
    void matchingCareersRedirectRefreshesTheVerifiedBoard() throws Exception {
        storeNamedPosting("https://publisher.example/apply");
        String careers = "https://publisher.example/careers";
        URI board = URI.create("https://jobs.lever.co/exampleboard");
        namedSite("publisher.example", "");
        when(pages.fetch(careers)).thenReturn(new SafeHtmlFetcher.FetchResult(URI.create(careers), board, null, 1, 302, 1));
        discover(false, 0);

        Instant renewedAt = OBSERVED.plus(Duration.ofDays(24));
        when(clock.instant()).thenReturn(renewedAt);
        discover(false, 0);
        assertEquals(1, count("verified_source_registry WHERE active AND verified_at=?",
                java.sql.Timestamp.from(renewedAt)));
        verify(pages, times(2)).fetch(careers);
        verify(pages, times(1)).fetch("https://publisher.example/");
    }

    @Test
    void renewalWithMixedPlatformsRequiresReviewEvenWhenTheOriginalBoardIsPresent() throws Exception {
        storeNamedPosting("https://publisher.example/apply");
        String careers = "https://publisher.example/careers";
        String original = "<a href='https://jobs.lever.co/exampleboard'>Jobs</a>";
        namedSite("publisher.example", original);
        discover(false, 0);

        when(clock.instant()).thenReturn(OBSERVED.plus(Duration.ofDays(24)));
        when(pages.fetch(careers)).thenReturn(html(careers,
                original + "<a href='https://jobs.ashbyhq.com/exampleboard'>Other jobs</a>"));
        discover(false, 0);
        assertEquals(1, count("verified_source_registry WHERE NOT active AND status='MANUAL_REVIEW'"));
        assertEquals(1, count("source_verification_attempts WHERE origin='automatic-board-renewal'"
                + " AND reason='MIXED_PLATFORM_LINKS'"));
    }

    private void discover(boolean searchEnabled, int previousAttempts) {
        monitoring.runUntil(clock.instant().plusSeconds(180), new DiscoveryBatchDTO(searchEnabled, 0, previousAttempts,
                0, 0, 0, 0, 0, 0, false));
    }

    private void storeNamedPosting(String application) throws Exception {
        var posting = new HashMap<>(job(POSTING_URL, "Software Engineer", "Develop Java backend services.", List.of()));
        if (application != null) {
            posting.put("applicationLink", application);
        }
        respond(page(posting), page(), page());
        assertEquals(1, intake.run().created());
    }

    private void searchHosts(String... hosts) throws Exception {
        when(clock.withZone(java.time.ZoneOffset.UTC)).thenReturn(Clock.fixed(OBSERVED, java.time.ZoneOffset.UTC));
        when(gateway.search(any())).thenAnswer(call -> {
            assertFalse(TransactionSynchronizationManager.isActualTransactionActive());
            com.alexs.jobagent.source.dto.SearchQueryDTO query = call.getArgument(0);
            assertTrue(query.query().contains("Example"));
            var urls = java.util.Arrays.stream(hosts).map(h -> new SearchResultDTO("https://" + h,
                    "Unverified", null, 1)).toList();
            return new SearchResponseDTO(urls, "synthetic-request", 1);
        });
    }

    private void namedSite(String host, String careersHtml) throws Exception {
        String home = "https://" + host + "/";
        when(pages.fetch(home)).thenReturn(html(home, "<meta property='og:site_name' content='Example'>"
                + "<a href='/careers'>Careers</a>"));
        when(pages.fetch(home + "careers")).thenReturn(html(home + "careers", careersHtml));
    }

    private static SafeHtmlFetcher.FetchResult html(String url, String body) {
        return new SafeHtmlFetcher.FetchResult(URI.create(url), null, body, 1, 200, 0);
    }

    private void respond(BoundedSourceHttpTransport.Response de, BoundedSourceHttpTransport.Response at,
                         BoundedSourceHttpTransport.Response worldwide) throws Exception {
        doAnswer(call -> {
            assertFalse(TransactionSynchronizationManager.isActualTransactionActive());
            URI uri = call.getArgument(0);
            if (uri.getRawQuery().contains("country=DE")) {
                return de;
            }
            return uri.getRawQuery().contains("country=AT") ? at : worldwide;
        }).when(transport).get(any(URI.class), any(Duration.class));
    }

    private static Map<String, Object> job(String url, String title, String description, List<String> locations) {
        return Map.of("guid", url, "title", title, "description", description, "companyName", "Example",
                "locationRestrictions", locations, "timezoneRestrictions", List.of());
    }

    @SafeVarargs
    private final BoundedSourceHttpTransport.Response page(Map<String, Object>... jobs) {
        return new BoundedSourceHttpTransport.Response(200, json.writeValueAsString(Map.of("jobs", List.of(jobs)))
                .getBytes(StandardCharsets.UTF_8), Map.of());
    }

    private int count(String table, Object... args) {
        return jdbc.queryForObject("SELECT count(*) FROM " + table, Integer.class, args);
    }
}
