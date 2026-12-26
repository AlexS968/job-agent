package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.skills.scoring.ScoringRequirements;
import com.alexs.jobagent.skills.scoring.SkillMatchCalculator;
import com.alexs.jobagent.skills.service.SkillScoreRefresh;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import org.springframework.stereotype.Component;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Comparison uses the real v2 assessment semantics, with no writes to v2 calculations or ranking. */
@Component
public class AdvisoryComparison {
    static final int PROJECTION_VERSION=1;
    private static final String MATCH_STATE = "matchState";
    private final SkillScoreRefresh scoring;
    private final JsonMapper json;
    public AdvisoryComparison(SkillScoreRefresh scoring,JsonMapper json){this.scoring=scoring;this.json=json;}

    Map<String,Object> project(AdvisoryRepository.Comparison item,SkillDictionary dictionary,Map<String,JsonNode> owner,Map<String,String> classifications,Map<String,AdvisoryRepository.Resolved> resolved) {
        return project(item.source(), read(item), dictionary, owner, classifications, resolved);
    }

    static final class InvalidDocument extends RuntimeException {
        InvalidDocument() { super("INVALID_STORED_EXTRACTION"); }
    }

    AdvisoryContract.Decoded read(AdvisoryRepository.Comparison item) {
        if (item.document() == null) throw new InvalidDocument();
        try {
            var root = json.readTree(item.document());
            var rejected = root.path("rejectedGroups");
            if (!root.path("complete").isBoolean() || !root.path("groups").isArray()
                || !rejected.isIntegralNumber() || !rejected.canConvertToInt() || rejected.asInt() < 0) {
                throw new InvalidDocument();
            }
            var decoded = json.treeToValue(root, AdvisoryContract.Decoded.class);
            if (decoded.complete() && (decoded.groups().isEmpty() || decoded.rejectedGroups() != 0)) {
                throw new InvalidDocument();
            }
            for (var group : decoded.groups()) validateGroup(group, item.source().text());
            return decoded;
        } catch (JacksonException ignored) {
            // Parser messages and causes may contain stored evidence.
            throw new InvalidDocument();
        }
    }

    private static void validateGroup(AdvisoryContract.Group group, String text) {
        if (group == null || group.operator() == null || group.terms() == null) throw new InvalidDocument();
        int size = group.terms().size();
        boolean valid = switch (group.operator()) {
            case "SINGLE" -> size == 1;
            case "OR", "AND" -> size >= 2;
            default -> false;
        };
        if (!valid) throw new InvalidDocument();
        for (var term : group.terms()) {
            if (term == null || term.name() == null || term.name().isBlank() || term.kind() == null
                || term.kind().isBlank() || term.constraints() == null || term.evidence() == null) throw new InvalidDocument();
            validateQuote(text, term.evidence());
            validateQuote(text, term.section());
            validateQuote(text, term.strengthEvidence());
        }
    }

    private static void validateQuote(String text, QuoteDTO quote) {
        if (quote == null) return;
        if (quote.start() < 0 || quote.end() <= quote.start() || quote.end() > text.length()
            || !text.substring(quote.start(), quote.end()).equals(quote.text())) throw new InvalidDocument();
    }

    Map<String,Object> empty(AdvisoryContract.Decoded decoded) {
        return result(decoded, new ArrayList<>(), null);
    }

    Map<String,Object> project(AdvisoryRepository.Source source, AdvisoryContract.Decoded decoded,
                               SkillDictionary dictionary, Map<String,JsonNode> owner,
                               Map<String,String> classifications, Map<String,AdvisoryRepository.Resolved> resolved) {
        var groups = new ScoringRequirements(dictionary).extract(source.title(), source.text(), classifications).groups();
        var candidates = groups.stream().flatMap(group -> group.alternatives().stream()).toList();
        var importance = new AdvisoryImportance(source.text(), decoded.groups());
        List<Map<String,Object>> rows = new ArrayList<>();
        LocalDate validThrough = null;
        for (var group : decoded.groups()) {
            List<Map<String,Object>> terms = new ArrayList<>();
            for (var leaf : group.terms()) {
                var resolution = Objects.requireNonNull(resolved.get(leaf.name()));
                var strength = importance.interpret(leaf);
                var row = termEvidence(leaf, resolution, strength);
                var match = strength.negated() ? null : uniqueMatch(candidates, resolution.id(), leaf.evidence());
                JsonNode assessment = resolution.id() == null ? null : owner.get(resolution.id());
                validThrough = applyAssessment(row, match, assessment, validThrough);
                terms.add(row);
            }
            rows.add(projectGroup(group.operator(), terms));
        }
        return result(decoded, rows, validThrough);
    }

