package com.alexs.jobagent.source.config;

import java.time.Instant;
import java.time.LocalDate;
import org.springframework.core.env.Environment;
import org.springframework.stereotype.Component;

/** Secrets are read lazily and are never part of a DTO or generated toString. */
@Component
public class LinkedInEnrichmentConfig {
    public static final int MAX_POSTINGS = 10;
    public static final int MAX_REQUESTS = 48;
    public static final int MAX_BATCHES = 5;
    public static final int MAX_INPUTS = 50;
    public static final int MAX_SECONDS = 150;
    public static final int MAX_READS = 20;
    public static final int MAX_ATTEMPTS = 2;
    private final Environment environment;

    public LinkedInEnrichmentConfig(Environment environment) {
        this.environment = environment;
        if (enabled()) {
            since();
            reviewedOn();
        }
    }

    public boolean enabled() {
        return environment.getProperty("jobagent.linkedin-enrichment.enabled", Boolean.class, false);
    }

    public Instant since() {
        try {
            return Instant.parse(environment.getRequiredProperty("jobagent.linkedin-enrichment.since"));
        } catch (RuntimeException invalid) {
            throw new IllegalArgumentException("LinkedIn enrichment requires an explicit enrollment boundary");
        }
    }

    public LocalDate reviewedOn() {
        try {
            return LocalDate.parse(environment.getRequiredProperty("jobagent.linkedin-enrichment.billing-reviewed-on"));
        } catch (RuntimeException invalid) {
            throw new IllegalArgumentException("LinkedIn enrichment requires account entitlement/billing review");
        }
    }

    public String token() {
        String value = environment.getProperty("BRIGHTDATA_API_TOKEN");
        if (value == null || !value.matches("[A-Za-z0-9_.-]{8,512}")) {
            throw new IllegalStateException("Bright Data credential is unavailable");
        }
        return value;
    }
}
