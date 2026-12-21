package com.alexs.jobagent.evaluation.requirements.baseline;

import com.alexs.jobagent.evaluation.requirements.dto.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.*;
import com.alexs.jobagent.evaluation.requirements.service.*;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.math.BigDecimal;
import java.util.*;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Test-only measurement. Labels are input; production scanner/matcher are never reimplemented or tuned here. */
public final class DictionaryBaselineHarness {
    public static final String CORPUS="src/test/resources/requirements/synthetic-baseline-b-v1.json";
    private final JsonMapper json=new JsonMapper();
    private final SkillDictionary dictionary=new SkillDictionaryConfiguration().reviewedSkillDictionary();
    private final RequirementLexicons lexicons=new RequirementLexicons(dictionary);
    public record ConstraintDTO(String key,String kind,String quote,String check) { }
    public record LeafDTO(String key,String name,String kind,int start,int end,String strength,String role,
                          String outcome,List<ConstraintDTO> constraints) { }
    public record RootDTO(String membership,String topology,int start,int end,String strength,String outcome,boolean topologyDefined) { }
    public record ObservationDTO(String status,Boolean additionalRequirementsUnknown,List<LeafDTO> leaves,List<RootDTO> roots) { }
    public record CaseDTO(JsonNode labels,SourceDTO source,InventoryDTO inventory,RequirementDocumentDTO annotated,
                         ObservationDTO expected) { }
    public record RatioDTO(long numerator,long denominator,Double value) { }
    public record DetectionDTO(long truePositive,long falsePositive,long falseNegative,RatioDTO precision,RatioDTO recall) { }
    public record MeasurementDTO(Map<String,Long> counts,Map<String,Object> metrics,List<Map<String,Object>> differences) { }