    private static Map<String,Object> termEvidence(AdvisoryContract.Term leaf, AdvisoryRepository.Resolved resolution,
                                                    AdvisoryImportance.Result strength) {
        var row = new LinkedHashMap<String,Object>();
        row.put("name", leaf.name());
        row.put("nameKey", resolution.key());
        row.put("kind", leaf.kind());
        row.put("evidence", leaf.evidence());
        row.put("constraints", leaf.constraints());
        row.put("strength", strength.strength());
        row.put("negated", strength.negated());
        row.put("skillId", resolution.id());
        row.put("strengthOrigin", strength.origin());
        row.put("interpretation", strength.interpretation());
        return row;
    }

    private static ScoringRequirements.Term uniqueMatch(List<ScoringRequirements.Term> candidates, String id, QuoteDTO quote) {
        var matches = candidates.stream().filter(term -> term.id().equals(id))
            .filter(term -> term.evidence().stream().anyMatch(e -> e.start() < quote.end() && e.end() > quote.start()))
            .limit(2).toList();
        return matches.size() == 1 ? matches.getFirst() : null;
    }

    private LocalDate applyAssessment(Map<String,Object> row, ScoringRequirements.Term match,
                                      JsonNode assessment, LocalDate validThrough) {
        if (match == null || assessment == null) {
            row.put(MATCH_STATE, SkillMatchCalculator.State.UNKNOWN);
            return validThrough;
        }
        var state = scoring.assessAdvisory(match, assessment).state();
        row.put("target", match.target());
        row.put("floor", match.floor());
        row.put("assessment", assessment.hasNonNull("level") ? assessment.get("level") : assessment.get("fact"));
        row.put(MATCH_STATE, state);
        return "CERTIFICATION".equals(match.kind()) ? expiry(assessment, validThrough) : validThrough;
    }

    private static Map<String,Object> projectGroup(String operator, List<Map<String,Object>> terms) {
        var strengths = terms.stream().map(t -> t.get("strength").toString()).distinct().toList();
        String strength = strengths.size() == 1 ? strengths.getFirst() : "UNKNOWN";
        var projected = new LinkedHashMap<String,Object>();
        projected.put("operator", operator);
        projected.put("importance", strength);
        projected.put("importanceOrigin", strength.equals("UNKNOWN") ? null : weakestOrigin(terms));
        projected.put("alternatives", terms);
        projected.put(MATCH_STATE, groupState(operator, terms));
        return projected;
    }

    private static LocalDate expiry(JsonNode assessment, LocalDate current) {
        var date = assessment.path("fact").path("expiry");
        if (!date.isString()) return current;
        var expires = LocalDate.parse(date.asString());
        if (expires.isBefore(LocalDate.now(ZoneOffset.UTC))) return current;
        return current == null || expires.isBefore(current) ? expires : current;
    }

    private Map<String,Object> result(AdvisoryContract.Decoded decoded, List<Map<String,Object>> rows,
                                      LocalDate validThrough) {
        int omitted=0;
        while(json.writeValueAsBytes(rows).length>140_000){rows.removeLast();omitted++;}
        var result=new LinkedHashMap<String,Object>();result.put("projectionVersion",PROJECTION_VERSION);result.put("items",rows);result.put("complete",decoded.complete()&&omitted==0);
        result.put("rejectedGroups",decoded.rejectedGroups()+omitted);result.put("validThrough",validThrough==null?null:validThrough.toString());
        return result;
    }
    private static String weakestOrigin(List<Map<String,Object>> terms) {
        for(var origin:List.of("DEFAULT","INHERITED","EXPLICIT")) {
            if(terms.stream().anyMatch(t->origin.equals(t.get("strengthOrigin"))))return origin;
        }
        throw new IllegalStateException("MISSING_IMPORTANCE_ORIGIN");
    }

    private static SkillMatchCalculator.State groupState(String operator,List<Map<String,Object>> terms) {
        var states=terms.stream().map(t->(SkillMatchCalculator.State)t.get(MATCH_STATE)).toList();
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
