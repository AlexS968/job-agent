package com.alexs.jobagent.evaluation.service;

import com.alexs.jobagent.source.dto.SourceEvidenceDTO;
import com.alexs.jobagent.source.service.LinkedInRoleLocation;
import com.alexs.jobagent.vacancy.dto.VacancyReadDTO;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;
import tools.jackson.databind.JsonNode;

/** Deterministic source claims about the role, not the owner's personal authorization. */
final class LinkedInCountryEvidence {
    private static final String UNKNOWN = "UNKNOWN";
    private static final Pattern ROLE_SCOPE = Pattern.compile(
            "(?i)(?:work location(?:s)?\\s*[:=]|(?:remote )?work (?:is )?(?:limited|restricted) to|"
            + "(?:remote )?work (?:is )?only (?:allowed|permitted) (?:from|in)|"
            + "(?:this role|the role|this position) is (?:based|located) (?:only )?in|"
            + "(?:you may|you can|employees may) work from|only candidates (?:based|located) in)\\s+([^.!?\\n]{1,200})");
    private static final Pattern PROHIBITION = Pattern.compile(
            "(?i)(?:cannot|may not|not permitted to) work from\\s+([^.!?\\n]{1,120})");

    private LinkedInCountryEvidence() { }

    static CountryEvidencePolicy.CountryEvidence assess(VacancyReadDTO vacancy, SourceEvidenceDTO source,
                                                         JsonNode raw, String country) {
        boolean acquired = "linkedin-posting-content-v1".equals(source.inputVersion());
        if (!acquired && !"linkedin-alert-v1".equals(source.inputVersion())) {
            return result(UNKNOWN, "Unsupported LinkedIn observation", source, "input_version");
        }
        String location = acquired && raw.path("location").isTextual() ? raw.path("location").asText() : null;
        if (location != null && !location.equals(vacancy.location())) {
            return result(UNKNOWN, "Posting location does not match the current vacancy", source, "location");
        }
        Set<String> posting = LinkedInRoleLocation.countries(location);
        Set<String> card = LinkedInRoleLocation.countries(source.cardLocation());
        if (!posting.isEmpty() && !card.isEmpty() && !posting.equals(card)) {
            return result(UNKNOWN, "Conflicting role locations: posting " + location + "; card " + source.cardLocation(),
                    source, "location + card location");
        }
        Set<String> supported = posting.isEmpty() ? card : posting;
        String selectedLocation = posting.isEmpty() ? source.cardLocation() : location;
        String field = posting.isEmpty() ? "card location" : "location";
        String description = acquired ? vacancy.description() : null;
        String temporaryAllowance = null;
        if (description != null) {
            var prohibited = PROHIBITION.matcher(description);
            while (prohibited.find()) {
                if (LinkedInRoleLocation.countries(prohibited.group(1)).contains(country)) {
                    return result(UNKNOWN, "Explicit work-location restriction: " + prohibited.group(), source, "description");
                }
            }
            var scope = ROLE_SCOPE.matcher(description);
            Set<String> explicit = null;
            String excerpt = null;
            while (scope.find()) {
                String statement = scope.group();
                // A short stay abroad is not permission for ongoing work in that country.
                if (statement.toLowerCase(Locale.ROOT).matches(".*\\b(weeks?|days?|temporary|abroad)\\b.*")) {
                    temporaryAllowance = statement;
                    continue;
                }
                Set<String> stated = LinkedInRoleLocation.countries(scope.group(1));
                if (stated.isEmpty()) {
                    String wording = statement.toLowerCase(Locale.ROOT);
                    if (wording.contains("limited") || wording.contains("restricted") || wording.contains("only")
                            || wording.contains("based") || wording.contains("located") || wording.startsWith("work location")) {
                        return result(UNKNOWN, "Explicit role-location statement needs review: " + statement, source, "description");
                    }
                    continue;
                }
                if (explicit != null && !explicit.equals(stated)) {
                    return result(UNKNOWN, "Conflicting explicit work-location statements", source, "description");
                }
                explicit = stated;
                excerpt = statement;
            }
            if (explicit != null) {
                if (!supported.isEmpty() && !explicit.containsAll(supported)) {
                    return result(UNKNOWN, "Conflicting role location " + selectedLocation + "; " + excerpt,
                            source, field + " + description");
                }
                return result(explicit.contains(country) ? "CONFIRMED" : UNKNOWN,
                        (explicit.contains(country) ? "Supported ongoing role work location: " : "Explicit work-location restriction: ")
                                + excerpt, source, "description");
            }
        }
        if (!supported.contains(country) && temporaryAllowance != null) {
            return result(UNKNOWN, "Short work-abroad allowance is not ongoing permission: " + temporaryAllowance,
                    source, "description");
        }
        if (!supported.isEmpty()) {
            return result(supported.contains(country) ? "CONFIRMED" : UNKNOWN,
                    (supported.contains(country) ? "Role work location: " : "Role location supports another country: ")
                            + selectedLocation, source, field);
        }
        return result(UNKNOWN, selectedLocation == null ? "Role work location is not supplied"
                : "Role location does not establish this country: " + selectedLocation, source, field);
    }

    private static CountryEvidencePolicy.CountryEvidence result(String status, String reason,
                                                                  SourceEvidenceDTO source, String field) {
        String text = "source " + source.sourceItemId() + ", " + field
                + (field.contains("card") ? " (observation " + source.cardSourceItemId() + ")" : "") + ": " + reason;
        text = text.replaceAll("[\\p{Cntrl}]", " ");
        return new CountryEvidencePolicy.CountryEvidence(status, text.substring(0, Math.min(320, text.length())));
    }
}
