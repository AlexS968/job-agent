package com.alexs.jobagent.skills.repository;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/** Only the two additive application EXECUTEs; no direct digest-table writes. */
@Repository
public class SkillsDigestRepository {
    private final JdbcTemplate jdbc;
    public SkillsDigestRepository(JdbcTemplate jdbc) {this.jdbc=jdbc;}
    public String next() {return jdbc.queryForObject("SELECT public.skills_digest_next()::text",String.class);}
    public void queued(String id,String token,String outcome) {
        jdbc.queryForObject("SELECT public.skills_digest_queued(?::uuid,?::uuid,?)::text",String.class,id,token,outcome);
    }
}
