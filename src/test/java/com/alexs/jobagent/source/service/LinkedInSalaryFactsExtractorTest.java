package com.alexs.jobagent.source.service;

import static org.junit.jupiter.api.Assertions.*;
import java.util.Map;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

class LinkedInSalaryFactsExtractorTest {
    private final JsonMapper json=new JsonMapper();
    private final LinkedInSalaryFactsExtractor extractor=new LinkedInSalaryFactsExtractor(json);
    private JsonNode facts(String description) { return extractor.extract(json.writeValueAsString(Map.of("description",description))); }
    @Test void syntheticContextFreeRangeAndMultilineClaims() {
        // Synthetic reconstruction of the confirmed pay span, not the retained private incident description.
        assertEquals("STATED",facts("USD 210,000–300,000 annually").path("salaryStatus").asText());
        var f=facts("Salary:\nUSD 210,000–300,000\nper year");
        assertEquals("STATED",f.path("salaryStatus").asText());
        assertEquals(300000,f.path("salary").path("maxSalary").asInt());
    }
    @Test void germanAndCompactAmountsKeepTheirExplicitPeriods() {
        assertEquals(85000.50,facts("Gehalt: EUR 85.000,50 jährlich").path("salary").path("minSalary").asDouble());
        assertEquals(80500,facts("Gehalt: EUR 80,5k jährlich").path("salary").path("minSalary").asInt());
        assertEquals(5000.50,facts("Gehalt: EUR 5.000,50 monatlich").path("salary").path("minSalary").asDouble());
        assertEquals(80.50,facts("Hourly rate: USD 80.50 per hour").path("salary").path("minSalary").asDouble());
    }
    @Test void qualifiersBelongToAmountsAndNeverToUnrelatedRemoteWording() {
        assertFalse(facts("Work from home; salary USD 80000 annually").path("salary").has("qualifier"));
        assertFalse(facts("Ab sofort remote; Gehalt EUR 80000 jährlich").path("salary").has("qualifier"));
        assertEquals("AT_LEAST",facts("Salary: from USD 80000 annually").path("salary").path("qualifier").asText());
        assertEquals("AT_LEAST",facts("Gehalt: ab EUR 80000 jährlich").path("salary").path("qualifier").asText());
        for (String text:new String[]{"Salary: up to USD 80000 annually","Up to USD 80000 annually","Gehalt: bis zu EUR 80000 jährlich"})
            assertEquals("AMBIGUOUS",facts(text).path("salaryStatus").asText(),text);
    }
    @Test void basePayRemainsSeparateFromUnresolvedOte() {
        assertEquals("AMBIGUOUS",facts("OTE: USD 150k annually").path("salaryStatus").asText());
        var f=facts("Base salary: USD 80000 annually\nOTE: USD 150000 annually");
        assertEquals("AMBIGUOUS",f.path("salaryStatus").asText());
        assertEquals(80000,f.path("salary").path("minSalary").asInt());
        assertEquals("BASE",f.path("salary").path("basis").asText());
        assertTrue(f.path("salary").path("evidence").asText().contains("OTE"));
        assertFalse(f.path("salary").has("qualifier"));
    }

    @Test void syntheticAnnualUsdClaimAndStableReplay() {
        String text="Salary: USD 210,000–300,000 annually";
        var f=facts(text);
        assertEquals("STATED",f.path("salaryStatus").asText());
        assertEquals(210000,f.path("salary").path("minSalary").asInt());
        assertEquals(300000,f.path("salary").path("maxSalary").asInt());
        assertEquals("USD",f.path("salary").path("currency").asText());
        assertEquals("year",f.path("salary").path("period").asText());
        assertEquals(text,f.path("salary").path("evidence").asText());
        assertEquals(f,facts(text));
    }
    @Test void singleAmountsSeparatorsPeriodsAndNoAnnualisation() {
        for (String text:new String[]{"Salary: EUR 80.000 annually","Salary: €80,000 per year","Salary: EUR 80k/year"}) {
            assertEquals(80000,facts(text).path("salary").path("minSalary").asInt(),text);
        }
        assertEquals(80.5,facts("Hourly rate: USD 80.50 per hour").path("salary").path("minSalary").asDouble());
        assertEquals("month",facts("Gehalt: EUR 5.000 monatlich").path("salary").path("period").asText());
        assertEquals("week",facts("Salary: GBP 1200 per week").path("salary").path("period").asText());
    }
    @Test void missingAmbiguousIncompleteAndConflictingRemainDistinct() {
        assertEquals("ABSENT",facts("Java backend development").path("salaryStatus").asText());
        for (String text:new String[]{"Competitive salary", "Salary: $80k annually", "Salary: USD 80000", "Salary: 80k per year", "Salary: EUR 90k–80k annually"})
            assertEquals("AMBIGUOUS",facts(text).path("salaryStatus").asText(),text);
        var f=facts("Salary: USD 210k–300k annually\nSalary: EUR 90k annually");
        assertEquals("CONFLICTING",f.path("salaryStatus").asText());
        assertFalse(f.path("salary").has("minSalary"));
        assertTrue(f.path("salary").path("evidence").asText().contains("EUR"));
    }
    @Test void duplicatesAreNotConflictsAndUnrelatedMoneyIsNotSalary() {
        assertEquals("STATED",facts("Salary: EUR 80k annually\nSalary: EUR 80k annually").path("salaryStatus").asText());
        assertEquals("ABSENT",facts("Our annual revenue reached USD 300000.").path("salaryStatus").asText());
    }
}
