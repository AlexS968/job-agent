package com.alexs.jobagent.evaluation.service;

import com.alexs.jobagent.source.dto.SourceEvidenceDTO;
import com.alexs.jobagent.source.service.LinkedInRoleLocation;
import com.alexs.jobagent.vacancy.dto.VacancyReadDTO;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import tools.jackson.databind.JsonNode;

/** Deterministic source claims about the role, not the owner's personal authorization. */
final class LinkedInCountryEvidence {
    private static final String UNKNOWN = "UNKNOWN";
    private static final String LOCATION = "location";
    private static final String DESCRIPTION = "description";
    private static final String STATEMENT_TAIL = "\\s+([^.!?\\n]{1,200})";
    private static final Pattern ROLE_LOCATION = statementPattern("work locations?\\s*[:=]");
    private static final Pattern LIMITED_WORK = statementPattern("(?:remote )?work (?:is )?(?:limited|restricted) to");
    private static final Pattern PERMITTED_WORK = statementPattern("(?:remote )?work (?:is )?only (?:allowed|permitted) (?:from|in)");
    private static final Pattern ROLE_BASED = statementPattern("(?:this role|the role|this position) is (?:based|located) (?:only )?in");
    private static final Pattern ALLOWED_COUNTRIES = statementPattern("(?:you may|you can|employees may) work from");
    private static final Pattern RESTRICTED_CANDIDATES = statementPattern("only candidates (?:based|located) in");
    private static final List<Pattern> ROLE_PATTERNS = List.of(ROLE_LOCATION, LIMITED_WORK, PERMITTED_WORK,
            ROLE_BASED, ALLOWED_COUNTRIES, RESTRICTED_CANDIDATES);
    private static final Pattern PROHIBITION = Pattern.compile(
            "(?i)(?:cannot|may not|not permitted to) work from\\s+([^.!?\\n]{1,120})");

    private LinkedInCountryEvidence() { }

    private static Pattern statementPattern(String prefix) {
        return Pattern.compile(prefix + STATEMENT_TAIL, Pattern.CASE_INSENSITIVE);
    }

    static CountryEvidencePolicy.CountryEvidence assess(VacancyReadDTO vacancy, SourceEvidenceDTO source,
                                                         JsonNode raw, String country) {
        boolean acquired = ("linkedin-posting-content-v1".equals(source.inputVersion()) || "linkedin-posting-content-v2".equals(source.inputVersion()));
        if (!acquired && !"linkedin-alert-v1".equals(source.inputVersion())) {
            return result(UNKNOWN, "Unsupported LinkedIn observation", source, "input_version");
        }
        String location = acquired && raw.path(LOCATION).isTextual() ? raw.path(LOCATION).asText() : null;
        if (location != null && !location.equals(vacancy.location())) {
            return result(UNKNOWN, "Posting location does not match the current vacancy", source, LOCATION);
        }
        LocationEvidence selected = selectLocation(location, source.cardLocation());
        if (selected.conflict()) {
            return result(UNKNOWN, "Conflicting role locations: posting " + location + "; card " + source.cardLocation(),
                    source, "location + card location");
        }
        DescriptionEvidence description = assessDescription(acquired ? vacancy.description() : null, country);
        if (description.reviewReason() != null) {
            return result(UNKNOWN, description.reviewReason(), source, DESCRIPTION);
        }
        if (description.countries() != null) {
            return explicitResult(selected, description, source, country);
        }
        return locationResult(selected, description.temporaryAllowance(), source, country);
    }

    private static LocationEvidence selectLocation(String location, String cardLocation) {
        Set<String> posting = LinkedInRoleLocation.countries(location);
        Set<String> card = LinkedInRoleLocation.countries(cardLocation);
        boolean conflict = !posting.isEmpty() && !card.isEmpty() && !posting.equals(card);
        return posting.isEmpty() ? new LocationEvidence(card, cardLocation, "card location", conflict)
                : new LocationEvidence(posting, location, LOCATION, conflict);
    }

    private static DescriptionEvidence assessDescription(String description, String country) {
        if (description == null) return DescriptionEvidence.empty();
        String prohibited = prohibition(description, country);
        if (prohibited != null) return DescriptionEvidence.review(prohibited);
        StatementCursor cursor = new StatementCursor(description);
        DescriptionEvidence state = DescriptionEvidence.empty();
        Statement statement = cursor.next();
        while (statement != null) {
            state = applyStatement(state, statement);
            if (state.reviewReason() != null) return state;
            statement = cursor.next();
        }
        return state;
    }

    private static String prohibition(String description, String country) {
        var prohibited = PROHIBITION.matcher(description);
        while (prohibited.find()) {
            if (LinkedInRoleLocation.countries(prohibited.group(1)).contains(country)) {
                return "Explicit work-location restriction: " + prohibited.group();
            }
        }
        return null;
    }

