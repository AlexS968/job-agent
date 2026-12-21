package com.alexs.jobagent.evaluation.requirements.comparison;

import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.model.SkillId;
import com.alexs.jobagent.skills.scoring.ScoringRequirements;
import com.alexs.jobagent.skills.scoring.ScoringRequirements.*;
import com.alexs.jobagent.skills.scoring.SkillMatchCalculator;
import com.alexs.jobagent.skills.scoring.SkillMatchPolicy;
import com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Importance;
import com.alexs.jobagent.skills.service.SkillScoreRefresh;
import java.lang.reflect.Method;
import java.lang.reflect.Constructor;
import java.util.regex.Pattern;
import java.time.*;
import java.util.*;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Test-only bridge; never starts Spring or opens JDBC. Reuses the frozen v2 implementation
 * via its private pure assessment/correction methods. A changed signature fails the experiment. */
public final class SkillsReplay {
    public enum Freshness { CURRENT, INACTIVE, NO_EVIDENCE, STALE, UNAVAILABLE, PENDING }
    public enum Decision { KEEP, EXCLUDE, UNDECIDABLE }
    public record Frozen(String title, String text, Map<String,JsonNode> assessments,
                         Map<String,String> classifications, List<JsonNode> corrections,
                         LocalDate date, Freshness freshness) {
        public Frozen { assessments=Map.copyOf(assessments);classifications=Map.copyOf(classifications);corrections=List.copyOf(corrections);Objects.requireNonNull(date);Objects.requireNonNull(freshness); }
    }
    public record Mapping(Boolean fullyMapped, int mappedGroups, int unmappedGroups, int scannerUnresolved,
                          boolean unknownDependentKeep, List<String> strengthDisagreements, List<String> targetDisagreements) {
        public Mapping(Boolean fullyMapped,int mappedGroups,int unmappedGroups,int scannerUnresolved,
                       boolean unknownDependentKeep,List<String> strengthDisagreements){
            this(fullyMapped,mappedGroups,unmappedGroups,scannerUnresolved,unknownDependentKeep,strengthDisagreements,List.of());
        }
    }
    public record Outcome(Decision decision, List<String> unsupported, int blockers, int unknownRequired,
                          SkillMatchCalculator.Result calculation, Mapping mapping) {
        public Outcome(Decision decision,List<String> unsupported,int blockers,int unknownRequired,SkillMatchCalculator.Result calculation){
            this(decision,unsupported,blockers,unknownRequired,calculation,new Mapping(false,0,0,0,false,List.of()));
        }
    }
    private record GroupPlan(Importance importance,boolean core,List<Term> terms,int unknownAlternatives) {}
    private static final class Plans {
        final List<GroupPlan> groups=new ArrayList<>();
        final List<String> unsupported=new ArrayList<>(), disagreements=new ArrayList<>();
        final Set<String> targetDisagreements=new LinkedHashSet<>();
        int unmappedGroups; boolean unknownStrengthOrMandatory;
        void unavailable(String reason,Strength strength){unsupported.add(reason);unmappedGroups++;unknownStrengthOrMandatory|=strength!=Strength.PREFERRED;}
    }
    private static final Method MERGE=method(SkillScoreRefresh.class,"mergeOverride",Map.class,JsonNode.class);
    private static final Method OVERRIDDEN=method(SkillScoreRefresh.class,"overridden",Snapshot.class,Map.class);
    private static final Method ASSESS=method(SkillScoreRefresh.class,"assess",Snapshot.class,Map.class);
    private static final Method REQUIREMENTS=method(ASSESS.getReturnType(),"requirements");
    // Reuse the production pre-deduplication line extraction with its original heading state.
    private static final Class<?> LINE_CONTEXT=nested("LineContext");
    private static final Constructor<?> LINE=constructor(LINE_CONTEXT,String.class,String.class,List.class,Importance.class,Evidence.class);
    private static final Method HITS=method(ScoringRequirements.class,"hits",String.class);
    private static final Method HIT_ID=method(nested("Hit"),"id");
    private static final Method NEXT_SECTION=method(ScoringRequirements.class,"nextSection",String.class,String.class,List.class,int.class,Importance.class);
    private static final Method EXTRACT_LINE=method(ScoringRequirements.class,"extractLine",LINE_CONTEXT,Set.class,Map.class,List.class,List.class);
    private static final Pattern SOURCE_LINES=Pattern.compile("[^\\r\\n;]+");

