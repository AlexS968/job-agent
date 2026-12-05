package com.alexs.jobagent.source.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;

/** Cached facts belong to the immutable source snapshot, not to an account or evaluation. */
@Service
public class HimalayasFactsService {
    private static final Logger LOGGER = LoggerFactory.getLogger(HimalayasFactsService.class);
    private final JdbcTemplate jdbc;
    private final HimalayasFactsExtractor extractor;
    private final TransactionTemplate isolatedWrite;

    public HimalayasFactsService(JdbcTemplate jdbc, HimalayasFactsExtractor extractor,
                                PlatformTransactionManager transactions) {
        this.jdbc = jdbc;
        this.extractor = extractor;
        isolatedWrite = new TransactionTemplate(transactions);
        // A savepoint uses the same connection and can see the new uncommitted source row.
        // REQUIRES_NEW would not see that FK target. Template rollback happens before catch.
        isolatedWrite.setPropagationBehavior(TransactionDefinition.PROPAGATION_NESTED);
    }

    public boolean store(long sourceId, String raw) {
        final String facts;
        try {
            facts = extractor.extract(raw);
        } catch (RuntimeException failure) {
            LOGGER.warn("HIMALAYAS_FACTS_EXTRACTION_FAILED");
            return false;
        }
        try {
            isolatedWrite.executeWithoutResult(status -> jdbc.update(
                    "INSERT INTO public.source_item_facts(source_item_id, facts) VALUES (?, ?::jsonb) "
                    + "ON CONFLICT (source_item_id) DO UPDATE SET facts=EXCLUDED.facts "
                    + "WHERE source_item_facts.facts IS DISTINCT FROM EXCLUDED.facts", sourceId, facts));
            return true;
        } catch (DataAccessException failure) {
            LOGGER.warn("HIMALAYAS_FACTS_STORE_FAILED");
            return false;
        }
    }

    @Transactional
    public BackfillResultDTO backfill(long after, int limit) {
        if (after < 0 || limit < 1 || limit > 500) throw new IllegalArgumentException("Invalid facts backfill range");
        var rows = jdbc.query("SELECT id,raw_payload::text FROM public.source_items WHERE source_namespace='himalayas' "
                + "AND input_version='himalayas-search-v1' AND id>? ORDER BY id LIMIT ?",
                (rs, n) -> new SourceRow(rs.getLong(1), rs.getString(2)), after, limit);
        int failed = 0;
        for (var row : rows) if (!store(row.id(), row.raw())) failed++;
        return new BackfillResultDTO(rows.size(), rows.isEmpty() ? after : rows.getLast().id(), failed);
    }

    public record BackfillResultDTO(int examined, long lastSourceItemId, int failed) { }
    private record SourceRow(long id, String raw) { }
}
