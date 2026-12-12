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
    private static final Pattern YEARS=Pattern.compile("(?iu)(?<![\\p{L}\\p{N}.,])([0-9]{1,2}(?:[.,][0-9]+)?)\\+?\\s*(?:years?|jahre[n]?)\\b");
    private static final Pattern LEVEL=words("familiarity|awareness|understanding of|basic|beginner|basics|intermediate|good|confident|solid|advanced|expert|deep knowledge|grundkenntnisse|expertenkenntnisse");
    private static final Pattern CEFR=words("A1|A2|B1|B2|C1|C2|native");
    private static final Pattern VERSION=Pattern.compile("(?iu)\\b(?:version\\s+)?[0-9]{1,3}(?:\\.[0-9]{1,3}){0,2}\\+?");
    private final SkillDictionary dictionary;
    private final Pattern names;

    public ScoringRequirements(SkillDictionary dictionary) {
        this.dictionary=dictionary;
        String aliases=String.join("|",dictionary.aliases().keySet().stream()
            .sorted(Comparator.comparingInt(String::length).reversed()).map(Pattern::quote).toList());
        names=Pattern.compile("(?iu)(?<![\\p{L}\\p{N}_])(?:"+aliases+")(?![\\p{L}\\p{N}_])");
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

    public Snapshot extract(String title,String source,Map<String,String> classification) {
        var groups=new ArrayList<Group>();var unresolved=new ArrayList<Evidence>();
        var titleIds=new HashSet<SkillId>();hits(title).forEach(hit->titleIds.add(hit.id()));
        Importance section=null;
        var lines=Pattern.compile("[^\\r\\n;]+").matcher(source);
        while(lines.find()) {
            String line=lines.group();var mentions=hits(line);
            int colon=line.indexOf(':');
            String heading=colon>=0?line.substring(0,colon):line;
            Importance local=headingImportance(heading);
            if(local!=null && (mentions.isEmpty()||colon>=0)) section=local;
            else if(mentions.isEmpty()&&RequirementLexicons.explicitHeading(line)) section=null;
            if(mentions.isEmpty()) continue;
            var quote=new Evidence(lines.start(),lines.end(),line);
            boolean list=section!=null||WORD_REQUIRED.matcher(line).find()||PREFERRED.matcher(line).find();
            var terms=new ArrayList<Group>();
            boolean or=false, and=false, ambiguous=false;
            for(int i=0;i<mentions.size();i++) {
                Hit hit=mentions.get(i);
                if(!list && Set.of("go","r","c","spring").contains(hit.name().toLowerCase(Locale.ROOT))
                        && !hit.name().equals(hit.name().toUpperCase(Locale.ROOT))) continue;
                String separator=i==0?"":line.substring(mentions.get(i-1).end(),hit.start());
                String prefix=i==0?line.substring(0,hit.start()):afterLastSeparator(separator);
                String suffix=i+1==mentions.size()?line.substring(hit.end()):beforeSeparator(line.substring(hit.end(),mentions.get(i+1).start()));
                if(i>0) {
                    boolean choice=separator.matches("(?isu).*\\b(?:or|oder)\\b.*")
                        ||separator.strip().equals("/")&&line.matches("(?isu).*\\b(?:one of|eines von)\\b.*");
                    or|=choice;and|=!choice;ambiguous|=!choice&&separator.contains("/");
                }
                String context=prefix+" "+hit.name()+" "+suffix;
                if(NEGATED.matcher(context).find())continue;
                boolean explicit=WORD_REQUIRED.matcher(context).find()||WORD_REQUIRED.matcher(heading).find()&&colon>=0;
                boolean preferred=PREFERRED.matcher(context).find();
                Importance importance=preferred?Importance.PREFERRED:explicit?Importance.REQUIRED:section;
                boolean uncertain=importance==null;if(uncertain)importance=Importance.PREFERRED;
                String kind=dictionary.definition(hit.id()).kind().name();
                String key=hit.id().value().toString();
                boolean soft="SOFT".equals(classification.get(key))
                    ||classification.get(key)==null&&SkillMatchPolicy.classification(kind,hit.name()).equals("SOFT");
                boolean guarded=soft||kind.equals("CERTIFICATION")||kind.equals("EDUCATION");
                boolean allowed=!guarded||explicit&&(!soft||OBSERVABLE.matcher(context).find());
                if(!allowed&&importance==Importance.REQUIRED)importance=Importance.PREFERRED;
                var level=LEVEL.matcher(context);int target=DEFAULT_TARGET,floor=DEFAULT_FLOOR;
                String targetSource="default",floorSource="default";
                if(level.find()&&!soft) {target=wordTarget(level.group());floor=target;targetSource="explicit";floorSource="explicit";}
                var notes=new ArrayList<String>();var years=YEARS.matcher(context);
                if(years.find()) {
                    int fromYears=yearsTarget(Double.parseDouble(years.group(1).replace(',','.')));
                    if(targetSource.equals("default")||fromYears>target) {target=fromYears;targetSource="years";}
                    notes.add(years.group()+" required; owner years are untracked.");
                }
                if(kind.equals("LANGUAGE")) {
                    var cefr=CEFR.matcher(context);
                    if(cefr.find()){floor=languageLevel(cefr.group());target=floor;targetSource="explicit";floorSource="explicit";}
                }
                var version=VERSION.matcher(suffix.strip());
                if(version.lookingAt()&&!YEARS.matcher(suffix.strip()).lookingAt())notes.add("Version: "+version.group());
                var term=new Term(key,hit.name(),kind,target,floor,targetSource,floorSource,allowed,
                    allowed?"SOURCE_EVIDENCE":"EXPLICIT_MEASURABLE_CRITERION_UNESTABLISHED",List.of(quote),List.copyOf(notes));
                terms.add(new Group(importance,titleIds.contains(hit.id())||CORE.matcher(context).find(),uncertain,List.of(term)));
            }
            if(ambiguous||or&&and){unresolved.add(quote);continue;}
            if(or&&!terms.isEmpty())groups.add(combine(terms));else groups.addAll(terms);
        }
        return deduplicate(groups,unresolved);
    }
    private static String afterLastSeparator(String text) {
        var cut=SEPARATOR.matcher(text);int start=0;
        while(cut.find())start=cut.end();
        return text.substring(start);
    }
    private static String beforeSeparator(String text) {
        var cut=SEPARATOR.matcher(text);
        return cut.find()?text.substring(0,cut.start()):text;
    }
    private static Importance headingImportance(String heading) {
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
        if(a.targetSource().equals("default"))high=b;
        else if(b.targetSource().equals("default"))high=a;
        else high=a.target()>=b.target()?a:b;
        int floor=a.floorSource().equals("explicit")&&b.floorSource().equals("explicit")?Math.max(a.floor(),b.floor()):
            a.floorSource().equals("explicit")?a.floor():b.floorSource().equals("explicit")?b.floor():DEFAULT_FLOOR;
        return new Term(a.id(),a.name(),a.kind(),high.target(),floor,high.targetSource(),a.floorSource().equals("explicit")||b.floorSource().equals("explicit")?"explicit":"default",a.mandatoryAllowed()||b.mandatoryAllowed(),
            high.classificationReason(),List.copyOf(evidence),List.copyOf(notes));
    }
    private static Snapshot deduplicate(List<Group> input,List<Evidence> unresolved) {
        var groups=new LinkedHashMap<Set<String>,Group>();var terms=new LinkedHashMap<String,Term>();
        for(var item:input) {
            var ids=new LinkedHashSet<String>();
            for(var term:item.alternatives()){ids.add(term.id());terms.merge(term.id(),term,ScoringRequirements::merge);}
            groups.merge(ids,item,(a,b)->combine(List.of(a,b)));
        }
        var result=new ArrayList<Group>();
        for(var entry:groups.entrySet()){
            var ids=entry.getKey();var item=entry.getValue();
            if(ids.size()==1&&groups.entrySet().stream().anyMatch(other->other.getKey().size()>1
                    &&other.getKey().containsAll(ids)&&other.getValue().importance().ordinal()<=item.importance().ordinal()))continue;
            boolean strongerStandalone=ids.size()>1&&ids.stream().anyMatch(id->{
                var single=groups.get(Set.of(id));return single!=null&&single.importance()==Importance.REQUIRED;
            });
            boolean overlap=strongerStandalone||groups.keySet().stream().anyMatch(other->other.size()>1&&!ids.equals(other)&&!Collections.disjoint(ids,other));
            if(overlap&&ids.size()>1){
                if(ids.size()>1||item.importance()==Importance.REQUIRED)ids.forEach(id->unresolved.addAll(terms.get(id).evidence()));
                continue;
            }
            result.add(new Group(item.importance(),item.core(),item.importanceUncertain(),ids.stream().map(terms::get).toList()));
        }
        return new Snapshot(List.copyOf(result),List.copyOf(new LinkedHashSet<>(unresolved)));
    }
}
