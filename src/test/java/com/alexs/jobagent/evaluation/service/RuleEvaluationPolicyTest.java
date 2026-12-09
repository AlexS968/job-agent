package com.alexs.jobagent.evaluation.service;

import static org.junit.jupiter.api.Assertions.*;

import com.alexs.jobagent.evaluation.dto.LoadedProfileDTO;
import com.alexs.jobagent.evaluation.dto.SearchProfileDTO;
import com.alexs.jobagent.source.dto.SourceEvidenceDTO;
import com.alexs.jobagent.vacancy.dto.VacancyReadDTO;
import java.util.List;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

class RuleEvaluationPolicyTest {
    private final RuleEvaluationPolicy policy = new RuleEvaluationPolicy(new JsonMapper());
    private final LoadedProfileDTO profile = new LoadedProfileDTO(new SearchProfileDTO("fictional", "v1", "DE",
            List.of("Senior Java", "Backend Engineer"), List.of("Application Manager"),
            List.of("Intern"), List.of("ONSITE"), List.of("Berlin"), true,
            new SearchProfileDTO.SalaryPreferenceDTO(60000, "EUR", "YEAR")), "a".repeat(64));

    @Test
    void persistedFactsAreAuthoritativeAndMissingFactsDoNotTriggerExtraction() {
        var vacancy=new VacancyReadDTO(1,"linkedin","Senior Java Engineer","Berlin (Remote)","Employer", "a".repeat(64));
        String raw="{\"description\":\"Salary: EUR 80000 annually\"}";
        String facts="{\"version\":\"linkedin-salary-facts-v2\",\"salaryStatus\":\"STATED\",\"salary\":{\"minSalary\":210000,\"maxSalary\":300000,\"currency\":\"USD\",\"period\":\"year\"}}";
        var source=new SourceEvidenceDTO(1,"https://www.linkedin.com/jobs/view/123456/",raw,"linkedin-posting-content-v2","v1",null,null,facts);
        var result=policy.evaluate(vacancy,source,profile,"a".repeat(64));
        assertTrue(result.unknowns().contains("SALARY_NOT_COMPARABLE"));
        assertFalse(result.reasons().contains("SALARY_MEETS_SOFT_PREFERENCE"));
        var missing=new SourceEvidenceDTO(1,source.originalUrl(),raw,source.inputVersion(),"v1");
        var unavailable=policy.evaluate(vacancy,missing,profile,"a".repeat(64));
        assertTrue(unavailable.unknowns().contains("SALARY_FACTS_UNAVAILABLE"));
        assertFalse(unavailable.unknowns().contains("SALARY_UNKNOWN"));
        assertEquals(com.alexs.jobagent.source.service.LinkedInSalaryFactsExtractor.VERSION.replace("-facts-","-"),
                RuleEvaluationPolicy.LINKEDIN_SALARY_VERSION.substring("rules-".length()));
    }

    @Test
    void legacyAcquiredDescriptionsAreNotReextractedByTheNewContract() {
        var vacancy=new VacancyReadDTO(1,"linkedin","Senior Java Engineer","Berlin (Remote)","Employer", "a".repeat(64));
        var source=new SourceEvidenceDTO(1,"https://www.linkedin.com/jobs/view/123456/",
                "{\"description\":\"Salary: USD 210000–300000 annually\"}","linkedin-posting-content-v1","linkedin-content-normalization-v1");
        assertEquals("rules-linkedin-location-v1",RuleEvaluationPolicy.versionFor(RuleEvaluationPolicy.VERSION,"linkedin",source.inputVersion()));
        assertEquals("rules-linkedin-salary-v2",RuleEvaluationPolicy.versionFor(RuleEvaluationPolicy.VERSION,"linkedin","linkedin-posting-content-v2"));
        String oldInputVersion=source.inputVersion();
        assertThrows(IllegalArgumentException.class, () -> RuleEvaluationPolicy.versionFor(RuleEvaluationPolicy.LINKEDIN_SALARY_VERSION,"linkedin",oldInputVersion));
        assertThrows(IllegalArgumentException.class, () -> RuleEvaluationPolicy.versionFor(RuleEvaluationPolicy.LINKEDIN_SALARY_VERSION,"himalayas","linkedin-posting-content-v2"));
        var result=policy.evaluate(vacancy,source,profile,"a".repeat(64));
        assertTrue(result.unknowns().contains("SALARY_UNKNOWN"));
        assertFalse(result.unknowns().contains("SALARY_NOT_COMPARABLE"));
    }

