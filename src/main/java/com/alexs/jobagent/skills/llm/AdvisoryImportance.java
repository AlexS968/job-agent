package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.Strength;
import com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons;
import com.alexs.jobagent.skills.llm.AdvisoryContract.Group;
import com.alexs.jobagent.skills.llm.AdvisoryContract.Position;
import com.alexs.jobagent.skills.llm.AdvisoryContract.Term;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.EnumSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

/** Source-local interpretation for advisory projections only. The vocabulary never determines cue scope. */
final class AdvisoryImportance {
    record Result(Strength strength, String origin, boolean negated, String interpretation) {}
    private enum Kind { NEGATIVE, REQUIRED, PREFERRED }
    private record Cue(int start, int end, Kind kind) {}
    private record CuePattern(Kind kind, Pattern pattern) {}

    private static final String NEGATED = "NEGATED";
    private static final String UNRESOLVED = "SCOPE_UNRESOLVED";
    private static final String EXPLICIT = "EXPLICIT";

    // Match canonical variants only in fixed expressions with German diacritics.
    // Matcher offsets always refer to the unmodified UTF-16 source.
    private static final List<CuePattern> CUES = List.of(
        new CuePattern(Kind.NEGATIVE, Pattern.compile("(?iu)\\b(?:isn't required|not required|not strictly required|"
            + "not necessarily required|no longer required|not a must|not mandatory|not preferred|not preferably|"
            + "not ideally|not nice[- ]to[- ]have)\\b")),
        new CuePattern(Kind.NEGATIVE, Pattern.compile("(?iu)\\b(?:kein muss|nicht erforderlich|nicht unbedingt erforderlich|"
            + "nicht zwingend erforderlich|nicht zwingend|nicht notwendig|unerwünscht|nicht erwünscht|"
            + "nicht idealerweise|nicht vorzugsweise|nicht wünschenswert)\\b", Pattern.CANON_EQ)),
        new CuePattern(Kind.REQUIRED, Pattern.compile("(?iu)\\b(?:zwingend erforderlich|required|must|mandatory|"
            + "erforderlich|vorausgesetzt)\\b")),
        new CuePattern(Kind.PREFERRED, Pattern.compile("(?iu)\\b(?:preferred|optional|a plus|bonus|advantageous|"
            + "desirable|welcome|ideally|preferably|nice[- ]to[- ]have)\\b")),
        new CuePattern(Kind.PREFERRED, Pattern.compile("(?iu)\\b(?:ein plus|vorteilhaft|gerne|erwünscht|idealerweise|"
            + "vorzugsweise|wünschenswert|von vorteil)\\b", Pattern.CANON_EQ)));
    private static final Pattern APPLICABLE = Pattern.compile("(?iu)\\b(?:experience|knowledge|skills|proficiency|"
        + "familiarity|understanding|kenntnisse|erfahrung|know-how|you have|du bringst|sie verfügen)\\b", Pattern.CANON_EQ);
    private static final Pattern LINK = Pattern.compile("(?iu)\\s*+(?:,|,?\\s*+(?:and|und|or|oder|bzw\\.|beziehungsweise))\\s*+");
    private static final Pattern OPEN = Pattern.compile("(?iu)(?:(?:^|\\s)(?:and|und|or|oder|bzw\\.|beziehungsweise)|,)\\s*+$");
    private static final Pattern TAIL = Pattern.compile("(?iu)^\\s*+(?:and\\b|und\\b|or\\b|oder\\b|bzw\\.|beziehungsweise\\b|,)");
    private static final Pattern HEAD_WORD = Pattern.compile("(?iu)(?:experience|knowledge|skills|kenntnisse|erfahrung|"
        + "is|are|ist|sind|a|ein)\\b");
    // Unicode case folding, without UNICODE_CHARACTER_CLASS: digits must remain ASCII.
    private static final Pattern HEAD_VERSION = Pattern.compile("(?iu)v?\\d{1,3}(?:\\.\\d{1,3}){0,2}\\b");
    private static final Pattern WHITESPACE = Pattern.compile("\\s++");
    private static final Pattern NEGATIVE_PREFIX = Pattern.compile("(?iu)\\b(?:no (?:prior )?|keine? )\\s*+$");
    private static final Pattern NEGATIVE_CONTEXT = Pattern.compile("(?iu)\\b(?:no|keine?|not|nicht|without|ohne|neither|nor|weder)\\b");
    private static final Pattern TITLE = Pattern.compile("[\\p{L}\\p{M}][\\p{L}\\p{M}\\p{N}'’ &/()?!-]{0,119}");
    private static final Set<String> OTHER = Set.of("tech stack", "technology stack", "tasks", "responsibilities",
        "aufgaben", "benefits", "about us", "wir bieten", "we offer", "über uns");
    private static final Pattern BREAK = Pattern.compile("(?iu)[;\\n\\r•!?]|(?<!bzw)\\.(?=\\s|$)");
    private static final Pattern PREFERENCE_BREAK = Pattern.compile("(?iu),\\s*+(?=\\b(?:ideally|preferably|"
        + "nice[- ]to[- ]have|idealerweise|vorzugsweise|wünschenswert)\\b)", Pattern.CANON_EQ);

