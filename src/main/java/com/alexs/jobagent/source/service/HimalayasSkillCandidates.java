package com.alexs.jobagent.source.service;

import java.text.Normalizer;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import org.jsoup.nodes.Element;

/** Source labels awaiting normalization, never additions to the recognized-skill dictionary. */
final class HimalayasSkillCandidates {
    private static final String LABEL = "(?:skills|technologies|technology stack|tech stack|tools|kenntnisse|technologien)";
    private static final Pattern PREFIX = Pattern.compile("(?iu)^((?:(?:required|preferred|optional|nice to have)\\s+)?"
            + LABEL + ")\\s*:\\s*(.+)$");
    private static final Pattern SECTION = Pattern.compile("(?iu)\\b" + LABEL + "\\b");
    private static final Pattern NAME = Pattern.compile("[\\p{L}.][\\p{L}\\p{N}+#./_-]*"
            + "(?: [\\p{L}\\p{N}][\\p{L}\\p{N}+#./_-]*){0,3}");
    private static final Set<String> PROSE = Set.of("with", "and", "or", "to", "for", "in", "of", "the",
            "a", "an", "as", "using", "is", "are", "not", "required", "preferred", "experience",
            "proficiency", "ability", "knowledge", "years", "skills", "working", "design", "build",
            "develop", "communicate", "collaborate", "must", "should", "have", "excellent", "strong",
            "understanding", "we", "you", "they", "our", "your", "use", "uses", "can", "will", "need",
            "work", "write", "support", "maintain", "ensure", "implement", "du", "wir", "sie", "im", "mit", "und", "oder", "der", "die", "das", "erfahrung", "kenntnisse");
    static final int MAX_CANDIDATES = 32;
    static final int MAX_REQUIREMENTS = 16;
    private final Set<String> recognized;
    private boolean candidatesTruncated;
    private boolean requirementsTruncated;
    private final Map<String, Map<String, Object>> candidates = new LinkedHashMap<>();
    private final Map<String, Map<String, Object>> unparsed = new LinkedHashMap<>();
    private boolean technologySection;
    private boolean requirementSection;

    HimalayasSkillCandidates(String[] known) {
        recognized = Arrays.stream(known).map(HimalayasSkillCandidates::key).collect(Collectors.toSet());
    }

    String accept(Element element, String line, String sectionRequirement) {
        var prefix = PREFIX.matcher(line);
        boolean explicit = prefix.matches();
        boolean heading = element.tagName().matches("h[1-4]") && element.closest("li") == null;
        if (heading) {
            technologySection = SECTION.matcher(line).find();
            requirementSection = technologySection || !sectionRequirement.equals("MENTIONED")
                    || line.toLowerCase(Locale.ROOT).matches(".*(requirements|qualifications|anforderungen).*");
        }
        String requirement = explicit ? requirement(prefix.group(1), sectionRequirement) : sectionRequirement;
        if (heading && !explicit) return requirement;
        if (!explicit && !technologySection) {
            if (requirementSection) saveRequirement(line, requirement);
            return requirement;
        }
        String list = explicit ? prefix.group(2) : line;
        var names = Arrays.stream(list.split("[,;•]", -1)).map(String::strip).toList();
        // Validate the entire source line before extracting any unknown labels.
        // A sentence containing commas is not a technology list merely because of its heading.
        if (names.stream().anyMatch(name -> !plainName(name))) {
            saveRequirement(line, requirement);
            return requirement;
        }
        for (String name : names) {
            if (recognized.contains(key(name))) continue;
            int start = line.indexOf(name);
            String rawKey = key(name);
            String rawEvidence = HimalayasFactsExtractor.evidence(line, start, start + name.length());
            String boundedKey = HimalayasFactsSize.clipUtf8(rawKey, 320);
            String boundedEvidence = HimalayasFactsSize.clipUtf8(rawEvidence, 512);
            boolean truncated = !rawKey.equals(boundedKey) || !line.equals(boundedEvidence);
            var record = new LinkedHashMap<String, Object>();
            record.put("name", name);
            record.put("key", boundedKey);
            record.put("requirement", requirement);
            record.put("evidence", boundedEvidence);
            record.put("status", "UNRECOGNIZED");
            record.put("truncated", truncated);
            candidatesTruncated |= truncated;
            // Deduplicate literal labels only; provisional keys do not establish aliases.
            candidatesTruncated |= retainStronger(candidates, name, record, MAX_CANDIDATES);
        }
        return requirement;
    }

    List<Map<String, Object>> candidates() { return candidates.values().stream().sorted(java.util.Comparator.comparingInt(HimalayasSkillCandidates::priority)).toList(); }
    List<Map<String, Object>> unparsedRequirements() { return unparsed.values().stream().sorted(java.util.Comparator.comparingInt(HimalayasSkillCandidates::priority)).toList(); }

    boolean candidatesTruncated() { return candidatesTruncated; }
    boolean requirementsTruncated() { return requirementsTruncated; }

    private void saveRequirement(String line, String requirement) {
        var record = new LinkedHashMap<String, Object>();
        String text = HimalayasFactsSize.clipUtf8(HimalayasFactsExtractor.limit(line, 800), 1024);
        boolean truncated = !text.equals(line);
        record.put("text", text);
        record.put("requirement", requirement);
        record.put("truncated", truncated);
        requirementsTruncated |= truncated;
        requirementsTruncated |= retainStronger(unparsed, line, record, MAX_REQUIREMENTS);
    }

    private static boolean retainStronger(Map<String, Map<String, Object>> records, String identity,
                                           Map<String, Object> record, int maximum) {
        var previous = records.get(identity);
        if (previous == null || priority(record) < priority(previous)) records.put(identity, record);
        if (records.size() <= maximum) return false;
        String worst = null;
        for (var entry : records.entrySet()) {
            if (worst == null || priority(entry.getValue()) >= priority(records.get(worst))) worst = entry.getKey();
        }
        records.remove(worst);
        return true;
    }

    private static int priority(Map<String, Object> record) {
        return switch ((String) record.get("requirement")) { case "REQUIRED" -> 0; case "PREFERRED" -> 1; default -> 2; };
    }

    private static String requirement(String label, String fallback) {
        String lower = label.toLowerCase(Locale.ROOT);
        if (lower.startsWith("preferred") || lower.startsWith("optional") || lower.startsWith("nice to have")) return "PREFERRED";
        return lower.startsWith("required") ? "REQUIRED" : fallback;
    }

    private static boolean plainName(String name) {
        return !name.isEmpty() && name.length() <= 80 && !name.endsWith(".") && NAME.matcher(name).matches()
                && Arrays.stream(name.toLowerCase(Locale.ROOT).split(" ")).noneMatch(PROSE::contains);
    }

    private static String key(String name) {
        // Preserve punctuation and word boundaries: Node.js and NodeJS are not merged.
        return Normalizer.normalize(name, Normalizer.Form.NFKC).toLowerCase(Locale.ROOT).strip().replaceAll("\\s+", " ");
    }
}
