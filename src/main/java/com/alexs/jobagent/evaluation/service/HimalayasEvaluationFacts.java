package com.alexs.jobagent.evaluation.service;

import com.alexs.jobagent.source.service.HimalayasFactsExtractor;
import java.util.Locale;
import java.util.Set;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Interprets reviewed source claims; never asserts a person's legal work authorization. */
final class HimalayasEvaluationFacts {
    enum Geography { COMPATIBLE, INCOMPATIBLE, UNKNOWN }
    private static final java.util.Map<String,String> COUNTRIES = countryAliases();
    private static java.util.Map<String,String> countryAliases() {
        var aliases = new java.util.HashMap<String,String>();
        for (String code : Locale.getISOCountries()) {
            aliases.put(code.toLowerCase(Locale.ROOT),code);
            aliases.put(Locale.of("",code).getDisplayCountry(Locale.ENGLISH).toLowerCase(Locale.ROOT),code);
        }
        aliases.put("deutschland","DE");aliases.put("österreich","AT");
        aliases.put("uk","GB");aliases.put("turkey","TR");
        return java.util.Map.copyOf(aliases);
    }
    private final JsonNode facts;
    private final boolean malformedRestrictions;

    HimalayasEvaluationFacts(JsonMapper json, String raw) {
        JsonNode source = json.readTree(raw);
        malformedRestrictions = source.has("locationRestrictions") && !source.path("locationRestrictions").isArray();
        facts = json.readTree(new HimalayasFactsExtractor(json).extractEvaluationFacts(raw));
    }

    JsonNode facts() { return facts; }

    Geography geography(String country) {
        if (malformedRestrictions) return Geography.UNKNOWN;
        if (!Set.of("DE", "AT").contains(country)) return Geography.UNKNOWN;
        JsonNode restrictions = facts.path("locationRestrictions");
        boolean worldwide = "WORLDWIDE".equals(facts.path("remoteScope").asText());
        if (worldwide && restrictions.isArray() && !restrictions.isEmpty()) return Geography.UNKNOWN;
        if (worldwide) return Geography.COMPATIBLE;
        if (!restrictions.isArray() || restrictions.isEmpty()) return Geography.UNKNOWN;
        boolean allowed = false;
        boolean understood = true;
        for (JsonNode value : restrictions) {
            String normalized = value.isTextual() ? value.asText().strip().toLowerCase(Locale.ROOT) : "";
            String code = COUNTRIES.get(normalized);
            // Unknown labels are not interpreted as exclusions or worldwide permission.
            understood &= code != null;
            allowed |= country.equals(code);
        }
        if (allowed) return Geography.COMPATIBLE;
        return understood ? Geography.INCOMPATIBLE : Geography.UNKNOWN;
    }
}
