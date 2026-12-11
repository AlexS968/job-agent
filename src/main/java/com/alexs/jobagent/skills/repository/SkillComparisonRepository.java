package com.alexs.jobagent.skills.repository;

import com.alexs.jobagent.skills.dto.SkillComparisonWorkDTO;
import com.alexs.jobagent.evaluation.requirements.service.RequirementsPolicy;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.CapabilityDTO;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.Level;
import com.alexs.jobagent.evaluation.requirements.model.SkillId;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import tools.jackson.databind.json.JsonMapper;

@Repository
public class SkillComparisonRepository {
    private static final String ZERO="00000000-0000-0000-0000-000000000000";
    private final JdbcTemplate jdbc;
    private final JsonMapper json;
    public SkillComparisonRepository(JdbcTemplate jdbc,JsonMapper json) { this.jdbc=jdbc; this.json=json; }
    public List<String[]> scopes() {
        return jdbc.query("SELECT namespace,profile_id FROM skills_refresh_scopes() ORDER BY namespace,profile_id",
            (rs,n)->new String[]{rs.getString(1),rs.getString(2)});
    }
    public InventoryDTO inventory(String namespace) {
        String revision=jdbc.queryForObject("SELECT coalesce((SELECT revision::text FROM skill_inventory_heads WHERE namespace=?),?)",String.class,namespace,ZERO);
        var skills=new HashMap<SkillId,CapabilityDTO>();var remaps=new HashMap<SkillId,Set<SkillId>>();
        jdbc.query("SELECT c.skill_id::text,a.payload::text,to_json(a.remap_from)::text FROM skill_inventory_current c JOIN skill_assessments a ON a.id=c.assessment_id WHERE c.namespace=? ORDER BY c.skill_id",rs->{
            var id=SkillId.parse(rs.getString(1));var payload=json.readTree(rs.getString(2));
            skills.put(id,new CapabilityDTO(Level.valueOf(payload.path("level").asText()),payload.path("years").isNull()?null:payload.path("years").decimalValue(),
                optional(payload.path("version")),optional(payload.path("languageLevel")),payload.path("qualificationConfirmed").isNull()?null:payload.path("qualificationConfirmed").asBoolean()));
            var from=new HashSet<SkillId>();for(var old:json.readTree(rs.getString(3))) from.add(SkillId.parse(old.asText()));remaps.put(id,Set.copyOf(from));
        },namespace);
        return new InventoryDTO(revision,skills,remaps);
    }
    private static String optional(tools.jackson.databind.JsonNode node) { return node.isNull()?null:node.asText(); }
    public SkillComparisonWorkDTO next(String namespace,String profile,long after,String revision,String dictionary,String policy,String strength,String constraints) {
        return jdbc.query("SELECT w.source_id,w.source_revision,w.source_text,w.document::text FROM skill_public_requirements w "
            + "JOIN vacancy_evaluation_inputs i ON i.source_item_id=w.source_id LEFT JOIN skill_comparisons c ON c.namespace=? AND c.profile_id=? AND c.source_id=w.source_id "
            + "WHERE w.source_id>? AND w.extractor_version=? AND w.document->>'extractionVersion'=? AND w.status='READY' AND w.derived_dictionary=? AND w.derived_strength=? AND w.derived_constraints=? "
            + "AND(c.source_id IS NULL OR c.inventory_revision IS DISTINCT FROM ?::uuid OR c.dictionary_version<>? OR c.policy_version<>? OR c.strength_version<>? OR c.constraint_version<>?) "
            + "ORDER BY w.source_id LIMIT 1",rs->rs.next()?new SkillComparisonWorkDTO(namespace,profile,rs.getLong(1),rs.getString(2),rs.getString(3),rs.getString(4)):null,
            namespace,profile,after,RequirementsPolicy.CAPTURE,RequirementsPolicy.SCANNER,dictionary,strength,constraints,revision,dictionary,policy,strength,constraints);
    }
    /** The INSERT rechecks live authority, current source and the captured inventory revision. */
    public int save(SkillComparisonWorkDTO work,String revision,String dictionary,String policy,String strength,String constraints,String result) {
        return jdbc.update("INSERT INTO skill_comparisons(namespace,profile_id,source_id,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result) "
            + "SELECT ?,?,?,?::uuid,?,?,?,?,?::jsonb WHERE coalesce((SELECT revision::text FROM skill_inventory_heads WHERE namespace=?),?)=? "
            + "AND EXISTS(SELECT FROM skills_refresh_scopes() WHERE namespace=? AND profile_id=?) "
            + "AND EXISTS(SELECT FROM vacancy_evaluation_inputs WHERE source_item_id=?) "
            + "ON CONFLICT(namespace,profile_id,source_id) DO UPDATE SET inventory_revision=excluded.inventory_revision,dictionary_version=excluded.dictionary_version,policy_version=excluded.policy_version,"
            + "strength_version=excluded.strength_version,constraint_version=excluded.constraint_version,result=excluded.result,completed_at=statement_timestamp()",
            work.namespace(),work.profileId(),work.sourceId(),revision,dictionary,policy,strength,constraints,result,work.namespace(),ZERO,revision,work.namespace(),work.profileId(),work.sourceId());
    }
}
