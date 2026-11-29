package com.alexs.jobagent.source.service;

import static org.junit.jupiter.api.Assertions.*;

import java.text.Normalizer;
import java.util.List;
import java.util.Set;
import org.junit.jupiter.api.Test;

class LinkedInRoleLocationTest {
    @Test
    void canonicalGermanNamesHaveTheSameCountryWithoutChangingScope() {
        for (String location : List.of("München, Germany", "München", "Österreich (Hybrid)")) {
            Set<String> expected = location.startsWith("München") ? Set.of("DE") : Set.of("AT");
            assertEquals(expected, LinkedInRoleLocation.countries(location));
            assertEquals(expected, LinkedInRoleLocation.countries(Normalizer.normalize(location, Normalizer.Form.NFD)));
        }
        assertEquals(Set.of("DE", "AT"), LinkedInRoleLocation.countries("München, Österreich"));
        assertEquals(Set.of(), LinkedInRoleLocation.countries("Our headquarters are in Österreich"));
        assertEquals(Set.of(), LinkedInRoleLocation.countries("Munchen")); // No new unaccented alias.
    }

    @Test
    void boundaryScanPreservesInternalSeparatorsAndTheOriginalInputBound() {
        assertEquals(Set.of("DE"), LinkedInRoleLocation.countries("-".repeat(124) + "Germany" + "-".repeat(124)));
        assertEquals(Set.of("AT"), LinkedInRoleLocation.countries(" ,- Austria (Hybrid) -, "));
        assertEquals(Set.of("DE", "AT"), LinkedInRoleLocation.countries("-,Germany / Austria,-"));
        assertEquals(Set.of(), LinkedInRoleLocation.countries("-".repeat(255)));
        assertEquals(Set.of(), LinkedInRoleLocation.countries(" ".repeat(255)));
        assertEquals(Set.of(), LinkedInRoleLocation.countries("-".repeat(256) + "Germany"));
        assertEquals(Set.of(), LinkedInRoleLocation.countries("Germany - Austria"));
        assertEquals(Set.of(), LinkedInRoleLocation.countries("Germany or Austria"));
        assertEquals(Set.of(), LinkedInRoleLocation.countries(null));
    }

    @Test
    void arrangementStillRequiresOneUnambiguousLabel() {
        assertEquals("REMOTE", LinkedInRoleLocation.arrangement("Germany (Remote)"));
        assertEquals("HYBRID", LinkedInRoleLocation.arrangement("Austria (Hybrid)"));
        assertEquals("ONSITE", LinkedInRoleLocation.arrangement("Berlin (On-site)"));
        assertNull(LinkedInRoleLocation.arrangement("Berlin (Remote / Hybrid)"));
        assertNull(LinkedInRoleLocation.arrangement("Europe"));
    }
}