    @Test
    void acquiredSalaryComparisonIsNotMistakenForMissingEvidence() {
        var vacancy=new VacancyReadDTO(1,"linkedin","Senior Java Engineer","Berlin (Remote)","Employer", "a".repeat(64));
        for (String text:List.of("Salary: USD 210,000–300,000 annually", "Salary: EUR 80000 annually", "Competitive salary", "Java development")) {
            String raw=new JsonMapper().writeValueAsString(java.util.Map.of("description",text));
            var source=new SourceEvidenceDTO(1,"https://www.linkedin.com/jobs/view/123456/",raw,"linkedin-posting-content-v2","linkedin-content-normalization-v1",null,null,
                    new com.alexs.jobagent.source.service.LinkedInSalaryFactsExtractor(new JsonMapper()).extract(raw).toString());
            var result=policy.evaluate(vacancy,source,profile,"a".repeat(64));
            if (text.contains("USD")) {
                assertTrue(result.unknowns().contains("SALARY_NOT_COMPARABLE"));
                assertFalse(result.unknowns().contains("SALARY_UNKNOWN"));
            } else if (text.contains("EUR")) assertTrue(result.reasons().contains("SALARY_MEETS_SOFT_PREFERENCE"));
            else if (text.contains("Competitive")) assertTrue(result.unknowns().contains("SALARY_EVIDENCE_UNRESOLVED"));
            else assertTrue(result.unknowns().contains("SALARY_UNKNOWN"));
        }
    }

    @Test
    void preferredCountryRemoteIsSuitableEvenWithMissingOrLowSalary() {
        var missing = evaluate("Senior Java Engineer", "{\"evaluationEvidence\":{\"arrangement\":\"REMOTE\","
                + "\"remoteScope\":\"COUNTRY\",\"eligibleCountries\":[\"DE\"]}}");
        assertEquals("SUITABLE", missing.decision());
        assertEquals(1, missing.preferenceRank());
        assertTrue(missing.reasons().contains("PREFERRED_ROLE"));
        assertTrue(missing.unknowns().contains("SALARY_UNKNOWN"));
        assertTrue(missing.evidence().stream().anyMatch(value -> value.startsWith("title:")));
        assertEquals("https://jobs.example/1", missing.originalUrl());

        var low = evaluate("Senior Java Engineer", "{\"evaluationEvidence\":{\"arrangement\":\"REMOTE\","
                + "\"remoteScope\":\"COUNTRY\",\"eligibleCountries\":[\"DE\"],"
                + "\"salary\":{\"amount\":45000,\"currency\":\"EUR\",\"period\":\"YEAR\"}}}");
        assertEquals("SUITABLE", low.decision());
        assertTrue(low.reasons().contains("SALARY_BELOW_SOFT_PREFERENCE"));
    }

    @Test
    void euRemoteAndAcceptableHybridAreRankedAfterCountryRemote() {
        var eu = evaluate("Backend Engineer", "{\"evaluationEvidence\":{\"arrangement\":\"REMOTE\","
                + "\"remoteScope\":\"EU\",\"eligibleCountries\":[\"DE\"]}}");
        var hybrid = evaluate("Application Manager", "{\"evaluationEvidence\":{\"arrangement\":\"HYBRID\","
                + "\"hybridLocation\":\"Berlin\"}}");
        assertEquals("SUITABLE", eu.decision());
        assertEquals(2, eu.preferenceRank());
        assertEquals("SUITABLE", hybrid.decision());
        assertEquals(3, hybrid.preferenceRank());
        assertTrue(hybrid.reasons().contains("RESERVE_ROLE"));
    }

