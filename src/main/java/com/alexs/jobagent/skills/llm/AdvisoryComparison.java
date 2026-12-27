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
    static final int PROJECTION_VERSION=3;
    private static final String INCOMPLETE_FIELD = "incomplete";
    private static final String EVIDENCE_FIELD = "evidence";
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

    private static final JsonMapper STORED = JsonMapper.builder()
        .enable(tools.jackson.core.StreamReadFeature.STRICT_DUPLICATE_DETECTION)
        .enable(tools.jackson.databind.DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
        .disable(tools.jackson.databind.DeserializationFeature.ACCEPT_FLOAT_AS_INT)
        .disable(tools.jackson.databind.MapperFeature.ALLOW_COERCION_OF_SCALARS).build();

    AdvisoryContract.Decoded read(AdvisoryRepository.Comparison item) {
        if (item.document() == null || item.document().getBytes(java.nio.charset.StandardCharsets.UTF_8).length > 256_000) {
            throw new InvalidDocument();
        }
        try {
            var root = STORED.readTree(item.document());
            if (!root.path("complete").isBoolean() || !root.path("groups").isArray()
                    || !root.path("rejectedGroups").isIntegralNumber()) throw new InvalidDocument();
            boolean current = requiresRole(item.configuration());
            for (var raw : root.path("groups")) {
                validateTypes(raw);
                validateRole(raw, current);
            }
            var decoded = STORED.treeToValue(root, AdvisoryContract.Decoded.class);
            validateStoredGroups(decoded, item.source().text());
            return decoded;
        } catch (JacksonException invalid) {
            throw new InvalidDocument();
        }
    }

    private static boolean requiresRole(String configuration) {
        if (configuration == null || !configuration.matches("advisory-requirements-v[2-5]:claude-haiku-5-5:[a-f0-9]{64}")) {
            throw new InvalidDocument();
        }
        return configuration.startsWith(AdvisoryConfiguration.VERSION + ":");
    }

    private static void validateRole(JsonNode group, boolean current) {
        if (!current) {
            if (group.has(AdvisoryContract.ROLE)) throw new InvalidDocument();
            return;
        }
        var role = AdvisoryContract.Role.parse(group.path(AdvisoryContract.ROLE));
        var importance = group.path(AdvisoryContract.FIELD);
        if (role == null || !importance.isString() || !AdvisoryContract.DIRECTIONS.contains(importance.asString())) {
            throw new InvalidDocument();
        }
        boolean discovery = role != AdvisoryContract.Role.QUALIFICATION || group.path(INCOMPLETE_FIELD).asBoolean(false);
        if (discovery && !AdvisoryContract.UNSPECIFIED.equals(importance.asString())) throw new InvalidDocument();
    }

    private static void validateTypes(JsonNode group) {
        var importance = group.path(AdvisoryContract.FIELD);
        if (!group.path("operator").isString() || group.hasNonNull(AdvisoryContract.FIELD) && !importance.isString()) {
            throw new InvalidDocument();
        }
        checkOptionalBoolean(group, AdvisoryContract.OPEN);
        checkOptionalBoolean(group, INCOMPLETE_FIELD);
        checkOffsets(group.path(AdvisoryContract.QUOTE));
        for (var term : group.path(AdvisoryContract.TERMS)) validateTermTypes(term);
    }

    private static void checkOptionalBoolean(JsonNode group, String field) {
        if (group.hasNonNull(field) && !group.get(field).isBoolean()) throw new InvalidDocument();
    }

    private static void validateTermTypes(JsonNode term) {
        if (!term.path("name").isString() || !term.path("kind").isString()) throw new InvalidDocument();
        checkOffsets(term.path(EVIDENCE_FIELD));
        checkOffsets(term.path("section"));
        checkOffsets(term.path("strengthEvidence"));
        for (var constraint : term.path("constraints")) {
            if (!constraint.path("kind").isString()) throw new InvalidDocument();
            checkOffsets(constraint.path(EVIDENCE_FIELD));
        }
    }

    private static void checkOffsets(JsonNode quote) {
        if (quote.isMissingNode() || quote.isNull()) return;
        if (!quote.path("start").isIntegralNumber() || !quote.path("end").isIntegralNumber()
                || !quote.path("text").isString()) throw new InvalidDocument();
    }

    private static void validateStoredGroups(AdvisoryContract.Decoded decoded, String text) {
        var groups = decoded.groups();
        if (groups.size() > 64 || decoded.rejectedGroups() < 0
                || decoded.diagnostics() != null && decoded.diagnostics().size() > 192
                || decoded.complete() && (groups.isEmpty() || decoded.rejectedGroups() != 0)) throw new InvalidDocument();
        int nodes = groups.size();
        for (var group : groups) {
            validateGroup(group, text);
            nodes += group.terms().size();
            if (nodes > 1024 || group.unresolved() && decoded.complete()) throw new InvalidDocument();
        }
    }

    private static void validateGroup(AdvisoryContract.Group group, String text) {
        if (group == null || group.operator() == null || group.terms() == null) throw new InvalidDocument();
        int size = group.terms().size();
        boolean valid = switch (group.operator()) {
            case "SINGLE" -> size == 1;
            case "OR" -> size >= 2;
            case "AND" -> size >= 2 && !group.open();
            default -> false;
        };
        if (!valid || size > 16 || group.importance() != null && !AdvisoryContract.DIRECTIONS.contains(group.importance())) {
            throw new InvalidDocument();
        }
        validateQuote(text, group.importanceQuote());
        if (group.importanceQuote() != null && group.importanceQuote().text().length() > 200) throw new InvalidDocument();
        for (var term : group.terms()) validateTerm(term, text);
    }

    private static void validateTerm(AdvisoryContract.Term term, String text) {
        if (term == null || !AdvisoryEvidence.validName(term.name()) || term.kind() == null
                || !AdvisoryContract.KINDS.contains(term.kind()) || term.evidence() == null
                || term.constraints() == null || term.constraints().size() > 8) throw new InvalidDocument();
        validateQuote(text, term.evidence());
        validateQuote(text, term.section());
        validateQuote(text, term.strengthEvidence());
        for (var constraint : term.constraints()) {
            if (constraint == null || constraint.kind() == null || constraint.evidence() == null) throw new InvalidDocument();
            validateQuote(text, constraint.evidence());
        }
    }

    private static void validateQuote(String text, QuoteDTO quote) {
        if (quote == null) return;
        if (quote.start() < 0 || quote.end() <= quote.start() || quote.end() > text.length()
                || quote.end() - quote.start() > 2048 || Character.isLowSurrogate(text.charAt(quote.start()))
                || Character.isHighSurrogate(text.charAt(quote.end() - 1))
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
        var resolver = new AdvisoryMatchResolver(scoring, dictionary, candidates);
        List<Map<String,Object>> rows = new ArrayList<>();
        LocalDate validThrough = null;
        for (var group : decoded.groups()) {
            List<Map<String,Object>> terms = new ArrayList<>();
            for (var leaf : group.terms()) {
                var resolution = Objects.requireNonNull(resolved.get(leaf.name()));
                var row = termEvidence(leaf, resolution, group);
                JsonNode assessment = resolution.id() == null || !eligible(group) ? null : owner.get(resolution.id());
                resolver.resolve(row, leaf, resolution.id(), assessment);
                if (assessment != null && "CERTIFICATION".equals(leaf.kind()) && row.get("matchOrigin") != null) {
                    validThrough = expiry(assessment, validThrough);
                }
                terms.add(row);
            }
            rows.add(projectGroup(group, terms));
        }
        return result(decoded, rows, validThrough);
    }

    private static boolean eligible(AdvisoryContract.Group group) {
        return (group.role() == null || group.role() == AdvisoryContract.Role.QUALIFICATION)
            && !group.unresolved() && ("REQUIRED".equals(group.importance()) || "PREFERRED".equals(group.importance()));
    }

    private static Map<String,Object> termEvidence(AdvisoryContract.Term leaf, AdvisoryRepository.Resolved resolution,
                                                   AdvisoryContract.Group group) {
        var row = new LinkedHashMap<String,Object>();
        row.put("name", leaf.name());
        row.put("nameKey", resolution.key());
        row.put("kind", leaf.kind());
        row.put(EVIDENCE_FIELD, leaf.evidence());
        row.put("constraints", leaf.constraints());
        row.put("strength", eligible(group) ? group.importance() : "UNKNOWN");
        row.put("negated", false);
        row.put("skillId", resolution.id());
        row.put("strengthOrigin", eligible(group) ? "MODEL" : null);
        row.put("interpretation", group.unresolved() ? "INCOMPLETE_GROUP" : null);
        return row;
    }

    private static Map<String,Object> projectGroup(AdvisoryContract.Group group, List<Map<String,Object>> terms) {
        String operator = group.effectiveOperator();
        if (group.open()) {
            for (var term : terms) {
                if (group.unresolved() || term.get(MATCH_STATE) != SkillMatchCalculator.State.MET) {
                    term.put(MATCH_STATE, SkillMatchCalculator.State.UNKNOWN);
                }
            }
        }
        var projected = new LinkedHashMap<String,Object>();
        projected.put("operator", operator);
        projected.put(AdvisoryContract.FIELD, terms.getFirst().get("strength"));
        projected.put("importanceOrigin", terms.getFirst().get("strengthOrigin"));
        projected.put("alternatives", terms);
        if (group.open()) projected.put(AdvisoryContract.OPEN, true);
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
