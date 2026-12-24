package com.alexs.jobagent.evaluation.requirements.service;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.Strength;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.model.ProposedSkillDictionary;
import java.math.BigDecimal;
import java.util.*;
import java.util.regex.Pattern;

/** Finite EN/DE proposals. Presence of an unsupported constraint never means success. */
public final class RequirementLexicons {
    public static final String STRENGTH_VERSION = "strength-en-de-b-v2";
    public static final String CONSTRAINT_VERSION = "constraints-en-de-b-v2";
    private static final Set<String> REQUIRED_SECTIONS = Set.of("requirements", "required skills", "skills and qualifications",
            "must have", "anforderungen", "qualifikationen", "dein profil", "ihr profil", "was du mitbringst");
    private static final Set<String> PREFERRED_SECTIONS = Set.of("preferred", "preferred skills", "nice to have", "nice-to-have", "wünschenswert", "von vorteil");
    private static final Set<String> OTHER_SECTIONS = Set.of("benefits", "we offer", "wir bieten", "responsibilities", "aufgaben", "about us", "über uns");
    private static final Pattern NEGATION = Pattern.compile("(?:isn't required|not strictly required|not necessarily required|nicht unbedingt erforderlich|nicht zwingend erforderlich|no longer required|not a must|not required|not mandatory|nicht erforderlich|nicht notwendig|keine? [^.;\n]{0,80}erforderlich|no experience[^.;\n]{0,80}required)");
    private static final Pattern REQUIRED = Pattern.compile("(?U)(?:^|\\W)(?:required|must|mandatory|erforderlich|vorausgesetzt)(?:$|\\W)");
    private static final Pattern PREFERRED = Pattern.compile("(?U)(?:preferred|nice[- ]to[- ]have|wünschenswert|von vorteil)");
    private static final Pattern ADVISORY_PREFERRED = Pattern.compile(PREFERRED.pattern() + "|(?U:\\b(?:erwünscht|ideally|preferably|idealerweise|vorzugsweise)\\b)");
    private static final Pattern ADVISORY_NEGATION = Pattern.compile(NEGATION.pattern() + "|(?U:\\b(?:nicht erwünscht|unerwünscht|not preferred|not preferably|not ideally|not nice[- ]to[- ]have|nicht idealerweise|nicht vorzugsweise|nicht wünschenswert)\\b)");
    private static final Map<String, Level> LEVELS = Map.ofEntries(Map.entry("expert", Level.EXCELLENT),
            Map.entry("expertenkenntnisse", Level.EXCELLENT), Map.entry("advanced", Level.GOOD),
            Map.entry("profound knowledge", Level.GOOD), Map.entry("fundierte kenntnisse", Level.GOOD),
            Map.entry("sehr gute kenntnisse", Level.GOOD), Map.entry("basic", Level.BASIC), Map.entry("grundkenntnisse", Level.BASIC));
    private static final Pattern YEARS = Pattern.compile("(?U)(?:(?:at least|mindestens) )?([0-9]{1,2}(?:[.,][0-9])?) (?:years?|jahre[n]?)");
    private static final Pattern YEAR_EVIDENCE = Pattern.compile("(?iu)(?:(?:at least|mindestens) )?[0-9]{1,2}(?:[.,][0-9])?(?: *[-–] *[0-9]{1,2})? (?:years?|jahre[n]?)");
    private static final Pattern LEVEL_EVIDENCE = Pattern.compile("(?iu)\\b(?:expert|expertenkenntnisse|advanced|profound knowledge|fundierte kenntnisse|sehr gute kenntnisse|basic|grundkenntnisse|strong|excellent|extensive|mastery|fluent|fließend|umfassende|ausgeprägte)\\b");
    private static final Pattern VERSION_EVIDENCE = Pattern.compile("(?iu)version [0-9]{1,3}(?:\\.[0-9]{1,3}){0,2}");
    private static final List<String> LANGUAGE_LEVELS = List.of("A1", "A2", "B1", "B2", "C1", "C2");
    private static final Pattern TITLE_HEADING = Pattern.compile("[\\p{L}\\p{M}][\\p{L}\\p{M}\\p{N}'’ &/()?!-]{0,119}");
    // Finite nominal heading forms may contain a technology name; a skill hit is not a requirement cue.
    private static final Pattern OTHER_PREFIX = Pattern.compile("(?iu)^(?:(?:your|our) (?:tasks|responsibilities)\\b|(?:deine|ihre|unsere) aufgaben\\b)");
    private static final Pattern EXPERIENCE_STATEMENT = Pattern.compile("(?iu)^(?:experience|knowledge|erfahrung|kenntnisse)\\s+.+");
    private static final Pattern EXPERIENCE_WORD = Pattern.compile("(?iu)\\b(?:experience|knowledge|erfahrung|kenntnisse[n]?)\\b");
    private static final Pattern BULLET = Pattern.compile("^(?:[-*•]|[0-9]{1,3}[.)])\\s+.*");
    private final SkillDictionary dictionary;
    /** Compatibility convenience for the synthetic A proposal; consumers pass their actual dictionary. */
    public RequirementLexicons() { this(ProposedSkillDictionary.create()); }
    public RequirementLexicons(SkillDictionary dictionary) { this.dictionary = Objects.requireNonNull(dictionary); }
    public record StrengthDTO(Strength strength, boolean negated) { }
    public enum Check { SATISFIED, FAILED, UNKNOWN }
    public static String normalized(String text) { return SkillDictionary.normalize(text).strip(); }
    public static Strength section(String text) {
        String key = normalized(text).replaceFirst(":$", "");
        if (REQUIRED_SECTIONS.contains(key)) return Strength.REQUIRED;
        if (PREFERRED_SECTIONS.contains(key)) return Strength.PREFERRED;
        return Strength.UNKNOWN;
    }
    public static boolean bullet(String text) { return BULLET.matcher(text.strip()).matches(); }
    public static boolean explicitHeading(String text) {
        String line = text.strip();
        if (section(line) != Strength.UNKNOWN) return true;
        if (bullet(line)) return false;
        return OTHER_SECTIONS.contains(normalized(line).replaceFirst(":$", "")) || otherHeading(line) || line.endsWith(":");
    }
    private static boolean lineTerminator(char value) {
        return value == '\n' || value == '\r' || value == '\u0085' || value == '\u2028' || value == '\u2029';
    }
    private static boolean singleLine(String text) {
        for (int i = 0; i < text.length(); i++) if (lineTerminator(text.charAt(i))) return false;
        return true;
    }
    // Equivalent to whole-string dot searches: do not cross Java regex line terminators.
    static boolean containsOnSingleLine(String text, String... words) {
        if (!singleLine(text)) return false;
        for (String word : words) if (text.contains(word)) return true;
        return false;
    }
    private static boolean tailHeading(String text, int start, String prefix) {
        int end = start + prefix.length();
        return end <= text.length() && text.regionMatches(true, start, prefix, 0, prefix.length())
                && (end == text.length() || " /&(-".indexOf(text.charAt(end)) >= 0);
    }
    static boolean otherHeading(String text) {
        if (!singleLine(text)) return false;
        if (OTHER_PREFIX.matcher(text).lookingAt()) return true;
        if (tailHeading(text, 0, "tech stack") || tailHeading(text, 0, "technology stack")
                || tailHeading(text, 0, "what we offer") || tailHeading(text, 0, "was wir bieten")) return true;
        if (text.equalsIgnoreCase("why join us") || text.equalsIgnoreCase("why join us?")
                || text.equalsIgnoreCase("why join us!")) return true;
        if (!text.regionMatches(true, 0, "our ", 0, 4)) return false;
        // The former 'our .+ ' requires at least one body character before the separator.
        for (int separator = 5; separator < text.length(); separator++) {
            if (text.charAt(separator) == ' ' && (tailHeading(text, separator + 1, "tech stack")
                    || tailHeading(text, separator + 1, "technology stack"))) return true;
        }
        return false;
    }
    private static int contentEnd(String text) {
        int end = text.length();
        if (end > 0 && lineTerminator(text.charAt(end - 1))) {
            end--;
            if (text.charAt(end) == '\n' && end > 0 && text.charAt(end - 1) == '\r') end--;
        }
        return end;
    }
    // Preserve replaceFirst's '$' behavior, including a final CRLF/Unicode terminator.
    static String stripSpacedSuffix(String text, String... suffixes) {
        int end = contentEnd(text);
        for (String suffix : suffixes) {
            int start = end - suffix.length();
            if (start > 0 && text.charAt(start - 1) == ' '
                    && text.regionMatches(true, start, suffix, 0, suffix.length())) {
                int left = start - 1;
                while (left > 0 && text.charAt(left - 1) == ' ') left--;
                return text.substring(0, left) + text.substring(end);
            }
        }
        return text;
    }
    public boolean heading(String text) {
        String line = text.strip();
        // Explicit accepted headings take precedence over uncertain title-style boundaries.
        if (explicitHeading(line)) return true;
        if (bullet(line) || requirementStatement(line)) return false;
        return TITLE_HEADING.matcher(line).matches() && Character.isUpperCase(line.codePointAt(0))
                && line.split(" +").length <= 8 && !skillHit(line);
    }
    public boolean requirementStatement(String line) {
        return EXPERIENCE_STATEMENT.matcher(line.strip()).matches()
                || skillHit(line) && EXPERIENCE_WORD.matcher(line).find();
    }
    public static boolean strengthCue(String line) {
        return REQUIRED.matcher(normalized(line)).find() || PREFERRED.matcher(normalized(line)).find();
    }
    public static boolean experienceStatement(String line) {
        return EXPERIENCE_STATEMENT.matcher(line.strip()).matches();
    }
    boolean skillHit(String line) {
        var view = new NormalizedText(line);
        for (String alias : dictionary.aliases().keySet()) {
            int from = 0;
            while (from < view.comparison().length()) {
                int at = view.comparison().indexOf(alias, from);
                if (at < 0) break;
                int end = at + alias.length();
                if (view.boundary(at, end)) return true;
                from = end;
            }
        }
        return false;
    }
    private static final Pattern CLAUSE_BOUNDARY = Pattern.compile("(?U)[;,\\n!?]|(?<![0-9])\\.|\\.(?![0-9])|\\b(?:and|und|but|whereas|while|aber|während)\\b");
    private List<QuoteDTO> clauses(QuoteDTO evidence) {
        var view = new NormalizedText(evidence.text()); var matcher = CLAUSE_BOUNDARY.matcher(view.comparison());
        var result = new ArrayList<QuoteDTO>(); int from = 0;
        while (matcher.find()) {
            int start = view.start(matcher.start()), end = view.end(matcher.end());
            if (start > from) result.add(new QuoteDTO(evidence.start() + from, evidence.start() + start, evidence.text().substring(from, start)));
            from = end;
        }
        if (from < evidence.text().length()) result.add(new QuoteDTO(evidence.start() + from, evidence.end(), evidence.text().substring(from)));
        return result;
    }
    private boolean termIn(String text, String term) {
        var view = new NormalizedText(text); String name = normalized(term); int from = 0;
        while (from < view.comparison().length()) {
            int at = view.comparison().indexOf(name, from); if (at < 0) return false;
            int end = at + name.length(); if (view.boundary(at, end)) return true; from = end;
        }
        return false;
    }
    private record Span(int start, int end) { }
    private static List<Span> occurrences(String text, String term) {
        var view = new NormalizedText(text); String name = normalized(term);
        var spans = new ArrayList<Span>(); int from = 0;
        while (from < view.comparison().length()) {
            int at = view.comparison().indexOf(name, from);
            if (at < 0) break;
            int end = at + name.length();
            if (view.boundary(at, end)) spans.add(new Span(at, end));
            from = end;
        }
        return spans;
    }
    private boolean anotherSkill(String text, String term) {
        var current = dictionary.resolve(term); var own = occurrences(text, term);
        for (var entry : dictionary.aliases().entrySet()) {
            if (current.filter(entry.getValue()::equals).isPresent()) continue;
            for (var other : occurrences(text, entry.getKey())) {
                // A shorter alias nested in this term is not a second skill's clause.
                if (own.stream().noneMatch(span -> span.start() <= other.start() && span.end() >= other.end())) return true;
            }
        }
        return false;
    }
    private static String wording(String text) { return normalized(text).replace('’', '\''); }
    public StrengthDTO strength(LeafDTO leaf, SourceDTO source) {
        return strength(leaf,source,PREFERRED,NEGATION);
    }
    public StrengthDTO advisoryStrength(LeafDTO leaf, SourceDTO source) {
        StrengthDTO result = strength(leaf,source,ADVISORY_PREFERRED,ADVISORY_NEGATION);
        if (result.strength() != Strength.UNKNOWN && omittedAdvisoryModifier(leaf.evidence(), source.text())) {
            return new StrengthDTO(Strength.UNKNOWN, false);
        }
        return result;
    }
    // A clipped quote must not turn a local preference or negation into inherited mandatory evidence.
    private static boolean omittedAdvisoryModifier(QuoteDTO evidence, String source) {
        int start = 0, end = source.length();
        var boundaries = CLAUSE_BOUNDARY.matcher(source);
        while (boundaries.find()) {
            if (boundaries.end() <= evidence.start()) start = boundaries.end();
            else if (boundaries.start() >= evidence.end()) { end = boundaries.start(); break; }
        }
        return advisoryModifier(source.substring(start, evidence.start()))
                || advisoryModifier(source.substring(evidence.end(), end));
    }
    private static boolean advisoryModifier(String text) {
        String normalized = wording(text);
        return ADVISORY_PREFERRED.matcher(normalized).find() || ADVISORY_NEGATION.matcher(normalized).find();
    }
    private StrengthDTO strength(LeafDTO leaf, SourceDTO source,Pattern preferredPattern,Pattern negationPattern) {
        var own = clauses(leaf.evidence()).stream().filter(c -> termIn(c.text(), leaf.name())).toList();
        if (own.isEmpty()) return new StrengthDTO(Strength.UNKNOWN, false);
        var derived = new ArrayList<StrengthDTO>();
        for (var clause : own) {
            QuoteDTO claim = leaf.strengthEvidence();
            if (claim != null && (claim.end() <= clause.start() || claim.start() >= clause.end())) {
                derived.add(new StrengthDTO(Strength.UNKNOWN, false)); continue;
            }
            String text = wording(clause.text());
            if (negationPattern.matcher(text).find()) { derived.add(new StrengthDTO(Strength.UNKNOWN, true)); continue; }
            if (anotherSkill(clause.text(), leaf.name()) && !text.matches(".*\\b(?:or|oder|und/oder)\\b.*")) {
                derived.add(new StrengthDTO(Strength.UNKNOWN, false)); continue;
            }
            boolean required = REQUIRED.matcher(text).find(), preferred = preferredPattern.matcher(text).find();
            if (required || preferred) {
                derived.add(new StrengthDTO(required == preferred ? Strength.UNKNOWN : required ? Strength.REQUIRED : Strength.PREFERRED, false));
                continue;
            }
            Strength inline = inlineStrength(source.text(),clause.start(),leaf.name(),preferredPattern,negationPattern);
            if (inline != Strength.UNKNOWN) { derived.add(new StrengthDTO(inline, false)); continue; }
            Strength inherited = leaf.section() != null && activeSection(leaf.section(), leaf.evidence(), source.text())
                    ? section(leaf.section().text()) : Strength.UNKNOWN;
            derived.add(new StrengthDTO(inherited, false));
        }
        boolean negated = derived.stream().anyMatch(StrengthDTO::negated);
        var values = derived.stream().map(StrengthDTO::strength).distinct().toList();
        return new StrengthDTO(negated || values.size() != 1 ? Strength.UNKNOWN : values.getFirst(), negated);
    }
    private Strength inlineStrength(String source,int at,String term,Pattern preferredPattern,Pattern negationPattern) {
        int start = source.lastIndexOf('\n', Math.max(0, at - 1)) + 1;
        int end = source.indexOf('\n', at); if (end < 0) end = source.length();
        String line = source.substring(start, end); int colon = line.indexOf(':');
        if (colon < 0 || colon > 160 || !termIn(line.substring(colon + 1), term)) return Strength.UNKNOWN;
        String body = wording(line.substring(colon + 1));
        if (negationPattern.matcher(body).find() || REQUIRED.matcher(body).find() && preferredPattern.matcher(body).find()) return Strength.UNKNOWN;
        return section(line.substring(0, colon));
    }
    public boolean sourceMention(LeafDTO leaf, SourceDTO source) {
        if (dictionary.resolve(leaf.name()).isEmpty()) return false;
        String line = leaf.evidence().text().strip();
        if (!bullet(line) || !normalized(line.replaceFirst("^[-*•] +", "")).equals(normalized(leaf.name()))) return false;
        if (leaf.section() != null && activeSection(leaf.section(), leaf.evidence(), source.text())
                && section(leaf.section().text()) != Strength.UNKNOWN) return false;
        Strength nearest = Strength.UNKNOWN;
        for (String preceding : source.text().substring(0, leaf.evidence().start()).split("\\R")) {
            if (heading(preceding.strip())) nearest = section(preceding);
        }
        return nearest == Strength.UNKNOWN;
    }
    private boolean activeSection(QuoteDTO section, QuoteDTO evidence, String source) {
        if (section.start() > 0 && source.charAt(section.start() - 1) != '\n') return false;
        if (section.end() < source.length() && source.charAt(section.end()) != '\n' && source.charAt(section.end()) != '\r') return false;
        for (String line : source.substring(section.end(), evidence.start()).split("\\R")) if (heading(line.strip())) return false;
        return true;
    }
    public List<ConstraintDTO> scanConstraints(QuoteDTO quote, Kind kind) {
        var result = new ArrayList<ConstraintDTO>();
        collect(quote, YEAR_EVIDENCE, ConstraintKind.YEARS, result);
        collect(quote, LEVEL_EVIDENCE, ConstraintKind.LEVEL, result);
        collect(quote, VERSION_EVIDENCE, ConstraintKind.VERSION, result);
        if (kind == Kind.LANGUAGE) collect(quote, Pattern.compile("(?i)\\b[ABC][12]\\b"), ConstraintKind.LANGUAGE_LEVEL, result);
        return List.copyOf(result);
    }
    public List<ConstraintDTO> scanConstraints(QuoteDTO quote, Kind kind, String term) {
        var result = new ArrayList<>(scanConstraints(quote, kind));
        var version = Pattern.compile(Pattern.quote(term) + " +(?:v(?:ersion)? *)?([0-9]{1,3}(?:\\.[0-9]{1,3}){0,2}\\+?)(?![0-9.])", Pattern.CASE_INSENSITIVE).matcher(quote.text());
        if (version.find() && result.stream().noneMatch(c -> c.kind() == ConstraintKind.VERSION)) {
            result.add(new ConstraintDTO(ConstraintKind.VERSION, new QuoteDTO(quote.start() + version.start(1), quote.start() + version.end(1), version.group(1))));
        }
        String text = normalized(quote.text());
        if (containsOnSingleLine(text, "year", "jahre") && result.stream().noneMatch(c -> c.kind() == ConstraintKind.YEARS)) {
            result.add(new ConstraintDTO(ConstraintKind.YEARS, quote));
        }
        if (containsOnSingleLine(text, "version", "latest", "aktuelle") && result.stream().noneMatch(c -> c.kind() == ConstraintKind.VERSION)) {
            result.add(new ConstraintDTO(ConstraintKind.VERSION, quote));
        }
        // Every captured constraint remains visible; overflow is explicitly incomplete upstream.
        return List.copyOf(result);
    }
    private static void collect(QuoteDTO quote, Pattern pattern, ConstraintKind kind, List<ConstraintDTO> result) {
        var matcher = pattern.matcher(quote.text());
        while (matcher.find() && result.size() <= 8) result.add(new ConstraintDTO(kind,
                new QuoteDTO(quote.start() + matcher.start(), quote.start() + matcher.end(), matcher.group())));
    }
    public Check check(ConstraintDTO constraint, CapabilityDTO capability) {
        String text = normalized(constraint.evidence().text());
        if (capability == null) return Check.UNKNOWN;
        return switch (constraint.kind()) {
            case LEVEL -> {
                Level minimum = LEVELS.get(text);
                yield minimum == null || capability.level() == Level.NOT_ASSESSED ? Check.UNKNOWN
                        : capability.level().ordinal() >= minimum.ordinal() ? Check.SATISFIED : Check.FAILED;
            }
            case YEARS -> {
                var years = YEARS.matcher(text);
                yield !years.matches() || capability.years() == null ? Check.UNKNOWN
                        : capability.years().compareTo(new BigDecimal(years.group(1).replace(',', '.'))) >= 0 ? Check.SATISFIED : Check.FAILED;
            }
            case VERSION -> {
                String version = text.replaceFirst("^version ", "");
                yield !version.matches("[0-9]{1,3}(?:\\.[0-9]{1,3}){0,2}") || capability.version() == null ? Check.UNKNOWN
                        : version.equals(capability.version()) ? Check.SATISFIED : Check.UNKNOWN;
            }
            case LANGUAGE_LEVEL -> {
                int minimum = LANGUAGE_LEVELS.indexOf(text.toUpperCase(Locale.ROOT));
                int actual = capability.languageLevel() == null ? -1 : LANGUAGE_LEVELS.indexOf(capability.languageLevel());
                yield minimum < 0 || actual < 0 ? Check.UNKNOWN : actual >= minimum ? Check.SATISFIED : Check.FAILED;
            }
            case QUALIFICATION -> Check.UNKNOWN;
        };
    }
}
