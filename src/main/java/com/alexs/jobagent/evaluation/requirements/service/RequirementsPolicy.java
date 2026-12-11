package com.alexs.jobagent.evaluation.requirements.service;

import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.Level;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind;
import java.util.Set;

/** Versioned proposals for A fixtures, not owner approval or production activation. */
public record RequirementsPolicy(String version, Level minimumLevel, Set<Kind> displayOnly) {
    public static final String SCHEMA = "schema-v4";
    public static final String SCANNER = "dictionary-scanner-b-v2";
    public static final String CAPTURE = SCANNER + "/rendered-text-b-v2";
    public static final int MAX_INPUT_CHARACTERS = 100_000;
    public static final int MAX_OUTPUT_BYTES = 256_000;
    public static final int MAX_GROUPS = 64;
    public static final int MAX_CHILDREN = 16;
    public static final int MAX_NODES = 1024;
    public static final int MAX_QUOTE = 2048;
    public static final int MAX_NAME = 160;
    public RequirementsPolicy {
        if (version == null || version.isBlank() || minimumLevel == null || minimumLevel.ordinal() < Level.BASIC.ordinal()) {
            throw new IllegalArgumentException("INVALID_MATCHING_POLICY");
        }
        displayOnly = Set.copyOf(displayOnly);
    }
    public static RequirementsPolicy approvedB() {
        return new RequirementsPolicy("matching-b-v3", Level.BASIC, Set.of(Kind.COMPETENCY));
    }
    public static RequirementsPolicy proposed() {
        return new RequirementsPolicy("matching-proposal-v1", Level.BASIC, Set.of(Kind.COMPETENCY));
    }
}
