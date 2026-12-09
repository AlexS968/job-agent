package com.alexs.jobagent.source.repository;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class LinkedInSalaryFactsRepository {
    private final JdbcTemplate jdbc;
    public LinkedInSalaryFactsRepository(JdbcTemplate jdbc) { this.jdbc=jdbc; }
    public void insert(long sourceId, String facts) {
        jdbc.update("INSERT INTO public.source_item_facts(source_item_id,facts) VALUES (?,?::jsonb) "
                + "ON CONFLICT(source_item_id) DO NOTHING",sourceId,facts);
    }
}
