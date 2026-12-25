package com.alexs.jobagent.skills.service;

import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.skills.scoring.*;
import java.time.Clock;
import java.time.LocalDate;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.ResultSetExtractor;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Refreshes activated accounts inside the existing, time-bounded private comparison loop. */
@Service
public class SkillScoreRefresh {
    private final JdbcTemplate jdbc;
    private final JsonMapper json;
    private final ScoringRequirements extraction;
    private final Clock clock;
    public SkillScoreRefresh(JdbcTemplate jdbc,JsonMapper json,SkillDictionary dictionary,Clock clock) {
        this.jdbc=jdbc;this.json=json;this.extraction=new ScoringRequirements(dictionary);this.clock=clock;
    }
    public boolean active(String ns) {
        return Boolean.TRUE.equals(jdbc.queryForObject("SELECT EXISTS(SELECT FROM skill_match_accounts WHERE namespace=? AND activated_at IS NOT NULL)",Boolean.class,ns));
    }
    private record Work(long id,String title,String text,String sourceRevision,String revision,String dictionary,long vacancy) {}
    public record Step(long cursor,boolean saved) {}
    public void progress(String ns,String profile,long source) {
        jdbc.update("""
            INSERT INTO skill_match_refresh_progress(namespace,profile_id,last_source) VALUES(?,?,?)
            ON CONFLICT(namespace,profile_id) DO UPDATE SET last_source=excluded.last_source
            """,ns,profile,source);
    }
    public Step next(String ns,String profile,java.util.function.LongConsumer selected) {
        return next(ns,profile,selected,new HashSet<>());
    }
    public Step next(String ns,String profile,java.util.function.LongConsumer selected,Set<Long> attempted) {
        return nextStored(ns,profile,selected,attempted,null);
    }
    Step nextStored(String ns,String profile,java.util.function.LongConsumer selected,Set<Long> attempted,Set<Long> allowed) {
        boolean recent=attempted.size()%2==1;
        ResultSetExtractor<Optional<Work>> extractor = rows -> {
            if (!rows.next()) {
                return Optional.empty();
            }
            return Optional.of(new Work(rows.getLong(1), rows.getString(2), rows.getString(3),
                rows.getString(4), rows.getString(5), rows.getString(6), rows.getLong(7)));
        };
        Optional<Work> selection = Objects.requireNonNull(jdbc.query("""
            WITH actionable AS MATERIALIZED (
                SELECT vacancy_id FROM public.skills_match_population(?,?)
            ), current_calculations AS MATERIALIZED (
                SELECT c.source_id,c.source_revision FROM public.skill_match_calculations c
                WHERE c.namespace=? AND c.profile_id=? AND c.formula_version=? AND public.skills_match_fresh(c)
            )
            SELECT w.source_id,v.title,w.source_text,w.source_revision,a.revision,cfg.dictionary_version,v.id
            FROM skill_public_requirements w JOIN vacancy_evaluation_inputs i ON i.source_item_id=w.source_id
            JOIN vacancies v ON v.id=i.vacancy_id AND v.content_digest=w.source_revision
            JOIN actionable selected_vacancy ON selected_vacancy.vacancy_id=v.id
            JOIN source_items si ON si.id=w.source_id AND si.content_digest=w.source_revision
            JOIN skill_match_accounts a ON a.namespace=? AND a.activated_at IS NOT NULL
            JOIN skills_config cfg ON cfg.singleton
            LEFT JOIN skill_match_refresh_progress p ON p.namespace=a.namespace AND p.profile_id=?
            WHERE w.status='READY' AND w.source_text IS NOT NULL
             AND NOT w.source_id=ANY(?::bigint[])
             AND (?::bigint[] IS NULL OR w.source_id=ANY(?::bigint[]))
             AND EXISTS(SELECT FROM skills_refresh_scopes() WHERE namespace=a.namespace AND profile_id=?)
             AND NOT EXISTS(SELECT FROM current_calculations c
              WHERE c.source_id=w.source_id AND c.source_revision=w.source_revision)
            ORDER BY CASE WHEN ? THEN 0 WHEN w.source_id>coalesce(p.last_source,0) THEN 0 ELSE 1 END,
             CASE WHEN ? THEN -w.source_id ELSE w.source_id END LIMIT 1
            """, extractor,
            profile,ns,ns,profile,SkillMatchPolicy.VERSION,ns,profile,attempted.toArray(Long[]::new),allowed==null?null:allowed.toArray(Long[]::new),allowed==null?null:allowed.toArray(Long[]::new),profile,recent,recent));
        if (selection.isEmpty()) {
            return null;
        }
        Work work = selection.orElseThrow();
        selected.accept(work.id());
        attempted.add(work.id());
        return refresh(ns, profile, work);
    }