    @Test
    void genericRemoteLabelAndUnknownRoleNeverProveEligibilityOrSkillFit() {
        var live = policy.evaluate(new VacancyReadDTO(1, "lever:global:example", "Backend Engineer", "Remote",
                        "Germany mentioned here", "b".repeat(64)),
                new SourceEvidenceDTO(1, "https://jobs.example/1", "{\"workplaceType\":\"remote\"}", "v1", "v1"),
                profile, "c".repeat(64));
        assertEquals("NEEDS_REVIEW", live.decision());
        assertTrue(live.unknowns().contains("WORK_ELIGIBILITY_UNCONFIRMED"));
        assertFalse(live.reasons().contains("CONFIRMED_COUNTRY_REMOTE"));
        var role = evaluate("Office Coordinator", "{\"evaluationEvidence\":{\"arrangement\":\"REMOTE\","
                + "\"remoteScope\":\"COUNTRY\",\"eligibleCountries\":[\"DE\"]}}");
        assertEquals("NEEDS_REVIEW", role.decision());
        assertTrue(role.unknowns().contains("ROLE_NOT_ESTABLISHED"));
    }

    @Test
    void leverOnSiteLabelIsExcludedButUnknownLabelRemainsForReview() {
        var lever = new VacancyReadDTO(1, "lever:global:example", "Backend Engineer", "Berlin", null,
                "b".repeat(64));
        var onSite = policy.evaluate(lever, new SourceEvidenceDTO(1, "https://jobs.example/1", """
                {"id":"listing-1","text":"Backend Engineer","categories":{"location":"Berlin"},
                 "workplaceType":"on-site"}
                """, "lever-postings-v1", "lever-normalization-v1"), profile, "c".repeat(64));
        assertEquals("EXCLUDED", onSite.decision());
        assertTrue(onSite.reasons().contains("EXPLICIT_ARRANGEMENT_EXCLUSION"));
        assertTrue(onSite.evidence().contains("source workplace label: on-site"));

        var unknown = policy.evaluate(lever, new SourceEvidenceDTO(2, "https://jobs.example/1", """
                {"id":"listing-1","workplaceType":"field-based"}
                """, "lever-postings-v1", "lever-normalization-v1"), profile, "c".repeat(64));
        assertEquals("NEEDS_REVIEW", unknown.decision());
        assertFalse(unknown.reasons().contains("EXPLICIT_ARRANGEMENT_EXCLUSION"));
        assertTrue(unknown.unknowns().contains("WORK_ELIGIBILITY_UNCONFIRMED"));
        assertTrue(unknown.evidence().contains("source workplace label: field-based"));
    }

    @Test
    void explicitExclusionsAndContradictionsAreConservative() {
        assertEquals("EXCLUDED", evaluate("Senior Java Intern", "{}").decision());
        assertEquals("EXCLUDED", evaluate("Backend Engineer", "{\"evaluationEvidence\":{\"arrangement\":\"ONSITE\"}}")
                .decision());
        var denied = evaluate("Backend Engineer", "{\"evaluationEvidence\":{\"arrangement\":\"REMOTE\","
                + "\"remoteScope\":\"COUNTRY\",\"excludedCountries\":[\"DE\"]}}");
        assertEquals("EXCLUDED", denied.decision());
        var conflict = evaluate("Backend Engineer", "{\"evaluationEvidence\":{\"arrangement\":\"REMOTE\","
                + "\"remoteScope\":\"COUNTRY\",\"eligibleCountries\":[\"DE\"],"
                + "\"excludedCountries\":[\"DE\"]}}");
        assertEquals("NEEDS_REVIEW", conflict.decision());
        assertTrue(conflict.unknowns().contains("CONFLICTING_COUNTRY_ELIGIBILITY"));
    }

    @Test
    void unsupportedSalaryComparisonStaysUnknown() {
        var result = evaluate("Backend Engineer", "{\"evaluationEvidence\":{\"arrangement\":\"REMOTE\","
                + "\"remoteScope\":\"COUNTRY\",\"eligibleCountries\":[\"DE\"],"
                + "\"salary\":{\"amount\":90000,\"currency\":\"USD\",\"period\":\"MONTH\"}}}");
        assertEquals("SUITABLE", result.decision());
        assertTrue(result.unknowns().contains("SALARY_NOT_COMPARABLE"));
    }

    private com.alexs.jobagent.evaluation.dto.VacancyEvaluationDTO evaluate(String title, String raw) {
        return policy.evaluate(new VacancyReadDTO(1, "synthetic-board", title, "Remote", null, null),
                new SourceEvidenceDTO(1, "https://jobs.example/1", raw, "v1", "v1"), profile, "c".repeat(64));
    }
}
