package com.alexs.jobagent.skills.scoring;

import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.model.SkillId;
import com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import static com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Importance;
import static com.alexs.jobagent.skills.scoring.SkillMatchPolicy.*;

/** Extract v2 requirements only from the selected immutable public capture. Offsets index the retained text. */
public final class ScoringRequirements {
    public record Evidence(int start, int end, String text) {}
    public record Term(String id,String name,String kind,int target,int floor,String targetSource,String floorSource,
                       boolean mandatoryAllowed,String classificationReason,List<Evidence> evidence,List<String> notes) {}
    public record Group(Importance importance,boolean core,boolean importanceUncertain,List<Term> alternatives) {}
    public record Snapshot(List<Group> groups,List<Evidence> unresolved) {}
    private record Hit(SkillId id,String name,int start,int end) {}
    private static final Pattern WORD_REQUIRED=words("required|mandatory|must|by law|erforderlich|zwingend|gesetzlich vorgeschrieben|need experience with");
    private static final Pattern PREFERRED=words("preferred|a plus|nice to have|desirable|welcome|wünschenswert|von vorteil");
    private static final Pattern NEGATED=words("not required|not mandatory|not needed|nicht erforderlich|nicht notwendig|kein muss");
    private static final Pattern DUTIES=words("duties|responsibilities|tasks|project stack|tech stack|aufgaben|technologiestack");
    private static final Pattern SEPARATOR=Pattern.compile("(?iu)\\b(?:and|or|und|oder)\\b|[,/]");
    private static final Pattern CORE=words("main stack|key|core|hauptstack");
    private static final Pattern OBSERVABLE=words("present technical findings to stakeholders|moderate incident reviews|facilitate retrospectives|moderate cross-team reviews|retrospektiven moderieren");
    private static final Pattern YEARS=Pattern.compile("(?iu)(?<![\\p{L}\\p{N}.,])(\\d{1,2}(?:[.,]\\d+)?)\\+?\\s*(?:years?|jahren?)\\b");
    private static final Pattern LEVEL=words("familiarity|awareness|understanding of|basic|beginner|basics|intermediate|good|confident|solid|advanced|expert|deep knowledge|grundkenntnisse|expertenkenntnisse");
    private static final Pattern CEFR=words("A1|A2|B1|B2|C1|C2|native");
    private static final Pattern VERSION=Pattern.compile("(?iu)\\b(?:version\\s+)?\\d{1,3}(?:\\.\\d{1,3}){0,2}\\+?");
    private final SkillDictionary dictionary;
    private final Pattern names;

    public ScoringRequirements(SkillDictionary dictionary) {
        this.dictionary=dictionary;
        String aliases=String.join("|",dictionary.aliases().keySet().stream()
            .sorted(Comparator.comparingInt(String::length).reversed()).map(alias -> Pattern.quote(alias) + (alias.equalsIgnoreCase("C++")
                ? "(?=(?:[0-9]{2})?(?![\\p{L}\\p{N}_+#]))"
                : "(?![\\p{L}\\p{N}_+#])")).toList());
        names=Pattern.compile("(?iu)(?<![\\p{L}\\p{N}_+#])(?:"+aliases+")");
    }
    private static Pattern words(String pattern) {return Pattern.compile("(?iu)\\b(?:"+pattern+")\\b");}
    public static int languageLevel(String level) {
        return SkillMatchPolicy.languageLevel(level);
    }
    private List<Hit> hits(String text) {
        var result=new ArrayList<Hit>();
        Matcher matcher=names.matcher(text);
        while(matcher.find()) dictionary.resolve(matcher.group()).ifPresent(id ->
            result.add(new Hit(id,matcher.group(),matcher.start(),matcher.end())));
        return result;
    }
    public List<String> canonicalIds(String text) {
        return hits(text).stream().map(hit->hit.id().value().toString()).distinct().sorted().toList();
    }

    private static final String DEFAULT_SOURCE = "default";
    private static final String EXPLICIT_SOURCE = "explicit";