    private static final String OVERRIDES = "overrides";
    private static final String IMPORTANCE = "importance";
    private static final String LEVEL = "level";
    private static final String EXPIRY = "expiry";
    private record OwnerEvidence(Map<String,JsonNode> assessments, Map<String,String> classifications) {}
    private record Dependencies(List<String> ids, String snapshot) {}
    private record Assessed(List<SkillMatchCalculator.Requirement> requirements, Map<String,JsonNode> ownerUsed) {}
    private record Validity(LocalDate since, LocalDate through) {}
    private record Calculation(ScoringRequirements.Snapshot extracted, ScoringRequirements.Snapshot requirements,
                               Map<String,JsonNode> overrides, Map<String,JsonNode> owner,
                               Map<String,Object> projection, Validity validity, Dependencies dependencies) {}

    private Step refresh(String ns, String profile, Work work) {
        var owner = ownerEvidence(ns);
        var dependencies = dependencies(ns, work);
        var extracted = extraction.extract(work.title(), work.text(), owner.classifications());
        var overrides = overrides(ns, work);
        var snapshot = overridden(extracted, overrides);
        var assessed = assess(snapshot, owner.assessments());
        var result = new SkillMatchCalculator().calculate(assessed.requirements());
        var projection = projection(snapshot, assessed.requirements(), result, owner.assessments(), overrides);
        var validity = validity(assessed.ownerUsed());
        return save(ns, profile, work, new Calculation(extracted, snapshot, overrides, assessed.ownerUsed(), projection, validity, dependencies));
    }

    private OwnerEvidence ownerEvidence(String ns) {
        var owner = new HashMap<String,JsonNode>();
        var classifications = new HashMap<String,String>();
        jdbc.query("""
            SELECT c.skill_id,e.request->'payload' FROM skill_match_current c JOIN skill_match_events e USING(namespace,request_id)
            WHERE c.namespace=?
            """, rs -> {
                owner.put(rs.getString(1), json.readTree(rs.getString(2)));
            }, ns);
        jdbc.query("""
            SELECT c.skill_id,e.request#>>'{payload,classification}'
            FROM skill_match_classifications c JOIN skill_match_events e USING(namespace,request_id)
            WHERE c.namespace=?
            """, rs -> {
                if (rs.getString(2) != null) {
                    classifications.put(rs.getString(1), rs.getString(2));
                }
            }, ns);
        return new OwnerEvidence(owner, classifications);
    }

    private Dependencies dependencies(String ns, Work work) {
        var ids = extraction.canonicalIds(work.text());
        var raw = jdbc.queryForObject("SELECT skills_match_dependencies(?,?::jsonb)::text",
            String.class, ns, json.writeValueAsString(ids));
        var snapshot = (tools.jackson.databind.node.ObjectNode) json.readTree(raw);
        if (!SkillMatchPolicy.EXTRACTION_VERSION.equals(snapshot.path("policy").asString())) {
            throw new IllegalStateException("SKILLS_EXTRACTION_VERSION_MISMATCH");
        }
        snapshot.set(OVERRIDES, json.readTree(jdbc.queryForObject("""
            SELECT coalesce(jsonb_agg(request_id ORDER BY request_id),'[]')::text
            FROM skill_match_events WHERE namespace=? AND request->>'action'='skills_v2_override'
             AND request#>>'{payload,sourceId}'=? AND request#>>'{payload,vacancyId}'=?
             AND request#>>'{payload,sourceRevision}'=?
            """, String.class, ns, Long.toString(work.id()), Long.toString(work.vacancy()), work.sourceRevision())));
        return new Dependencies(ids, json.writeValueAsString(snapshot));
    }

    private Map<String,JsonNode> overrides(String ns, Work work) {
        var edits = new LinkedHashMap<String,JsonNode>();
        jdbc.query("""
            SELECT jsonb_strip_nulls(request->'payload') || jsonb_build_object('recordedAt',created_at) FROM skill_match_events WHERE namespace=? AND request->>'action'='skills_v2_override'
              AND request#>>'{payload,sourceId}'=? AND request#>>'{payload,vacancyId}'=? AND request#>>'{payload,sourceRevision}'=?
            ORDER BY created_at,revision
            """, rs -> {
                mergeOverride(edits, json.readTree(rs.getString(1)));
            },
            ns, Long.toString(work.id()), Long.toString(work.vacancy()), work.sourceRevision());
        return edits;
    }

