package com.alexs.jobagent.source.repository;

import com.alexs.jobagent.source.entity.SourceItemEntity;
import java.sql.Timestamp;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class SourceObservationRepository {
    private final JdbcTemplate jdbc;

    public SourceObservationRepository(JdbcTemplate jdbc) { this.jdbc = jdbc; }

    public void append(SourceItemEntity snapshot, String facts) {
        jdbc.update("INSERT INTO source_observation_facts(source_item_id, observed_at, facts) "
                + "SELECT id, ?, ?::jsonb FROM source_items WHERE source_namespace=? AND source_item_id=? "
                + "ON CONFLICT(source_item_id, observed_at) DO NOTHING", Timestamp.from(snapshot.fetchedAt()), facts,
                snapshot.sourceNamespace(), snapshot.sourceItemId());
    }
}