    public List<CaseDTO> load(Path root) throws Exception {
        return loadCorpus(json.readTree(Files.readString(root.resolve(CORPUS))));
    }
    public List<CaseDTO> loadCorpus(JsonNode corpus) {
        var cases=new ArrayList<CaseDTO>();var seen=new HashSet<String>();
        for(var labels:corpus.path("cases")) {
            String id=labels.path("id").asText();if(!seen.add(id))throw new IllegalArgumentException("DUPLICATE_FIXTURE_ID");
            String text=labels.path("text").isNull()?null:labels.path("text").asText();
            var source=new SourceDTO("synthetic-baseline:"+id,labels.path("sourceRevision").asText("synthetic-b-v1"),text);
            var inventory=inventory(labels.path("inventory"),id);
            var nodes=new ArrayList<NodeDTO>();var leaves=new ArrayList<LeafDTO>();var roots=new ArrayList<RootDTO>();
            for(var group:labels.path("groups")) {
                String anchor=group.path("anchor").asText();var span=quote(source,anchor);
                var node=annotatedNode(group.path("tree"),source);nodes.add(node);
                var local=new ArrayList<LeafDTO>();expectedLeaves(group.path("tree"),source,local);leaves.addAll(local);
                roots.add(new RootDTO(membership(local),topology(node),span.start(),span.end(),group.path("tree").path("strength").asText(),
                    nullable(group.path("tree").path("outcome")),group.path("topologyDefined").asBoolean()));
            }
            Status status=source.missing()?Status.NO_SOURCE_TEXT:nodes.isEmpty()||nodes.stream().anyMatch(n->!RequirementContractValidator.complete(n))?Status.PARTIAL:Status.COMPLETE;
            var document=new RequirementDocumentDTO(RequirementsPolicy.SCHEMA,"synthetic-annotations-b-v1",source.sourceItem(),source.revision(),source.digest(),status,nodes);
            new RequirementContractValidator().validate(document,source);
            cases.add(new CaseDTO(labels,source,inventory,document,new ObservationDTO("ANNOTATED",null,leaves,roots)));
        }
        return List.copyOf(cases);
    }
    private InventoryDTO inventory(JsonNode object,String id) {
        var skills=new HashMap<SkillId,CapabilityDTO>();
        var fields=object.properties();
        for(var entry:fields) {
            var key=dictionary.resolve(entry.getKey()).orElseThrow(()->new IllegalArgumentException("INVENTORY_TERM_NOT_IN_CURRENT_DICTIONARY"));
            var value=entry.getValue();
            skills.put(key,new CapabilityDTO(Level.valueOf(value.path("level").asText()),value.path("years").isNull()?null:new BigDecimal(value.path("years").asText()),
                nullable(value.path("version")),nullable(value.path("languageLevel")),value.path("qualificationConfirmed").isNull()?null:value.path("qualificationConfirmed").asBoolean()));
        }
        return new InventoryDTO("synthetic-inventory:"+id,skills);
    }
    private NodeDTO annotatedNode(JsonNode node,SourceDTO source) {
        if(node.has("operator")) {
            var children=new ArrayList<NodeDTO>();for(var child:node.path("children"))children.add(annotatedNode(child,source));
            return new GroupDTO(Operator.valueOf(node.path("operator").asText()),children,node.path("complete").asBoolean());
        }
        var constraints=new ArrayList<RequirementDocumentDTO.ConstraintDTO>();
        for(var item:node.path("constraints"))constraints.add(new RequirementDocumentDTO.ConstraintDTO(ConstraintKind.valueOf(item.path("kind").asText()),quote(source,item.path("quote").asText())));
        return new RequirementDocumentDTO.LeafDTO(Kind.valueOf(node.path("kind").asText()),node.path("name").asText(),quote(source,node.path("quote").asText()),
            node.path("section").isNull()?null:quote(source,node.path("section").asText()),
            node.path("strengthEvidence").isString()?quote(source,node.path("strengthEvidence").asText()):null,constraints,node.path("complete").asBoolean());
    }
    private void expectedLeaves(JsonNode node,SourceDTO source,List<LeafDTO> output) {
        if(node.has("operator")){for(var child:node.path("children"))expectedLeaves(child,source,output);return;}
        var q=quote(source,node.path("quote").asText());var constraints=new ArrayList<ConstraintDTO>();
        for(var item:node.path("constraints")) {
            var evidence=quote(source,item.path("quote").asText());
            constraints.add(new ConstraintDTO(constraintKey(item.path("kind").asText(),evidence),item.path("kind").asText(),evidence.text(),nullable(item.path("check"))));
        }
        output.add(new LeafDTO(identity(node.path("name").asText()),node.path("name").asText(),node.path("kind").asText(),q.start(),q.end(),node.path("strength").asText(),
            node.path("role").asText(),nullable(node.path("outcome")),constraints));
    }
    private static QuoteDTO quote(SourceDTO source,String text) {
        if(text==null||text.isBlank()||source.text()==null)throw new IllegalArgumentException("ANNOTATION_QUOTE_REQUIRED");
        int start=source.text().indexOf(text);if(start<0)throw new IllegalArgumentException("ANNOTATION_QUOTE_NOT_IN_SOURCE");
        return new QuoteDTO(start,start+text.length(),text);
    }
    private static String nullable(JsonNode node){return node.isNull()||node.isMissingNode()?null:node.asText();}
    private String identity(String name){return dictionary.resolve(name).map(id->"skill:"+id.value()).orElse("term:"+SkillDictionary.normalize(name));}
    private static String constraintKey(String kind,QuoteDTO quote){return kind+":"+quote.start()+":"+quote.end();}
    private String topology(NodeDTO node) {
        if(node instanceof RequirementDocumentDTO.LeafDTO leaf)return identity(leaf.name());
        var group=(GroupDTO)node;return group.operator()+"("+String.join(",",group.children().stream().map(this::topology).toList())+")";
    }
    private static String membership(List<LeafDTO> leaves){return String.join("|",leaves.stream().map(LeafDTO::key).sorted().toList());}
    public ObservationDTO observe(MatchResultDTO result,InventoryDTO inventory) {
        var leaves=new ArrayList<LeafDTO>();var roots=new ArrayList<RootDTO>();
        for(var group:result.groups()) {
            var local=new ArrayList<LeafDTO>();observedLeaves(group,inventory,local);leaves.addAll(local);
            int start=local.stream().mapToInt(LeafDTO::start).min().orElse(0),end=local.stream().mapToInt(LeafDTO::end).max().orElse(0);
            roots.add(new RootDTO(membership(local),topology(group.requirement()),start,end,group.strength().name(),group.outcome()==null?null:group.outcome().name(),true));
        }
        return new ObservationDTO(result.status().name(),result.additionalRequirementsUnknown(),leaves,roots);
    }
    private void observedLeaves(GroupResultDTO group,InventoryDTO inventory,List<LeafDTO> output) {
        if(!(group.requirement() instanceof RequirementDocumentDTO.LeafDTO leaf)){for(var child:group.children())observedLeaves(child,inventory,output);return;}
        var capability=dictionary.resolve(leaf.name()).map(inventory.skills()::get).orElse(null);
        var constraints=leaf.constraints().stream().map(c->new ConstraintDTO(constraintKey(c.kind().name(),c.evidence()),c.kind().name(),c.evidence().text(),lexicons.check(c,capability).name())).toList();
        String role=group.reason().equals("NEGATED_REQUIREMENT")?"NEGATED":group.reason().equals("SOURCE_MENTION")?"MENTION":group.displayOnly()?"DISPLAY_ONLY":"REQUIREMENT";
        output.add(new LeafDTO(identity(leaf.name()),leaf.name(),leaf.kind().name(),leaf.evidence().start(),leaf.evidence().end(),group.strength().name(),role,
            group.outcome()==null?null:group.outcome().name(),constraints));
    }