    private void mergeOverride(Map<String,JsonNode> edits, JsonNode edit) {
        var id = edit.get("alternative").asString();
        var merged = json.createObjectNode();
        if (edits.containsKey(id)) {
            edits.get(id).properties().forEach(e -> merged.set(e.getKey(), e.getValue()));
        }
        edit.properties().forEach(e -> merged.set(e.getKey(), e.getValue()));
        edits.put(id, merged);
    }

    private Assessed assess(ScoringRequirements.Snapshot snapshot, Map<String,JsonNode> owner) {
        var requirements = new ArrayList<SkillMatchCalculator.Requirement>();
        var ownerUsed = new TreeMap<String,JsonNode>();
        for (var group : snapshot.groups()) {
            var alternatives = group.alternatives().stream().map(term -> {
                var payload = owner.get(term.id());
                if (payload != null) {
                    ownerUsed.put(term.id(), payload);
                }
                return assess(term, payload);
            }).toList();
            requirements.add(new SkillMatchCalculator.Requirement(group.importance(), group.core(), alternatives));
        }
        return new Assessed(requirements, ownerUsed);
    }

    private Map<String,Object> projection(ScoringRequirements.Snapshot snapshot,
            List<SkillMatchCalculator.Requirement> requirements, SkillMatchCalculator.Result result,
            Map<String,JsonNode> owner, Map<String,JsonNode> overrides) {
        var projection = new LinkedHashMap<String,Object>();
        projection.put("section", result.section());
        projection.put("worst", result.worstKnownRequired());
        projection.put("category", switch (result.worstKnownRequired()) {
            case BLOCKER -> "red";
            case SEVERE -> "orange";
            case MINOR -> "yellow";
            default -> "green";
        });
        projection.put("preliminary", result.preliminary());
        projection.put("noRequiredDetected", result.noRequiredDetected());
        projection.put("score", result.score());
        projection.put("coverage", result.coverage());
        projection.put("potential", result.potential());
        projection.put("satisfiedPreferred", result.satisfiedPreferred());
        projection.put("additionalRequirementsUnknown", !snapshot.unresolved().isEmpty());
        var items = new ArrayList<Map<String,Object>>();
        for (int i = 0; i < result.items().size(); i++) {
            items.add(itemProjection(snapshot.groups().get(i), result.items().get(i), requirements.get(i), owner, overrides));
        }
        for (var unresolved : snapshot.unresolved()) {
            items.add(Map.of("unresolved", unresolved));
        }
        projection.put("items", items);
        projection.put("largestLosses", largestLosses(snapshot, result));
        projection.put("unknownRequired", unknownSkills(result, SkillMatchCalculator.Importance.REQUIRED));
        projection.put("unknownPreferred", unknownSkills(result, SkillMatchCalculator.Importance.PREFERRED));
        return projection;
    }

    private Map<String,Object> itemProjection(ScoringRequirements.Group group, SkillMatchCalculator.Item calculation,
            SkillMatchCalculator.Requirement requirement, Map<String,JsonNode> owner, Map<String,JsonNode> overrides) {
        var row = new LinkedHashMap<String,Object>();
        row.put(IMPORTANCE, group.importance());
        row.put("importanceUncertain", group.importanceUncertain());
        row.put("alternatives", group.alternatives());
        row.put("eligibility", calculation.eligibility());
        row.put("points", calculation.points());
        row.put("fulfilment", calculation.fulfilment());
        var levels = new TreeMap<String,Object>();
        var reasons = new TreeMap<String,String>();
        for (var term : group.alternatives()) {
            var assessment = owner.get(term.id());
            var decision = qualification(term, assessment);
            if (decision != null) {
                reasons.put(term.id(), decision.reason());
            }
            if (assessment != null) {
                levels.put(term.id(), assessment.path(assessment.path(LEVEL).isNull() ? "fact" : LEVEL));
            }
        }
        row.put("qualificationReasons", reasons);
        row.put("assessmentEffects", assessmentEffects(group.importance(), requirement.alternatives()));
        row.put(OVERRIDES, group.alternatives().stream().map(t -> overrides.get(t.id())).filter(Objects::nonNull).toList());
        row.put("assessed", levels);
        row.put("loss", calculation.loss());
        return row;
    }