    private final String text;
    private final List<Position> positions;
    AdvisoryImportance(String text,List<Group> groups) {
        this.text=text;
        positions=groups.stream().flatMap(g->g.terms().stream()).map(AdvisoryImportance::position)
            .distinct().sorted(Comparator.comparingInt(Position::start)).toList();
    }

    private static Position position(Term term) {
        var quote=term.evidence();
        var span=AdvisoryContract.anchor(quote.text(),term.name()).span();
        return new Position(quote.start()+span.start(),quote.start()+span.end());
    }

    private record Scope(Position body, Strength label, int hintStart) {}

    private static String headingKey(String heading) {
        return Normalizer.normalize(heading, Normalizer.Form.NFC).toLowerCase(Locale.ROOT);
    }

    private Strength inlineLabel(int start,int colon) {
        String prefix=text.substring(start,colon).strip();
        var section=RequirementLexicons.section(prefix);
        if(section!=Strength.UNKNOWN)return section;
        return switch(headingKey(prefix)) {
            case "required","mandatory","erforderlich" -> Strength.REQUIRED;
            case "optional","erwünscht" -> Strength.PREFERRED;
            default -> Strength.UNKNOWN;
        };
    }

    private Scope scope(Position term) {
        var sentence = AdvisoryContract.scope(text, term, BREAK, new Position(0, text.length()));
        var clause = AdvisoryContract.scope(text, term, PREFERENCE_BREAK, sentence);
        int colon = text.indexOf(':', clause.start());
        var label = colon >= 0 && colon < term.start() ? inlineLabel(clause.start(), colon) : Strength.UNKNOWN;
        int start = label == Strength.UNKNOWN ? clause.start() : colon + 1;
        var body = commaScope(term, start, clause.end());
        int hintStart = body.start() == start ? clause.start() : body.start();
        return new Scope(body, label, hintStart);
    }

    // Only a segment with a cue introduces a boundary. Scan each segment once per fixed pattern.
    private Position commaScope(Position term, int start, int end) {
        int segment = start;
        int left = start;
        for (int i = start; i < end; i++) {
            if (text.charAt(i) != ',' || (i >= term.start() && i < term.end())) {
                continue;
            }
            boolean modified = hasCue(segment, i);
            segment = i + 1;
            if (modified) {
                if (i >= term.end()) {
                    return new Position(left, i);
                }
                left = segment;
            }
        }
        return new Position(left, end);
    }

    private boolean hasCue(int start, int end) {
        return CUES.stream().anyMatch(c -> c.pattern().matcher(text).region(start, end).find());
    }

    private boolean connected(Position left,Position right) {
        return left.end()<=right.start()&&LINK.matcher(text).region(left.end(),right.start()).matches();
    }

    private Position coordination(Position term,Position scope) {
        int first = positions.indexOf(term);
        int last = first;
        while (first > 0 && positions.get(first - 1).start() >= scope.start()
                && connected(positions.get(first - 1), positions.get(first))) {
            first--;
        }
        while (last + 1 < positions.size() && positions.get(last + 1).end() <= scope.end()
                && connected(positions.get(last), positions.get(last + 1))) {
            last++;
        }
        return new Position(positions.get(first).start(), positions.get(last).end());
    }

    private List<Cue> cues(Position scope) {
        var matches = new ArrayList<Cue>();
        for (var rule : CUES) {
            var matcher = rule.pattern().matcher(text).region(scope.start(), scope.end());
            while (matcher.find()) {
                matches.add(new Cue(matcher.start(), matcher.end(), rule.kind()));
            }
        }
        // Consume whole phrases first, including any phrase overlapping a skill name.
        // For example, "not required" must consume the nested positive "required".
        matches.sort(Comparator.comparingInt(Cue::start));
        var found = new ArrayList<Cue>();
        int cursor = scope.start();
        for (var cue : matches) {
            if (cue.start() >= cursor) {
                cursor = cue.end();
                if (positions.stream().noneMatch(p -> p.start() < cue.end() && p.end() > cue.start())) {
                    found.add(cue);
                }
            }
        }
        return found;
    }

    private static boolean adjacent(String gap) {
        String head = AdvisoryContract.VERSION_RANGE.matcher(gap).replaceAll(" ");
        var space = WHITESPACE.matcher(head);
        var word = HEAD_WORD.matcher(head);
        var version = HEAD_VERSION.matcher(head);
        int cursor = 0;
        while (cursor < head.length()) {
            if (space.region(cursor, head.length()).lookingAt()) {
                cursor = space.end();
            } else if (word.region(cursor, head.length()).lookingAt()) {
                cursor = word.end();
            } else if (version.region(cursor, head.length()).lookingAt()) {
                cursor = version.end();
            } else {
                return false;
            }
        }
        return true;
    }

