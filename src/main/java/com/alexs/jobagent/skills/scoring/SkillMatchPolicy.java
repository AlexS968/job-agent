package com.alexs.jobagent.skills.scoring;

import java.util.List;

/** Approved v2.0 constants. Targets and eligibility floors have independent meanings. */
public final class SkillMatchPolicy {
    private SkillMatchPolicy() {}
    public static final String VERSION = "v2.0";
    public static final String EXTRACTION_VERSION = "skill-requirements-v2.2";
    public static final String DEPENDENCY_VERSION = "skill-dependencies-v1";

    private static final tools.jackson.databind.JsonNode RULES=readRules();
    private static tools.jackson.databind.JsonNode readRules() {
        try(var stream=SkillMatchPolicy.class.getResourceAsStream("/skills/scoring-rules-v2.json")) {
            var rules=new tools.jackson.databind.json.JsonMapper().readTree(java.util.Objects.requireNonNull(stream));
            if(!EXTRACTION_VERSION.equals(rules.path("version").asString()))throw new IllegalStateException("Scoring rules identity mismatch");
            return rules;
        } catch(java.io.IOException failure) {
            throw new java.io.UncheckedIOException(failure);
        }
    }

    public static int languageLevel(String level) {
        String key;
        if (level.equalsIgnoreCase("native")) {
            key = "native";
        } else if (level.equalsIgnoreCase("none")) {
            key = "none";
        } else {
            key = level.toUpperCase(java.util.Locale.ROOT);
        }
        var value=RULES.path("cefr").get(key);
        if(value==null)throw new IllegalArgumentException("Unrecognized language level");
        return value.asInt();
    }

    public static int wordTarget(String word) {
        var value=RULES.path("wordTargets").get(word.toLowerCase(java.util.Locale.ROOT));
        if(value==null)throw new IllegalArgumentException("Unrecognized worded level");
        return value.asInt();
    }

    public static String classification(String kind,String name) {
        for (var value : RULES.path("hardKinds")) {
            if (value.asString().equals(kind)) {
                return "HARD";
            }
        }
        if (kind.equals("COMPETENCY")) {
            for (var value : RULES.path("softNames")) {
                if (value.asString().equals(name.toLowerCase(java.util.Locale.ROOT))) {
                    return "SOFT";
                }
            }
        }
        return "UNCLASSIFIED";
    }
    private static final List<Double> COEFFICIENTS = List.of(0d, .2, .5, .8, 1d);
    static final double REQUIRED_SHARE = .8;
    static final double PREFERRED_SHARE = .2;
    static final double BLOCKER_CAP = 25;
    static final double SEVERE_CAP = 60;
    static final double SCALE = 100;
    static final int CORE_WEIGHT = 2;
    static final int ORDINARY_WEIGHT = 1;
    static final double MENTION_WEIGHT = .5;
    static final double MIN_COVERAGE = .5;
    public static final int DEFAULT_TARGET = 3;
    public static final int DEFAULT_FLOOR = 2;
    private static final List<Double> YEAR_THRESHOLDS = List.of(1d, 3d, 5d);

    public static int yearsTarget(double years) {
        if (!Double.isFinite(years) || years < 0) throw new IllegalArgumentException("Invalid years");
        return 1 + (int) YEAR_THRESHOLDS.stream().filter(threshold -> years >= threshold).count();
    }

    static double fulfilment(int level, int target) {
        return Math.min(1, COEFFICIENTS.get(level) / COEFFICIENTS.get(target));
    }
}
