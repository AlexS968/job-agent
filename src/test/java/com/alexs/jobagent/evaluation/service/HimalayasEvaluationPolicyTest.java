package com.alexs.jobagent.evaluation.service;

import static org.junit.jupiter.api.Assertions.*;
import com.alexs.jobagent.evaluation.dto.*;
import com.alexs.jobagent.source.dto.SourceEvidenceDTO;
import com.alexs.jobagent.vacancy.dto.VacancyReadDTO;
import com.alexs.jobagent.vacancy.service.CandidateAssessmentPolicy;
import java.util.*;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

class HimalayasEvaluationPolicyTest {
    private final JsonMapper json = new JsonMapper();
    private final RuleEvaluationPolicy rules = new RuleEvaluationPolicy(json);
    private final CountryEvidencePolicy countries = new CountryEvidencePolicy(json);
    private final CandidateAssessmentPolicy candidates = new CandidateAssessmentPolicy();
    private final LoadedProfileDTO profile = new LoadedProfileDTO(new SearchProfileDTO("alex-de","test","DE",
            List.of("Java"),List.of("Backend"),List.of("Intern"),List.of("ONSITE"),List.of("Berlin"),true,
            new SearchProfileDTO.SalaryPreferenceDTO(60000,"EUR","YEAR")),"a".repeat(64));

    private Map<String,Object> raw(List<String> restrictions, String description) {
        return new LinkedHashMap<>(Map.of("locationRestrictions",restrictions,"description",description,
                "minSalary",65000,"maxSalary",85000,"currency","EUR","salaryPeriod","annual","employmentType","Full Time"));
    }
    private SourceEvidenceDTO source(Map<String,Object> raw) {
        return new SourceEvidenceDTO(42,"https://example.test/role",json.writeValueAsString(raw),"himalayas-search-v1","v1");
    }
    private VacancyReadDTO vacancy(String title) {
        return new VacancyReadDTO(7,"himalayas",title,"Office: Austria","Java backend services","d".repeat(64));
    }
    private VacancyEvaluationDTO evaluate(Map<String,Object> raw,String title) {
        var v=vacancy(title);
        return rules.evaluateCandidate(v,source(raw),profile,rules.revision(v,source(raw)),
                candidates.assessHimalayas(title,v.description()));
    }
    @Test void sourceGeographyDoesNotAssertPersonalAuthorization() {
        var worldwide=raw(List.of(),"<p>Remote (Globally)</p>");
        var germany=raw(List.of("Germany"),"<p>100% Remote</p>");
        for (var data:List.of(worldwide,germany)) {
            var country=countries.assess(vacancy("Java Engineer"),source(data),"DE");
            assertEquals("CONFIRMED",country.status());
            assertTrue(country.evidence().contains("personal work authorization not assessed"));
            var result=evaluate(data,"Java Engineer");
            assertEquals("SUITABLE",result.decision());
            assertFalse(result.unknowns().contains("WORK_ELIGIBILITY_UNCONFIRMED"));
            assertTrue(result.reasons().contains("SALARY_MEETS_SOFT_PREFERENCE"));
        }
        for (String other:List.of("Austria","United States","France","GB"))
            assertEquals("EXCLUDED",evaluate(raw(List.of(other),"100% Remote"),"Java Engineer").decision());
        for (var data:List.of(raw(List.of(),"Office: Austria"),raw(List.of("Austria"),"Remote (Globally)"))) {
            assertEquals("UNKNOWN",countries.assess(vacancy("Java Engineer"),source(data),"DE").status());
            var result=evaluate(data,"Java Engineer");
            assertEquals("NEEDS_REVIEW",result.decision());
            assertTrue(result.unknowns().contains("SOURCE_COUNTRY_UNRESOLVED"));
        }
    }
    @Test void missingMalformedCountryFieldsNeverMeanWorldwide() {
        for (Object restrictions:List.of("Germany",List.of("Unexpected source label"))) {
            var data=raw(List.of(),"Office: Austria");data.put("locationRestrictions",restrictions);
            assertEquals("UNKNOWN",countries.assess(vacancy("Java Engineer"),source(data),"DE").status());
        }
        var absent=raw(List.of(),"Remote");absent.remove("locationRestrictions");
        assertEquals("NEEDS_REVIEW",evaluate(absent,"Java Engineer").decision());
    }
    @Test void optionalDisplayCacheBudgetCannotBlockEvaluation() {
        var data=raw(List.of("Germany"),"100% Remote");
        data.put("timezoneRestrictions",List.of("UTC "+"技術".repeat(40000)));
        var result=evaluate(data,"Java Engineer");
        assertEquals("SUITABLE",result.decision());
        assertEquals("CONFIRMED",countries.assess(vacancy("Java Engineer"),source(data),"DE").status());
        assertEquals("INCOMPATIBLE",countries.assess(vacancy("Java Engineer"),source(raw(List.of("Austria"),"100% Remote")),"DE").status());
    }
    @Test void roleArrangementAndSalaryBasisAreIndependent() {
        var data=raw(List.of("Germany"),"100% Remote");
        assertEquals("CANDIDATE",candidates.assessHimalayas("Java Backend Entwickler (m/w/d)","").decision());
        assertEquals("CANDIDATE",candidates.assessHimalayas("Senior Fullstack Developer Java oder Kotlin","").decision());
        assertEquals("PREFERRED",evaluate(data,"Java Backend Entwickler (m/w/d)").roleClassification());
        assertEquals("EXCLUDED",evaluate(data,"Recruiter").decision());
        var uncertain=rules.evaluateCandidate(vacancy("Software Engineer"),source(data),profile,"r",
                candidates.assessHimalayas("Software Engineer","Distributed systems"));
        assertEquals("UNMATCHED",uncertain.roleClassification());assertEquals("NEEDS_REVIEW",uncertain.decision());
        data.put("salaryPeriod","hourly");data.put("currency","USD");
        assertTrue(evaluate(data,"Java Engineer").unknowns().contains("SALARY_NOT_COMPARABLE"));
        assertFalse(evaluate(data,"Java Engineer").unknowns().contains("SALARY_UNKNOWN"));
        data.put("description","Office: Austria");data.put("workplaceType","onsite");
        assertEquals("EXCLUDED",evaluate(data,"Java Engineer").decision());
        assertEquals("rules-himalayas-facts-v1",RuleEvaluationPolicy.versionFor("rules-v3","himalayas"));
        assertEquals("country-himalayas-facts-v1",CountryEvidencePolicy.versionFor("himalayas"));
        assertNotEquals(rules.revision(vacancy("Java Engineer"),source(data)),
                rules.revision(vacancy("Java Engineer"),new SourceEvidenceDTO(43,"https://example.test/role",json.writeValueAsString(data),"himalayas-search-v1","v1")));
    }
}
