package com.alexs.jobagent.source.service;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Keep the stored JSON, including PostgreSQL jsonb spacing, within the existing cache bound. */
final class HimalayasFactsSize {
    static final int MAX_BYTES = 64_000;

    private HimalayasFactsSize() { }

    static String serialize(Map<String, Object> facts, JsonMapper json) {
        String output = json.writeValueAsString(facts);
        while (storageBytes(json.readTree(output), json) > MAX_BYTES) {
            facts.put("factsTruncated", true);
            // Drop only the tail of priority-ordered additional collections first.
            if (!dropLast(facts, "unparsedRequirements", "unparsedRequirementsTruncated")
                    && !dropLast(facts, "skillCandidates", "skillCandidatesTruncated")
                    && !shortenDescription(facts)) {
                // Irreducible source metadata cannot be represented safely. The caller records
                // a redacted optional-facts failure, without losing the source/vacancy transaction.
                throw new IllegalArgumentException("FACTS_SIZE_LIMIT");
            }
            output = json.writeValueAsString(facts);
        }
        return output;
    }

    private static boolean dropLast(Map<String, Object> facts, String field, String flag) {
        if (!(facts.get(field) instanceof List<?> values) || values.isEmpty()) return false;
        var reduced = new ArrayList<>(values);
        reduced.removeLast();
        facts.put(field, reduced);
        facts.put(flag, true);
        return true;
    }

    private static boolean shortenDescription(Map<String, Object> facts) {
        if (!(facts.get("description") instanceof String text) || text.isEmpty()) return false;
        String reduced = clipUtf8(text, text.getBytes(StandardCharsets.UTF_8).length / 2);
        facts.put("description", reduced);
        facts.put("descriptionTruncated", true);
        return true;
    }

    static String clipUtf8(String text, int bytes) {
        if (text.getBytes(StandardCharsets.UTF_8).length <= bytes) return text;
        if (bytes < 4) return "";
        int end = 0, used = 0;
        while (end < text.length()) {
            int point = text.codePointAt(end);
            int width = new String(Character.toChars(point)).getBytes(StandardCharsets.UTF_8).length;
            if (used + width > bytes - 3) break;
            used += width;
            end += Character.charCount(point);
        }
        while (end > 0 && end < text.length() && !Character.isWhitespace(text.charAt(end))) {
            end -= Character.charCount(text.codePointBefore(end));
        }
        return end == 0 ? "" : text.substring(0, end).stripTrailing() + "…";
    }

    static long storageBytes(JsonNode node, JsonMapper json) {
        if (node.isObject()) {
            long result = 2;
            boolean first = true;
            for (var entry : node.properties()) {
                if (!first) result += 2; // PostgreSQL uses comma + space.
                first = false;
                result += json.writeValueAsString(entry.getKey()).getBytes(StandardCharsets.UTF_8).length + 2;
                result += storageBytes(entry.getValue(), json);
            }
            return result;
        }
        if (node.isArray()) {
            long result = 2;
            boolean first = true;
            for (var value : node) {
                if (!first) result += 2;
                first = false;
                result += storageBytes(value, json);
            }
            return result;
        }
        long encoded = json.writeValueAsString(node).getBytes(StandardCharsets.UTF_8).length;
        if (!node.isNumber()) return encoded;
        var number = node.decimalValue();
        long scale = number.scale(), precision = number.precision();
        long plain = scale < 0 ? precision - scale : scale >= precision ? scale + 2 : precision + (scale > 0 ? 1 : 0);
        return Math.max(encoded, plain + (number.signum() < 0 ? 1 : 0));
    }
}