    public Snapshot extract(String title, String source, Map<String,String> classification) {
        var groups = new ArrayList<Group>();
        var unresolved = new ArrayList<Evidence>();
        var titleIds = new HashSet<SkillId>();
        hits(title).forEach(hit -> titleIds.add(hit.id()));
        Importance section = null;
        var lines = Pattern.compile("[^\\r\\n;]+").matcher(source);
        while (lines.find()) {
            String line = lines.group();
            var mentions = hits(line);
            int colon = line.indexOf(':');
            String heading = colon >= 0 ? line.substring(0, colon) : line;
            section = nextSection(line, heading, mentions, colon, section);
            var quote = new Evidence(lines.start(), lines.end(), line);
            extractLine(new LineContext(line, heading, mentions, section, quote), titleIds, classification, groups, unresolved);
        }
        return deduplicate(groups, unresolved);
    }

    private static Importance nextSection(String line, String heading, List<Hit> mentions,
                                         int colon, Importance previous) {
        Importance local = headingImportance(heading);
        if (local != null && (mentions.isEmpty() || colon >= 0)) {
            return local;
        }
        if (mentions.isEmpty() && RequirementLexicons.explicitHeading(line)) {
            return null;
        }
        return previous;
    }

    /** Tracks logical separators independently of whether a particular mention is assessable. */
    private static final class Operators {
        boolean or;
        boolean and;
        boolean ambiguous;
        void add(String separator, String line) {
            boolean choice = separator.matches("(?isu).*\\b(?:or|oder)\\b.*")
                || separator.strip().equals("/") && line.matches("(?isu).*\\b(?:one of|eines von)\\b.*");
            or |= choice;
            and |= !choice;
            ambiguous |= !choice && separator.contains("/");
        }
        boolean unresolved() { return ambiguous || or && and; }
    }

    private record LineContext(String text, String heading, List<Hit> mentions, Importance section, Evidence quote) {}

    private void extractLine(LineContext input, Set<SkillId> titleIds, Map<String,String> classification,
                             List<Group> groups, List<Evidence> unresolved) {
        String line = input.text();
        var mentions = input.mentions();
        boolean list = input.section() != null || WORD_REQUIRED.matcher(line).find() || PREFERRED.matcher(line).find();
        var terms = new ArrayList<Group>();
        var operators = new Operators();
        for (int i = 0; i < mentions.size(); i++) {
            Hit hit = mentions.get(i);
            if (ambiguousNameOutsideList(hit, list)) {
                continue;
            }
            var clause = clause(line, mentions, i);
            if (i > 0) {
                operators.add(clause.separator(), line);
            }
            var group = interpret(hit, clause, input, titleIds, classification);
            if (group != null) {
                terms.add(group);
            }
        }
        if (operators.unresolved()) {
            unresolved.add(input.quote());
        } else if (operators.or && !terms.isEmpty()) {
            groups.add(combine(terms));
        } else {
            groups.addAll(terms);
        }
    }

    private record Clause(String context, String suffix, String separator) {}

    private static Clause clause(String line, List<Hit> mentions, int index) {
        var hit = mentions.get(index);
        String separator = index == 0 ? "" : line.substring(mentions.get(index - 1).end(), hit.start());
        String prefix = index == 0 ? line.substring(0, hit.start()) : afterLastSeparator(separator);
        String suffix = index + 1 == mentions.size() ? line.substring(hit.end())
            : beforeSeparator(line.substring(hit.end(), mentions.get(index + 1).start()));
        return new Clause(prefix + " " + hit.name() + " " + suffix, suffix, separator);
    }

    private static boolean ambiguousNameOutsideList(Hit hit, boolean list) {
        return !list && Set.of("go", "r", "c", "spring").contains(hit.name().toLowerCase(Locale.ROOT))
            && !hit.name().equals(hit.name().toUpperCase(Locale.ROOT));
    }

