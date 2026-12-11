package com.alexs.jobagent.skills.repository;

import com.alexs.jobagent.skills.dto.SkillWorkDTO;
import com.alexs.jobagent.evaluation.requirements.service.RequirementsPolicy;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class SkillEvidenceRepository {
    private final JdbcTemplate jdbc;
    public SkillEvidenceRepository(JdbcTemplate jdbc) { this.jdbc=jdbc; }
    public String eligibleRevision(long source) {
        return jdbc.query("SELECT s.content_digest FROM source_items s CROSS JOIN skills_config c WHERE c.singleton AND s.id=? AND s.id>c.source_ceiling "
            + "AND(s.source_namespace='himalayas' OR s.source_namespace LIKE 'greenhouse:%' OR s.source_namespace LIKE 'lever:%' "
            + "OR(s.source_namespace='linkedin:brightdata' AND s.input_version IN('linkedin-posting-content-v1','linkedin-posting-content-v2')))",
            rs->rs.next()?rs.getString(1):null,source);
    }
    public void capture(long source,String revision,String text,String digest,String state,String extractor) {
        jdbc.update("INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version) "
            + "VALUES(?,?,?,?,?,?) ON CONFLICT(source_id) DO NOTHING",source,revision,text,digest,state,extractor);
        if(state.equals("FAILED"))jdbc.update("UPDATE skill_public_requirements SET error_category='CAPTURE_INPUT_UNAVAILABLE' WHERE source_id=? AND status='FAILED' AND source_text IS NULL",source);
        var matches=jdbc.queryForObject("SELECT source_revision=? AND source_digest IS NOT DISTINCT FROM ? AND extractor_version=? "
            + "FROM skill_public_requirements WHERE source_id=?",Boolean.class,revision,digest,extractor,source);
        if(!Boolean.TRUE.equals(matches)) throw new IllegalStateException("SKILLS_CAPTURE_IDENTITY_CONFLICT");
    }
    public SkillWorkDTO next(long after,String dictionary,String strength,String constraints) {
        return jdbc.query("SELECT source_id,source_revision,source_text,document::text FROM skill_public_requirements "
            + "WHERE source_id>? AND source_text IS NOT NULL AND extractor_version=? AND (document IS NULL OR document->>'extractionVersion'=?) AND (status IN('PENDING','FAILED') OR(status='READY' AND (derived_dictionary IS DISTINCT FROM ? "
            + "OR derived_strength IS DISTINCT FROM ? OR derived_constraints IS DISTINCT FROM ?))) ORDER BY source_id LIMIT 1 FOR UPDATE SKIP LOCKED",
            rs->rs.next()?new SkillWorkDTO(rs.getLong(1),rs.getString(2),rs.getString(3),rs.getString(4)):null,after,RequirementsPolicy.CAPTURE,RequirementsPolicy.SCANNER,dictionary,strength,constraints);
    }
    public void ready(long source,String document,String dictionary,String strength,String constraints) {
        jdbc.update("UPDATE skill_public_requirements SET document=coalesce(document,?::jsonb),status='READY',error_category=NULL,derived_dictionary=?,derived_strength=?,derived_constraints=? WHERE source_id=?",
            document,dictionary,strength,constraints,source);
    }
    public void failed(long source) { jdbc.update("UPDATE skill_public_requirements SET status='FAILED',error_category='INTERPRETATION_FAILED' WHERE source_id=? AND status<>'READY'",source); }
    public void clearFacts(long source) { jdbc.update("DELETE FROM skill_public_facts WHERE source_id=?",source); }
    public void fact(long source,String skill,String dictionary,String strengthVersion,String constraints,String strength,String role,String evidence) {
        jdbc.update("INSERT INTO skill_public_facts(source_id,skill_id,dictionary_version,strength_version,constraint_version,strength,role,evidence) VALUES(?,?::uuid,?,?,?,?,?,?::jsonb)",
            source,skill,dictionary,strengthVersion,constraints,strength,role,evidence);
    }
    public boolean captured(long source) { return Boolean.TRUE.equals(jdbc.queryForObject("SELECT EXISTS(SELECT FROM skill_public_requirements WHERE source_id=?)",Boolean.class,source)); }
    public String configuredDictionary() { return jdbc.queryForObject("SELECT dictionary_version FROM skills_config WHERE singleton",String.class); }
}
