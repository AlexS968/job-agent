package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons;
import com.alexs.jobagent.skills.scoring.ScoringRequirements;
import com.alexs.jobagent.skills.scoring.SkillMatchCalculator;
import com.alexs.jobagent.skills.service.SkillScoreRefresh;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Comparison uses the real v2 assessment semantics, with no writes to v2 calculations or ranking. */
@Component
public class AdvisoryComparison {
    private final SkillScoreRefresh scoring;
    private final JsonMapper json;
    public AdvisoryComparison(SkillScoreRefresh scoring,JsonMapper json){this.scoring=scoring;this.json=json;}

    Map<String,Object> project(AdvisoryRepository.Comparison item,SkillDictionary dictionary,Map<String,JsonNode> owner,Map<String,String> classifications,Map<String,AdvisoryRepository.Resolved> resolved) {
        var source=item.source();
        var decoded=json.readValue(item.document(),AdvisoryContract.Decoded.class);
        var context=new SourceDTO(Long.toString(source.sourceId()),source.revision(),source.text());
        var javaGroups=new ScoringRequirements(dictionary).extract(source.title(),source.text(),classifications).groups();
        var lexicons=new RequirementLexicons(dictionary);
        List<Map<String,Object>> rows=new ArrayList<>();
        java.time.LocalDate validThrough=null;
        for(var group:decoded.groups()) {
            List<Map<String,Object>> terms=new ArrayList<>();
            for(var leaf:group.terms()) {
                var parsed=new LeafDTO(Kind.valueOf(leaf.kind()),leaf.name(),leaf.evidence(),leaf.section(),leaf.strengthEvidence(),leaf.constraints(),true);
                var strength=lexicons.advisoryStrength(parsed,context);
                var resolution=java.util.Objects.requireNonNull(resolved.get(leaf.name()));
                String normalized=resolution.key(),id=resolution.id();
                var row=new LinkedHashMap<String,Object>();
                row.put("name",leaf.name());row.put("nameKey",normalized);row.put("kind",leaf.kind());row.put("evidence",leaf.evidence());
                row.put("constraints",leaf.constraints());row.put("strength",strength.strength());row.put("negated",strength.negated());row.put("skillId",id);
                var matches=javaGroups.stream().flatMap(g->g.alternatives().stream()).filter(t->t.id().equals(id)&&t.evidence().stream().anyMatch(e->e.start()<leaf.evidence().end()&&e.end()>leaf.evidence().start())).toList();
                JsonNode assessment=id==null?null:owner.get(id);
                var state=SkillMatchCalculator.State.UNKNOWN;
                if(!strength.negated()&&matches.size()==1&&assessment!=null) {
                    var match=matches.getFirst();
                    state=scoring.assessAdvisory(match,assessment).state();
                    row.put("target",match.target());row.put("floor",match.floor());
                    row.put("assessment",assessment.hasNonNull("level")?assessment.get("level"):assessment.get("fact"));
                    if(match.kind().equals("CERTIFICATION")&&assessment.path("fact").path("expiry").isString()) {
                        var expires=java.time.LocalDate.parse(assessment.path("fact").path("expiry").asString());
                        if(!expires.isBefore(java.time.LocalDate.now(java.time.ZoneOffset.UTC))&&(validThrough==null||expires.isBefore(validThrough)))validThrough=expires;
                    }
                }
                row.put("matchState",state);terms.add(row);
            }
            var strengths=terms.stream().map(t->t.get("strength").toString()).distinct().toList();
            String strength=strengths.size()==1?strengths.getFirst():"UNKNOWN";
            rows.add(Map.of("operator",group.operator(),"importance",strength,"alternatives",terms,"matchState",groupState(group.operator(),terms)));
        }
        int omitted=0;
        while(json.writeValueAsBytes(rows).length>140_000){rows.removeLast();omitted++;}
        var result=new LinkedHashMap<String,Object>();result.put("items",rows);result.put("complete",decoded.complete()&&omitted==0);
        result.put("rejectedGroups",decoded.rejectedGroups()+omitted);result.put("validThrough",validThrough==null?null:validThrough.toString());
        return result;
    }
    private static SkillMatchCalculator.State groupState(String operator,List<Map<String,Object>> terms) {
        var states=terms.stream().map(t->(SkillMatchCalculator.State)t.get("matchState")).toList();
        if(operator.equals("OR")) {
            if(states.contains(SkillMatchCalculator.State.MET))return SkillMatchCalculator.State.MET;
            if(states.contains(SkillMatchCalculator.State.UNKNOWN))return SkillMatchCalculator.State.UNKNOWN;
            return states.stream().min(SkillMatchCalculator.State::compareTo).orElseThrow();
        }
        if(states.contains(SkillMatchCalculator.State.BLOCKER))return SkillMatchCalculator.State.BLOCKER;
        if(states.contains(SkillMatchCalculator.State.UNKNOWN))return SkillMatchCalculator.State.UNKNOWN;
        return states.stream().max(SkillMatchCalculator.State::compareTo).orElseThrow();
    }
}