    public static RatioDTO ratio(long numerator,long denominator){return new RatioDTO(numerator,denominator,denominator==0?null:(double)numerator/denominator);}
    private static void add(Map<String,Long> counts,String key,long value){counts.merge(key,value,Long::sum);}
    private static long n(Map<String,Long> counts,String key){return counts.getOrDefault(key,0L);}
    private static <T> Map<String,Deque<T>> pool(List<T> values,java.util.function.Function<T,String> key) {
        var map=new LinkedHashMap<String,Deque<T>>();for(var item:values)map.computeIfAbsent(key.apply(item),ignored->new ArrayDeque<>()).add(item);return map;
    }
    private static <T> T take(Map<String,Deque<T>> pool,String key){var values=pool.get(key);return values==null||values.isEmpty()?null:values.removeFirst();}
    private static void difference(List<Map<String,Object>> list,String type,String label,Object expected,Object actual) {
        var detail=new LinkedHashMap<String,Object>();detail.put("type",type);detail.put("item",label);detail.put("expected",expected);detail.put("actual",actual);list.add(detail);
    }
    public static MeasurementDTO measure(ObservationDTO expected,ObservationDTO actual) {
        var counts=new LinkedHashMap<String,Long>();var differences=new ArrayList<Map<String,Object>>();
        var leaves=pool(actual.leaves(),LeafDTO::key);
        for(var gold:expected.leaves()) {
            add(counts,"expectedLeaves",1);if(gold.strength().equals("REQUIRED"))add(counts,"expectedRequiredLeaves",1);
            var found=take(leaves,gold.key());
            if(found==null) {
                add(counts,"skillFN",1);add(counts,"constraintFN",gold.constraints().size());difference(differences,"MISSING_SKILL",gold.name(),gold,null);continue;
            }
            add(counts,"skillTP",1);add(counts,"matchedLeaves",1);
            compare(counts,differences,"strength",gold.name(),gold.strength(),found.strength());
            compare(counts,differences,"kind",gold.name(),gold.kind(),found.kind());compare(counts,differences,"role",gold.name(),gold.role(),found.role());
            if(found.strength().equals("REQUIRED")&&gold.strength().equals("REQUIRED"))add(counts,"requiredTP",1);
            if(found.strength().equals("REQUIRED")&&!gold.strength().equals("REQUIRED")){add(counts,"falseRequiredLeaves",1);difference(differences,"FALSE_REQUIRED",gold.name(),gold.strength(),found.strength());}
            var constraints=pool(found.constraints(),ConstraintDTO::key);
            for(var c:gold.constraints()) {
                var got=take(constraints,c.key());
                if(got==null){add(counts,"constraintFN",1);difference(differences,"MISSING_CONSTRAINT",gold.name(),c,null);continue;}
                add(counts,"constraintTP",1);
                if(c.check()==null){add(counts,"undefinedConstraintLabels",1);continue;}
                add(counts,"interpretableConstraintPairs",1);compare(counts,differences,"constraintInterpretation",gold.name(),c.check(),got.check());
            }
            for(var extra:constraints.values())for(var c:extra){add(counts,"constraintFP",1);difference(differences,"EXTRA_CONSTRAINT",found.name(),null,c);}
        }
        for(var remaining:leaves.values())for(var extra:remaining) {
            add(counts,"skillFP",1);add(counts,"constraintFP",extra.constraints().size());difference(differences,"EXTRA_SKILL",extra.name(),null,extra);
            if(extra.strength().equals("REQUIRED")){add(counts,"unsupportedRequiredLeaves",1);difference(differences,"UNSUPPORTED_REQUIRED",extra.name(),null,extra.strength());}
        }
        add(counts,"predictedRequiredLeaves",actual.leaves().stream().filter(l->l.strength().equals("REQUIRED")).count());
        var groups=pool(actual.roots(),RootDTO::membership);
        for(var gold:expected.roots()) {
            if(!gold.topologyDefined())add(counts,"undefinedTopologyLabels",1);
            var got=take(groups,gold.membership());
            if(got==null){add(counts,"groupFN",1);difference(differences,"MISSING_GROUP",gold.membership(),gold,null);continue;}
            add(counts,"groupTP",1);
            if(!gold.topologyDefined())continue;
            add(counts,"topologyPairs",1);compare(counts,differences,"topology",gold.membership(),gold.topology(),got.topology());
        }
        for(var remaining:groups.values())for(var extra:remaining){add(counts,"groupFP",1);difference(differences,"EXTRA_GROUP",extra.membership(),null,extra);}
        // Outcome alignment uses source-span overlap, never membership/outcome agreement.
        // Thus omitting an AND child cannot hide a false COVERED result from outcome scoring.
        var unused=new ArrayList<>(actual.roots());
        for(var gold:expected.roots()) {
            RootDTO best=null;int overlap=0;
            for(var candidate:unused) {
                int shared=Math.max(0,Math.min(gold.end(),candidate.end())-Math.max(gold.start(),candidate.start()));
                if(shared>overlap){best=candidate;overlap=shared;}
            }
            if(best!=null)unused.remove(best);
            if("COVERED".equals(gold.outcome()))add(counts,"expectedCoveredGroups",1);
            if(gold.outcome()!=null) {
                add(counts,"scorableExpectedGroups",1);
                if(gold.topologyDefined()) {
                    add(counts,"strictScorableGroups",1);
                    if(best!=null&&gold.outcome().equals(best.outcome())&&gold.membership().equals(best.membership())&&gold.topology().equals(best.topology()))add(counts,"strictCorrect",1);
                }
                if(best!=null&&gold.outcome().equals(best.outcome()))add(counts,"correctOutcomes",1);
                else difference(differences,"INCORRECT_OUTCOME",gold.membership(),gold.outcome(),best==null?"MISSING":best.outcome());
            } else {
                add(counts,"expectedNonScoringGroups",1);
                if(best!=null&&best.outcome()==null)add(counts,"correctNonScoringGroups",1);
                else difference(differences,"NON_SCORING_OUTCOME",gold.membership(),null,best==null?"MISSING":best.outcome());
            }
            if(best!=null&&"COVERED".equals(best.outcome())) {
                if("COVERED".equals(gold.outcome()))add(counts,"coveredTP",1);
                else {add(counts,"falseCoveredGroups",1);difference(differences,"FALSE_COVERED",gold.membership(),gold.outcome(),best.outcome());}
            }
        }
        for(var extra:unused)if("COVERED".equals(extra.outcome())){add(counts,"falseCoveredGroups",1);difference(differences,"UNSUPPORTED_COVERED",extra.membership(),null,extra.outcome());}
        add(counts,"predictedCoveredGroups",actual.roots().stream().filter(g->"COVERED".equals(g.outcome())).count());
        if("COMPLETE".equals(actual.status())&&(n(counts,"skillFN")>0||n(counts,"groupFN")>0||n(counts,"constraintFN")>0))add(counts,"completeDespiteOmissionCases",1);
        return measurement(counts,differences);
    }
    private static void compare(Map<String,Long> counts,List<Map<String,Object>> differences,String category,String label,Object expected,Object actual) {
        if(Objects.equals(expected,actual))add(counts,category+"Correct",1);else difference(differences,category.toUpperCase(Locale.ROOT)+"_ERROR",label,expected,actual);
    }
    private static DetectionDTO detection(Map<String,Long> c,String key) {
        long tp=n(c,key+"TP"),fp=n(c,key+"FP"),fn=n(c,key+"FN");return new DetectionDTO(tp,fp,fn,ratio(tp,tp+fp),ratio(tp,tp+fn));
    }
    public static MeasurementDTO measurement(Map<String,Long> c,List<Map<String,Object>> differences) {
        var normalized=new LinkedHashMap<String,Long>();
        for(String key:List.of("expectedLeaves","expectedRequiredLeaves","predictedRequiredLeaves","skillTP","skillFP","skillFN","matchedLeaves","strengthCorrect","kindCorrect","roleCorrect","requiredTP","falseRequiredLeaves","unsupportedRequiredLeaves","constraintTP","constraintFP","constraintFN","interpretableConstraintPairs","constraintInterpretationCorrect","undefinedConstraintLabels","groupTP","groupFP","groupFN","topologyPairs","topologyCorrect","undefinedTopologyLabels","scorableExpectedGroups","correctOutcomes","strictScorableGroups","strictCorrect","expectedNonScoringGroups","correctNonScoringGroups","expectedCoveredGroups","predictedCoveredGroups","coveredTP","falseCoveredGroups","completeDespiteOmissionCases")) normalized.put(key,n(c,key));
        c=normalized;
        var metrics=new LinkedHashMap<String,Object>();metrics.put("skillDetection",detection(c,"skill"));metrics.put("groupDetection",detection(c,"group"));metrics.put("constraintDetection",detection(c,"constraint"));
        metrics.put("strengthAccuracyOnDetectedLeaves",ratio(n(c,"strengthCorrect"),n(c,"matchedLeaves")));metrics.put("kindAccuracyOnDetectedLeaves",ratio(n(c,"kindCorrect"),n(c,"matchedLeaves")));
        metrics.put("roleAccuracyOnDetectedLeaves",ratio(n(c,"roleCorrect"),n(c,"matchedLeaves")));metrics.put("constraintInterpretationOnExactEvidencePairs",ratio(n(c,"constraintInterpretationCorrect"),n(c,"interpretableConstraintPairs")));
        metrics.put("definedTopologyAccuracyOnMembershipMatches",ratio(n(c,"topologyCorrect"),n(c,"topologyPairs")));metrics.put("rootOutcomeAccuracy",ratio(n(c,"correctOutcomes"),n(c,"scorableExpectedGroups")));
        metrics.put("strictEndToEndGroupAccuracy",ratio(n(c,"strictCorrect"),n(c,"strictScorableGroups")));
        metrics.put("nonScoringGroupsRetained",ratio(n(c,"correctNonScoringGroups"),n(c,"expectedNonScoringGroups")));metrics.put("requiredPrecision",ratio(n(c,"requiredTP"),n(c,"predictedRequiredLeaves")));metrics.put("requiredRecall",ratio(n(c,"requiredTP"),n(c,"expectedRequiredLeaves")));
        metrics.put("coveredPrecision",ratio(n(c,"coveredTP"),n(c,"predictedCoveredGroups")));metrics.put("coveredRecall",ratio(n(c,"coveredTP"),n(c,"expectedCoveredGroups")));
        return new MeasurementDTO(Collections.unmodifiableMap(new LinkedHashMap<>(c)),metrics,List.copyOf(differences));
    }
    public Map<String,Object> run(Path root,String committedBase) throws Exception {
        var corpus=json.readTree(Files.readString(root.resolve(CORPUS)));var results=new ArrayList<Map<String,Object>>();var pipelineCounts=new LinkedHashMap<String,Long>();var oracleCounts=new LinkedHashMap<String,Long>();
        int pipelineErrors=0,oracleErrors=0;
        for(var fixture:load(root)) {
            var item=new LinkedHashMap<String,Object>();item.put("id",fixture.labels().path("id").asText());item.put("language",fixture.labels().path("language").asText());item.put("reuse",fixture.labels().path("reuse").asText());item.put("sourceDigest",fixture.source().digest());item.put("expected",fixture.expected());
            var matcher=new RequirementMatcher(dictionary,RequirementsPolicy.approvedB());
            for(String stage:List.of("pipeline","annotatedInput")) {
                ObservationDTO actual;
                try {
                    var document=stage.equals("pipeline")?new DictionaryRequirementScanner(dictionary).scan(fixture.source()):fixture.annotated();
                    actual=observe(matcher.match(document,fixture.source(),fixture.inventory()),fixture.inventory());
                } catch(RuntimeException failure) {
                    actual=new ObservationDTO("EXECUTION_ERROR",null,List.of(),List.of());item.put(stage+"Error",failure.getClass().getSimpleName());
                    if(stage.equals("pipeline"))pipelineErrors++;else oracleErrors++;
                }
                var measured=measure(fixture.expected(),actual);item.put(stage,actual);item.put(stage+"Measurement",measured);
                var aggregate=stage.equals("pipeline")?pipelineCounts:oracleCounts;measured.counts().forEach((key,value)->add(aggregate,key,value));
            }
            results.add(item);
        }
        var output=new LinkedHashMap<String,Object>();output.put("measurementVersion","dictionary-baseline-measurement-v1");output.put("scope","SYNTHETIC_ONLY_NOT_OWNER_GOLD_NOT_ACCEPTANCE");
        output.put("committedBase",committedBase);output.put("codeState","uncommitted A+B, exact source hashes below");output.put("corpusVersion",corpus.path("version").asText());output.put("corpusSha256",sha(root.resolve(CORPUS)));
        output.put("independence",corpus.path("independence").asText());output.put("versions",new TreeMap<>(Map.of("schema",RequirementsPolicy.SCHEMA,"scanner",RequirementsPolicy.SCANNER,"dictionary",dictionary.version(),"strength",RequirementLexicons.STRENGTH_VERSION,"constraints",RequirementLexicons.CONSTRAINT_VERSION,"matching",RequirementsPolicy.approvedB().version())));
        var reuse=new TreeMap<String,Integer>();var language=new TreeMap<String,Integer>();for(var result:results){reuse.merge((String)result.get("reuse"),1,Integer::sum);language.merge((String)result.get("language"),1,Integer::sum);}
        output.put("cases",results.size());output.put("reuse",reuse);output.put("languages",language);output.put("pipelineExecutionErrors",pipelineErrors);output.put("annotatedInputExecutionErrors",oracleErrors);
        output.put("pipelineTotals",measurement(pipelineCounts,List.of()));output.put("annotatedInputTotals",measurement(oracleCounts,List.of()));output.put("fixtures",results);output.put("sourceSha256",sourceHashes(root));
        output.put("unmeasured",List.of("Real owner-labelled corpus; authorized private texts/labels absent","RELATED_ONLY has no positive labels under the current dictionary without relation entries","R4 pre-C performance review; no performance acceptance inferred","Mixed unscoped operator topology is undefined, with explicit counts"));
        return output;
    }
    public static String sha(Path file) throws Exception{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(file)));}
    private static Map<String,String> sourceHashes(Path root) throws Exception {
        var paths=new TreeSet<Path>();
        for(String directory:List.of("src/main/java/com/alexs/jobagent/evaluation/requirements","src/test/java/com/alexs/jobagent/evaluation/requirements/baseline")) {
            try(var stream=Files.walk(root.resolve(directory))){stream.filter(p->p.toString().endsWith(".java")).forEach(paths::add);}
        }
        paths.add(root.resolve("src/main/java/com/alexs/jobagent/skills/config/SkillDictionaryConfiguration.java"));paths.add(root.resolve("src/main/resources/requirements/dictionary-b-v1.json"));paths.add(root.resolve(CORPUS));
        var hashes=new LinkedHashMap<String,String>();for(var path:paths)hashes.put(root.relativize(path).toString(),sha(path));return hashes;
    }
}