    private Group interpret(Hit hit, Clause clause, LineContext line, Set<SkillId> titleIds,
                            Map<String,String> classification) {
        String context = clause.context();
        if (NEGATED.matcher(context).find()) {
            return null;
        }
        boolean explicit = WORD_REQUIRED.matcher(context).find()
            || WORD_REQUIRED.matcher(line.heading()).find() && line.text().indexOf(':') >= 0;
        Importance importance = importance(context, explicit, line.section());
        boolean uncertain = importance == null;
        if (uncertain) {
            importance = Importance.PREFERRED;
        }
        String kind = dictionary.definition(hit.id()).kind().name();
        String key = hit.id().value().toString();
        boolean soft = "SOFT".equals(classification.get(key))
            || classification.get(key) == null && SkillMatchPolicy.classification(kind, hit.name()).equals("SOFT");
        boolean guarded = soft || kind.equals("CERTIFICATION") || kind.equals("EDUCATION");
        boolean allowed = !guarded || explicit && (!soft || OBSERVABLE.matcher(context).find());
        if (!allowed && importance == Importance.REQUIRED) {
            importance = Importance.PREFERRED;
        }
        var target = TargetEvidence.read(context, clause.suffix(), kind, soft);
        var term = new Term(key, hit.name(), kind, target.target, target.floor, target.source,
            target.floorSource, allowed, allowed ? "SOURCE_EVIDENCE" : "EXPLICIT_MEASURABLE_CRITERION_UNESTABLISHED",
            List.of(line.quote()), List.copyOf(target.notes));
        return new Group(importance, titleIds.contains(hit.id()) || CORE.matcher(context).find(), uncertain, List.of(term));
    }

    private static Importance importance(String context, boolean explicit, Importance section) {
        if (PREFERRED.matcher(context).find()) {
            return Importance.PREFERRED;
        }
        return explicit ? Importance.REQUIRED : section;
    }

    /** Keeps target evidence and floor provenance independent while applying constraints in source order. */
    private static final class TargetEvidence {
        int target = DEFAULT_TARGET;
        int floor = DEFAULT_FLOOR;
        String source = DEFAULT_SOURCE;
        String floorSource = DEFAULT_SOURCE;
        final List<String> notes = new ArrayList<>();
        static TargetEvidence read(String context, String suffix, String kind, boolean soft) {
            var target = new TargetEvidence();
            target.worded(context, soft);
            target.years(context);
            if (kind.equals("LANGUAGE")) {
                target.language(context);
            }
            var version = VERSION.matcher(suffix.strip());
            if (version.lookingAt() && !YEARS.matcher(suffix.strip()).lookingAt()) {
                target.notes.add("Version: " + version.group());
            }
            return target;
        }
        void worded(String context, boolean soft) {
            var level = LEVEL.matcher(context);
            if (level.find() && !soft) {
                target = wordTarget(level.group());
                floor = target;
                source = EXPLICIT_SOURCE;
                floorSource = EXPLICIT_SOURCE;
            }
        }
        void years(String context) {
            var years = YEARS.matcher(context);
            if (years.find()) {
                int fromYears = yearsTarget(Double.parseDouble(years.group(1).replace(',', '.')));
                if (source.equals(DEFAULT_SOURCE) || fromYears > target) {
                    target = fromYears;
                    source = "years";
                }
                notes.add(years.group() + " required; owner years are untracked.");
            }
        }
        void language(String context) {
            var cefr = CEFR.matcher(context);
            if (cefr.find()) {
                floor = languageLevel(cefr.group());
                target = floor;
                source = EXPLICIT_SOURCE;
                floorSource = EXPLICIT_SOURCE;
            }
        }
    }
    private static String afterLastSeparator(String text) {
        var cut=SEPARATOR.matcher(text);
        int start=0;
        while(cut.find())start=cut.end();
        return text.substring(start);
    }
    private static String beforeSeparator(String text) {
        var cut=SEPARATOR.matcher(text);
        return cut.find()?text.substring(0,cut.start()):text;
    }
    private static Importance headingImportance(String heading) {
        // This explicit applicant-requirements heading affects private scoring only.
        if (RequirementLexicons.normalized(heading).replaceFirst(":$", "").equals("about you")) {
            return Importance.REQUIRED;
        }
        return switch(RequirementLexicons.section(heading)) {
            case REQUIRED -> Importance.REQUIRED;case PREFERRED -> Importance.PREFERRED;
            default -> DUTIES.matcher(heading).find()?Importance.MENTIONED:null;
        };
    }
    private static Group combine(List<Group> items) {
        return new Group(items.stream().map(Group::importance).min(Comparator.naturalOrder()).orElseThrow(),
            items.stream().anyMatch(Group::core),items.stream().allMatch(Group::importanceUncertain),
            items.stream().flatMap(item->item.alternatives().stream()).toList());
    }
    private static Term merge(Term a,Term b) {
        var evidence=new LinkedHashSet<>(a.evidence());evidence.addAll(b.evidence());
        var notes=new LinkedHashSet<>(a.notes());notes.addAll(b.notes());
        Term high;
        if(a.targetSource().equals(DEFAULT_SOURCE))high=b;
        else if(b.targetSource().equals(DEFAULT_SOURCE))high=a;
        else high=a.target()>=b.target()?a:b;
        int floor = mergedFloor(a, b);
        return new Term(a.id(),a.name(),a.kind(),high.target(),floor,high.targetSource(),a.floorSource().equals(EXPLICIT_SOURCE)||b.floorSource().equals(EXPLICIT_SOURCE)?EXPLICIT_SOURCE:DEFAULT_SOURCE,a.mandatoryAllowed()||b.mandatoryAllowed(),
            high.classificationReason(),List.copyOf(evidence),List.copyOf(notes));
    }
    private static int mergedFloor(Term a, Term b) {
        if (a.floorSource().equals(EXPLICIT_SOURCE)) {
            return b.floorSource().equals(EXPLICIT_SOURCE) ? Math.max(a.floor(), b.floor()) : a.floor();
        }
        return b.floorSource().equals(EXPLICIT_SOURCE) ? b.floor() : DEFAULT_FLOOR;
    }

