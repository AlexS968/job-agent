package com.alexs.jobagent.evaluation.requirements.model;

import java.util.Objects;
import java.util.UUID;

/** Opaque identity: neither aliases nor display names are identifiers. */
public record SkillId(UUID value) {
    public SkillId { Objects.requireNonNull(value); }
    public static SkillId parse(String value) { return new SkillId(UUID.fromString(value)); }
}
