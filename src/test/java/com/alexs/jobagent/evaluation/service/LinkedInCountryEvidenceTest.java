package com.alexs.jobagent.evaluation.service;

import static org.junit.jupiter.api.Assertions.*;

import com.alexs.jobagent.source.dto.SourceEvidenceDTO;
import com.alexs.jobagent.vacancy.dto.VacancyReadDTO;
import java.util.Map;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

class LinkedInCountryEvidenceTest {
    private final JsonMapper json = new JsonMapper();
    private final CountryEvidencePolicy policy = new CountryEvidencePolicy(json);

    @Test
    void dedicatedLocationsHaveEquivalentMeaningAcrossTrustedSources() {
        for (var example : Map.of("Berlin, Germany", "DE", "Vienna, Austria", "AT",
                "Germany (Remote)", "DE", "Austria (Hybrid)", "AT").entrySet()) {
            String location = example.getKey();
            String selected = example.getValue();
            var linkedin = linkedin(location, null, null, selected);
            var lever = new SourceEvidenceDTO(1, "https://example.test/1", json.writeValueAsString(
                    Map.of("categories", Map.of("location", location))), "lever-postings-v1", "v1");
            var greenhouse = new SourceEvidenceDTO(1, "https://example.test/1", json.writeValueAsString(
                    Map.of("location", Map.of("name", location))), "greenhouse-board-v1", "v1");
            assertEquals("CONFIRMED", linkedin.status(), location);
            for (var source : new SourceEvidenceDTO[]{lever, greenhouse}) {
                String namespace = source.inputVersion().startsWith("lever") ? "lever:global:demo" : "greenhouse:demo";
                assertEquals(linkedin.status(), policy.assess(vacancy(namespace, location, ""), source, selected).status());
            }
            assertEquals("UNKNOWN", linkedin(location, null, null, "DE".equals(selected) ? "AT" : "DE").status());
        }
    }

    @Test
    void cardLocationIsAttributedAndArrangementsAreNotEligibility() {
        var card = new SourceEvidenceDTO(3, "https://www.linkedin.com/jobs/view/7001/", "{}",
                "linkedin-alert-v1", "v1", 3L, "Austria (Hybrid)");
        var result = policy.assess(vacancy("linkedin", null, null), card, "AT");
        assertEquals("CONFIRMED", result.status());
        assertTrue(result.evidence().contains("card location (observation 3)"));
        for (String location : new String[]{"Remote Europe", "Worldwide", "Headquarters: Germany",
                "Germany / Austria", "Remote"}) {
            // A genuinely multilateral dedicated field is allowed; generic scopes and HQ are not.
            String expected = "Germany / Austria".equals(location) ? "CONFIRMED" : "UNKNOWN";
            assertEquals(expected, linkedin(location, null, null, "DE").status(), location);
        }
    }

    @Test
    void roleRestrictionsAndConflictsRemainExplainableUnknowns() {
        var france = linkedin("Remote Europe", "Remote work is limited to France.", null, "DE");
        assertEquals("UNKNOWN", france.status());
        assertTrue(france.evidence().contains("Explicit work-location restriction"));
        assertTrue(france.evidence().contains("France"));
        assertTrue(france.evidence().contains("description"));
        assertEquals("UNKNOWN", linkedin("Berlin, Germany", "This role is based in France only.", null, "DE").status());
        var conflict = linkedin("Berlin, Germany", "", "Vienna, Austria", "DE");
        assertEquals("UNKNOWN", conflict.status());
        assertTrue(conflict.evidence().contains("Conflicting"));
        assertEquals("UNKNOWN", linkedin("Remote Europe", "Our headquarters are in Austria.", null, "AT").status());
        assertEquals("UNKNOWN", linkedin("Berlin, Germany", "Employees may work from Austria for 12 weeks per year.", null, "AT").status());
        assertTrue(linkedin("Berlin, Germany", "Employees may work from Austria for 12 weeks per year.", null, "AT")
                .evidence().contains("12 weeks"));
        assertEquals("CONFIRMED", linkedin("Berlin, Germany", "Employees may work from Austria for 12 weeks per year.", null, "DE").status());
        assertEquals("UNKNOWN", linkedin("Austria", "You may not work from Austria.", null, "AT").status());
        for (String country : new String[]{"DE", "AT"}) {
            assertEquals("CONFIRMED", linkedin("Remote Europe", "You may work from Germany and Austria.", null, country).status());
        }
    }

    @Test
    void missingMismatchedAndMalformedEvidenceCannotConfirm() {
        assertEquals("UNKNOWN", linkedin(null, "Java backend", null, "DE").status());
        var raw = new SourceEvidenceDTO(1, "https://example.test/1", "{bad", "linkedin-posting-content-v1", "v1");
        assertEquals("UNKNOWN", policy.assess(vacancy("linkedin", "Germany", ""), raw, "DE").status());
        raw = new SourceEvidenceDTO(1, "https://example.test/1", "{\"location\":\"Germany\"}", "linkedin-posting-content-v1", "v1");
        assertEquals("UNKNOWN", policy.assess(vacancy("linkedin", "Austria", ""), raw, "DE").status());
        assertEquals("UNKNOWN", linkedin("Germany", "", null, "FR").status());
    }

    @Test
    void arrangementUsesDedicatedLocationWithoutEstablishingPersonalAuthorization() {
        var profile = new com.alexs.jobagent.evaluation.dto.LoadedProfileDTO(
                new com.alexs.jobagent.evaluation.dto.SearchProfileDTO("synthetic", "v1", "AT",
                        java.util.List.of("Backend"), java.util.List.of(), java.util.List.of(),
                        java.util.List.of("HYBRID"), java.util.List.of(), true, null), "a".repeat(64));
        var source = new SourceEvidenceDTO(1, "https://www.linkedin.com/jobs/view/7001/", "{}",
                "linkedin-alert-v1", "v1", 1L, "Austria (Hybrid)");
        var result = new RuleEvaluationPolicy(json).evaluate(vacancy("linkedin", null, null), source, profile, "b".repeat(64));
        assertEquals("EXCLUDED", result.decision());
        assertTrue(result.reasons().contains("EXPLICIT_ARRANGEMENT_EXCLUSION"));
        assertTrue(result.unknowns().contains("WORK_ELIGIBILITY_UNCONFIRMED"));
        assertTrue(result.evidence().contains("source role-location arrangement: HYBRID"));
    }

    private CountryEvidencePolicy.CountryEvidence linkedin(String location, String description, String card, String country) {
        var raw = new java.util.HashMap<String, String>();
        if (location != null) raw.put("location", location);
        var source = new SourceEvidenceDTO(2, "https://www.linkedin.com/jobs/view/7001/",
                json.writeValueAsString(raw), "linkedin-posting-content-v1", "v1", card == null ? null : 1L, card);
        return policy.assess(vacancy("linkedin", location, description), source, country);
    }

    private static VacancyReadDTO vacancy(String namespace, String location, String description) {
        return new VacancyReadDTO(1, namespace, "Java Backend Engineer", location, description, "a".repeat(64));
    }
}
