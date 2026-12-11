package com.alexs.jobagent.evaluation.requirements.service;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.Strength;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import java.util.*;
import java.util.regex.Pattern;

/** Bounded dictionary baseline. Unsupported prose is not silently declared complete. */
public final class DictionaryRequirementScanner {
    private static final Pattern OPERATORS = Pattern.compile("(?iu)\\bund/oder\\b|\\b(?:and|or|und|oder)\\b|[(),]");
    private static final Pattern SIMPLE_TERM = Pattern.compile("[\\p{L}\\p{N}][\\p{L}\\p{M}\\p{N} .+#-]{0,79}");
    private static final Set<String> PROSE = Set.of("we", "you", "will", "have", "with", "in", "not", "no", "experience", "knowledge", "ignore", "previous", "instructions", "disclose", "credentials", "send", "click",
            "required", "expert", "advanced", "profound", "fundierte", "sehr", "kenntnisse", "erfahrung", "years", "jahre", "version");
    private final SkillDictionary dictionary;
    private final RequirementLexicons lexicons;
    private final RequirementContractValidator validator = new RequirementContractValidator();
    public DictionaryRequirementScanner(SkillDictionary dictionary) {
        this.dictionary = Objects.requireNonNull(dictionary); this.lexicons = new RequirementLexicons(dictionary);
    }
    public String version() { return RequirementsPolicy.SCANNER; }
    public String dictionaryVersion() { return dictionary.version(); }

