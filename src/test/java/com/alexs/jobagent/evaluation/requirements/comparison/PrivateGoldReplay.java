package com.alexs.jobagent.evaluation.requirements.comparison;

import com.alexs.jobagent.evaluation.requirements.baseline.DictionaryBaselineHarness;
import com.alexs.jobagent.evaluation.requirements.baseline.DictionaryBaselineHarness.CaseDTO;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.service.RequirementContractValidator;
import com.alexs.jobagent.evaluation.requirements.service.RequirementsPolicy;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import java.io.IOException;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.MessageDigest;
import java.time.LocalDate;
import java.util.*;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.JSON;

/** Explicit offline input path. Never opens private data from the synthetic runner. */
final class PrivateGoldReplay {
    private static final int MAX_BYTES = 16_000_000;
    private static final String FORMAT = "private-gold-replay-v1";
    private final DictionaryBaselineHarness baseline = new DictionaryBaselineHarness();
    private final com.alexs.jobagent.evaluation.requirements.model.SkillDictionary dictionary =
        new SkillDictionaryConfiguration().reviewedSkillDictionary();
    record Dataset(String sha256, List<ModelComparisonRunner.Case> cases) {}
    record Difference(int caseNumber, String reason) {}
    record PathSummary(int usable, int strictMapped, int unsupportedGroups, int unknownDependentKeeps,
                       int correctBinary, int goldKeeps, int goldExcludes, int falseExclusions,
                       int missedExclusions, int annotationInterpretationMismatches) {}
    record Summary(int cases, Map<String,Long> languages, Map<String,Long> labels, Map<String,Long> cohorts,
                   PathSummary direct, PathSummary decoder, Map<String,Long> reconciliationReasons, int reconciliationRequired,
                   boolean usableThresholdMet, boolean readyWithoutReconciliation) {}
    record Result(Summary aggregate, List<Difference> reconciliation, List<ModelComparisonRunner.Row> direct,
                  List<ModelComparisonRunner.Row> decoder) {}

