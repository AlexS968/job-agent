package com.alexs.jobagent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.alexs.jobagent.source.entity.SourceItemEntity;
import com.alexs.jobagent.source.repository.SourceItemRepository;
import com.alexs.jobagent.source.service.SourceObservationService;
import java.time.Instant;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionCallback;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.postgresql.PostgreSQLContainer;

@SpringBootTest
class SourceObservationIT {
    private static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17.11-alpine")
            .withDatabaseName("dates_test").withUsername("test_user").withPassword("synthetic_test_secret_123");
    static { POSTGRES.start(); }
    @DynamicPropertySource static void database(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url",POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username",POSTGRES::getUsername);
        registry.add("spring.datasource.password",POSTGRES::getPassword);
    }
    @Autowired JdbcTemplate jdbc;
    @Autowired SourceItemRepository sources;
    @Autowired SourceObservationService observations;
    @Autowired PlatformTransactionManager manager;

    @BeforeEach void clean() {
        jdbc.execute("TRUNCATE vacancies,source_items,employers RESTART IDENTITY CASCADE");
    }

    private SourceItemEntity snapshot(String identity, String version, String payload, String at) {
        return new SourceItemEntity("synthetic-dates",identity,"himalayas","posting",
                "https://example.test/job",Instant.parse(at),payload,version,"v1","a".repeat(64));
    }
    private long persistObservation(SourceItemEntity source) {
        return new TransactionTemplate(manager).execute(status -> {
            long id = sources.insertOrFindObservedSnapshot(source,null,"a".repeat(64));
            observations.recordObservation(source); return id;
        });
    }
    private void link(long id) {
        jdbc.execute("INSERT INTO employers(source_namespace,external_id,name) VALUES('synthetic','one','Synthetic employer')");
        jdbc.execute("INSERT INTO vacancies(employer_id,source_namespace,listing_id,title,content_digest) VALUES(1,'himalayas','posting','Java Engineer',repeat('a',64))");
        jdbc.update("INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1,?)",id);
    }
    private String fact(String expression) {
        return jdbc.queryForObject("SELECT "+expression+" FROM vacancy_date_facts WHERE vacancy_id=1",String.class);
    }

    @Test void replayAndWeakerObservationPreserveFirstStorageAndPublication() {
        var first = snapshot("one","himalayas-search-v1","{\"pubDate\":1795867200}","2026-11-29T12:00:00Z");
        long id=persistObservation(first); link(id);
        String stored=fact("facts->>'firstStoredAt'");
        persistObservation(first);
        assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM source_observation_facts",Integer.class));
        var teaser=snapshot("two","linkedin-alert-v1","{}","2026-11-30T12:00:00Z");
        long second=persistObservation(teaser); jdbc.update("INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1,?)",second);
        assertEquals(stored,fact("facts->>'firstStoredAt'"));
        assertEquals("TIMESTAMP",fact("facts->'publication'->>'kind'"));
        assertEquals(Long.toString(id),fact("facts->'publication'->>'sourceItemId'"));
    }

    @Test void repeatedAndUnusableClaimsCannotEvictPublicationButARealConflictRemains() {
        var first=snapshot("one","himalayas-search-v1","{\"pubDate\":1795867200}","2026-11-29T12:00:00Z");
        link(persistObservation(first)); String stored=fact("facts->>'firstStoredAt'");
        String evidence=fact("facts->'publication'");
        for (int index=1; index<=60; index++) {
            persistObservation(snapshot("one","himalayas-search-v1","{\"pubDate\":1795867200}",
                    first.fetchedAt().plusSeconds(index).toString()));
        }
        assertEquals(61,jdbc.queryForObject("SELECT count(*) FROM source_observation_facts",Integer.class));
        assertEquals("TIMESTAMP",fact("facts->'publication'->>'kind'"));
        assertEquals("false",fact("facts->>'evidenceLimitReached'"));
        assertEquals(evidence,fact("facts->'publication'"));
        for (int index=1; index<=60; index++) {
            long source=persistObservation(snapshot("weak-"+index,"linkedin-posting-content-v1","{\"postedDate\":\"malformed\"}",
                    first.fetchedAt().plusSeconds(100+index).toString()));
            jdbc.update("INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1,?)",source);
        }
        assertEquals("TIMESTAMP",fact("facts->'publication'->>'kind'"));
        assertEquals(evidence,fact("facts->'publication'"));
        assertEquals(stored,fact("facts->>'firstStoredAt'"));
        assertEquals("false",fact("facts->>'evidenceLimitReached'"));
        String day=fact("facts->'publication'->>'day'");
        for (int index=1; index<=60; index++) {
            long source=persistObservation(snapshot("weak-date","linkedin-posting-content-v1","{\"postedDate\":\""+day+"\"}",
                    first.fetchedAt().plusSeconds(200+index).toString()));
            jdbc.update("INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1,?) ON CONFLICT DO NOTHING",source);
        }
        assertEquals(evidence,fact("facts->'publication'"));
        assertEquals("false",fact("facts->>'evidenceLimitReached'"));
        long changed=persistObservation(snapshot("conflict","himalayas-search-v1","{\"pubDate\":1795953600}","2026-12-01T12:00:00Z"));
        jdbc.update("INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1,?)",changed);
        assertEquals("UNKNOWN",fact("facts->'publication'->>'kind'"));
        assertEquals("true",fact("facts->>'publicationDisagreement'"));
        assertEquals(stored,fact("facts->>'firstStoredAt'"));
        for (int index=1; index<=51; index++) {
            long source=persistObservation(snapshot("distinct-"+index,"himalayas-search-v1","{\"pubDate\":"+(1795867200L+index*86400L)+"}",
                    first.fetchedAt().plusSeconds(400+index).toString()));
            jdbc.update("INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1,?)",source);
        }
        assertEquals("true",fact("facts->>'evidenceLimitReached'"));
        assertEquals("UNKNOWN",fact("facts->'publication'->>'kind'"));
        assertEquals(3,jdbc.queryForObject("SELECT jsonb_array_length(facts->'publicationEvidence') FROM vacancy_date_facts WHERE vacancy_id=1",Integer.class));
    }

    @Test void pairedProviderClaimsRetainApproximatePublicationUnlessTheyActuallyConflict() {
        long source=persistObservation(snapshot("one","linkedin-posting-content-v1", """
                {"postedDate":"2026-11-27T12:00:00Z","postedRelative":"2 days ago",
                 "providerTimestamp":"2026-11-29T12:00:00Z"}
                """, "2026-11-29T12:00:00Z"));
        link(source);
        assertEquals("TIMESTAMP",fact("facts->'publication'->>'kind'"));
        assertEquals("PROVIDER_APPROXIMATE",fact("facts->'publication'->>'precision'"));
        assertEquals("COMPATIBLE",fact("facts->'publication'->>'comparisonStatus'"));
        long conflict=persistObservation(snapshot("two","linkedin-posting-content-v1", """
                {"postedDate":"2026-11-27T12:00:00Z","postedRelative":"8 days ago",
                 "providerTimestamp":"2026-11-29T12:00:00Z"}
                """, "2026-11-29T12:01:00Z"));
        jdbc.update("INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1,?)",conflict);
        assertEquals("UNKNOWN",fact("facts->'publication'->>'kind'"));
        assertEquals("true",fact("facts->>'publicationDisagreement'"));
    }

    @Test void metadataRollsBackWithSourceAndRequiresTheIngestionTransaction() {
        var source=snapshot("one","lever-postings-v1","{}","2026-11-29T12:00:00Z");
        assertThrows(IllegalStateException.class,()->observations.recordObservation(source));
        var transaction = new TransactionTemplate(manager);
        TransactionCallback<Void> failingWork = status -> {
            sources.insertOrFindObservedSnapshot(source,null,"a".repeat(64)); observations.recordObservation(source);
            throw new IllegalArgumentException("synthetic rollback");
        };
        assertThrows(IllegalArgumentException.class,()->transaction.execute(failingWork));
        assertEquals(0,jdbc.queryForObject("SELECT count(*) FROM source_items",Integer.class));
        assertEquals(0,jdbc.queryForObject("SELECT count(*) FROM source_observation_facts",Integer.class));
    }

    @Test void successfulRepeatAdvancesOnlyTheAvailabilityCheckNotFirstStorage() {
        var first=snapshot("one","lever-postings-v1","{}","2026-11-29T12:00:00Z");
        link(persistObservation(first)); String stored=fact("facts->>'firstStoredAt'");
        persistObservation(snapshot("one","lever-postings-v1","{}","2026-11-30T12:00:00Z"));
        assertEquals(stored,fact("facts->>'firstStoredAt'"));
        assertEquals("OPEN",fact("facts->'availability'->>'status'"));
        assertEquals(Instant.parse("2026-11-30T12:00:00Z"),Instant.parse(fact("facts->'availability'->>'checkedAt'")));
        // A failed HTTP attempt never enters this source transaction; no check is appended.
        assertEquals(2,jdbc.queryForObject("SELECT count(*) FROM source_observation_facts",Integer.class));
    }
}