    private final SkillDictionary dictionary;
    private final ScoringRequirements scanner;
    public SkillsReplay(SkillDictionary dictionary){this.dictionary=dictionary;scanner=new ScoringRequirements(dictionary);}
    private static Method method(Class<?> type,String name,Class<?>... args) {
        try { var m=type.getDeclaredMethod(name,args);m.setAccessible(true);return m; }
        catch(ReflectiveOperationException error){throw new IllegalStateException("V2_REPLAY_CONTRACT_CHANGED",error);}
    }
    private static Class<?> nested(String name){
        return Arrays.stream(ScoringRequirements.class.getDeclaredClasses()).filter(type->type.getSimpleName().equals(name))
            .findFirst().orElseThrow(()->new IllegalStateException("V2_REPLAY_CONTRACT_CHANGED"));
    }
    private static Constructor<?> constructor(Class<?> type,Class<?>... args){
        try { var c=type.getDeclaredConstructor(args);c.setAccessible(true);return c; }
        catch(ReflectiveOperationException error){throw new IllegalStateException("V2_REPLAY_CONTRACT_CHANGED",error);}
    }
    private static Object lineContext(String text,String heading,List<?> hits,Importance section,Evidence evidence){
        try { return LINE.newInstance(text,heading,hits,section,evidence); }
        catch(ReflectiveOperationException error){throw new IllegalStateException("V2_REPLAY_CONTRACT_CHANGED",error);}
    }
    private static Object invoke(Method method,Object receiver,Object... arguments){
        try { return method.invoke(receiver,arguments); }
        catch(ReflectiveOperationException error){throw new IllegalStateException("V2_REPLAY_CONTRACT_CHANGED",error);}
    }
    public Outcome control(Frozen frozen){
        Outcome control;
        if(frozen.text()==null || frozen.text().isBlank()) control=unavailable(frozen);
        else control=calculate(scanner.extract(frozen.title(),frozen.text(),frozen.classifications()),frozen,List.of());
        // The control does not bridge model evidence into v2. Its scanner coverage is separate.
        var mapping=new Mapping(null,0,0,control.mapping().scannerUnresolved(),control.mapping().unknownDependentKeep(),List.of(),List.of());
        return new Outcome(control.decision(),control.unsupported(),control.blockers(),control.unknownRequired(),control.calculation(),mapping);
    }
    private static Outcome unavailable(Frozen frozen){
        // Missing text cannot be a successful current calculation. Non-current control is retained by V59.
        return new Outcome(frozen.freshness()==Freshness.CURRENT?Decision.UNDECIDABLE:Decision.KEEP,List.of("NO_SOURCE"),0,0,null);
    }
    public Outcome candidate(com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO matched,Frozen frozen){
        if(matched.status()!=Status.COMPLETE) return new Outcome(Decision.UNDECIDABLE,List.of("INCOMPLETE_EXTRACTION"),0,0,null);
        if(frozen.text()==null || frozen.text().isBlank())return unavailable(frozen);
        var original=scanner.extract(frozen.title(),frozen.text(),frozen.classifications());
        var plans=new Plans();
        boolean repeated=original.groups().stream().flatMap(g->g.alternatives().stream()).anyMatch(t->t.evidence().size()>1);
        var occurrences=repeated?contextualOccurrences(frozen):List.<Term>of();
        for(var group:matched.groups()) map(group,original,frozen,occurrences,plans);
        var known=plans.groups.stream().filter(g->!g.terms().isEmpty())
            .map(g->new Group(g.importance(),g.core(),false,g.terms())).toList();
        var assessed=assess(new Snapshot(known,List.of()),frozen).iterator();
        var requirements=new ArrayList<SkillMatchCalculator.Requirement>();
        int unknownIndex=0;
        for(var plan:plans.groups){
            var mapped=plan.terms().isEmpty()?null:assessed.next();
            var alternatives=new ArrayList<SkillMatchCalculator.Alternative>();
            if(mapped!=null)alternatives.addAll(mapped.alternatives());
            // Unknown alternatives have no numeric target/floor or owner skill identity.
            for(int i=0;i<plan.unknownAlternatives();i++)
                alternatives.add(SkillMatchCalculator.Alternative.qualification("unmapped-"+(unknownIndex++),null));
            requirements.add(new SkillMatchCalculator.Requirement(mapped==null?plan.importance():mapped.importance(),
                mapped==null?plan.core():mapped.core(),alternatives));
        }
        return outcome(requirements,frozen,plans.unsupported,plans.groups.size()-plans.groups.stream().filter(g->g.unknownAlternatives()>0).count(),
            plans.unmappedGroups,original.unresolved().size(),plans.disagreements,List.copyOf(plans.targetDisagreements),plans.unknownStrengthOrMandatory);
    }
    private void map(GroupResultDTO candidate,Snapshot original,Frozen frozen,List<Term> occurrences,Plans plans){
        if(candidate.incomplete()){plans.unavailable("INCOMPLETE_GROUP",candidate.strength());return;}
        if(candidate.requirement() instanceof GroupDTO group && group.operator()==Operator.AND){
            for(var child:candidate.children())map(child,original,frozen,occurrences,plans);return;
        }
        if(candidate.displayOnly()) {
            if(!onlyNegatedOrMention(candidate))plans.unavailable("V2_DISPLAY_ONLY_MAPPING",candidate.strength());
            return;
        }
        var children=candidate.requirement() instanceof GroupDTO?candidate.children():List.of(candidate);
        if(candidate.strength()==Strength.UNKNOWN || children.stream().anyMatch(c->!(c.requirement() instanceof LeafDTO))){
            plans.unavailable("UNSUPPORTED_STRENGTH_OR_TOPOLOGY",candidate.strength());return;
        }
        Importance importance=candidate.strength()==Strength.REQUIRED?Importance.REQUIRED:Importance.PREFERRED;
        var terms=new ArrayList<Term>();boolean core=false;int unknown=0;
        for(var child:children){
            if(child.displayOnly()||child.strength()!=candidate.strength()){
                plans.unsupported.add("UNSUPPORTED_ALTERNATIVE");unknown++;continue;
            }
            var leaf=(LeafDTO)child.requirement();var resolved=resolve(leaf,original,frozen,occurrences,importance,plans);
            if(resolved==null){unknown++;continue;}
            terms.add(resolved.term());core|=resolved.core();
        }
        if(unknown>0)plans.unmappedGroups++;
        plans.groups.add(new GroupPlan(importance,core,List.copyOf(terms),unknown));
    }
    private record Resolved(Term term,boolean core) {}
    private Resolved resolve(LeafDTO leaf,Snapshot original,Frozen frozen,List<Term> occurrences,Importance importance,Plans plans){
        var id=dictionary.resolve(leaf.name());
        if(id.isEmpty()||dictionary.definition(id.get()).kind()!=leaf.kind()){
            plans.unsupported.add("UNMAPPED_CONCEPT");return null;
        }
        String key=id.get().value().toString();
        var matches=original.groups().stream().filter(g->g.alternatives().stream()
            .anyMatch(t->t.id().equals(key)&&overlap(t,leaf.evidence(),leaf.name(),frozen.text()))).toList();
        var terms=matches.stream().flatMap(g->g.alternatives().stream()).filter(t->t.id().equals(key)
            &&overlap(t,leaf.evidence(),leaf.name(),frozen.text())).distinct().toList();
        if(terms.isEmpty()){plans.unsupported.add("V2_EVIDENCE_UNSUPPORTED");return null;}
        if(terms.size()!=1){plans.unsupported.add("V2_CONFLICTING_TARGETS");return null;}
        var term=terms.getFirst();
        var repeatedEvidence=term.evidence().size()>1?occurrences.stream().filter(t->t.id().equals(term.id())
            &&t.evidence().stream().anyMatch(term.evidence()::contains)).toList():List.<Term>of();
        if(term.evidence().size()>1){
            if(term.evidence().stream().anyMatch(e->repeatedEvidence.stream().noneMatch(t->t.evidence().contains(e)))){
                plans.unsupported.add("V2_EVIDENCE_UNSUPPORTED");return null;
            }
            // Numeric disagreement is retained as a strict-mapping limitation, not a visibility veto.
            // The merged production term determines the actual v2 calculation (level zero blocks regardless of floor/target).
            if(repeatedEvidence.stream().anyMatch(t->t.target()!=term.target()||t.floor()!=term.floor()))
                plans.targetDisagreements.add(key);
        }
        if(importance==Importance.REQUIRED&&(!term.mandatoryAllowed()||!mandatoryOccurrence(term,leaf,frozen,repeatedEvidence))){
            plans.unsupported.add("V2_MANDATORY_GUARD");return null;
        }
        if(matches.stream().anyMatch(g->g.importance()!=importance||g.importanceUncertain()))
            plans.disagreements.add(key+":"+importance);
        return new Resolved(term,matches.stream().anyMatch(Group::core));
    }
    private boolean mandatoryOccurrence(Term term,LeafDTO leaf,Frozen frozen,List<Term> occurrences){
        if(term.evidence().size()==1)return true;
        var matched=occurrences.stream().filter(t->overlap(t,leaf.evidence(),leaf.name(),frozen.text())).toList();
        // Production guards only soft classifications and qualifications. Ordinary numeric skills
        // use the full scanner's mandatoryAllowed result; no isolated line can cancel that result.
        if(!guarded(term,frozen)&&matched.stream().noneMatch(t->guarded(t,frozen)))return true;
        return matched.stream().anyMatch(Term::mandatoryAllowed);
    }
    private static boolean guarded(Term term,Frozen frozen){
        String classification=frozen.classifications().get(term.id());
        boolean soft="SOFT".equals(classification)||classification==null&&"SOFT".equals(SkillMatchPolicy.classification(term.kind(),term.name()));
        return soft||Set.of("CERTIFICATION","EDUCATION").contains(term.kind());
    }
    private List<Term> contextualOccurrences(Frozen frozen){
        var titleIds=new HashSet<SkillId>();
        for(var hit:(List<?>)invoke(HITS,scanner,frozen.title()))titleIds.add((SkillId)invoke(HIT_ID,hit));
        var groups=new ArrayList<Group>();var unresolved=new ArrayList<Evidence>();
        var lines=SOURCE_LINES.matcher(frozen.text());Importance section=null;
        while(lines.find()){
            String line=lines.group();var mentions=(List<?>)invoke(HITS,scanner,line);
            int colon=line.indexOf(':');String heading=colon>=0?line.substring(0,colon):line;
            section=(Importance)invoke(NEXT_SECTION,null,line,heading,mentions,colon,section);
            invoke(EXTRACT_LINE,scanner,lineContext(line,heading,mentions,section,new Evidence(lines.start(),lines.end(),line)),
                titleIds,frozen.classifications(),groups,unresolved);
        }
        return groups.stream().flatMap(g->g.alternatives().stream()).toList();
    }
    private static boolean onlyNegatedOrMention(GroupResultDTO candidate){
        if(candidate.requirement() instanceof LeafDTO)return Set.of("NEGATED_REQUIREMENT","SOURCE_MENTION").contains(candidate.reason());
        return candidate.children().stream().allMatch(SkillsReplay::onlyNegatedOrMention);
    }
    private static boolean overlap(Term term,QuoteDTO quote,String name,String text){
        return term.evidence().stream().anyMatch(e->overlapEvidence(e,quote,name,text));
    }
    private static boolean overlapEvidence(Evidence evidence,QuoteDTO quote,String name,String text){
        int start=Math.max(evidence.start(),quote.start()),end=Math.min(evidence.end(),quote.end());
        if(start>=end)return false;
        var pattern=java.util.regex.Pattern.compile("(?<![\\p{L}\\p{N}\\p{M}_+#])"+java.util.regex.Pattern.quote(name)+"(?![\\p{L}\\p{N}\\p{M}_+#])");
        return pattern.matcher(text).region(start,end).useTransparentBounds(true).find();
    }
    @SuppressWarnings("unchecked")
    private List<SkillMatchCalculator.Requirement> assess(Snapshot snapshot,Frozen frozen){
        var service=new SkillScoreRefresh(null,new JsonMapper(),dictionary,Clock.fixed(frozen.date().atStartOfDay(ZoneOffset.UTC).toInstant(),ZoneOffset.UTC));
        var edits=new LinkedHashMap<String,JsonNode>();
        for(var edit:frozen.corrections())invoke(MERGE,service,edits,edit);
        var corrected=(Snapshot)invoke(OVERRIDDEN,null,snapshot,edits);
        var assessed=invoke(ASSESS,service,corrected,frozen.assessments());
        return (List<SkillMatchCalculator.Requirement>)invoke(REQUIREMENTS,assessed);
    }
    private Outcome calculate(Snapshot snapshot,Frozen frozen,List<String> unsupported){
        return outcome(assess(snapshot,frozen),frozen,unsupported,snapshot.groups().size(),0,snapshot.unresolved().size(),List.of(),List.of(),false);
    }
    private Outcome outcome(List<SkillMatchCalculator.Requirement> requirements,Frozen frozen,List<String> unsupported,
                            long mappedGroups,int unmappedGroups,int scannerUnresolved,List<String> disagreements,List<String> targetDisagreements,boolean unknownConcern){
        var result=new SkillMatchCalculator().calculate(requirements);
        int blockers=(int)result.items().stream().filter(i->i.requirement().importance()==Importance.REQUIRED && i.eligibility()==SkillMatchCalculator.State.BLOCKER).count();
        int unknown=(int)result.items().stream().filter(i->i.requirement().importance()==Importance.REQUIRED && i.eligibility()==SkillMatchCalculator.State.UNKNOWN).count();
        var decision=visibility(frozen.freshness(),blockers);
        var mapping=new Mapping(unsupported.isEmpty()&&targetDisagreements.isEmpty(),Math.toIntExact(mappedGroups),unmappedGroups,scannerUnresolved,
            decision==Decision.KEEP&&frozen.freshness()==Freshness.CURRENT&&(unknown>0||unknownConcern),List.copyOf(disagreements),List.copyOf(targetDisagreements));
        return new Outcome(decision,List.copyOf(unsupported),blockers,unknown,result,mapping);
    }
    /** Exact business predicate from V59, after the caller has frozen the authorized freshness state. */
    public static Decision visibility(Freshness state,int requiredBlockers){return state==Freshness.CURRENT&&requiredBlockers>0?Decision.EXCLUDE:Decision.KEEP;}
}
