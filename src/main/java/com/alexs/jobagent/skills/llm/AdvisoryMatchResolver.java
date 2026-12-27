package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.model.SkillId;
import com.alexs.jobagent.skills.scoring.QualificationEvidence;
import com.alexs.jobagent.skills.scoring.ScoringRequirements;
import com.alexs.jobagent.skills.scoring.SkillMatchCalculator;
import com.alexs.jobagent.skills.scoring.SkillMatchCalculator.State;
import com.alexs.jobagent.skills.service.SkillScoreRefresh;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import tools.jackson.databind.JsonNode;

/** Only an established deterministic requirement can supply a target and floor. */
final class AdvisoryMatchResolver {
    private static final String CERTIFICATE = "CERTIFICATION";
    private static final String FACT = "fact";
    private static final String LEVEL = "level";
    private final SkillScoreRefresh scoring;
    private final SkillDictionary dictionary;
    private final List<ScoringRequirements.Term> candidates;

    AdvisoryMatchResolver(SkillScoreRefresh scoring, SkillDictionary dictionary, List<ScoringRequirements.Term> candidates) {
        this.scoring = scoring;
        this.dictionary = dictionary;
        this.candidates = candidates;
    }

    void resolve(Map<String,Object> row, AdvisoryContract.Term term, String id, JsonNode assessment) {
        row.put("matchOrigin", null);
        row.put("matchState", State.UNKNOWN);
        if (id == null || assessment == null || !compatible(id, term.kind())) return;
        var match = deterministic(id, term);
        State state;
        if (match != null) {
            state = scoring.assessAdvisory(match, assessment).state();
            row.put("target", match.target());
            row.put("floor", match.floor());
        } else {
            if ("EDUCATION".equals(term.kind())) return;
            state = fallback(id, term.kind(), assessment);
        }
        row.put("assessment", assessment.hasNonNull(LEVEL) ? assessment.get(LEVEL) : assessment.get(FACT));
        row.put("matchState", state);
        row.put("matchOrigin", match == null ? "ADVISORY_FALLBACK" : "DETERMINISTIC");
    }

    private boolean compatible(String id, String kind) {
        var definition = dictionary.definition(SkillId.parse(id));
        return definition != null && kind.equals(definition.kind().name());
    }

    private ScoringRequirements.Term deterministic(String id, AdvisoryContract.Term term) {
        var quote = term.evidence();
        var matches = candidates.stream().filter(candidate -> id.equals(candidate.id()) && term.kind().equals(candidate.kind()))
            .filter(candidate -> candidate.evidence().stream().anyMatch(e -> e.start() < quote.end() && e.end() > quote.start()))
            .limit(2).toList();
        return matches.size() == 1 ? matches.getFirst() : null;
    }

    private static State fallback(String id, String kind, JsonNode assessment) {
        var fact = assessment.path(FACT);
        if (CERTIFICATE.equals(kind)) {
            if (!fact.path("held").isBoolean()) return State.UNKNOWN;
            var expiry = fact.path("expiry");
            var date = expiry.isString() ? LocalDate.parse(expiry.asString()) : null;
            var decision = QualificationEvidence.certificate(fact.get("held").asBoolean(), date, LocalDate.now(ZoneOffset.UTC));
            return SkillMatchCalculator.Alternative.qualification(id, decision.met()).state();
        }
        int level = "LANGUAGE".equals(kind) ? language(fact) : numeric(assessment.path(LEVEL));
        return switch (level) {
            case 0 -> State.BLOCKER;
            case 4 -> State.MET;
            default -> State.UNKNOWN;
        };
    }

    private static int numeric(JsonNode level) {
        return level.isInt() ? level.asInt() : -1;
    }

    private static int language(JsonNode fact) {
        if (!fact.isString()) return -1;
        try {
            return ScoringRequirements.languageLevel(fact.asString());
        } catch (IllegalArgumentException unknown) {
            return -1;
        }
    }
}
