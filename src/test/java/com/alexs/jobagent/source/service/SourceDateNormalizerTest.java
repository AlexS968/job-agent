package com.alexs.jobagent.source.service;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Instant;
import java.util.Map;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

class SourceDateNormalizerTest {
    private final SourceDateNormalizer normalizer = new SourceDateNormalizer();
    private final JsonMapper json = new JsonMapper();
    private static final Instant OBSERVED = Instant.parse("2026-11-29T12:00:00Z");

    private Map<?, ?> publication(String version, String payload) {
        return (Map<?, ?>) normalizer.normalize(version, json.readTree(payload), OBSERVED).get("publication");
    }

    @Test void timestampAndProviderCertaintyAreIndependentAndOffsetsAreNormalized() {
        var source = publication("greenhouse-board-v1", "{\"first_published\":\"2026-11-28T01:00:00+02:00\"}");
        assertEquals("TIMESTAMP", source.get("kind"));
        assertEquals("2026-11-27T23:00:00Z", source.get("value"));
        assertEquals("2026-11-27", source.get("day"));
        assertEquals("SOURCE_REPORTED", source.get("precision"));
        var provider = publication("linkedin-posting-content-v1", "{\"postedDate\":\"2026-11-28T00:00:00Z\"}");
        assertEquals("TIMESTAMP", provider.get("kind"));
        assertEquals("PROVIDER_APPROXIMATE", provider.get("precision"));
    }

    @Test void dateOnlyNeverBecomesAMidnightInstant() {
        var date = publication("linkedin-posting-content-v1", "{\"postedDate\":\"2026-11-28\"}");
        assertEquals("DATE_ONLY", date.get("kind"));
        assertEquals("2026-11-28", date.get("value"));
        assertNull(date.get("offset"));
    }

    @Test void relativeWordingHasAFixedReferenceAndDoesNotInventAnInstant() {
        var date = publication("linkedin-posting-content-v1", "{\"postedRelative\":\"2 days ago\",\"providerTimestamp\":\"2026-11-28T12:00:00Z\"}");
        assertEquals("RELATIVE", date.get("kind"));
        assertEquals("2 days ago", date.get("wording"));
        assertEquals("2026-11-28T12:00:00Z", date.get("referenceTime"));
        assertNull(date.get("value"));
        var invalidReference = publication("linkedin-posting-content-v1", "{\"postedRelative\":\"recently\",\"providerTimestamp\":\"invalid\"}");
        assertEquals(OBSERVED.toString(), invalidReference.get("referenceTime"));
    }

    @Test void conflictingProviderFieldsAndMalformedDatesStayInspectable() {
        var date = publication("linkedin-posting-content-v1", "{\"postedDate\":\"2026-11-28\",\"postedRelative\":\"months ago\"}");
        assertEquals("UNINTERPRETED", date.get("comparisonStatus"));
        assertEquals("DATE_ONLY", date.get("kind"));
        assertEquals("months ago", date.get("relativeWording"));
        for (String value : new String[]{"2026-02-30", "2026-11-28T00:00:00", "not a date"}) {
            assertEquals("UNKNOWN", publication("linkedin-posting-content-v1",
                    json.writeValueAsString(Map.of("postedDate", value))).get("kind"));
        }
    }

    @Test void pairedWholeDayWordingCanConfirmCompatibilityWithoutMakingTheTimestampExact() {
        var date = publication("linkedin-posting-content-v1", """
                {"postedDate":"2026-11-27T12:00:00Z","postedRelative":"2 days ago",
                 "providerTimestamp":"2026-11-29T12:00:00Z"}
                """);
        assertEquals("TIMESTAMP", date.get("kind"));
        assertEquals("COMPATIBLE", date.get("comparisonStatus"));
        assertEquals("PROVIDER_APPROXIMATE", date.get("precision"));
        assertEquals("2 days ago", date.get("relativeWording"));
        assertEquals("2026-11-27T12:00:00Z", date.get("reportedWording"));
        var day = publication("linkedin-posting-content-v1", """
                {"postedDate":"2026-11-27","postedRelative":"2 days ago",
                 "providerTimestamp":"2026-11-29T12:00:00Z"}
                """);
        assertEquals("DATE_ONLY", day.get("kind"));
        assertEquals("COMPATIBLE", day.get("comparisonStatus"));
        assertEquals("2026-11-27", day.get("value"));
    }

    @Test void contradictoryPairedFieldsAndUnusableAbsoluteHaveDifferentOutcomes() {
        var conflict = publication("linkedin-posting-content-v1", """
                {"postedDate":"2026-11-20T12:00:00Z","postedRelative":"2 days ago",
                 "providerTimestamp":"2026-11-29T12:00:00Z"}
                """);
        assertEquals("CONTRADICTORY", conflict.get("comparisonStatus"));
        var relative = publication("linkedin-posting-content-v1", """
                {"postedDate":"malformed","postedRelative":"2 days ago",
                 "providerTimestamp":"2026-11-29T12:00:00Z"}
                """);
        assertEquals("RELATIVE", relative.get("kind"));
        assertEquals("ABSOLUTE_UNUSABLE", relative.get("comparisonStatus"));
        assertEquals("malformed", relative.get("reportedWording"));
        assertEquals("2 days ago", relative.get("wording"));
        assertEquals("2026-11-29T12:00:00Z", relative.get("referenceTime"));
        assertNull(relative.get("value"));
    }

    @Test void sourceUpdateExpiryAndProviderFlagsNeverProvePublicationOrClosure() {
        assertEquals("UNKNOWN", publication("greenhouse-board-v1", "{\"updated_at\":\"2026-11-28T00:00:00Z\"}").get("kind"));
        assertEquals("UNKNOWN", publication("lever-postings-v1", "{}").get("kind"));
        var facts = normalizer.normalize("himalayas-search-v1", json.readTree("{\"expiryDate\":1}"), OBSERVED);
        assertEquals("UNVERIFIED", ((Map<?, ?>) facts.get("availability")).get("status"));
        facts = normalizer.normalize("linkedin-posting-content-v1", json.readTree("{\"applicationAvailability\":false,\"dead_page\":true}"), OBSERVED);
        assertEquals("UNVERIFIED", ((Map<?, ?>) facts.get("availability")).get("status"));
        assertFalse(((Map<?, ?>) facts.get("availability")).containsKey("checkedAt"));
    }

    @Test void himalayasUnixSecondsAndMissingOrInvalidFieldsAreBounded() {
        var date = publication("himalayas-search-v1", "{\"pubDate\":1795867200}");
        assertEquals("TIMESTAMP", date.get("kind"));
        assertEquals("pubDate", date.get("field"));
        for (String payload : new String[]{"{}", "{\"pubDate\":-1}", "{\"pubDate\":\"yesterday\"}", "{\"pubDate\":9223372036854775807}"}) {
            assertEquals("UNKNOWN", publication("himalayas-search-v1", payload).get("kind"));
        }
        assertEquals("UNKNOWN", publication("linkedin-posting-content-v1",json.writeValueAsString(Map.of("postedDate","x".repeat(121)))).get("kind"));
        assertTrue(((Map<?, ?>) normalizer.normalize("lever-postings-v1",json.readTree("{}"),OBSERVED).get("availability")).containsKey("checkedAt"));
    }
}
