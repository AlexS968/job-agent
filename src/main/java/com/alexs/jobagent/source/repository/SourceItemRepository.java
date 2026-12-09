package com.alexs.jobagent.source.repository;

import com.alexs.jobagent.source.entity.SourceItemEntity;
import com.alexs.jobagent.source.dto.SourceEvidenceDTO;
import java.sql.Timestamp;
import java.time.Instant;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class SourceItemRepository {
    private final JdbcTemplate jdbc;

    public SourceItemRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public Long insertIfAbsent(SourceItemEntity item) {
        return jdbc.query("INSERT INTO source_items(source_namespace, source_item_id, listing_namespace, listing_id, "
                        + "original_url, fetched_at, raw_payload, input_version, normalization_version, input_digest) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?::jsonb, ?, ?, ?) ON CONFLICT (source_namespace, source_item_id) "
                        + "DO NOTHING RETURNING id",
                ps -> {
                    ps.setString(1, item.sourceNamespace());
                    ps.setString(2, item.sourceItemId());
                    ps.setString(3, item.listingNamespace());
                    ps.setString(4, item.listingId());
                    ps.setString(5, item.originalUrl());
                    ps.setTimestamp(6, java.sql.Timestamp.from(item.fetchedAt()));
                    ps.setString(7, item.rawPayload());
                    ps.setString(8, item.inputVersion());
                    ps.setString(9, item.normalizationVersion());
                    ps.setString(10, item.inputDigest());
                }, rs -> rs.next() ? rs.getLong(1) : null);
    }

    public String digest(String namespace, String itemId) {
        return jdbc.queryForObject("SELECT input_digest FROM source_items WHERE source_namespace = ? AND source_item_id = ?",
                String.class, namespace, itemId);
    }

    public Long insertLiveSnapshot(SourceItemEntity item, Instant updatedAt, String contentDigest) {
        return jdbc.query("INSERT INTO source_items(source_namespace, source_item_id, listing_namespace, listing_id, "
                        + "original_url, fetched_at, raw_payload, input_version, normalization_version, "
                        + "input_digest, source_updated_at, content_digest) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?) "
                        + "ON CONFLICT (source_namespace, source_item_id) DO NOTHING RETURNING id",
                ps -> {
                    ps.setString(1, item.sourceNamespace());
                    ps.setString(2, item.sourceItemId());
                    ps.setString(3, item.listingNamespace());
                    ps.setString(4, item.listingId());
                    ps.setString(5, item.originalUrl());
                    ps.setTimestamp(6, Timestamp.from(item.fetchedAt()));
                    ps.setString(7, item.rawPayload());
                    ps.setString(8, item.inputVersion());
                    ps.setString(9, item.normalizationVersion());
                    ps.setString(10, item.inputDigest());
                    ps.setTimestamp(11, updatedAt == null ? null : Timestamp.from(updatedAt));
                    ps.setString(12, contentDigest);
                }, rs -> rs.next() ? rs.getLong(1) : null);
    }

    public String liveDigest(String namespace, String itemId) {
        return jdbc.queryForObject("SELECT content_digest FROM source_items "
                + "WHERE source_namespace = ? AND source_item_id = ?", String.class, namespace, itemId);
    }

    public long insertOrFindObservedSnapshot(SourceItemEntity item, String applyUrl, String contentDigest) {
        Long inserted = jdbc.query("INSERT INTO source_items(source_namespace, source_item_id, listing_namespace, "
                        + "listing_id, original_url, apply_url, fetched_at, raw_payload, input_version, "
                        + "normalization_version, input_digest, content_digest) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?) "
                        + "ON CONFLICT (source_namespace, source_item_id) DO NOTHING RETURNING id",
                ps -> {
                    ps.setString(1, item.sourceNamespace());
                    ps.setString(2, item.sourceItemId());
                    ps.setString(3, item.listingNamespace());
                    ps.setString(4, item.listingId());
                    ps.setString(5, item.originalUrl());
                    ps.setString(6, applyUrl);
                    ps.setTimestamp(7, Timestamp.from(item.fetchedAt()));
                    ps.setString(8, item.rawPayload());
                    ps.setString(9, item.inputVersion());
                    ps.setString(10, item.normalizationVersion());
                    ps.setString(11, item.inputDigest());
                    ps.setString(12, contentDigest);
                }, rs -> rs.next() ? rs.getLong(1) : null);
        if (inserted != null) {
            return inserted;
        }
        return jdbc.queryForObject("SELECT id FROM source_items WHERE source_namespace = ? AND source_item_id = ? "
                        + "AND content_digest = ?", Long.class,
                item.sourceNamespace(), item.sourceItemId(), contentDigest);
    }

    public SourceEvidenceDTO latestForVacancy(long vacancyId) {
        return jdbc.query("SELECT si.id, si.original_url, si.raw_payload::text, si.input_version, "
                        + "si.normalization_version, card.source_item_id, card.location, facts.facts::text FROM source_items si "
                        + "LEFT JOIN source_item_facts facts ON facts.source_item_id=si.id "
                        + "JOIN vacancy_sources vs ON vs.source_item_id = si.id "
                        + "JOIN vacancies v ON v.id = vs.vacancy_id "
                        + "LEFT JOIN LATERAL (SELECT c.source_item_id, coalesce(c.advertised_location, c.direction_evidence) AS location "
                        + "FROM gmail_alert_cards c JOIN source_items observation ON observation.id = c.source_item_id "
                        + "WHERE c.vacancy_id = v.id AND observation.listing_namespace = 'linkedin' "
                        + "AND observation.listing_id = si.listing_id AND c.linkedin_job_id = si.listing_id "
                        + "AND ((si.input_version = 'linkedin-alert-v1' AND c.source_item_id = si.id) "
                        + "OR (si.input_version IN ('linkedin-posting-content-v1','linkedin-posting-content-v2') AND observation.fetched_at <= si.fetched_at)) "
                        + "ORDER BY observation.fetched_at DESC, observation.id DESC LIMIT 1) card ON TRUE "
                        + "WHERE vs.vacancy_id = ? AND si.content_digest IS NOT DISTINCT FROM v.content_digest "
                        + "ORDER BY si.id DESC LIMIT 1",
                rs -> rs.next() ? new SourceEvidenceDTO(rs.getLong(1), rs.getString(2), rs.getString(3),
                        rs.getString(4), rs.getString(5), rs.getObject(6, Long.class), rs.getString(7), rs.getString(8)) : null, vacancyId);
    }
    public String acquiredApplicationUrl(long sourceId) {
        return jdbc.query("SELECT application_url FROM linkedin_enrichment_evidence WHERE source_item_id = ?",
                rs -> rs.next() ? rs.getString(1) : null, sourceId);
    }

}
