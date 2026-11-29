package com.alexs.jobagent.source.config;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;

class LinkedInEnrichmentConfigTest {
    @Test void disabledStartupNeedsNoCredentialOrAccountMetadata() {
        var config=new LinkedInEnrichmentConfig(new MockEnvironment());
        assertFalse(config.enabled());
        assertThrows(IllegalStateException.class,config::token);
    }
    @Test void enabledStartupRejectsMissingOrMalformedReviewedBoundariesWithoutEchoingValues() {
        for (String field:new String[]{"jobagent.linkedin-enrichment.since","jobagent.linkedin-enrichment.billing-reviewed-on"}) {
            var environment=valid();environment.setProperty(field,"private-invalid-value");
            var failure=assertThrows(IllegalArgumentException.class,()->new LinkedInEnrichmentConfig(environment));
            assertFalse(failure.getMessage().contains("private-invalid-value"));
        }
        var missing=new MockEnvironment().withProperty("jobagent.linkedin-enrichment.enabled","true");
        assertThrows(IllegalArgumentException.class,()->new LinkedInEnrichmentConfig(missing));
        missing.setProperty("jobagent.linkedin-enrichment.since","2026-11-28T00:00:00Z");
        assertThrows(IllegalArgumentException.class,()->new LinkedInEnrichmentConfig(missing));
    }
    @Test void tokenValidationIsBoundedAndSecretSafe() {
        var env=valid();var config=new LinkedInEnrichmentConfig(env);
        for(String token:new String[]{"short","x".repeat(513),"private token\nvalue","tökén-value"}) {
            env.setProperty("BRIGHTDATA_API_TOKEN",token);
            var failure=assertThrows(IllegalStateException.class,config::token);
            assertEquals("Bright Data credential is unavailable",failure.getMessage());
        }
        env.setProperty("BRIGHTDATA_API_TOKEN","synthetic-token_123");
        assertEquals("synthetic-token_123",config.token());
    }
    private static MockEnvironment valid() {
        return new MockEnvironment().withProperty("jobagent.linkedin-enrichment.enabled","true")
                .withProperty("jobagent.linkedin-enrichment.since","2026-11-28T00:00:00Z")
                .withProperty("jobagent.linkedin-enrichment.billing-reviewed-on","2026-11-28");
    }
}
