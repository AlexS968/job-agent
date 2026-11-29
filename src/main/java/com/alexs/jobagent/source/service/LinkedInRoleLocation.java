package com.alexs.jobagent.source.service;

import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Set;

/** Interprets dedicated role-location fields, never arbitrary company or description text. */
public final class LinkedInRoleLocation {
    private LinkedInRoleLocation() { }

    public static Set<String> countries(String location) {
        if (location == null || location.length() > 255) return Set.of();
        String value = location.toLowerCase(Locale.ROOT).strip();
        if (value.matches(".*\\b(headquarters|head office|office address|temporary|weeks?|abroad|except|not)\\b.*")) {
            return Set.of();
        }
        Set<String> result = new LinkedHashSet<>();
        // Accept location labels/lists, not arbitrary sentences mentioning a country.
        String label = value.replaceAll("\\b(remote|hybrid|on-site|onsite|only)\\b", "")
                .replace('(', ' ').replace(')', ' ').strip().replaceAll("^[-, ]+|[-, ]+$", "");
        String countryOrCity = "(?:germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)";
        if (!label.matches("(?:[\\p{L}. -]+,\\s*)?" + countryOrCity
                + "(?:\\s*(?:/|,|&|and)\\s*" + countryOrCity + "){0,4}")) return Set.of();
        if (value.matches(".*\\b(germany|deutschland|berlin|munich|münchen|hamburg)\\b.*")) result.add("DE");
        if (value.matches(".*\\b(austria|österreich|vienna|wien|graz)\\b.*")) result.add("AT");
        if (value.matches(".*\\b(france|paris)\\b.*")) result.add("FR");
        return Set.copyOf(result);
    }

    public static String arrangement(String location) {
        if (location == null || location.length() > 255) return null;
        String value = location.toLowerCase(Locale.ROOT);
        boolean remote = value.matches(".*\\b(remote|fernarbeit)\\b.*");
        boolean hybrid = value.matches(".*\\bhybrid\\b.*");
        boolean onsite = value.matches(".*\\b(on-site|onsite|vor ort)\\b.*");
        if ((remote ? 1 : 0) + (hybrid ? 1 : 0) + (onsite ? 1 : 0) != 1) return null;
        return remote ? "REMOTE" : hybrid ? "HYBRID" : "ONSITE";
    }
}