    private static Map<String,String> assessmentEffects(SkillMatchCalculator.Importance importance,
                                                       List<SkillMatchCalculator.Alternative> alternatives) {
        boolean blockerPossible = alternatives.stream().allMatch(a -> a.fulfilment() == null
            || a.state() == SkillMatchCalculator.State.BLOCKER);
        String effect;
        if (importance != SkillMatchCalculator.Importance.REQUIRED) {
            effect = "PREFERRED_ONLY";
        } else if (blockerPossible) {
            effect = "BLOCKER_POSSIBLE";
        } else {
            effect = "GROUP_BLOCKER_RULED_OUT";
        }
        var effects = new TreeMap<String,String>();
        for (var alternative : alternatives) {
            if (alternative.fulfilment() == null) {
                effects.put(alternative.skill(), effect);
            }
        }
        return effects;
    }

    private static List<Map<String,Object>> largestLosses(ScoringRequirements.Snapshot snapshot,
                                                         SkillMatchCalculator.Result result) {
        var losses = new ArrayList<Map<String,Object>>();
        var ordered = new ArrayList<>(result.items());
        ordered.removeIf(item -> item.loss() == null || item.loss() <= 0);
        ordered.sort(Comparator.comparing(SkillMatchCalculator.Item::loss).reversed());
        for (var item : ordered.stream().limit(3).toList()) {
            var group = snapshot.groups().get(result.items().indexOf(item));
            losses.add(Map.of("names", group.alternatives().stream().map(ScoringRequirements.Term::name).toList(), "points", item.loss()));
        }
        return losses;
    }

    private static Set<String> unknownSkills(SkillMatchCalculator.Result result, SkillMatchCalculator.Importance importance) {
        var ids = new TreeSet<String>();
        for (var item : result.items()) {
            if (item.requirement().importance() == importance && item.fulfilment() == null) {
                item.requirement().alternatives().stream().filter(a -> a.fulfilment() == null).forEach(a -> ids.add(a.skill()));
            }
        }
        return ids;
    }

    private Validity validity(Map<String,JsonNode> ownerUsed) {
        LocalDate today = LocalDate.now(clock.withZone(java.time.ZoneOffset.UTC));
        LocalDate since = LocalDate.of(1, 1, 1);
        LocalDate through = null;
        for (var value : ownerUsed.values()) {
            var expiry = value.path("fact").path(EXPIRY);
            if (expiry.isString()) {
                var date = LocalDate.parse(expiry.asString());
                if (date.isBefore(today) && date.plusDays(1).isAfter(since)) {
                    since = date.plusDays(1);
                }
                if (!date.isBefore(today) && (through == null || date.isBefore(through))) {
                    through = date;
                }
            }
        }
        return new Validity(since, through);
    }

    private Step save(String ns, String profile, Work work, Calculation calculation) {
        var snapshot = calculation.requirements();
        var overrides = calculation.overrides();
        var extracted = calculation.extracted();
        var ownerUsed = calculation.owner();
        var projection = calculation.projection();
        var validity = calculation.validity();
        var dependencies = calculation.dependencies();
        int saved=jdbc.update("""
            INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
             dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,valid_through,dependencies)
            SELECT ?,?,?,?,?::uuid,?,?,?::jsonb,?::jsonb,?::jsonb,?,?,?::jsonb
            WHERE public.skills_match_fence(?,?::uuid)
             AND skills_match_dependencies(?,?::jsonb)=(?::jsonb-'overrides')
             AND EXISTS(SELECT FROM skills_refresh_scopes() WHERE namespace=? AND profile_id=?)
             AND EXISTS(SELECT FROM vacancy_evaluation_inputs i JOIN vacancies v ON v.id=i.vacancy_id
              JOIN source_items si ON si.id=i.source_item_id AND si.content_digest=v.content_digest WHERE i.source_item_id=?)
            ON CONFLICT DO NOTHING
            """,ns,profile,work.id(),work.sourceRevision(),work.revision(),SkillMatchPolicy.VERSION,work.dictionary(),
            json.writeValueAsString(Map.of("extractionVersion",SkillMatchPolicy.EXTRACTION_VERSION,"groups",snapshot.groups(),"unresolved",snapshot.unresolved(),"extracted",extracted,OVERRIDES,overrides)),json.writeValueAsString(ownerUsed),json.writeValueAsString(projection),validity.since(),validity.through(),dependencies.snapshot(),
            ns,work.revision(),ns,json.writeValueAsString(dependencies.ids()),dependencies.snapshot(),ns,profile,work.id());
        return new Step(work.id(),saved==1);
    }
    private static ScoringRequirements.Snapshot overridden(ScoringRequirements.Snapshot source, Map<String,JsonNode> edits) {
        if (edits.isEmpty()) {
            return source;
        }
        var groups = source.groups().stream().map(group -> overrideGroup(group, edits)).toList();
        return new ScoringRequirements.Snapshot(groups, source.unresolved());
    }

