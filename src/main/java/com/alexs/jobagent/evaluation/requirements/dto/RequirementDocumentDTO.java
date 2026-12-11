package com.alexs.jobagent.evaluation.requirements.dto;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;

/** Separate v4 public-evidence envelope; offsets are original Java UTF-16 indices. */
public record RequirementDocumentDTO(String schemaVersion, String extractionVersion, String sourceItem, String sourceRevision,
        String sourceDigest, Status status, List<NodeDTO> groups) {
    public RequirementDocumentDTO { groups = List.copyOf(groups); }
    public enum Status { COMPLETE, PARTIAL, TRUNCATED, NO_SOURCE_TEXT, OVERSIZE }
    public enum Kind { TECHNOLOGY, COMPETENCY, LANGUAGE, EDUCATION, CERTIFICATION, EXPERIENCE, UNKNOWN }
    public enum Operator { AND, OR }
    public enum ConstraintKind { LEVEL, YEARS, VERSION, LANGUAGE_LEVEL, QUALIFICATION }
    public record QuoteDTO(int start, int end, String text) { }
    public record ConstraintDTO(ConstraintKind kind, QuoteDTO evidence) { }
    public sealed interface NodeDTO permits LeafDTO, GroupDTO { boolean complete(); }
    public record LeafDTO(Kind kind, String name, QuoteDTO evidence, QuoteDTO section,
            QuoteDTO strengthEvidence, List<ConstraintDTO> constraints, boolean complete) implements NodeDTO {
        public LeafDTO { constraints = List.copyOf(constraints); }
    }
    public record GroupDTO(Operator operator, List<NodeDTO> children, boolean complete) implements NodeDTO {
        public GroupDTO { children = List.copyOf(children); }
    }
    public record SourceDTO(String sourceItem, String revision, String text) {
        public String digest() {
            try {
                return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                        .digest((text == null ? "" : text).getBytes(StandardCharsets.UTF_8)));
            } catch (NoSuchAlgorithmException impossible) {
                throw new IllegalStateException("SHA256_UNAVAILABLE", impossible);
            }
        }
        public boolean missing() { return text == null || text.isBlank(); }
    }
}
