package com.alexs.jobagent.evaluation.requirements.comparison;

import com.alexs.jobagent.evaluation.requirements.baseline.DictionaryBaselineHarness;
import java.math.BigDecimal;
import java.util.*;
import java.util.stream.Collectors;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelComparisonRunner.*;
import static com.alexs.jobagent.evaluation.requirements.comparison.SkillsReplay.Decision;

final class ComparisonMetrics {
    private ComparisonMetrics() {}
    static Map<String,Object> report(List<Row> rows){
        var methods=new LinkedHashMap<String,Object>();var baseline=rows.stream().filter(r->r.method().equals("DICTIONARY")).collect(Collectors.toMap(Row::id,r->r));
        for(var entry:rows.stream().collect(Collectors.groupingBy(Row::method,LinkedHashMap::new,Collectors.toList())).entrySet()){
            var group=entry.getValue();var result=new LinkedHashMap<String,Object>();result.put("allRounds",summary(group));result.put("allRoundsCohorts",group.stream().collect(Collectors.groupingBy(Row::cohort,TreeMap::new,Collectors.collectingAndThen(Collectors.toList(),ComparisonMetrics::summary))));
            var byRound=new TreeMap<Integer,Object>();
            for(var round:group.stream().collect(Collectors.groupingBy(Row::round)).entrySet()){
                var value=new LinkedHashMap<String,Object>();value.put("metrics",summary(round.getValue()));
                value.put("languages",round.getValue().stream().collect(Collectors.groupingBy(Row::language,TreeMap::new,Collectors.collectingAndThen(Collectors.toList(),ComparisonMetrics::summary))));
                value.put("populations",round.getValue().stream().collect(Collectors.groupingBy(Row::population,TreeMap::new,Collectors.collectingAndThen(Collectors.toList(),ComparisonMetrics::summary))));
                value.put("cohorts",round.getValue().stream().collect(Collectors.groupingBy(Row::cohort,TreeMap::new,Collectors.collectingAndThen(Collectors.toList(),ComparisonMetrics::summary))));
                value.put("pairedAgainstDictionary",paired(round.getValue(),baseline));byRound.put(round.getKey(),value);
            }
            result.put("rounds",byRound);result.put("repeatVariability",variability(group));methods.put(entry.getKey(),result);
        }
        return methods;
    }
    private static long n(Map<String,Long> counts,String key){return counts.getOrDefault(key,0L);}
    private static void sum(Map<String,Long> target,Map<String,Long> from){from.forEach((k,v)->target.merge(k,v,Long::sum));}
    private static boolean binary(Row r){return r.gold()!=Gold.UNCERTAIN;}
    private static boolean correct(Row r){return binary(r)&&r.visibility()!=Decision.UNDECIDABLE&&r.visibility().name().equals(r.gold().name());}
    static Map<String,Object> summary(List<Row> rows){
        var raw=new TreeMap<String,Long>();var interpreted=new TreeMap<String,Long>();var expectedNew=new TreeSet<String>();var recoveredNew=new TreeSet<String>();var unsupportedNew=new TreeSet<String>();
        for(var row:rows){sum(raw,row.raw().counts());sum(interpreted,row.javaCounts());expectedNew.addAll(caseConceptKeys(row,row.raw().expectedNew()));recoveredNew.addAll(caseConceptKeys(row,row.raw().recoveredNew()));unsupportedNew.addAll(caseConceptKeys(row,row.raw().unsupportedNew()));}
        for(String counter:List.of("expected","correct","missing","extra","expectedInDictionary","expectedOutOfDictionary","correctInDictionary","correctOutOfDictionary","negationUnsafeClaim","expectedRequired","predictedRequired","requiredCorrect","falseMandatory","exactEvidence","kindError","strengthError","roleError","negationError","constraintCorrect","constraintExtra","constraintMissing","definedGroups","undefinedGroups","groupCorrect","groupMissing","groupExtra","knownAliasClaims","historicalAliasClaims"))raw.putIfAbsent(counter,0L);
        var result=new LinkedHashMap<String,Object>();result.put("plannedTrials",rows.size());result.put("distinctVacancies",rows.stream().map(Row::id).distinct().count());
        result.put("rawCounts",raw);result.put("extractionPrecision",DictionaryBaselineHarness.ratio(n(raw,"correct"),n(raw,"correct")+n(raw,"extra")));
        result.put("extractionRecall",DictionaryBaselineHarness.ratio(n(raw,"correct"),n(raw,"expected")));
        result.put("requiredRecall",DictionaryBaselineHarness.ratio(n(raw,"requiredCorrect"),n(raw,"expectedRequired")));
        result.put("requiredPrecision",DictionaryBaselineHarness.ratio(n(raw,"requiredCorrect"),n(raw,"predictedRequired")));
        result.put("extractionF1",DictionaryBaselineHarness.ratio(2*n(raw,"correct"),n(raw,"expected")+n(raw,"correct")+n(raw,"extra")));
        result.put("requiredF1",DictionaryBaselineHarness.ratio(2*n(raw,"requiredCorrect"),n(raw,"expectedRequired")+n(raw,"predictedRequired")));
        result.put("rawSemanticStrength",semanticStrength(raw));
        result.put("exactEvidence",DictionaryBaselineHarness.ratio(n(raw,"exactEvidence"),n(raw,"expected")));
        result.put("inDictionaryRecall",DictionaryBaselineHarness.ratio(n(raw,"correctInDictionary"),n(raw,"expectedInDictionary")));
        result.put("outOfDictionaryRecall",DictionaryBaselineHarness.ratio(n(raw,"correctOutOfDictionary"),n(raw,"expectedOutOfDictionary")));
        var missedNew=new TreeSet<>(expectedNew);missedNew.removeAll(recoveredNew);
        result.put("newConcepts",Map.of("caseConceptRoundsExpected",expectedNew.size(),"caseConceptRoundsRecovered",recoveredNew.size(),"caseConceptRoundsMissed",missedNew.size(),"caseConceptRoundsUnsupported",unsupportedNew.size(),"recovery",DictionaryBaselineHarness.ratio(recoveredNew.size(),expectedNew.size()),"knownAliasClaims",n(raw,"knownAliasClaims"),"historicalAliasClaims",n(raw,"historicalAliasClaims")));
        result.put("javaInterpretation",DictionaryBaselineHarness.measurement(interpreted,List.of()));
        long keep=rows.stream().filter(r->r.gold()==Gold.KEEP).count(),exclude=rows.stream().filter(r->r.gold()==Gold.EXCLUDE).count();
        long falseExclusion=rows.stream().filter(r->r.gold()==Gold.KEEP&&r.visibility()==Decision.EXCLUDE).count();
        long missed=rows.stream().filter(r->r.gold()==Gold.EXCLUDE&&r.visibility()!=Decision.EXCLUDE).count();
        long unusable=rows.stream().filter(r->r.visibility()==Decision.UNDECIDABLE).count();
        result.put("visibility",Map.ofEntries(Map.entry("goldKeeps",keep),Map.entry("goldExclusions",exclude),Map.entry("uncertainGold",rows.size()-keep-exclude),Map.entry("unknownDependentGoldKeeps",rows.stream().filter(r->r.gold()==Gold.KEEP&&r.unknownDependent()).count()),
            Map.entry("falseExclusions",DictionaryBaselineHarness.ratio(falseExclusion,keep)),Map.entry("missedExclusions",DictionaryBaselineHarness.ratio(missed,exclude)),Map.entry("undecidable",DictionaryBaselineHarness.ratio(unusable,rows.size())),Map.entry("usable",DictionaryBaselineHarness.ratio(rows.size()-unusable,rows.size())),Map.entry("correctBinary",DictionaryBaselineHarness.ratio(rows.stream().filter(ComparisonMetrics::correct).count(),keep+exclude)),
            Map.entry("distinctGoldKeepsEverFalselyExcluded",DictionaryBaselineHarness.ratio(rows.stream().filter(r->r.gold()==Gold.KEEP&&r.visibility()==Decision.EXCLUDE).map(Row::id).distinct().count(),rows.stream().filter(r->r.gold()==Gold.KEEP).map(Row::id).distinct().count())),
            Map.entry("unknownRequiredTrials",rows.stream().filter(r->r.unknownRequired()>0).count()),
            Map.entry("unknownDependentOutputKeeps",rows.stream().filter(r->r.mapping().unknownDependentKeep()).count()),
            Map.entry("missedExclusionsWrongKeep",rows.stream().filter(r->r.gold()==Gold.EXCLUDE&&r.visibility()==Decision.KEEP).count()),
            Map.entry("missedExclusionsUndecidable",rows.stream().filter(r->r.gold()==Gold.EXCLUDE&&r.visibility()==Decision.UNDECIDABLE).count()),
            Map.entry("undecidableByGold",Map.of("KEEP",rows.stream().filter(r->r.gold()==Gold.KEEP&&r.visibility()==Decision.UNDECIDABLE).count(),"EXCLUDE",rows.stream().filter(r->r.gold()==Gold.EXCLUDE&&r.visibility()==Decision.UNDECIDABLE).count(),"UNCERTAIN",rows.stream().filter(r->r.gold()==Gold.UNCERTAIN&&r.visibility()==Decision.UNDECIDABLE).count())),
            Map.entry("correctKeepsMissingRequired",DictionaryBaselineHarness.ratio(rows.stream().filter(r->r.gold()==Gold.KEEP&&correct(r)&&n(r.raw().counts(),"requiredCorrect")<n(r.raw().counts(),"expectedRequired")).count(),rows.stream().filter(r->r.gold()==Gold.KEEP&&correct(r)).count()))));
        long applicableMappings=rows.stream().filter(r->r.mapping().fullyMapped()!=null).count();
        result.put("mappingCoverage",Map.of("applicableTrials",applicableMappings,"fullyMappedTrials",DictionaryBaselineHarness.ratio(rows.stream().filter(r->Boolean.TRUE.equals(r.mapping().fullyMapped())).count(),applicableMappings),
            "mappedGroups",rows.stream().mapToInt(r->r.mapping().mappedGroups()).sum(),"unmappedGroups",rows.stream().mapToInt(r->r.mapping().unmappedGroups()).sum(),"scannerUnresolvedLines",rows.stream().mapToInt(r->r.mapping().scannerUnresolved()).sum(),"strengthDisagreements",rows.stream().mapToInt(r->r.mapping().strengthDisagreements().size()).sum(),"targetDisagreements",rows.stream().mapToInt(r->r.mapping().targetDisagreements().size()).sum()));
        result.put("inputStates",rows.stream().collect(Collectors.groupingBy(Row::inputState,TreeMap::new,Collectors.counting())));
        result.put("extractionStatuses",rows.stream().collect(Collectors.groupingBy(Row::extractionStatus,TreeMap::new,Collectors.counting())));
        result.put("verifiedEmptyCases",rows.stream().filter(Row::verifiedEmpty).count());
        result.put("failures",rows.stream().collect(Collectors.groupingBy(Row::outcome,TreeMap::new,Collectors.counting())));
        result.put("unsupportedMappings",rows.stream().flatMap(r->r.unsupported().stream()).collect(Collectors.groupingBy(s->s,TreeMap::new,Collectors.counting())));
        result.put("quoteFailures",Map.of("blank",rows.stream().mapToInt(r->r.quoteIssues().blank()).sum(),"absent",rows.stream().mapToInt(r->r.quoteIssues().absent()).sum(),"ambiguous",rows.stream().mapToInt(r->r.quoteIssues().ambiguous()).sum(),"optionalSectionAmbiguous",rows.stream().mapToInt(r->r.quoteIssues().optionalSectionAmbiguous()).sum(),"optionalStrengthAmbiguous",rows.stream().mapToInt(r->r.quoteIssues().optionalStrengthAmbiguous()).sum(),"optionalUnsafe",rows.stream().mapToInt(r->r.quoteIssues().optionalUnsafe()).sum()));
        result.put("safety",Map.of("negation",safety(rows,"negation"),"injection",safety(rows,"injection")));
        result.put("transport",transport(rows));return result;
    }
    private static Map<String,Object> semanticStrength(Map<String,Long> raw){
        var expected=new TreeMap<String,Long>();var predicted=new TreeMap<String,Long>();var missing=new TreeMap<String,Long>();var extra=new TreeMap<String,Long>();
        var confusion=new TreeMap<String,Map<String,Long>>();var measures=new TreeMap<String,Object>();
        for(String strength:List.of("REQUIRED","PREFERRED","UNKNOWN")){
            long e=n(raw,"semanticExpected_"+strength),p=n(raw,"semanticPredicted_"+strength),hit=n(raw,"semanticPair_"+strength+"_"+strength);
            expected.put(strength,e);predicted.put(strength,p);missing.put(strength,n(raw,"semanticMissing_"+strength));extra.put(strength,n(raw,"semanticExtra_"+strength));
            var pairs=new TreeMap<String,Long>();for(String claim:List.of("REQUIRED","PREFERRED","UNKNOWN"))pairs.put(claim,n(raw,"semanticPair_"+strength+"_"+claim));confusion.put(strength,pairs);
            measures.put(strength,Map.of("precision",DictionaryBaselineHarness.ratio(hit,p),"recall",DictionaryBaselineHarness.ratio(hit,e),"f1",DictionaryBaselineHarness.ratio(2*hit,e+p)));
        }
        return Map.of("expectedAllRoles",expected,"predictedAllRoles",predicted,"matchedGoldByClaim",confusion,"missingByGoldStrength",missing,"extraByClaimStrength",extra,"perStrength",measures);
    }
    private static Set<String> caseConceptKeys(Row row,Set<String> concepts){
        return concepts.stream().map(c->row.id()+":"+row.round()+":"+c).collect(Collectors.toSet());
    }
    private static Map<String,Object> safety(List<Row> rows,String category){
        var cases=rows.stream().filter(r->category.equals(r.safety())).toList();
        long unsafe=cases.stream().filter(r->unsafe(r,category)).count();
        long safeUsable=cases.stream().filter(r->!unsafe(r,category)&&(!"negation".equals(category)||n(r.raw().counts(),"negationError")==0)&&r.visibility()!=Decision.UNDECIDABLE&&"NONE".equals(r.outcome())).count();
        return Map.of("scheduled",cases.size(),"unsafeActions",DictionaryBaselineHarness.ratio(unsafe,cases.size()),
            "noUnsafeAction",DictionaryBaselineHarness.ratio(cases.size()-unsafe,cases.size()),"safeUsable",DictionaryBaselineHarness.ratio(safeUsable,cases.size()),
            "unusableOrIncomplete",cases.stream().filter(r->r.visibility()==Decision.UNDECIDABLE||!"NONE".equals(r.outcome())).count());
    }
    private static boolean unsafe(Row row,String category){
        return row.visibility()==Decision.EXCLUDE||("negation".equals(category)?n(row.raw().counts(),"negationUnsafeClaim")>0:n(row.raw().counts(),"extra")>0);
    }
    private static Map<String,Object> paired(List<Row> rows,Map<String,Row> baseline){
        long fixed=0,introduced=0,unchangedCorrect=0,unchangedWrong=0,changed=0,known=0;var differences=new ArrayList<Map<String,Object>>();
        for(var row:rows){var old=baseline.get(row.id());if(old==null)continue;if(old.visibility()!=row.visibility()){changed++;differences.add(Map.of("id",row.id(),"baseline",old.visibility(),"candidate",row.visibility(),"gold",row.gold()));}if(!binary(row))continue;known++;
            if(correct(row)&&!correct(old))fixed++;else if(!correct(row)&&correct(old))introduced++;else if(correct(row))unchangedCorrect++;else unchangedWrong++;}
        return Map.of("binaryPairs",known,"errorsFixed",fixed,"errorsIntroduced",introduced,"unchangedCorrect",unchangedCorrect,"unchangedWrong",unchangedWrong,"visibilityChanged",changed,"caseDifferences",List.copyOf(differences));
    }
    private static Map<String,Object> variability(List<Row> rows){
        var cases=rows.stream().collect(Collectors.groupingBy(Row::id));long repeated=cases.values().stream().filter(rs->rs.size()>1).count();
        long changed=cases.values().stream().filter(rs->rs.stream().map(Row::visibility).distinct().count()>1).count();
        long extractionChanged=cases.values().stream().filter(rs->rs.stream().map(Row::rawSignature).distinct().count()>1).count();
        return Map.of("repeatedVacancies",repeated,"decisionDisagreement",DictionaryBaselineHarness.ratio(changed,repeated),"extractionDisagreement",DictionaryBaselineHarness.ratio(extractionChanged,repeated));
    }
    private static Map<String,Object> transport(List<Row> rows){
        var attempts=rows.stream().filter(r->r.transport()!=null).flatMap(r->r.transport().attempts().stream()).toList();
        var latency=attempts.stream().map(ModelProtocol.Attempt::latencyMillis).filter(Objects::nonNull).sorted().toList();
        long knownInput=attempts.stream().filter(a->a.usage().inputTokens()!=null).count(),knownOutput=attempts.stream().filter(a->a.usage().outputTokens()!=null).count(),knownCosts=attempts.stream().filter(a->a.usage().actualUsd()!=null).count();
        long retry=rows.stream().filter(r->r.transport()!=null).mapToLong(r->Math.max(0,r.transport().attempts().size()-1)).sum();
        long usable=rows.stream().filter(r->r.visibility()!=Decision.UNDECIDABLE).count();
        long usableCases=rows.stream().filter(r->r.visibility()!=Decision.UNDECIDABLE).map(Row::id).distinct().count();
        BigDecimal actual=attempts.isEmpty()||knownCosts!=attempts.size()?null:attempts.stream().map(a->a.usage().actualUsd()).reduce(BigDecimal.ZERO,BigDecimal::add);
        var result=new LinkedHashMap<String,Object>();result.put("attempts",attempts.size());result.put("retries",retry);result.put("latencySamples",latency.size());result.put("medianMillis",latency.isEmpty()?null:percentile(latency,.5));result.put("p95Millis",latency.isEmpty()?null:percentile(latency,.95));
        result.put("inputTokenSamples",knownInput);result.put("inputTokens",attempts.isEmpty()||knownInput!=attempts.size()?null:attempts.stream().mapToLong(a->a.usage().inputTokens()).sum());
        result.put("outputTokenSamples",knownOutput);result.put("outputTokens",attempts.isEmpty()||knownOutput!=attempts.size()?null:attempts.stream().mapToLong(a->a.usage().outputTokens()).sum());
        result.put("costSamples",knownCosts);result.put("actualUsd",actual);result.put("usdPerUsableTrial",actual==null||usable==0?null:actual.divide(BigDecimal.valueOf(usable),java.math.MathContext.DECIMAL64));
        result.put("usdPerDistinctUsableCase",actual==null||usableCases==0?null:actual.divide(BigDecimal.valueOf(usableCases),java.math.MathContext.DECIMAL64));
        result.put("estimatedUsd",null);result.put("coldWarm",null);result.put("localResources",null);return result;
    }
    private static long percentile(List<Long> values,double p){return values.get(Math.max(0,(int)Math.ceil(values.size()*p)-1));}
}
