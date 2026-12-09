package com.alexs.jobagent.source.service;

import java.time.DateTimeException;
import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.Map;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;

/** Normalizes source claims, never personal eligibility or independently verified publication. */
@Component
public class SourceDateNormalizer {
    private static final String UNKNOWN = "UNKNOWN";
    private static final String PRECISION = "precision";
    private static final String EXPLANATION = "explanation";
    private static final String UNUSABLE_SOURCE_DATE = "Publication date unknown: unusable source date";
    private static final String FIRST_PUBLISHED = "first_published";
    private static final String VALUE = "value";
    // Keep digit matching ASCII-only: do not enable UNICODE_CHARACTER_CLASS.
    private static final java.util.regex.Pattern WHOLE_DAYS_AGO = java.util.regex.Pattern.compile(
            "(\\d{1,4}) days? ago", java.util.regex.Pattern.CASE_INSENSITIVE);
    public Map<String, Object> normalize(String version, JsonNode row, Instant observedAt) {
        var publication = new LinkedHashMap<String, Object>();
        publication.put("kind", UNKNOWN);
        publication.put(PRECISION, UNKNOWN);
        publication.put(EXPLANATION, "Publication date unknown");
        if ("linkedin-posting-content-v1".equals(version) || "linkedin-posting-content-v2".equals(version)) {
            publication = linkedInPublication(row, observedAt);
        } else if ("himalayas-search-v1".equals(version)) {
            JsonNode value = row.path("pubDate");
            if (value.isIntegralNumber() && value.canConvertToLong() && value.asLong() > 0) {
                try {
                    publication = date(Instant.ofEpochSecond(value.asLong()).toString(), "pubDate", "SOURCE_REPORTED");
                } catch (DateTimeException outsideRange) {
                    publication.put(EXPLANATION, UNUSABLE_SOURCE_DATE);
                }
            } else if (!value.isMissingNode() && !value.isNull()) {
                publication.put(EXPLANATION, UNUSABLE_SOURCE_DATE);
            }
        } else if ("greenhouse-board-v1".equals(version) && text(row, FIRST_PUBLISHED) != null) {
            publication = date(text(row, FIRST_PUBLISHED), FIRST_PUBLISHED, "SOURCE_REPORTED");
        }
        boolean listed = "greenhouse-board-v1".equals(version) || "lever-postings-v1".equals(version);
        Map<String, Object> availability = listed
                ? Map.of("status", "OPEN", "basis", "SOURCE_PUBLISHED_LIST", "checkedAt", observedAt.toString())
                : Map.of("status", "UNVERIFIED", "basis", "NO_ACCEPTED_STATUS_EVIDENCE");
        return Map.of("version", "vacancy-dates-v1", "publication", publication, "availability", availability);
    }

    private static LinkedHashMap<String, Object> linkedInPublication(JsonNode row, Instant observedAt) {
        String reported = text(row, "postedDate");
        String relative = text(row, "postedRelative");
        var publication = date(reported, "postedDate", "PROVIDER_APPROXIMATE");
        if (relative == null) {
            return publication;
        }
        ReferenceDTO reference = reference(row, observedAt);
        publication.put("relativeWording", relative);
        publication.put("referenceTime", reference.time().toString());
        publication.put("referenceField", reference.field());
        if (reported != null) {
            publication.put("reportedWording", reported);
        }
        if (UNKNOWN.equals(publication.get("kind"))) {
            publication.put("kind", "RELATIVE");
            publication.put(PRECISION, "RELATIVE_UNINTERPRETED");
            publication.put("field", "postedRelative");
            publication.put("wording", relative);
            publication.put(EXPLANATION, "Relative source wording; no exact publication time established");
            publication.put("comparisonStatus", reported == null ? "RELATIVE_ONLY" : "ABSOLUTE_UNUSABLE");
        } else {
            publication.put("comparisonStatus", compareRelative(publication, relative, reference.time()));
        }
        return publication;
    }

    private static String compareRelative(Map<String, Object> absolute, String wording, Instant reference) {
        // Deliberately narrow: whole days only. Other wording is preserved, not guessed.
        var match = WHOLE_DAYS_AGO.matcher(wording.trim());
        if (!match.matches()) {
            return "UNINTERPRETED";
        }
        long days = Long.parseLong(match.group(1));
        if ("DATE_ONLY".equals(absolute.get("kind"))) {
            LocalDate expected = reference.atOffset(java.time.ZoneOffset.UTC).toLocalDate().minusDays(days);
            return expected.toString().equals(absolute.get(VALUE)) ? "COMPATIBLE" : "CONTRADICTORY";
        }
        var elapsed = java.time.Duration.between(Instant.parse((String) absolute.get(VALUE)), reference);
        return !elapsed.isNegative() && elapsed.compareTo(java.time.Duration.ofDays(days)) >= 0
                && elapsed.compareTo(java.time.Duration.ofDays(days + 1)) < 0 ? "COMPATIBLE" : "CONTRADICTORY";
    }

    private static LinkedHashMap<String, Object> date(String wording, String field, String precision) {
        var result = new LinkedHashMap<String, Object>();
        result.put("kind", UNKNOWN);
        result.put(PRECISION, precision);
        result.put("field", field);
        if (wording == null) {
            result.put(EXPLANATION, "Publication date unknown");
            return result;
        }
        result.put("wording", wording);
        try {
            if (wording.matches("\\d{4}-\\d{2}-\\d{2}")) {
                String day = LocalDate.parse(wording).toString();
                result.put("kind", "DATE_ONLY"); result.put(VALUE, day); result.put("day", day);
            } else {
                var timestamp = OffsetDateTime.parse(wording);
                result.put("kind", "TIMESTAMP"); result.put(VALUE, timestamp.toInstant().toString());
                result.put("day", timestamp.toInstant().atOffset(java.time.ZoneOffset.UTC).toLocalDate().toString());
                result.put("offset", timestamp.getOffset().toString());
            }
        } catch (DateTimeException invalid) {
            result.put(EXPLANATION, UNUSABLE_SOURCE_DATE);
        }
        return result;
    }

    private static String text(JsonNode row, String field) {
        JsonNode value = row.path(field);
        return value.isTextual() && !value.asText().isBlank() && value.asText().length() <= 120 ? value.asText() : null;
    }

    private static ReferenceDTO reference(JsonNode row, Instant fallback) {
        String value = text(row, "providerTimestamp");
        try {
            if (value == null) {
                return new ReferenceDTO(fallback, "observedAt");
            }
            var calendarReference = Instant.parse(value).atOffset(java.time.ZoneOffset.UTC);
            return new ReferenceDTO(calendarReference.toInstant(), "providerTimestamp");
        } catch (DateTimeException invalid) {
            return new ReferenceDTO(fallback, "observedAt");
        }
    }

    private record ReferenceDTO(Instant time, String field) { }
}