    private static ScoringRequirements.Group overrideGroup(ScoringRequirements.Group group, Map<String,JsonNode> edits) {
        var terms = new ArrayList<ScoringRequirements.Term>();
        var importance = group.importance();
        for (var term : group.alternatives()) {
            var edit = edits.get(term.id());
            if (edit != null && edit.path(IMPORTANCE).isString()) {
                importance = SkillMatchCalculator.Importance.valueOf(edit.path(IMPORTANCE).asString());
            }
            terms.add(overrideTarget(term, edit));
        }
        if (importance == SkillMatchCalculator.Importance.REQUIRED && terms.stream().anyMatch(t -> !t.mandatoryAllowed())) {
            importance = group.importance();
        }
        return new ScoringRequirements.Group(importance, group.core(), group.importanceUncertain(), List.copyOf(terms));
    }

    private static ScoringRequirements.Term overrideTarget(ScoringRequirements.Term term, JsonNode edit) {
        if (edit == null || !edit.path("target").isInt()) {
            return term;
        }
        return new ScoringRequirements.Term(term.id(), term.name(), term.kind(), edit.get("target").asInt(),
            term.floor(), "owner override", term.floorSource(), term.mandatoryAllowed(), term.classificationReason(), term.evidence(), term.notes());
    }
    private static QualificationEvidence.Education academicRequirement(ScoringRequirements.Term term){
        var text=String.join(" ",term.evidence().stream().map(ScoringRequirements.Evidence::text).toList());
        var level=java.util.regex.Pattern.compile("(?iu)\\b(bachelor|master|doctorate)\\b").matcher(text);
        if(!level.find())return new QualificationEvidence.Education(null,null,null);
        var academic=QualificationEvidence.AcademicLevel.valueOf(level.group().toUpperCase(Locale.ROOT));
        var field=java.util.regex.Pattern.compile("(?iu)^.{0,20}?\\bin\\s+([^.;,\\n]+)").matcher(text.substring(level.end()));
        return new QualificationEvidence.Education("ACADEMIC",academic,field.find()?field.group(1).strip():null);
    }
    private QualificationEvidence.Decision qualification(ScoringRequirements.Term term, JsonNode payload) {
        JsonNode fact = payload == null ? null : payload.get("fact");
        return switch (term.kind()) {
            case "CERTIFICATION" -> certificate(fact);
            case "EDUCATION" -> QualificationEvidence.education(academicRequirement(term), education(fact));
            default -> null;
        };
    }

    private QualificationEvidence.Decision certificate(JsonNode fact) {
        Boolean held = fact == null || !fact.path("held").isBoolean() ? null : fact.get("held").asBoolean();
        LocalDate expiry = fact == null || !fact.path(EXPIRY).isString() ? null : LocalDate.parse(fact.get(EXPIRY).asString());
        return QualificationEvidence.certificate(held, expiry, LocalDate.now(clock.withZone(java.time.ZoneOffset.UTC)));
    }

    private static QualificationEvidence.Education education(JsonNode fact) {
        if (fact == null || !fact.isObject()) {
            return null;
        }
        var academic = fact.path(LEVEL);
        return new QualificationEvidence.Education(fact.path("type").asString(),
            academic.isString() ? QualificationEvidence.AcademicLevel.valueOf(academic.asString()) : null,
            fact.path("field").isString() ? fact.path("field").asString() : null);
    }
    public SkillMatchCalculator.Alternative assessAdvisory(ScoringRequirements.Term term,JsonNode payload) {
        return assess(term,payload);
    }

    private SkillMatchCalculator.Alternative assess(ScoringRequirements.Term term,JsonNode payload) {
        var decision=qualification(term,payload);
        if(decision!=null)return SkillMatchCalculator.Alternative.qualification(term.id(),decision.met());
        JsonNode fact=payload==null?null:payload.get("fact");
        Integer level=null;
        if(term.kind().equals("LANGUAGE")&&fact!=null&&fact.isString())level=ScoringRequirements.languageLevel(fact.asString());
        else if(payload!=null&&payload.path(LEVEL).isInt())level=payload.get(LEVEL).asInt();
        return SkillMatchCalculator.Alternative.numeric(term.id(),level,term.target(),term.floor());
    }
}