    private static DescriptionEvidence applyStatement(DescriptionEvidence previous, Statement statement) {
        // A short stay abroad is not permission for ongoing work in that country.
        if (statement.text().toLowerCase(Locale.ROOT).matches(".*\\b(weeks?|days?|temporary|abroad)\\b.*")) {
            return new DescriptionEvidence(previous.countries(), previous.excerpt(), statement.text(), null);
        }
        Set<String> stated = LinkedInRoleLocation.countries(statement.location());
        if (stated.isEmpty()) {
            return needsReview(statement.text())
                    ? DescriptionEvidence.review("Explicit role-location statement needs review: " + statement.text())
                    : previous;
        }
        if (previous.countries() != null && !previous.countries().equals(stated)) {
            return DescriptionEvidence.review("Conflicting explicit work-location statements");
        }
        return new DescriptionEvidence(stated, statement.text(), previous.temporaryAllowance(), null);
    }

    private static boolean needsReview(String statement) {
        String wording = statement.toLowerCase(Locale.ROOT);
        return wording.contains("limited") || wording.contains("restricted") || wording.contains("only")
                || wording.contains("based") || wording.contains("located") || wording.startsWith("work location");
    }

    private static CountryEvidencePolicy.CountryEvidence explicitResult(LocationEvidence location,
            DescriptionEvidence description, SourceEvidenceDTO source, String country) {
        Set<String> explicit = description.countries();
        if (!location.countries().isEmpty() && !explicit.containsAll(location.countries())) {
            return result(UNKNOWN, "Conflicting role location " + location.location() + "; " + description.excerpt(),
                    source, location.field() + " + description");
        }
        boolean confirmed = explicit.contains(country);
        return result(confirmed ? "CONFIRMED" : UNKNOWN,
                (confirmed ? "Supported ongoing role work location: " : "Explicit work-location restriction: ")
                        + description.excerpt(), source, DESCRIPTION);
    }

    private static CountryEvidencePolicy.CountryEvidence locationResult(LocationEvidence location,
            String temporaryAllowance, SourceEvidenceDTO source, String country) {
        boolean supported = location.countries().contains(country);
        if (!supported && temporaryAllowance != null) {
            return result(UNKNOWN, "Short work-abroad allowance is not ongoing permission: " + temporaryAllowance,
                    source, DESCRIPTION);
        }
        if (!location.countries().isEmpty()) {
            return result(supported ? "CONFIRMED" : UNKNOWN,
                    (supported ? "Role work location: " : "Role location supports another country: ")
                            + location.location(), source, location.field());
        }
        return result(UNKNOWN, location.location() == null ? "Role work location is not supplied"
                : "Role location does not establish this country: " + location.location(), source, location.field());
    }

    private record LocationEvidence(Set<String> countries, String location, String field, boolean conflict) { }
    private record Statement(String text, String location) { }
    private record DescriptionEvidence(Set<String> countries, String excerpt, String temporaryAllowance, String reviewReason) {
        static DescriptionEvidence empty() { return new DescriptionEvidence(null, null, null, null); }
        static DescriptionEvidence review(String reason) { return new DescriptionEvidence(null, null, null, reason); }
    }

    /** Merge the small named patterns in original text/alternative order, without
     * rescanning exhausted patterns or accepting matches inside an earlier statement. */
    private static final class StatementCursor {
        private final List<Matcher> matchers;
        private final boolean[] available;
        private int position;

        private StatementCursor(String description) {
            matchers = ROLE_PATTERNS.stream().map(pattern -> pattern.matcher(description)).toList();
            available = new boolean[matchers.size()];
            for (int i = 0; i < matchers.size(); i++) available[i] = matchers.get(i).find();
        }

        private Statement next() {
            Matcher selected = null;
            for (int i = 0; i < matchers.size(); i++) {
                Matcher matcher = matchers.get(i);
                if (available[i] && matcher.start() < position) available[i] = matcher.find(position);
                if (available[i] && (selected == null || matcher.start() < selected.start())) selected = matcher;
            }
            if (selected == null) return null;
            position = selected.end();
            return new Statement(selected.group(), selected.group(1));
        }
    }

    private static CountryEvidencePolicy.CountryEvidence result(String status, String reason,
                                                                  SourceEvidenceDTO source, String field) {
        String text = "source " + source.sourceItemId() + ", " + field
                + (field.contains("card") ? " (observation " + source.cardSourceItemId() + ")" : "") + ": " + reason;
        text = text.replaceAll("[\\p{Cntrl}]", " ");
        return new CountryEvidencePolicy.CountryEvidence(status, text.substring(0, Math.min(320, text.length())));
    }
}
