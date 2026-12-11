package com.alexs.jobagent.evaluation.requirements.service;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.exception.RequirementValidationException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import tools.jackson.core.StreamReadFeature;
import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Strict independent v4 reader. The frozen v3 pilot is neither invoked nor modified. */
public final class RequirementContractValidator {
    private final JsonMapper json = JsonMapper.builder().enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION)
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS).build();
    public RequirementDocumentDTO parse(String content, SourceDTO source) {
        require(content != null && content.length() <= RequirementsPolicy.MAX_OUTPUT_BYTES, "OUTPUT_TOO_LARGE");
        require(content.getBytes(StandardCharsets.UTF_8).length <= RequirementsPolicy.MAX_OUTPUT_BYTES, "OUTPUT_TOO_LARGE");
        try {
            JsonNode root = json.readTree(content);
            keys(root, "schemaVersion", "extractionVersion", "sourceItem", "sourceRevision", "sourceDigest", "status", "groups");
            var groups = new ArrayList<NodeDTO>();
            array(root.path("groups"), RequirementsPolicy.MAX_GROUPS);
            for (JsonNode node : root.path("groups")) groups.add(node(node, 0));
            return validate(new RequirementDocumentDTO(string(root, "schemaVersion"), string(root, "extractionVersion"), string(root, "sourceItem"),
                    string(root, "sourceRevision"), root.path("sourceDigest").isNull() ? null : string(root, "sourceDigest"),
                    Status.valueOf(string(root, "status")), groups), source);
        } catch (RequirementValidationException invalid) { throw invalid; }
        catch (RuntimeException invalid) { throw new RequirementValidationException("INVALID_V4_JSON"); }
    }
    private static NodeDTO node(JsonNode node, int depth) {
        require(depth <= 2, "UNSUPPORTED_NESTING");
        require(node.path("complete").isBoolean(), "COMPLETE_BOOLEAN_REQUIRED");
        boolean complete = node.path("complete").asBoolean();
        if (node.has("name")) {
            keys(node, "kind", "name", "evidence", "section", "strengthEvidence", "constraints", "complete");
            array(node.path("constraints"), 8);
            var constraints = new ArrayList<ConstraintDTO>();
            for (var c : node.path("constraints")) {
                keys(c, "kind", "evidence");
                constraints.add(new ConstraintDTO(ConstraintKind.valueOf(string(c, "kind")), quote(c.path("evidence"))));
            }
            return new LeafDTO(Kind.valueOf(string(node, "kind")), string(node, "name"), quote(node.path("evidence")),
                    nullableQuote(node.path("section")), nullableQuote(node.path("strengthEvidence")), constraints, complete);
        }
        keys(node, "operator", "children", "complete");
        array(node.path("children"), RequirementsPolicy.MAX_CHILDREN);
        var children = new ArrayList<NodeDTO>();
        for (var child : node.path("children")) children.add(node(child, depth + 1));
        return new GroupDTO(Operator.valueOf(string(node, "operator")), children, complete);
    }
    private static QuoteDTO nullableQuote(JsonNode node) { return node.isNull() ? null : quote(node); }
    private static QuoteDTO quote(JsonNode node) {
        keys(node, "start", "end", "text");
        require(node.path("start").isIntegralNumber() && node.path("start").canConvertToInt()
                && node.path("end").isIntegralNumber() && node.path("end").canConvertToInt(), "INVALID_QUOTE_OFFSETS");
        return new QuoteDTO(node.path("start").asInt(), node.path("end").asInt(), string(node, "text"));
    }
    private static String string(JsonNode node, String name) {
        require(node.path(name).isString(), "STRING_REQUIRED"); return node.path(name).asText();
    }
    private static void array(JsonNode node, int maximum) {
        require(node.isArray() && node.size() <= maximum, "ARRAY_BOUND");
    }
    private static void keys(JsonNode node, String... names) {
        require(node != null && node.isObject() && node.size() == names.length, "UNEXPECTED_FIELDS");
        for (String name : names) require(node.has(name), "MISSING_FIELD");
    }
    public RequirementDocumentDTO validate(RequirementDocumentDTO document, SourceDTO source) {
        require(source != null && source.sourceItem() != null && !source.sourceItem().isBlank()
                && source.sourceItem().length() <= 128 && source.revision() != null && !source.revision().isBlank()
                && source.revision().length() <= 128, "SOURCE_IDENTITY_REQUIRED");
        require(document.extractionVersion() != null && !document.extractionVersion().isBlank() && document.extractionVersion().length() <= 80, "EXTRACTION_VERSION_REQUIRED");
        require(RequirementsPolicy.SCHEMA.equals(document.schemaVersion()) && source.sourceItem().equals(document.sourceItem())
                && source.revision().equals(document.sourceRevision()), "SOURCE_OR_SCHEMA_MISMATCH");
        require(document.status() != null && document.groups().size() <= RequirementsPolicy.MAX_GROUPS, "DOCUMENT_BOUND");
        if (source.text() != null && source.text().length() > RequirementsPolicy.MAX_INPUT_CHARACTERS) {
            require(document.status() == Status.OVERSIZE && document.groups().isEmpty() && document.sourceDigest() == null, "OVERSIZE_SOURCE_STATE");
            return document;
        }
        require(source.digest().equals(document.sourceDigest()), "SOURCE_OR_SCHEMA_MISMATCH");
        if (source.missing()) {
            require(document.status() == Status.NO_SOURCE_TEXT && document.groups().isEmpty(), "MISSING_SOURCE_STATE");
            return document;
        }
        require(document.status() != Status.NO_SOURCE_TEXT && document.status() != Status.OVERSIZE, "INVALID_SOURCE_STATE");
        require(document.status() != Status.COMPLETE || !document.groups().isEmpty(), "EMPTY_NOT_COMPLETE");
        int[] count = {0};
        for (var node : document.groups()) {
            validateNode(node, source.text(), 0, null, count);
            if (document.status() == Status.COMPLETE) require(complete(node), "INCOMPLETE_GROUP_IN_COMPLETE_OUTPUT");
        }
        require(json.writeValueAsBytes(document).length <= RequirementsPolicy.MAX_OUTPUT_BYTES, "OUTPUT_TOO_LARGE");
        return document;
    }
    private static void validateNode(NodeDTO node, String source, int depth, Operator parent, int[] count) {
        require(++count[0] <= RequirementsPolicy.MAX_NODES, "NODE_BOUND");
        if (node instanceof GroupDTO group) {
            require(depth < 2 && group.operator() != null && !group.children().isEmpty()
                    && group.children().size() <= RequirementsPolicy.MAX_CHILDREN, "INVALID_GROUP");
            require(parent == null || parent == Operator.AND && group.operator() == Operator.OR, "UNSUPPORTED_NESTING");
            for (var child : group.children()) validateNode(child, source, depth + 1, group.operator(), count);
        } else if (node instanceof LeafDTO leaf) {
            require(leaf.kind() != null && leaf.name() != null && !leaf.name().isBlank()
                    && leaf.name().length() <= RequirementsPolicy.MAX_NAME && leaf.constraints().size() <= 8, "INVALID_LEAF");
            validateQuote(leaf.evidence(), source);
            require(termPresent(leaf.evidence().text(), leaf.name()), "TERM_NOT_IN_QUOTE");
            if (leaf.section() != null) {
                validateQuote(leaf.section(), source);
                require(leaf.section().end() <= leaf.evidence().start(), "SECTION_AFTER_REQUIREMENT");
            }
            if (leaf.strengthEvidence() != null) contained(leaf.strengthEvidence(), leaf.evidence(), source);
            for (var c : leaf.constraints()) {
                require(c.kind() != null, "CONSTRAINT_KIND_REQUIRED"); contained(c.evidence(), leaf.evidence(), source);
            }
        } else throw new RequirementValidationException("UNKNOWN_NODE");
    }
    public static boolean complete(NodeDTO node) {
        return node.complete() && (!(node instanceof GroupDTO g) || g.children().stream().allMatch(RequirementContractValidator::complete));
    }
    private static boolean termPresent(String quote, String name) {
        int from = 0;
        while (from <= quote.length() - name.length()) {
            int at = quote.indexOf(name, from);
            if (at < 0) return false;
            int end = at + name.length();
            if ((at == 0 || !word(quote.codePointBefore(at))) && (end == quote.length() || !word(quote.codePointAt(end)))) return true;
            from = end;
        }
        return false;
    }
    private static boolean word(int codePoint) {
        int type = Character.getType(codePoint);
        return Character.isLetterOrDigit(codePoint) || type == Character.NON_SPACING_MARK || type == Character.COMBINING_SPACING_MARK
                || codePoint == '_' || codePoint == '+' || codePoint == '#';
    }
    private static void contained(QuoteDTO quote, QuoteDTO parent, String source) {
        validateQuote(quote, source);
        require(quote.start() >= parent.start() && quote.end() <= parent.end(), "EVIDENCE_OUTSIDE_REQUIREMENT");
    }
    private static void validateQuote(QuoteDTO quote, String source) {
        require(quote != null && quote.text() != null && !quote.text().isBlank()
                && quote.start() >= 0 && quote.end() > quote.start() && quote.end() <= source.length()
                && quote.text().length() <= RequirementsPolicy.MAX_QUOTE, "INVALID_QUOTE");
        require(source.substring(quote.start(), quote.end()).equals(quote.text()), "QUOTE_NOT_EXACT_AT_OFFSET");
        require(!splitsSurrogate(source, quote.start()) && !splitsSurrogate(source, quote.end()), "QUOTE_SPLITS_CODEPOINT");
    }
    private static boolean splitsSurrogate(String text, int at) {
        return at > 0 && at < text.length() && Character.isHighSurrogate(text.charAt(at - 1)) && Character.isLowSurrogate(text.charAt(at));
    }
    private static void require(boolean valid, String code) { if (!valid) throw new RequirementValidationException(code); }
}
