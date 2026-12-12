package com.alexs.jobagent.skills.scoring;

import java.time.LocalDate;
import java.util.Objects;

/** Evaluates factual evidence at the snapshot date. An unresolved comparison has no binary result. */
public final class QualificationEvidence {
    private QualificationEvidence() {}
    public enum AcademicLevel { BACHELOR, MASTER, DOCTORATE }
    public record Education(String type, AcademicLevel level, String field) {}
    public record Decision(Boolean met, String reason) {}

    public static Decision certificate(Boolean held, LocalDate expiry, LocalDate asOf) {
        Objects.requireNonNull(asOf);
        if (expiry != null && expiry.isBefore(asOf)) return new Decision(false, "CERTIFICATE_EXPIRED");
        if (held == null) return new Decision(null, "CERTIFICATE_UNASSESSED");
        return new Decision(held, held ? "CERTIFICATE_HELD" : "CERTIFICATE_NOT_HELD");
    }

    /** This compares one factual record; an unmatched field alone does not establish equivalence. */
    public static Decision education(Education requirement, Education record) {
        if (record == null || requirement.type() == null || !requirement.type().equals(record.type())) {
            return new Decision(null, "EDUCATION_TYPE_UNRESOLVED");
        }
        if (requirement.field() != null && !requirement.field().equalsIgnoreCase(record.field())) {
            return new Decision(null, "EDUCATION_FIELD_UNRESOLVED");
        }
        if (requirement.level() != null) {
            if (!"ACADEMIC".equals(requirement.type()) || record.level() == null) {
                return new Decision(null, "ACADEMIC_LEVEL_UNRESOLVED");
            }
            if (record.level().compareTo(requirement.level()) < 0) return new Decision(false, "ACADEMIC_LEVEL_BELOW_REQUIRED");
        }
        return new Decision(true, "EDUCATION_MATCH");
    }
}