    private record IndexedGroups(Map<Set<String>,Group> groups, Map<String,Term> terms) {}

    private static IndexedGroups indexGroups(List<Group> input) {
        var groups = new LinkedHashMap<Set<String>,Group>();
        var terms = new LinkedHashMap<String,Term>();
        for (var item : input) {
            var ids = new LinkedHashSet<String>();
            for (var term : item.alternatives()) {
                ids.add(term.id());
                terms.merge(term.id(), term, ScoringRequirements::merge);
            }
            groups.merge(ids, item, (a, b) -> combine(List.of(a, b)));
        }
        return new IndexedGroups(groups, terms);
    }

    private static boolean redundantStandalone(Set<String> ids, Group item, Map<Set<String>,Group> groups) {
        return ids.size() == 1 && groups.entrySet().stream().anyMatch(other -> other.getKey().size() > 1
            && other.getKey().containsAll(ids) && other.getValue().importance().ordinal() <= item.importance().ordinal());
    }

    private static boolean overlaps(Set<String> ids, Map<Set<String>,Group> groups) {
        boolean strongerStandalone = ids.size() > 1 && ids.stream().anyMatch(id -> {
            var single = groups.get(Set.of(id));
            return single != null && single.importance() == Importance.REQUIRED;
        });
        return strongerStandalone || groups.keySet().stream().anyMatch(other -> other.size() > 1
            && !ids.equals(other) && !Collections.disjoint(ids, other));
    }

    private static Snapshot deduplicate(List<Group> input, List<Evidence> unresolved) {
        var indexed = indexGroups(input);
        var result = new ArrayList<Group>();
        for (var entry : indexed.groups().entrySet()) {
            var ids = entry.getKey();
            var item = entry.getValue();
            if (redundantStandalone(ids, item, indexed.groups())) {
                continue;
            }
            if (overlaps(ids, indexed.groups()) && ids.size() > 1) {
                ids.forEach(id -> unresolved.addAll(indexed.terms().get(id).evidence()));
            } else {
                result.add(new Group(item.importance(), item.core(), item.importanceUncertain(),
                    ids.stream().map(indexed.terms()::get).toList()));
            }
        }
        return new Snapshot(List.copyOf(result), List.copyOf(new LinkedHashSet<>(unresolved)));
    }
}