    private boolean binds(Cue cue, Position span, Position scope, List<Cue> cues) {
        if (cue.end() <= span.start()) {
            String gap = text.substring(cue.end(), span.start());
            return adjacent(gap) && !TAIL.matcher(text).region(span.end(), scope.end()).find();
        }
        if (cue.start() < span.end() || OPEN.matcher(text).region(scope.start(), span.start()).find()) {
            return false;
        }
        return adjacentSuffix(span.end(), cue.start(), cues);
    }

    private boolean adjacentSuffix(int start, int end, List<Cue> cues) {
        int from = start;
        for (var prior : cues) {
            if (prior.start() < from || prior.end() > end) {
                continue;
            }
            if (!adjacent(text.substring(from, prior.start()))) {
                return false;
            }
            from = prior.end();
            if (text.regionMatches(true, from, " and ", 0, 5) || text.regionMatches(true, from, " und ", 0, 5)) {
                from += 5;
            }
        }
        return adjacent(text.substring(from, end));
    }

    Result interpret(Term term) {
        var position = position(term);
        var local = scope(position);
        var body = local.body();
        var span = coordination(position, body);
        var cues = cues(body);
        var bound = EnumSet.noneOf(Kind.class);
        for (var cue : cues) {
            if (binds(cue, span, body, cues)) {
                bound.add(cue.kind());
            }
        }
        String before = text.substring(body.start(), span.start());
        if (bound.contains(Kind.NEGATIVE) || NEGATIVE_PREFIX.matcher(before).find()) {
            return unknown(NEGATED);
        }
        if (bound.size() > 1 || outsideScope(term, local)) {
            return unknown("CONFLICT");
        }
        String clause = text.substring(body.start(), body.end());
        if (NEGATIVE_CONTEXT.matcher(clause).find()) {
            return unknown(UNRESOLVED);
        }
        if (!bound.isEmpty()) {
            return definite(bound.contains(Kind.REQUIRED) ? Strength.REQUIRED : Strength.PREFERRED, EXPLICIT);
        }
        if (!cues.isEmpty()) {
            return unknown(UNRESOLVED);
        }
        return contextualStrength(term, position, local, span, before, clause);
    }

    private static boolean outsideScope(Term term, Scope scope) {
        var hint = term.strengthEvidence();
        return hint != null && (hint.start() < scope.hintStart() || hint.end() > scope.body().end());
    }

    private Result contextualStrength(Term term, Position position, Scope local, Position span, String before, String clause) {
        if (local.label() != Strength.UNKNOWN) {
            if (!before.isBlank() || TAIL.matcher(text).region(span.end(), local.body().end()).find()) {
                return unknown(UNRESOLVED);
            }
            return definite(local.label(), EXPLICIT);
        }
        if (term.section() != null && activeSection(term)) {
            var inherited = RequirementLexicons.section(term.section().text());
            if (inherited != Strength.UNKNOWN) {
                return definite(inherited, "INHERITED");
            }
        }
        if (!otherHeading(position) && APPLICABLE.matcher(clause).find()) {
            return definite(Strength.PREFERRED, "DEFAULT");
        }
        return unknown("DESCRIPTIVE");
    }

    private boolean activeSection(Term term) {
        var section=term.section();
        if(section.start()>0&&text.charAt(section.start()-1)!='\n')return false;
        if(section.end()>=text.length()||"\r\n".indexOf(text.charAt(section.end()))<0)return false;
        if(!text.substring(section.start(),section.end()).equals(section.text()))return false;
        int limit=position(term).start();
        int start=section.end();
        while(start<limit) {
            int end=text.indexOf('\n',start);
            if(end<0||end>=limit)break;
            String line=text.substring(start,end).strip();
            if(RequirementLexicons.explicitHeading(line)||titleBoundary(line,start,end))return false;
            start=end+1;
        }
        return true;
    }

    private boolean titleBoundary(String line,int start,int end) {
        // TITLE excludes inline labels. Only extracted spans can identify a skill line.
        return !RequirementLexicons.bullet(line)&&TITLE.matcher(line).matches()
            &&Character.isUpperCase(line.codePointAt(0))&&line.split(" +").length<=8
            &&positions.stream().noneMatch(p->p.start()<end&&p.end()>start);
    }

    private boolean otherHeading(Position term) {
        int end=text.lastIndexOf('\n',term.start());
        while(end>=0) {
            int start=text.lastIndexOf('\n',end-1)+1;
            String line=text.substring(start,end).strip();
            String heading = line.endsWith(":") ? line.substring(0, line.length() - 1).stripTrailing() : line;
            if (OTHER.contains(headingKey(heading))) {
                return true;
            }
            if(RequirementLexicons.explicitHeading(line))return RequirementLexicons.section(line)==Strength.UNKNOWN;
            end=start-1;
        }
        return false;
    }

    private static Result definite(Strength strength,String origin) {
        return new Result(strength,origin,false,null);
    }

    private static Result unknown(String reason) {
        return new Result(Strength.UNKNOWN,null,reason.equals(NEGATED),reason);
    }
}
