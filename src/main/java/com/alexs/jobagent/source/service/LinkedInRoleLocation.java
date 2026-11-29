package com.alexs.jobagent.source.service;

import java.text.Normalizer;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Set;

/** Interprets dedicated role-location fields, never arbitrary company or description text. */
public final class LinkedInRoleLocation {
    private LinkedInRoleLocation() { }

    public static Set<String> countries(String location) {
        if (location == null || location.length() > 255) return Set.of();
        // Normalize only the bounded matching input; retain original evidence and fingerprints.
        String value = Normalizer.normalize(location, Normalizer.Form.NFC).toLowerCase(Locale.ROOT).strip()
                .replace("münchen", "munich").replace("österreich", "austria");
        if (value.matches(".*\\b(headquarters|head office|office address|temporary|weeks?|abroad|except|not)\\b.*")) {
            return Set.of();
        }
        Set<String> result = new LinkedHashSet<>();
        // Accept location labels/lists, not arbitrary sentences mentioning a country.
        String label = trimLocationBoundaries(value.replaceAll("\\b(remote|hybrid|on-site|onsite|only)\\b", "")
                .replace('(', ' ').replace(')', ' ').strip());
        String countryOrCity = "(?:germany|deutschland|austria|france|berlin|munich|hamburg|vienna|wien|graz|paris)";
        if (!label.matches("(?:[\\p{L}. -]+,\\s*)?" + countryOrCity
                + "(?:\\s*(?:/|,|&|and)\\s*" + countryOrCity + "){0,4}")) return Set.of();
        if (value.matches(".*\\b(germany|deutschland|berlin|munich|hamburg)\\b.*")) result.add("DE");
        if (value.matches(".*\\b(austria|vienna|wien|graz)\\b.*")) result.add("AT");
        if (value.matches(".*\\b(france|paris)\\b.*")) result.add("FR");
        return Set.copyOf(result);
    }

    private static String trimLocationBoundaries(String value) {
        int start = 0;
        int end = value.length();
        while (start < end && isLocationBoundary(value.charAt(start))) start++;
        while (end > start && isLocationBoundary(value.charAt(end - 1))) end--;
        return value.substring(start, end);
    }

    private static boolean isLocationBoundary(char value) {
        return value == '-' || value == ',' || value == ' ';
    }

    public static String arrangement(String location) {
        if (location == null || location.length() > 255) return null;
        String value = location.toLowerCase(Locale.ROOT);
        boolean remote = value.matches(".*\\b(remote|fernarbeit)\\b.*");
        boolean hybrid = value.matches(".*\\bhybrid\\b.*");
        boolean onsite = value.matches(".*\\b(on-site|onsite|vor ort)\\b.*");
        if ((remote ? 1 : 0) + (hybrid ? 1 : 0) + (onsite ? 1 : 0) != 1) return null;
        if (remote) return "REMOTE";
        if (hybrid) return "HYBRID";
        return "ONSITE";
    }
}
