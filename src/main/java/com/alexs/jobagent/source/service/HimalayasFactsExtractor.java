package com.alexs.jobagent.source.service;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;
import org.jsoup.Jsoup;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Deterministic source claims, separate from evaluation and employer verification. */
@Component
public class HimalayasFactsExtractor {
    public static final String VERSION = "himalayas-facts-v1";
    private static final String[] SKILLS = {"Java", "Kotlin", "Spring Boot", "Spring", "Hibernate", "JPA",
            "JVM", "TypeScript", "Angular", "React", "Python", "C++", "GoLang", "Rust", "Docker",
            "Kubernetes", "GitLab CI/CD", "Git", "REST", "PostgreSQL", "Kafka", "RabbitMQ", "AWS",
            "Playwright", "Cypress", "Vaadin", "Scrum", "RAG"};
    private final JsonMapper json;

    public HimalayasFactsExtractor(JsonMapper json) { this.json = json; }

    public String extract(String rawPayload) { return extract(rawPayload, false); }

    /** Evaluation must not depend on the optional display cache fitting its storage budget. */
    public String extractEvaluationFacts(String rawPayload) { return extract(rawPayload, true); }

    private String extract(String rawPayload, boolean evaluationOnly) {
        JsonNode raw = json.readTree(rawPayload);
        var facts = new LinkedHashMap<String, Object>();
        facts.put("version", VERSION);
        facts.put("employerVerification", "UNVERIFIED");
        putText(facts, "employer", raw, "companyName");
        putText(facts, "contract", raw, "employmentType");
        var salary = new LinkedHashMap<String, Object>();
        for (String name : List.of("minSalary", "maxSalary")) {
            JsonNode number = raw.path(name);
            if (number.isNumber() && number.asDouble() > 0) salary.put(name, number.decimalValue());
        }
        putText(salary, "currency", raw, "currency");
        putText(salary, "period", raw, "salaryPeriod");
        if (salary.containsKey("minSalary") || salary.containsKey("maxSalary")) facts.put("salary", salary);
        for (String name : List.of("locationRestrictions", "timezoneRestrictions")) {
            JsonNode values = raw.path(name);
            if (values.isArray()) facts.put(name, values);
        }
        var document = Jsoup.parse(raw.path("description").asText(""));
        document.select("script,style").remove();
        String plain = document.text();
        // Paragraphs and list items preserve local evidence and alternatives such as "Java or Kotlin".
        List<Map<String, String>> skills = new ArrayList<>();
        var seen = new java.util.HashSet<String>();
        var candidateCollector = new HimalayasSkillCandidates(SKILLS);
        String requirement = "MENTIONED";
        List<String> paragraphs = new ArrayList<>();
        for (var element : document.select("h1,h2,h3,h4,p,li")) {
            if (element.tagName().equals("li") && !element.select("p,h1,h2,h3,h4").isEmpty()) continue;
            String line = element.text();
            if (line.isBlank() || line.startsWith("Originally posted on")) continue;
            if (element.tagName().matches("h[1-4]") && element.closest("li") == null) {
                String heading = line.toLowerCase(Locale.ROOT);
                requirement = heading.matches(".*(preferred|nice to have|von vorteil).*")
                        ? "PREFERRED" : heading.matches(".*(not required|nicht erforderlich|kein muss).*")
                        ? "MENTIONED" : heading.matches(".*(required|das erwarten wir|das bringst du mit).*")
                        ? "REQUIRED" : "MENTIONED";
            } else if (!paragraphs.contains(line)) paragraphs.add(line);
            String lineRequirement = candidateCollector.accept(element, line, requirement);
            for (String skill : SKILLS) {
                var match = Pattern.compile((skill.equals("REST") ? "(?u)" : "(?iu)") + "(?<![\\p{L}\\p{N}])" + Pattern.quote(skill)
                        + "(?![\\p{L}\\p{N}+#])").matcher(line);
                if (match.find()) {
                    String key = skill.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9+]", "-");
                    // Preserve each explicit section and the whole alternative clause as evidence.
                    String skillRequirement = Pattern.compile("(?iu)^\\s*[,(:-]?\\s*(?:is\\s+)?not\\s+required\\b")
                            .matcher(line.substring(match.end())).find() ? "MENTIONED" : lineRequirement;
                    String identity = key + ":" + skillRequirement;
                    if (seen.add(identity)) skills.add(Map.of("name", match.group(), "key", key,
                            "requirement", skillRequirement, "evidence", evidence(line, match.start(), match.end())));
                }
            }
        }
        var prioritized = new LinkedHashMap<String, Map<String, String>>();
        skills.stream().sorted(java.util.Comparator.comparingInt(s -> skillPriority(s.get("requirement"))))
                .forEach(skill -> prioritized.putIfAbsent(skill.get("key"), skill));
        facts.put("skills", prioritized.values().stream().limit(32).toList());
        facts.put("skillCandidateVersion", "explicit-source-labels-v1");
        facts.put("skillCandidates", candidateCollector.candidates());
        facts.put("unparsedRequirements", candidateCollector.unparsedRequirements());
        facts.put("skillCandidatesTruncated", candidateCollector.candidatesTruncated());
        facts.put("unparsedRequirementsTruncated", candidateCollector.requirementsTruncated());
        facts.put("description", limit(String.join("\n", paragraphs), 5000));
        String excerpt = Jsoup.parse(raw.path("excerpt").asText("")).text();
        String summary = paragraphs.stream().filter(p -> p.startsWith("Job Summary:")
                || p.startsWith("Du arbeitest in Kundenprojekten") || p.startsWith("Als Java Backend Entwickler"))
                .findFirst().orElse(excerpt.isBlank() ? String.join(" ", paragraphs) : excerpt);
        facts.put("summary", limit(summary.replaceFirst("^Job Summary:\\s*", ""), 550));
        var hours = Pattern.compile("(?iu)(?:~\\s*)?\\d+(?:[.,]\\d+)?\\s*(?:hrs?\\s+a\\s+week|hours?\\s+(?:per|a)\\s+week|Stunden(?:\\s+pro\\s+Woche)?)").matcher(plain);
        hours.results().map(java.util.regex.MatchResult::group)
                .max(java.util.Comparator.comparingInt(String::length)).ifPresent(value -> facts.put("workload", value));
        // Remote wording is evidence, never personal work authorization or country eligibility.
        var remote = Pattern.compile("(?iu)(?:Remote\\s*\\(Globally\\)|100\\s*%\\s*Remote|überwiegend remote|Homeoffice, Büro oder Mix)").matcher(plain);
        if (remote.find()) {
            facts.put("remoteEvidence", remote.group());
            facts.put("arrangement", remote.group().toLowerCase(Locale.ROOT).contains("mix") ? "HYBRID" : "REMOTE");
            if (remote.group().equalsIgnoreCase("Remote (Globally)")) facts.put("remoteScope", "WORLDWIDE");
        }
        // Preserve conditions that qualify an attractive headline rate or remote claim.
        if (!salary.isEmpty()) {
            paragraphs.stream().filter(p -> p.toLowerCase(Locale.ROOT).matches(".*ab\\s+(mind[.]?\\s*)?[0-9].*€.*"))
                    .findFirst().ifPresent(p -> { salary.put("qualifier", "AT_LEAST"); salary.put("evidence", limit(p, 320)); });
        }
        facts.put("conditions", paragraphs.stream().filter(p -> p.toLowerCase(Locale.ROOT).matches(
                ".*(output-based|paid per task|kundentermine|workation|brutto monatlich|festanstellung).*"))
                .map(p -> limit(p, 500)).limit(5).toList());
        if (evaluationOnly) {
            var evaluation = new LinkedHashMap<String,Object>();
            for (String key : List.of("salary","contract","locationRestrictions","timezoneRestrictions","arrangement","remoteScope")) {
                if (facts.containsKey(key)) evaluation.put(key,facts.get(key));
            }
            return json.writeValueAsString(evaluation);
        }
        return HimalayasFactsSize.serialize(facts, json);
    }

    private static void putText(Map<String, Object> output, String key, JsonNode raw, String field) {
        JsonNode value = raw.path(field);
        if (value.isTextual() && !value.asText().isBlank()) output.put(key, limit(value.asText(), 200));
    }

    static String evidence(String text, int start, int end) {
        if (text.getBytes(java.nio.charset.StandardCharsets.UTF_8).length <= 300) return text;
        int from = Math.max(0, start - 48);
        while (from < start && from > 0 && !Character.isWhitespace(text.charAt(from - 1))) from++;
        int to = Math.min(text.length(), from + 314);
        while (to > end && to < text.length() && !Character.isWhitespace(text.charAt(to))) to--;
        return (from > 0 ? "… " : "") + text.substring(from, to).strip() + (to < text.length() ? " …" : "");
    }

    private static int skillPriority(String requirement) {
        return switch (requirement) { case "REQUIRED" -> 0; case "PREFERRED" -> 1; default -> 2; };
    }

    static String limit(String text, int length) {
        if (text.length() <= length) return text;
        int end = length - 1;
        while (end > 0 && !Character.isWhitespace(text.charAt(end))) end--;
        return text.substring(0, end).stripTrailing() + "…";
    }
}