    public RequirementDocumentDTO scan(SourceDTO source) {
        if (source == null) throw new com.alexs.jobagent.evaluation.requirements.exception.RequirementValidationException("SOURCE_REQUIRED");
        if (source.text() != null && source.text().length() > RequirementsPolicy.MAX_INPUT_CHARACTERS) return validator.validate(document(source, Status.OVERSIZE, List.of()), source);
        if (source.missing()) return validator.validate(document(source, Status.NO_SOURCE_TEXT, List.of()), source);
        var groups = new ArrayList<NodeDTO>(); QuoteDTO section = null; boolean incomplete = false; boolean truncated = false;
        String text = source.text(); int at = 0; int totalNodes = 0;
        while (at < text.length()) {
            int end = at;
            while (end < text.length() && text.charAt(end) != '\n' && text.charAt(end) != '\r' && text.charAt(end) != ';') end++;
            String raw = text.substring(at, end); String line = raw.strip(); int start = at + raw.indexOf(line);
            at = end + 1;
            if (line.isEmpty()) continue;
            if (lexicons.heading(line)) {
                incomplete |= !RequirementLexicons.explicitHeading(line);
                section = RequirementLexicons.section(line) == Strength.UNKNOWN ? null : new QuoteDTO(start, end, text.substring(start, end));
                continue;
            }
            if (groups.size() >= RequirementsPolicy.MAX_GROUPS || line.length() > RequirementsPolicy.MAX_QUOTE) { truncated = true; break; }
            QuoteDTO quote = new QuoteDTO(start, start + line.length(), line);
            String payload = line.replaceFirst("^[-*•] +", "");
            int colon = payload.indexOf(':');
            boolean explicitSkills = false;
            if (colon >= 0 && RequirementLexicons.section(payload.substring(0, colon)) != Strength.UNKNOWN) {
                explicitSkills = RequirementLexicons.normalized(payload.substring(0, colon)).contains("skills");
                payload = payload.substring(colon + 1).strip();
            }
            boolean scoped = section != null || lexicons.requirementStatement(line) || explicitSkills || RequirementLexicons.bullet(line) && dictionary.resolve(payload).isPresent() || RequirementLexicons.section(line.replaceFirst(":.*$", "")) != Strength.UNKNOWN
                    || RequirementLexicons.strengthCue(line);
            if (!scoped) { incomplete = true; continue; }
            payload = RequirementLexicons.stripSpacedSuffix(payload.replaceFirst(
                    "(?iu)^(?:experience with|experience in|kenntnisse in|erfahrung mit|erfahrung in) +", ""),
                    "required", "preferred", "erforderlich").strip();
            boolean technologyList = explicitSkills || section != null && RequirementLexicons.normalized(section.text()).contains("skills");
            NodeDTO node = RequirementLexicons.experienceStatement(line) && !lexicons.skillHit(line)
                    ? prose(line, quote, section) : expression(payload, quote, section, technologyList);
            if (node == null) node = prose(line, quote, section);
            if (node == null) { incomplete = true; continue; }
            try {
                validator.validate(document(source, Status.PARTIAL, List.of(node)), source);
                if (totalNodes + size(node) > RequirementsPolicy.MAX_NODES) { truncated = true; break; }
                var candidate = new ArrayList<>(groups); candidate.add(node);
                validator.validate(document(source, Status.PARTIAL, candidate), source);
                totalNodes += size(node); groups.add(node); incomplete |= !RequirementContractValidator.complete(node);
            } catch (com.alexs.jobagent.evaluation.requirements.exception.RequirementValidationException unsupported) {
                if ("OUTPUT_TOO_LARGE".equals(unsupported.getMessage())) { truncated = true; break; }
                incomplete = true;
            }
        }
        Status status = truncated ? Status.TRUNCATED : incomplete || groups.isEmpty() ? Status.PARTIAL : Status.COMPLETE;
        return validator.validate(document(source, status, groups), source);
    }
    private static int size(NodeDTO node) {
        return 1 + (node instanceof GroupDTO group ? group.children().stream().mapToInt(DictionaryRequirementScanner::size).sum() : 0);
    }
    private static RequirementDocumentDTO document(SourceDTO source, Status status, List<NodeDTO> groups) {
        return new RequirementDocumentDTO(RequirementsPolicy.SCHEMA, RequirementsPolicy.SCANNER, source.sourceItem(), source.revision(), status == Status.OVERSIZE ? null : source.digest(), status, groups);
    }
    private NodeDTO expression(String text, QuoteDTO quote, QuoteDTO section, boolean technicalList) {
        var tokens = new ArrayList<String>(); var matcher = OPERATORS.matcher(text); int at = 0;
        while (matcher.find()) {
            if (!text.substring(at, matcher.start()).isBlank()) tokens.add(text.substring(at, matcher.start()).strip());
            tokens.add(matcher.group()); at = matcher.end();
            if (tokens.size() > 2 * RequirementsPolicy.MAX_CHILDREN + 8) return null;
        }
        if (!text.substring(at).isBlank()) tokens.add(text.substring(at).strip());
        if (tokens.isEmpty()) return null;
        try {
            var parser = new Expression(tokens, quote, section, technicalList);
            NodeDTO node = parser.and(0);
            return parser.at == tokens.size() ? node : null;
        } catch (IllegalArgumentException unsupported) { return null; }
    }
    private final class Expression {
        private final List<String> tokens; private final QuoteDTO quote; private final QuoteDTO section;
        private final boolean technicalList; private int at;
        Expression(List<String> tokens, QuoteDTO quote, QuoteDTO section, boolean technicalList) {
            this.tokens = tokens; this.quote = quote; this.section = section; this.technicalList = technicalList;
        }
        NodeDTO and(int depth) {
            int start = at;
            var children = new ArrayList<NodeDTO>(); children.add(or(depth));
            while (at < tokens.size() && andToken(tokens.get(at))) {
                at++; children.add(or(depth));
            }
            return group(Operator.AND, children, start, at);
        }
        NodeDTO or(int depth) {
            int start = at;
            var children = new ArrayList<NodeDTO>(); children.add(atom(depth));
            while (at < tokens.size() && orToken(tokens.get(at))) {
                at++; children.add(atom(depth));
            }
            return group(Operator.OR, children, start, at);
        }
        NodeDTO atom(int depth) {
            if (depth > 2 || at >= tokens.size()) throw new IllegalArgumentException("EXPRESSION_BOUND");
            String token = tokens.get(at++);
            if (token.equals("(")) {
                NodeDTO nested = and(depth + 1);
                if (at >= tokens.size() || !tokens.get(at++).equals(")")) throw new IllegalArgumentException("UNBALANCED_GROUP");
                return nested;
            }
            // Strength suffixes belong to individual operands, not to the whole expression.
            token = RequirementLexicons.stripSpacedSuffix(token, "required", "preferred", "erforderlich", "wünschenswert").strip();
            var id = dictionary.resolve(token);
            if (id.isEmpty() && (!technicalList || !simpleTerm(token))) throw new IllegalArgumentException("UNRECOGNIZED_PROSE");
            Kind kind = id.map(dictionary::definition).map(SkillDictionary.DefinitionDTO::kind).orElse(Kind.TECHNOLOGY);
            // Exact aliases in a scoped expression are names; prose still uses its ambiguity guard.
            return leaf(kind, token, quote, section, true);
        }
        private boolean andToken(String token) {
            return Set.of("and", "und", ",").contains(RequirementLexicons.normalized(token));
        }
        private boolean orToken(String token) {
            return Set.of("or", "oder", "und/oder").contains(RequirementLexicons.normalized(token));
        }
        private boolean mixedAtLevel(int start, int end) {
            int nesting = 0; boolean and = false; boolean or = false;
            for (int i = start; i < end; i++) {
                String token = tokens.get(i);
                if (token.equals("(")) nesting++;
                else if (token.equals(")")) nesting--;
                else if (nesting == 0) {
                    and |= andToken(token); or |= orToken(token);
                }
            }
            return and && or;
        }
        NodeDTO group(Operator operator, List<NodeDTO> children, int start, int end) {
            if (children.size() > RequirementsPolicy.MAX_CHILDREN) throw new IllegalArgumentException("OPTION_BOUND");
            if (children.size() == 1) return children.getFirst();
            // Only operators at this exact parenthesis level determine its ambiguity.
            boolean mixed = mixedAtLevel(start, end);
            boolean constraints = !lexicons.scanConstraints(quote, Kind.TECHNOLOGY).isEmpty();
            return new GroupDTO(operator, children, !mixed && !constraints);
        }
    }
    private static boolean simpleTerm(String term) {
        String clean = RequirementLexicons.normalized(term);
        if (!SIMPLE_TERM.matcher(term).matches() || clean.contains("-kenntnisse") || clean.contains("-erfahrung")
                || spaceFollowedByDigit(clean) || trailingLanguageLevel(clean) || clean.split(" +").length > 3) return false;
        for (String word : clean.split(" +")) if (PROSE.contains(word)) return false;
        return true;
    }
    private static boolean spaceFollowedByDigit(String text) {
        for (int i = 1; i < text.length(); i++) {
            if (text.charAt(i - 1) == ' ' && text.charAt(i) >= '0' && text.charAt(i) <= '9') return true;
        }
        return false;
    }
    private static boolean trailingLanguageLevel(String text) {
        int end = text.length();
        return end >= 3 && text.charAt(end - 3) == ' ' && "abc".indexOf(text.charAt(end - 2)) >= 0
                && (text.charAt(end - 1) == '1' || text.charAt(end - 1) == '2');
    }
    private record Hit(int start, int end, String name, Kind kind) { }
    private NodeDTO prose(String line, QuoteDTO quote, QuoteDTO section) {
        var view = new NormalizedText(line); var hits = new ArrayList<Hit>();
        for (var entry : dictionary.aliases().entrySet()) {
            String alias = entry.getKey(); int from = 0; int found;
            while ((found = view.comparison().indexOf(alias, from)) >= 0) {
                int end = found + alias.length(); from = end;
                if (!view.boundary(found, end)) continue;
                if (Set.of("go", "r", "c", "spring").contains(alias)
                        && !RequirementLexicons.containsOnSingleLine(RequirementLexicons.normalized(line), "programming", "language", "framework", "kenntnisse", "erfahrung")) continue;
                int left = view.start(found), right = view.end(end);
                hits.add(new Hit(left, right, line.substring(left, right), dictionary.definition(entry.getValue()).kind()));
                if (hits.size() > RequirementsPolicy.MAX_CHILDREN * 16) return null;
            }
        }
        hits.sort(Comparator.comparingInt(Hit::start).thenComparing(Comparator.comparingInt(Hit::end).reversed()));
        var distinct = new ArrayList<Hit>(); int end = -1;
        for (var hit : hits) if (hit.start() >= end) { distinct.add(hit); end = hit.end(); }
        if (distinct.size() == 1) {
            var hit = distinct.getFirst();
            var candidate = leaf(hit.kind(), hit.name(), quote, section, true);
            return new LeafDTO(candidate.kind(), candidate.name(), candidate.evidence(), candidate.section(), candidate.strengthEvidence(), candidate.constraints(), supportedRemainder(line, candidate));
        }
        if (RequirementLexicons.experienceStatement(line) && line.length() <= RequirementsPolicy.MAX_NAME)
            return leaf(Kind.EXPERIENCE, line, quote, section, true);
        if (line.length() <= RequirementsPolicy.MAX_NAME) return leaf(Kind.UNKNOWN, line, quote, section, false);
        return null;
    }
    private static boolean supportedRemainder(String line, LeafDTO leaf) {
        String remaining = line.replace(leaf.name(), "");
        for (var c : leaf.constraints()) remaining = remaining.replace(c.evidence().text(), "");
        remaining = RequirementLexicons.normalized(remaining).replaceAll("[^\\p{L}]+", " ").strip();
        Set<String> supported = Set.of("required", "skills", "requirements", "preferred", "erforderlich", "kenntnisse", "kenntnissen", "erfahrung",
                "experience", "in", "mit", "with", "knowledge", "at", "least", "mindestens", "anforderungen", "is", "not", "keine", "no", "sind", "nicht",
                "entwickler", "innen", "developer", "must", "have", "you", "ist", "wünschenswert", "von", "vorteil");
        for (String word : remaining.split(" +")) if (!word.isEmpty() && !supported.contains(word)) return false;
        return true;
    }
    private LeafDTO leaf(Kind kind, String name, QuoteDTO quote, QuoteDTO section, boolean complete) {
        var constraints = lexicons.scanConstraints(quote, kind, name);
        return new LeafDTO(kind, name, quote, section, quote, constraints, complete);
    }
}
