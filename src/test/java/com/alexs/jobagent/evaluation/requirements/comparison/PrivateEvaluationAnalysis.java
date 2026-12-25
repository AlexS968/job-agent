package com.alexs.jobagent.evaluation.requirements.comparison;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.*;
import com.alexs.jobagent.evaluation.requirements.service.*;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import java.lang.reflect.Method;
import java.math.BigDecimal;
import java.util.*;
import java.util.regex.Pattern;

/** Private, read-only counterfactual diagnosis. Never changes the gold document or production rules. */
final class PrivateEvaluationAnalysis {
    private final com.alexs.jobagent.evaluation.requirements.model.SkillDictionary dictionary=new SkillDictionaryConfiguration().reviewedSkillDictionary();
    private final RequirementLexicons lexicons=new RequirementLexicons(dictionary);
    private final RequirementMatcher matcher=new RequirementMatcher(dictionary,RequirementsPolicy.approvedB());
    private static final Method CLAUSES=method("clauses",QuoteDTO.class),TERM=method("termIn",String.class,String.class),OTHER=method("anotherSkill",String.class,String.class),ACTIVE=method("activeSection",QuoteDTO.class,QuoteDTO.class,String.class);
    private static Method method(String name,Class<?>...types){try{var m=RequirementLexicons.class.getDeclaredMethod(name,types);m.setAccessible(true);return m;}catch(ReflectiveOperationException e){throw new IllegalStateException("DIAGNOSTIC_SIGNATURE_CHANGED");}}
    private static final Pattern ALTERNATIVE=Pattern.compile(".*\\b(?:or|oder|und/oder)\\b.*");
    record CaseReport(String id,EvaluationSizing.Size sizing,Map<String,Long> counters){}
    record Report(int cases,List<CaseReport> caseReports,Map<String,Long> counters,Map<String,Object> dictionaryBaseline,
                  BigDecimal oneRoundReservation,BigDecimal ninetyReservation,int context16384Sufficient,int context32768Sufficient){}
    Report analyze(PrivateGoldReplay.Dataset dataset){
        var perCase=new ArrayList<CaseReport>();var totals=new TreeMap<String,Long>();var runner=new ModelComparisonRunner();var baseline=new ArrayList<ModelComparisonRunner.Row>();
        BigDecimal oneRound=BigDecimal.ZERO;int small=0,large=0;
        for(var item:dataset.cases()){
            var counts=new TreeMap<String,Long>();var fixture=item.fixture();var source=fixture.source();var doc=fixture.annotated();
            var size=EvaluationSizing.size(source.text());oneRound=oneRound.add(size.cloudReservation());if(size.totalUpper()<=EvaluationSizing.SMALL_CONTEXT)small++;if(size.totalUpper()<=EvaluationSizing.LARGE_CONTEXT)large++;
            var match=matcher.match(doc,source,fixture.inventory());var leaves=new ArrayList<GroupResultDTO>();
            for(var group:match.groups()){flatten(group,leaves,counts);}
            var labels=fixture.expected().leaves();if(leaves.size()!=labels.size())throw new IllegalStateException("DIAGNOSTIC_ALIGNMENT");
            for(int i=0;i<leaves.size();i++){
                var result=leaves.get(i);var leaf=(LeafDTO)result.requirement();var label=labels.get(i);increment(counts,"allLeaves");
                var id=dictionary.resolve(leaf.name());if(id.isEmpty())increment(counts,"allOutOfDictionary");else {increment(counts,"allInDictionary");if(item.frozen().assessments().containsKey(id.orElseThrow().value().toString()))increment(counts,"allWithV2Assessment");}
                if(!label.strength().equals("REQUIRED"))continue;
                increment(counts,"requiredLabel");increment(counts,"requiredRole_"+label.role());increment(counts,"javaStrength_"+result.strength());
                if(result.strength()==Strength.REQUIRED)increment(counts,"recognizedRequiredRole_"+label.role());
                if(result.displayOnly())increment(counts,"requiredDisplayOnlyJava");
                if(leaf.strengthEvidence()==null)increment(counts,"requiredNullStrengthEvidence");
                if(leaf.section()==null)increment(counts,"requiredNullSection");else if(RequirementLexicons.section(leaf.section().text())==Strength.UNKNOWN)increment(counts,"requiredUnrecognizedExplicitHeading");else if(!active(leaf.section(),leaf.evidence(),source.text()))increment(counts,"requiredInactiveExplicitHeading");else increment(counts,"requiredActiveRecognizedHeading");
                if(id.isPresent()) {increment(counts,"requiredInDictionary");if(item.frozen().assessments().containsKey(id.orElseThrow().value().toString()))increment(counts,"requiredWithV2Assessment");}
                if(result.strength()==Strength.REQUIRED)continue;
                increment(counts,"notRequiredByJava");
                if(multiSkillGuard(leaf))increment(counts,"multiSkillWithoutAlternative");
                if(lexicons.strength(leaf,source).negated())increment(counts,"negatedByLexicon");
                if(lexicons.sourceMention(leaf,source))increment(counts,"sourceMentionByLexicon");
                var heading=nearestHeading(source.text(),leaf.evidence());
                if(leaf.section()==null && heading!=null && RequirementLexicons.section(heading.text())==Strength.REQUIRED && active(heading,leaf.evidence(),source.text())){
                    increment(counts,"omittedActiveRequiredHeading");
                    if(quoteUnique(source.text(),heading)&&strength(leaf,source,leaf.evidence(),heading)==Strength.REQUIRED)increment(counts,"recoverWithUniqueHeadingOnly");
                }
                var line=fullLine(source.text(),leaf.evidence());
                if(line!=null && !line.equals(leaf.evidence()) && line.text().length()<=RequirementsPolicy.MAX_QUOTE && quoteUnique(source.text(),line)){
                    if(strength(leaf,source,line,leaf.section())==Strength.REQUIRED)increment(counts,"recoverWithFullLineOnly");
                    if(heading!=null && quoteUnique(source.text(),heading) && strength(leaf,source,line,heading)==Strength.REQUIRED)increment(counts,"recoverWithFullLineAndHeading");
                }
                if(leaf.section()==null && (heading==null||RequirementLexicons.section(heading.text())!=Strength.REQUIRED))increment(counts,"noRecognizedRequiredHeading");
            }
            var direct=runner.annotated(item);baseline.add(runner.dictionary(item));
            if(Boolean.TRUE.equals(direct.mapping().fullyMapped()))increment(counts,"strictMappedCases");
            direct.unsupported().forEach(code->increment(counts,"mapping_"+code));
            counts.forEach((name,n)->totals.merge(name,n,Long::sum));perCase.add(new CaseReport(item.id(),size,Map.copyOf(counts)));
        }
        // Report baseline only aggregate metrics without private case IDs or term names.
        var summary=ComparisonMetrics.summary(baseline);summary.remove("unsupportedMappings");
        return new Report(dataset.cases().size(),List.copyOf(perCase),Map.copyOf(totals),summary,oneRound,oneRound.multiply(BigDecimal.valueOf(3)),small,large);
    }
    private static void increment(Map<String,Long> counts,String key){counts.merge(key,1L,Long::sum);}
    private void flatten(GroupResultDTO group,List<GroupResultDTO> leaves,Map<String,Long> counts){
        if(group.requirement() instanceof LeafDTO){leaves.add(group);return;}
        var node=(GroupDTO)group.requirement();increment(counts,"group_"+node.operator());if(group.strength()==Strength.UNKNOWN)increment(counts,"unknownCompoundGroup");if(group.children().stream().filter(c->!c.displayOnly()).map(GroupResultDTO::strength).distinct().count()>1)increment(counts,"mixedEligibleStrengthGroup");
        for(var child:group.children())flatten(child,leaves,counts);
    }
    @SuppressWarnings("unchecked") private boolean multiSkillGuard(LeafDTO leaf){
        try{for(var clause:(List<QuoteDTO>)CLAUSES.invoke(lexicons,leaf.evidence()))if((boolean)TERM.invoke(lexicons,clause.text(),leaf.name())&&(boolean)OTHER.invoke(lexicons,clause.text(),leaf.name())&&!ALTERNATIVE.matcher(RequirementLexicons.normalized(clause.text())).matches())return true;return false;}
        catch(ReflectiveOperationException e){throw new IllegalStateException("DIAGNOSTIC_SIGNATURE_CHANGED");}
    }
    private boolean active(QuoteDTO heading,QuoteDTO evidence,String text){try{return (boolean)ACTIVE.invoke(lexicons,heading,evidence,text);}catch(ReflectiveOperationException e){throw new IllegalStateException("DIAGNOSTIC_SIGNATURE_CHANGED");}}
    private Strength strength(LeafDTO leaf,SourceDTO source,QuoteDTO quote,QuoteDTO section){return lexicons.strength(new LeafDTO(leaf.kind(),leaf.name(),quote,section,leaf.strengthEvidence(),leaf.constraints(),leaf.complete()),source).strength();}
    private static boolean quoteUnique(String source,QuoteDTO quote){return source.indexOf(quote.text())==quote.start()&&source.indexOf(quote.text(),quote.start()+1)<0;}
    private QuoteDTO nearestHeading(String text,QuoteDTO evidence){
        QuoteDTO nearest=null;var pattern=Pattern.compile("[^\\r\\n]+(?:\\r?\\n|$)");var lines=pattern.matcher(text);
        while(lines.find()&&lines.start()<evidence.start()){
            String line=lines.group().replaceFirst("\\r?\\n$","");int end=lines.start()+line.length();if(end<=evidence.start()&&lexicons.heading(line.strip()))nearest=new QuoteDTO(lines.start(),end,line);
        }return nearest;
    }
    private static QuoteDTO fullLine(String text,QuoteDTO evidence){
        int start=text.lastIndexOf('\n',evidence.start()-1)+1;int end=text.indexOf('\n',evidence.end());if(end<0)end=text.length();if(end>start&&text.charAt(end-1)=='\r')end--;if(end<evidence.end())return null;return new QuoteDTO(start,end,text.substring(start,end));
    }
}