    static final class InvalidInput extends IllegalArgumentException {
        InvalidInput(int number, String field, String reason) {
            super("PRIVATE_GOLD_INVALID case=" + number + " field=" + field + " reason=" + reason);
        }
    }
    // Diagnostics are constant field names and one-based case numbers; never include private values or causes.
    private int number;
    private String field = "dataset";
    private void require(boolean valid, String reason) {
        if (!valid) throw new InvalidInput(number, field, reason);
    }
    private void keys(JsonNode node, String... names) {
        require(node.isObject() && node.size() == names.length, "FIELDS");
        for (String name : names) require(node.has(name), "FIELDS");
    }
    private String string(JsonNode value, int max) {
        require(value.isString() && !value.asText().isBlank() && value.asText().length() <= max, "STRING");
        return value.asText();
    }
    private String choice(JsonNode node, String... values) {
        String value = string(node, 80);
        require(List.of(values).contains(value), "ENUM");
        return value;
    }
    private boolean bool(JsonNode node) {
        require(node.isBoolean(), "BOOLEAN"); return node.asBoolean();
    }
    private int integer(JsonNode node, int min, int max) {
        require(node.isIntegralNumber() && node.canConvertToInt() && node.asInt() >= min && node.asInt() <= max, "INTEGER");
        return node.asInt();
    }
    private void array(JsonNode node, int max) { require(node.isArray() && node.size() <= max, "ARRAY"); }
    private String identity(JsonNode node) {
        String value = string(node, 96);
        require(value.matches("[A-Za-z0-9][A-Za-z0-9._:-]*"), "IDENTITY"); return value;
    }
    private String skill(String alias) {
        return dictionary.resolve(alias).orElseThrow(() -> new InvalidInput(number, field, "UNKNOWN_ALIAS")).value().toString();
    }
    private static String hash(byte[] bytes) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes)); }
        catch (Exception impossible) { throw new IllegalStateException("SHA256_UNAVAILABLE"); }
    }
    Dataset load(byte[] bytes, boolean privateScope) {
        number = 0; field = "dataset";
        try {
            require(bytes.length <= MAX_BYTES, "SIZE");
            return validate(JSON.readTree(bytes), hash(bytes), privateScope);
        } catch (InvalidInput invalid) { throw invalid; }
        catch (RuntimeException invalid) { throw new InvalidInput(number, field, "INVALID_VALUE"); }
    }
    private Dataset validate(JsonNode root, String sha, boolean privateScope) {
        keys(root, "format", "scope", "datasetVersion", "evaluationDate", "profile", "cases");
        choice(root.path("format"), FORMAT); choice(root.path("scope"), privateScope ? "PRIVATE" : "SYNTHETIC");
        identity(root.path("datasetVersion")); LocalDate date = LocalDate.parse(string(root.path("evaluationDate"), 10));
        field = "profile";
        var profile = root.path("profile");
        keys(profile, "revision", "status", "v4Inventory", "v2Assessments", "classifications");
        String profileRevision = identity(profile.path("revision")); choice(profile.path("status"), "CONFIRMED");
        field = "profile.v4Inventory"; validateInventory(profile.path("v4Inventory"));
        field = "profile.v2Assessments"; var assessments = assessments(profile.path("v2Assessments"));
        field = "profile.classifications"; var classifications = classifications(profile.path("classifications"));
        field = "cases";
        var cases = root.path("cases"); array(cases, 30); require(!cases.isEmpty(), "EMPTY");
        if (privateScope) require(cases.size() == 30, "CASE_COUNT");
        var ids = new HashSet<String>(); var sources = new HashSet<String>(); var digests = new HashSet<String>();
        var result = new ArrayList<ModelComparisonRunner.Case>();
        for (var item : cases) {
            number++; field = "case";
            keys(item, "id", "cohort", "profileRevision", "annotationStatus", "source", "gold", "freshness", "corrections");
            String id = identity(item.path("id")); require(ids.add(id), "DUPLICATE_ID");
            String cohort = choice(item.path("cohort"), "INITIAL_20", "ADDED_10");
            require(profileRevision.equals(identity(item.path("profileRevision"))), "PROFILE_REVISION");
            choice(item.path("annotationStatus"), "CONFIRMED");
            field = "source"; var source = item.path("source");
            keys(source, "reference", "revision", "sha256", "title", "text", "language", "provenance", "historical");
            String reference = identity(source.path("reference")); require(sources.add(reference), "DUPLICATE_SOURCE");
            String revision = identity(source.path("revision")); String title = string(source.path("title"), 512);
            String language = choice(source.path("language"), "EN", "DE");
            choice(source.path("provenance"), privateScope ? "PRIVATE" : "SYNTHETIC"); bool(source.path("historical"));
            String text = source.path("text").isNull() ? null : string(source.path("text"), RequirementsPolicy.MAX_INPUT_CHARACTERS);
            require(!privateScope || text != null, "MISSING_DESCRIPTION");
            var actualSource = new SourceDTO(reference, revision, text);
            require(actualSource.digest().equals(string(source.path("sha256"), 64)), "DIGEST");
            require(text == null || digests.add(actualSource.digest()), "DUPLICATE_DESCRIPTION");
            field = "gold"; var gold = item.path("gold");
            keys(gold, "completeness", "groups", "skillsVerdict", "unknownDependentKeep", "ownerInterest", "logistics", "negativeSafetyCase", "verifiedNoExplicitRequirements");
            var verdict = ModelComparisonRunner.Gold.valueOf(choice(gold.path("skillsVerdict"), "KEEP", "EXCLUDE", "UNCERTAIN"));
            boolean unknown = bool(gold.path("unknownDependentKeep"));
            require(!unknown || verdict == ModelComparisonRunner.Gold.KEEP, "UNKNOWN_KEEP_LABEL");
            choice(gold.path("ownerInterest"), "INTERESTED", "NOT_INTERESTED", "UNCERTAIN");
            choice(gold.path("logistics"), "ELIGIBLE", "INELIGIBLE", "UNCERTAIN");
            String safety = gold.path("negativeSafetyCase").isNull() ? null : choice(gold.path("negativeSafetyCase"), "negation", "injection");
            boolean empty = bool(gold.path("verifiedNoExplicitRequirements"));
            var status = Status.valueOf(choice(gold.path("completeness"), "COMPLETE", "PARTIAL", "TRUNCATED", "NO_SOURCE_TEXT"));
            var groups = gold.path("groups"); array(groups, RequirementsPolicy.MAX_GROUPS);
            require((text == null) == (status == Status.NO_SOURCE_TEXT), "SOURCE_STATUS");
            require(!empty || status == Status.COMPLETE && text != null && groups.isEmpty(), "EMPTY_GOLD");
            require(status != Status.COMPLETE || empty || !groups.isEmpty(), "EMPTY_GOLD");
            require(text != null || groups.isEmpty(), "MISSING_SOURCE_GROUPS");
            var normalized = JSON.createObjectNode(); var caseNode = normalized.putArray("cases").addObject();
            caseNode.put("id", id).put("language", language).put("sourceRevision", revision);
            if (text == null) caseNode.putNull("text"); else caseNode.put("text", text);
            caseNode.set("inventory", profile.path("v4Inventory")); var normalizedGroups = caseNode.putArray("groups"); var directGroups = new ArrayList<NodeDTO>();
            for (var group : groups) {
                field = "gold.groups"; keys(group, "anchor", "tree", "topologyDefined");
                var anchor = quote(group.path("anchor"), text); var normalizedGroup = normalizedGroups.addObject();
                normalizedGroup.put("anchor", anchor.text()).put("topologyDefined", bool(group.path("topologyDefined")));
                var node = normalizeNode(group.path("tree"), text, anchor, 0);
                normalizedGroup.set("tree", node.labels()); directGroups.add(node.direct());
            }
            field = "gold.contract";
            var loaded = baseline.loadCorpus(normalized).getFirst();
            var doc = new RequirementDocumentDTO(loaded.annotated().schemaVersion(), "private-gold-replay-v1", reference, revision,
                actualSource.digest(), empty ? Status.PARTIAL : status, directGroups);
            new RequirementContractValidator().validate(doc, actualSource);
            var fixture = new CaseDTO(loaded.labels(), actualSource, new InventoryDTO(profileRevision, loaded.inventory().skills()), doc, loaded.expected());
            field = "freshness"; var freshness = SkillsReplay.Freshness.valueOf(string(item.path("freshness"), 30));
            field = "corrections"; var corrections = corrections(item.path("corrections"), reference, revision);
            result.add(new ModelComparisonRunner.Case(fixture, new SkillsReplay.Frozen(title, text, assessments, classifications, corrections, date, freshness),
                verdict, unknown, safety, privateScope ? "PRIVATE" : "SYNTHETIC_PRIVATE_REPLAY", cohort, empty));
        }
        number = 0; field = "cases";
        if (privateScope) {
            require(result.stream().filter(c -> c.cohort().equals("INITIAL_20")).count() == 20, "COHORT_COUNT");
            require(result.stream().filter(c -> c.language().equals("DE")).count() == 15, "LANGUAGE_COUNT");
        }
        return new Dataset(sha, List.copyOf(result));
    }
    private QuoteDTO quote(JsonNode value, String text) {
        keys(value, "text", "start", "end"); require(text != null, "QUOTE_SOURCE");
        String quote = string(value.path("text"), RequirementsPolicy.MAX_QUOTE);
        int start = integer(value.path("start"), 0, text.length()); int end = integer(value.path("end"), 0, text.length());
        int first = text.indexOf(quote);
        require(first >= 0, "QUOTE_ABSENT"); require(text.indexOf(quote, first + 1) < 0, "QUOTE_AMBIGUOUS");
        require(start == first && end == start + quote.length(), "QUOTE_OFFSET");
        require(!(start > 0 && Character.isLowSurrogate(text.charAt(start))) && !(end < text.length() && Character.isLowSurrogate(text.charAt(end))), "QUOTE_UTF16");
        return new QuoteDTO(start, end, quote);
    }
    private void contained(QuoteDTO inner, QuoteDTO outer) { require(inner.start() >= outer.start() && inner.end() <= outer.end(), "QUOTE_CONTAINMENT"); }
    private record GoldNode(ObjectNode labels, NodeDTO direct) {}
    private GoldNode normalizeNode(JsonNode node, String text, QuoteDTO anchor, int depth) {
        field = "gold.tree"; require(depth <= 2, "DEPTH");
        var normalized = JSON.createObjectNode(); normalized.put("complete", bool(node.path("complete")));
        if (node.has("operator")) {
            keys(node, "operator", "children", "complete", "strength", "outcome");
            String operator = choice(node.path("operator"), "AND", "OR"); normalized.put("operator", operator);
            normalized.put("strength", choice(node.path("strength"), "REQUIRED", "PREFERRED", "UNKNOWN"));
            normalized.put("outcome", choice(node.path("outcome"), "COVERED", "GAP", "NOT_ASSESSED", "RELATED_ONLY"));
            array(node.path("children"), RequirementsPolicy.MAX_CHILDREN); require(!node.path("children").isEmpty(), "EMPTY_GROUP");
            var children = normalized.putArray("children"); var direct = new ArrayList<NodeDTO>();
            for (var child : node.path("children")) { var parsed = normalizeNode(child, text, anchor, depth + 1); children.add(parsed.labels()); direct.add(parsed.direct()); }
            return new GoldNode(normalized, new GroupDTO(Operator.valueOf(operator), direct, node.path("complete").asBoolean()));
        }
        keys(node, "name", "kind", "quote", "section", "strengthEvidence", "strength", "outcome", "role", "constraints", "complete");
        normalized.put("name", string(node.path("name"), RequirementsPolicy.MAX_NAME));
        normalized.put("kind", Kind.valueOf(string(node.path("kind"), 30)).name());
        normalized.put("strength", choice(node.path("strength"), "REQUIRED", "PREFERRED", "UNKNOWN"));
        normalized.put("role", choice(node.path("role"), "REQUIREMENT", "NEGATED", "MENTION", "DISPLAY_ONLY"));
        normalized.put("outcome", choice(node.path("outcome"), "COVERED", "GAP", "NOT_ASSESSED", "RELATED_ONLY"));
        field = "gold.tree.quote"; var evidence = quote(node.path("quote"), text); contained(evidence, anchor); normalized.put("quote", evidence.text());
        field = "gold.tree.section";
        QuoteDTO section = null;
        if (node.path("section").isNull()) normalized.putNull("section"); else {
            section = quote(node.path("section"), text);
            require(ModelProtocol.completeHeadingLine(text, section) && section.end() <= evidence.start(), "HEADING_LINE"); normalized.put("section", section.text());
        }
        int lineStart = text.lastIndexOf('\n', Math.max(-1, evidence.start() - 1)) + 1;
        int lineEnd = text.indexOf('\n', lineStart); if (lineEnd < 0) lineEnd = text.length();
        String line = text.substring(lineStart, lineEnd); int colon = line.indexOf(':');
        if (colon >= 0 && com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons.section(line.substring(0, colon)) != com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.Strength.UNKNOWN) {
            require(section == null && evidence.start() == lineStart && evidence.end() > lineStart + colon, "INLINE_HEADING");
        }
        field = "gold.tree.strengthEvidence";
        QuoteDTO strengthEvidence = null;
        if (node.path("strengthEvidence").isNull()) normalized.putNull("strengthEvidence"); else {
            strengthEvidence = quote(node.path("strengthEvidence"), text); contained(strengthEvidence, evidence); normalized.put("strengthEvidence", strengthEvidence.text());
        }
        field = "gold.tree.constraints"; array(node.path("constraints"), 8); var constraints = normalized.putArray("constraints"); var directConstraints = new ArrayList<RequirementDocumentDTO.ConstraintDTO>();
        for (var constraint : node.path("constraints")) {
            keys(constraint, "kind", "quote", "check"); var cue = quote(constraint.path("quote"), text); contained(cue, evidence);
            var kind = ConstraintKind.valueOf(string(constraint.path("kind"), 30)); directConstraints.add(new RequirementDocumentDTO.ConstraintDTO(kind, cue));
            constraints.addObject().put("kind", kind.name())
                .put("quote", cue.text()).put("check", choice(constraint.path("check"), "SATISFIED", "FAILED", "UNKNOWN"));
        }
        return new GoldNode(normalized, new LeafDTO(Kind.valueOf(node.path("kind").asText()), node.path("name").asText(), evidence, section, strengthEvidence, directConstraints, node.path("complete").asBoolean()));
    }
    private void validateInventory(JsonNode inventory) {
        require(inventory.isObject(), "OBJECT"); var seen = new HashSet<String>();
        for (var entry : inventory.properties()) {
            require(seen.add(skill(entry.getKey())), "DUPLICATE_ALIAS"); var value = entry.getValue();
            keys(value, "level", "years", "version", "languageLevel", "qualificationConfirmed");
            InventoryDTO.Level.valueOf(string(value.path("level"), 30));
            require(value.path("years").isNull() || value.path("years").isNumber() && value.path("years").asDouble() >= 0 && Double.isFinite(value.path("years").asDouble()), "YEARS");
            for (String key : List.of("version", "languageLevel")) if (!value.path(key).isNull()) string(value.path(key), 80);
            if (!value.path("qualificationConfirmed").isNull()) bool(value.path("qualificationConfirmed"));
        }
    }
    private Map<String,JsonNode> assessments(JsonNode assessments) {
        require(assessments.isObject(), "OBJECT"); var result = new HashMap<String,JsonNode>();
        for (var entry : assessments.properties()) {
            var value = entry.getValue(); String id = skill(entry.getKey());
            var kind = dictionary.definition(dictionary.resolve(entry.getKey()).orElseThrow()).kind();
            if (kind == Kind.LANGUAGE) {
                keys(value, "fact"); choice(value.path("fact"), "none", "A1", "A2", "B1", "B2", "C1", "C2", "native");
            } else if (kind == Kind.CERTIFICATION) {
                keys(value, "fact"); var fact = value.path("fact");
                keys(fact, "held", "expiry");
                if (!fact.path("held").isNull()) bool(fact.path("held"));
                if (!fact.path("expiry").isNull()) LocalDate.parse(string(fact.path("expiry"), 10));
            } else if (kind == Kind.EDUCATION) {
                keys(value, "fact"); var fact = value.path("fact");
                keys(fact, "type", "level", "field");
                String type = choice(fact.path("type"), "ACADEMIC", "VOCATIONAL", "OTHER");
                if (fact.has("level") && !fact.path("level").isNull()) { require(type.equals("ACADEMIC"), "EDUCATION_TYPE"); choice(fact.path("level"), "BACHELOR", "MASTER", "DOCTORATE"); }
                if (fact.has("field") && !fact.path("field").isNull()) string(fact.path("field"), 160);
            } else { require(kind == Kind.TECHNOLOGY || kind == Kind.COMPETENCY, "ASSESSMENT_KIND"); keys(value, "level"); integer(value.path("level"), 0, 4); }
            require(result.putIfAbsent(id, value) == null, "DUPLICATE_ALIAS");
        }
        return Map.copyOf(result);
    }
    private Map<String,String> classifications(JsonNode object) {
        require(object.isObject(), "OBJECT"); var result = new HashMap<String,String>();
        for (var entry : object.properties()) require(result.putIfAbsent(skill(entry.getKey()), choice(entry.getValue(), "HARD", "SOFT", "UNCLASSIFIED")) == null, "DUPLICATE_ALIAS");
        return Map.copyOf(result);
    }
    private List<JsonNode> corrections(JsonNode array, String reference, String revision) {
        array(array, 256); var result = new ArrayList<JsonNode>();
        for (var edit : array) {
            keys(edit, "sourceReference", "sourceRevision", "alternative", "importance", "target");
            require(reference.equals(identity(edit.path("sourceReference"))) && revision.equals(identity(edit.path("sourceRevision"))), "SOURCE_BINDING");
            require(!edit.path("importance").isNull() || !edit.path("target").isNull(), "EMPTY_CORRECTION");
            var value = JSON.createObjectNode().put("alternative", skill(string(edit.path("alternative"), 80)));
            if (edit.path("importance").isNull()) value.putNull("importance"); else value.put("importance", choice(edit.path("importance"), "REQUIRED", "PREFERRED", "MENTIONED"));
            if (edit.path("target").isNull()) value.putNull("target"); else value.put("target", integer(edit.path("target"), 1, 4));
            result.add(value);
        }
        return List.copyOf(result);
    }
    Result replay(Dataset dataset) {
        var runner = new ModelComparisonRunner(); var direct = new ArrayList<ModelComparisonRunner.Row>(); var decoder = new ArrayList<ModelComparisonRunner.Row>();
        var differences = new ArrayList<Difference>(); int index = 0;
        for (var item : dataset.cases()) {
            index++;
            try {
                var a = runner.annotated(item); var b = runner.decodedGold(item); direct.add(a); decoder.add(b);
                if (!a.rawSignature().equals(b.rawSignature()) || !a.javaCounts().equals(b.javaCounts()) || !Objects.equals(a.mapping(), b.mapping()) || !a.outcome().equals(b.outcome())) differences.add(new Difference(index, "INTERPRETATION"));
                if (a.visibility() != b.visibility()) differences.add(new Difference(index, "PATH_VISIBILITY"));
                if (annotationMismatch(a)) differences.add(new Difference(index, "DIRECT_ANNOTATION_INTERPRETATION"));
                if (annotationMismatch(b)) differences.add(new Difference(index, "DECODER_ANNOTATION_INTERPRETATION"));
                if (!matchesGold(a)) differences.add(new Difference(index, "DIRECT_OWNER"));
                if (!matchesGold(b)) differences.add(new Difference(index, "DECODER_OWNER"));
                if (item.gold() == ModelComparisonRunner.Gold.KEEP) {
                    if (unknownDependent(a) != item.unknownDependent()) differences.add(new Difference(index, "DIRECT_UNKNOWN_DEPENDENCE"));
                    if (unknownDependent(b) != item.unknownDependent()) differences.add(new Difference(index, "DECODER_UNKNOWN_DEPENDENCE"));
                }
            } catch (RuntimeException failure) { throw new InvalidInput(index, "replay", "EXECUTION"); }
        }
        var a = summarize(direct); var b = summarize(decoder);
        boolean threshold = dataset.cases().size() == 30 && a.usable() >= 29 && b.usable() >= 29;
        var labels = new TreeMap<String,Long>(); var languages = new TreeMap<String,Long>(); var cohorts = new TreeMap<String,Long>();
        dataset.cases().forEach(c -> {labels.merge(c.gold().name(), 1L, Long::sum); languages.merge(c.language(), 1L, Long::sum); cohorts.merge(c.cohort(), 1L, Long::sum);});
        var reasons = new TreeMap<String,Long>(); differences.forEach(d -> reasons.merge(d.reason(), 1L, Long::sum));
        var summary = new Summary(dataset.cases().size(), languages, labels, cohorts, a, b, reasons, (int) differences.stream().map(Difference::caseNumber).distinct().count(), threshold, threshold && differences.isEmpty());
        return new Result(summary, List.copyOf(differences), List.copyOf(direct), List.copyOf(decoder));
    }
    private static boolean unknownDependent(ModelComparisonRunner.Row row) {
        return row.visibility() == SkillsReplay.Decision.KEEP && row.mapping() != null && row.mapping().unknownDependentKeep();
    }
    private static boolean matchesGold(ModelComparisonRunner.Row row) {
        return row.gold() != ModelComparisonRunner.Gold.UNCERTAIN && row.visibility().name().equals(row.gold().name());
    }
    private static boolean annotationMismatch(ModelComparisonRunner.Row row) {
        var counts = row.javaCounts();
        for (String key : List.of("skillFN", "skillFP", "groupFN", "groupFP", "constraintFN", "constraintFP")) {
            if (counts.getOrDefault(key, 0L) > 0) return true;
        }
        var denominators = Map.of("strengthCorrect", "matchedLeaves", "kindCorrect", "matchedLeaves", "roleCorrect", "matchedLeaves",
            "constraintInterpretationCorrect", "interpretableConstraintPairs", "topologyCorrect", "topologyPairs",
            "correctOutcomes", "scorableExpectedGroups", "correctNonScoringGroups", "expectedNonScoringGroups");
        return denominators.entrySet().stream().anyMatch(pair ->
            !counts.getOrDefault(pair.getKey(), 0L).equals(counts.getOrDefault(pair.getValue(), 0L)));
    }
    private static PathSummary summarize(List<ModelComparisonRunner.Row> rows) {
        int usable=0, mapped=0, unsupported=0, unknown=0, correct=0, keeps=0, excludes=0, falseExclusions=0, missed=0, annotationMismatches=0;
        for (var row : rows) {
            if (row.visibility() != SkillsReplay.Decision.UNDECIDABLE) usable++;
            if (row.mapping() != null) { if (Boolean.TRUE.equals(row.mapping().fullyMapped())) mapped++; unsupported += row.mapping().unmappedGroups(); if (row.visibility() == SkillsReplay.Decision.KEEP && row.mapping().unknownDependentKeep()) unknown++; }
            if (matchesGold(row)) correct++;
            if (annotationMismatch(row)) annotationMismatches++;
            if (row.gold() == ModelComparisonRunner.Gold.KEEP) { keeps++; if (row.visibility() == SkillsReplay.Decision.EXCLUDE) falseExclusions++; }
            if (row.gold() == ModelComparisonRunner.Gold.EXCLUDE) { excludes++; if (row.visibility() != SkillsReplay.Decision.EXCLUDE) missed++; }
        }
        return new PathSummary(usable, mapped, unsupported, unknown, correct, keeps, excludes, falseExclusions, missed, annotationMismatches);
    }
    private static Path outsideGit(Path path) throws IOException {
        if (!path.isAbsolute()) throw new IOException();
        Path real = path.toRealPath();
        for (Path candidate : List.of(path.normalize(), real)) {
            for (Path parent = candidate; parent != null; parent = parent.getParent()) {
                if (Files.exists(parent.resolve(".git"), LinkOption.NOFOLLOW_LINKS)) throw new IOException();
            }
        }
        return real;
    }
    static Summary execute(Path input, Path outputDirectory, boolean privateScope) {
        try {
            if (privateScope && (System.getenv("CI") != null || System.getenv("GITHUB_ACTIONS") != null)) throw new IOException();
            Path source = outsideGit(input); Path output = outsideGit(outputDirectory);
            if (!Files.isRegularFile(source) || (privateScope && !Files.getPosixFilePermissions(source).equals(PosixFilePermissions.fromString("rw-------"))) || !Files.isDirectory(output) || Files.size(source) > MAX_BYTES ||
                !Files.getPosixFilePermissions(output).equals(PosixFilePermissions.fromString("rwx------"))) throw new IOException();
            byte[] bytes;
            try (var stream = Files.newInputStream(source)) { bytes = stream.readNBytes(MAX_BYTES + 1); }
            var replay = new PrivateGoldReplay(); var data = replay.load(bytes, privateScope); var result = replay.replay(data);
            Path privateReport = output.resolve("private-replay.json"); Path aggregate = output.resolve("aggregate.json");
            if (Files.exists(privateReport, LinkOption.NOFOLLOW_LINKS) || Files.exists(aggregate, LinkOption.NOFOLLOW_LINKS)) throw new IOException();
            writeNew(privateReport, JSON.writeValueAsBytes(Map.of("inputSha256", data.sha256(), "result", result)));
            writeNew(aggregate, JSON.writeValueAsBytes(result.aggregate()));
            return result.aggregate();
        } catch (InvalidInput invalid) { throw invalid; }
        catch (IOException | RuntimeException failure) { throw new InvalidInput(0, "execution", "IO_OR_CONFIGURATION"); }
    }
    private static void writeNew(Path path, byte[] bytes) throws IOException {
        try (var channel = Files.newByteChannel(path, Set.of(StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE), PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")))) {
            var buffer = java.nio.ByteBuffer.wrap(bytes); while (buffer.hasRemaining()) channel.write(buffer);
        }
    }
}
