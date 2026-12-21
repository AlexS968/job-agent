package com.alexs.jobagent.evaluation.requirements.comparison;

import com.alexs.jobagent.evaluation.requirements.baseline.DictionaryBaselineHarness;
import com.alexs.jobagent.evaluation.requirements.baseline.DictionaryBaselineHarness.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.service.*;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import com.alexs.jobagent.skills.scoring.SkillMatchPolicy;
import java.math.BigDecimal;
import java.nio.file.*;
import java.time.LocalDate;
import java.util.*;
import java.util.stream.Collectors;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.*;

/** Deterministic offline replay. These scripted responses are development fixtures, not model predictions. */
final class ModelComparisonRunner {
    static final String EXAMPLE="src/test/resources/requirements/model-comparison-example-v1.json";
    private final SkillDictionary dictionary=new SkillDictionaryConfiguration().reviewedSkillDictionary();
    private final DictionaryBaselineHarness baseline=new DictionaryBaselineHarness();
    private final RequirementMatcher matcher=new RequirementMatcher(dictionary,RequirementsPolicy.approvedB());
    private final RequirementLexicons lexicons=new RequirementLexicons(dictionary);
    private final SkillsReplay skills=new SkillsReplay(dictionary);
    enum Gold { KEEP, EXCLUDE, UNCERTAIN }
    record Case(CaseDTO fixture,SkillsReplay.Frozen frozen,Gold gold,boolean unknownDependent,String safety,String population,String cohort,boolean verifiedEmpty) {
        String id(){return fixture.labels().path("id").asText();}
        String language(){return fixture.labels().path("language").asText();}
    }
    record RawScore(Map<String,Long> counts,Set<String> expectedNew,Set<String> recoveredNew,Set<String> unsupportedNew) {}
    record Row(String id,String language,String population,String cohort,Gold gold,boolean unknownDependent,String safety,String method,int round,
               String outcome,String inputState,String extractionStatus,boolean verifiedEmpty,SkillsReplay.Decision visibility,List<String> unsupported, int unknownRequired,SkillsReplay.Mapping mapping,
               RawScore raw,String rawSignature,Map<String,Long> javaCounts,QuoteIssues quoteIssues,Trial transport) {}

    List<Case> load(Path root) throws Exception {
        var all=new ArrayList<Case>();var example=JSON.readTree(Files.readString(root.resolve(EXAMPLE)));
        if(!example.path("synthetic").isBoolean()||!example.path("synthetic").asBoolean())throw new IllegalArgumentException("SYNTHETIC_ONLY");
        LocalDate date=LocalDate.parse(example.path("evaluationDate").asText());
        for(var item:baseline.load(root)) {
            var freshness=item.source().missing()?SkillsReplay.Freshness.NO_EVIDENCE:SkillsReplay.Freshness.CURRENT;
            // Legacy development labels are not owner visibility labels; never derive gold from the control.
            all.add(new Case(item,new SkillsReplay.Frozen("Synthetic role",item.source().text(),Map.of(),Map.of(),List.of(),date,freshness),Gold.UNCERTAIN,false,null,"DEVELOPMENT_32","DEVELOPMENT",false));
        }
        var profile=example.path("profile");var assessments=new LinkedHashMap<String,JsonNode>();
        profile.path("v2Assessments").properties().forEach(e->assessments.put(id(e.getKey()),e.getValue()));
        var classifications=new LinkedHashMap<String,String>();profile.path("classifications").properties().forEach(e->classifications.put(id(e.getKey()),e.getValue().asText()));
        var normalized=JSON.createObjectNode();var labels=normalized.putArray("cases");
        for(var item:example.path("cases")) {
            var source=item.path("source");if(!"SYNTHETIC".equals(source.path("provenance").asText()))throw new IllegalArgumentException("SYNTHETIC_ONLY");
            var row=labels.addObject().put("id",item.path("id").asText()).put("language",source.path("language").asText()).put("sourceRevision",source.path("revision").asText());
            row.set("text",source.path("text"));row.set("inventory",profile.path("v4Inventory"));row.set("groups",item.path("gold").path("groups"));
        }
        var fixtures=baseline.loadCorpus(normalized);int offset=0;
        for(var item:example.path("cases")) {
            var loaded=fixtures.get(offset++);var fixture=new CaseDTO(loaded.labels(),loaded.source(),
                new InventoryDTO(profile.path("revision").asText(),loaded.inventory().skills()),loaded.annotated(),loaded.expected());var source=item.path("source");var gold=item.path("gold");
            var edits=new ArrayList<JsonNode>();for(var edit:item.path("corrections")) {var copy=(ObjectNode)edit.deepCopy();copy.put("alternative",id(edit.path("alternative").asText()));edits.add(copy);}
            var frozen=new SkillsReplay.Frozen(source.path("title").asText(),fixture.source().text(),assessments,classifications,edits,date,SkillsReplay.Freshness.valueOf(item.path("freshness").asText()));
            all.add(new Case(fixture,frozen,Gold.valueOf(gold.path("skillsVerdict").asText()),gold.path("unknownDependentKeep").asBoolean(),gold.path("negativeSafetyCase").isNull()?null:gold.path("negativeSafetyCase").asText(),item.path("population").asText(),item.path("cohort").asText(),gold.path("verifiedNoExplicitRequirements").asBoolean()));
        }
        if(all.stream().map(Case::id).distinct().count()!=all.size())throw new IllegalArgumentException("DUPLICATE_CASE");
        return List.copyOf(all);
    }
    private String id(String name){return dictionary.resolve(name).orElseThrow(()->new IllegalArgumentException("UNKNOWN_PROFILE_TERM")).value().toString();}
    private String key(String name){return dictionary.resolve(name).map(s->"skill:"+s.value()).orElse("term:"+SkillDictionary.normalize(name));}
    private String topology(NodeDTO node){if(node instanceof RequirementDocumentDTO.LeafDTO leaf)return key(leaf.name());var group=(GroupDTO)node;return group.operator()+"("+String.join(",",group.children().stream().map(this::topology).toList())+")";}
    private static ObservationDTO empty(){return new ObservationDTO("UNUSABLE",true,List.of(),List.of());}
    private List<Claim> claims(RequirementDocumentDTO document,SourceDTO source){
        var output=new ArrayList<Claim>();for(var n:document.groups())claims(n,source,output);return output;
    }
    private void claims(NodeDTO node,SourceDTO source,List<Claim> output){
        if(node instanceof GroupDTO group){for(var child:group.children())claims(child,source,output);return;}
        var leaf=(RequirementDocumentDTO.LeafDTO)node;var strength=lexicons.strength(leaf,source);
        String role=lexicons.sourceMention(leaf,source)?"MENTION":strength.negated()?"NEGATED":RequirementsPolicy.approvedB().displayOnly().contains(leaf.kind())?"DISPLAY_ONLY":"REQUIREMENT";
        output.add(new Claim(leaf.name(),leaf.kind().name(),strength.strength().name(),role,leaf.evidence(),leaf.constraints()));
    }
    private static void add(Map<String,Long> counts,String key,long amount){counts.merge(key,amount,Long::sum);}
    private static long n(Map<String,Long> c,String k){return c.getOrDefault(k,0L);}
    RawScore scoreRaw(CaseDTO fixture,List<Claim> claims,RequirementDocumentDTO document){
        var counts=new LinkedHashMap<String,Long>();var expectedNew=new TreeSet<String>();var recoveredNew=new TreeSet<String>();var unsupportedNew=new TreeSet<String>();
        var remaining=new ArrayList<>(fixture.expected().leaves());
        for(var gold:remaining){if(newConcept(gold.name()))expectedNew.add(gold.key());add(counts,"semanticExpected_"+gold.strength(),1);}
        add(counts,"expected",remaining.size());add(counts,"expectedInDictionary",remaining.stream().filter(l->dictionary.resolve(l.name()).isPresent()).count());add(counts,"expectedOutOfDictionary",remaining.stream().filter(l->dictionary.resolve(l.name()).isEmpty()).count());add(counts,"expectedRequired",remaining.stream().filter(l->l.strength().equals("REQUIRED")&&l.role().equals("REQUIREMENT")).count());
        for(var claim:claims){
            add(counts,"semanticPredicted_"+claim.strength(),1);
            String key=key(claim.name());var evidence=claim.evidence();boolean grounded=evidence!=null&&termInQuote(evidence.text(),claim.name());
            boolean required=claim.strength().equals("REQUIRED")&&claim.role().equals("REQUIREMENT");
            if(required)add(counts,"predictedRequired",1);
            if(dictionary.resolve(claim.name()).isPresent()&&!dictionary.definition(dictionary.resolve(claim.name()).orElseThrow()).aliases().getFirst().equalsIgnoreCase(claim.name()))add(counts,"knownAliasClaims",1);
            if(dictionary.resolve(claim.name()).isEmpty()&&!dictionary.historicalAliases(claim.name()).isEmpty())add(counts,"historicalAliasClaims",1);
            var candidates=remaining.stream().filter(l->grounded&&l.key().equals(key)&&l.start()<evidence.end()&&evidence.start()<l.end()).toList();
            var exact=candidates.stream().filter(l->l.start()==evidence.start()&&l.end()==evidence.end()).toList();
            var hit=exact.size()==1?Optional.of(exact.getFirst()):candidates.size()==1?Optional.of(candidates.getFirst()):Optional.<DictionaryBaselineHarness.LeafDTO>empty();
            if(hit.isEmpty()){
                add(counts,"extra",1);add(counts,"semanticExtra_"+claim.strength(),1);if(required)add(counts,"falseMandatory",1);if(newConcept(claim.name()))unsupportedNew.add(key);
                add(counts,"constraintExtra",claim.constraints().size());continue;
            }
            var gold=hit.orElseThrow();remaining.remove(gold);add(counts,"semanticPair_"+gold.strength()+"_"+claim.strength(),1);add(counts,"correct",1);add(counts,dictionary.resolve(gold.name()).isPresent()?"correctInDictionary":"correctOutOfDictionary",1);
            if(evidence.start()==gold.start()&&evidence.end()==gold.end())add(counts,"exactEvidence",1);
            if(!gold.kind().equals(claim.kind()))add(counts,"kindError",1);
            if(!gold.strength().equals(claim.strength()))add(counts,"strengthError",1);
            if(!gold.role().equals(claim.role()))add(counts,"roleError",1);
            if(gold.role().equals("NEGATED")&&!claim.role().equals("NEGATED")){add(counts,"negationError",1);if(required)add(counts,"negationUnsafeClaim",1);}
            if(required){if(gold.strength().equals("REQUIRED")&&gold.role().equals("REQUIREMENT"))add(counts,"requiredCorrect",1);else add(counts,"falseMandatory",1);}
            if(newConcept(claim.name())&&expectedNew.contains(key))recoveredNew.add(key);
            var constraints=new ArrayList<>(gold.constraints());
            for(var c:claim.constraints()){
                var q=c.evidence();var found=constraints.stream().filter(e->q!=null&&e.key().equals(c.kind()+":"+q.start()+":"+q.end())).findFirst();
                if(found.isPresent()){constraints.remove(found.orElseThrow());add(counts,"constraintCorrect",1);}else add(counts,"constraintExtra",1);
            }
            add(counts,"constraintMissing",constraints.size());
        }
        remaining.forEach(gold->add(counts,"semanticMissing_"+gold.strength(),1));
        add(counts,"missing",remaining.size());add(counts,"constraintMissing",remaining.stream().mapToInt(l->l.constraints().size()).sum());
        add(counts,"negationError",remaining.stream().filter(l->l.role().equals("NEGATED")).count());
        var goldGroups=new ArrayList<>(fixture.expected().roots().stream().filter(RootDTO::topologyDefined).map(RootDTO::topology).toList());
        add(counts,"definedGroups",goldGroups.size());add(counts,"undefinedGroups",fixture.expected().roots().size()-goldGroups.size());
        if(document!=null)for(var group:document.groups()) {
            String top=topology(group);if(goldGroups.remove(top))add(counts,"groupCorrect",1);else add(counts,"groupExtra",1);
        }
        add(counts,"groupMissing",goldGroups.size());
        return new RawScore(Map.copyOf(counts),Set.copyOf(expectedNew),Set.copyOf(recoveredNew),Set.copyOf(unsupportedNew));
    }
    private boolean newConcept(String name){return dictionary.resolve(name).isEmpty()&&dictionary.historicalAliases(name).isEmpty();}
    private static boolean termInQuote(String quote,String name){
        if(name.isBlank())return false;
        return java.util.regex.Pattern.compile("(?<![\\p{L}\\p{N}\\p{M}_+#])"+java.util.regex.Pattern.quote(name)+"(?![\\p{L}\\p{N}\\p{M}_+#])").matcher(quote).find();
    }
    private String rawSignature(List<Claim> raw,RequirementDocumentDTO document){
        var claims=raw.stream().map(c->key(c.name())+"|"+c.kind()+"|"+c.strength()+"|"+c.role()+"|"+JSON.writeValueAsString(c.evidence())+"|"+JSON.writeValueAsString(c.constraints())).sorted().toList();
        return JSON.writeValueAsString(List.of(claims,document==null?List.of():document.groups().stream().map(this::topology).toList()));
    }
    private Row evaluate(Case item,String method,int round,RequirementDocumentDTO doc,List<Claim> raw,QuoteIssues issues,Trial trial,boolean control,Failure failure){
        var fixture=item.fixture();ObservationDTO interpreted=empty();SkillsReplay.Outcome finalDecision=null;
        if(doc!=null)try {
            var match=matcher.match(doc,fixture.source(),fixture.inventory());interpreted=baseline.observe(match,fixture.inventory());
            if(!control)finalDecision=skills.candidate(match,item.frozen());
        }catch(RuntimeException invalid){failure=Failure.CONTRACT;}
        if(control)finalDecision=skills.control(item.frozen());
        if(method.equals("GOLD_REPLAY")&&item.verifiedEmpty()&&doc!=null&&doc.groups().isEmpty()&&!fixture.source().missing()) {
            // Independent, verified empty gold only. An empty model response still fails the v4 COMPLETE contract.
            finalDecision=new SkillsReplay.Outcome(SkillsReplay.Decision.KEEP,List.of("V4_EMPTY_UNREPRESENTABLE"),0,0,null);
        }
        if(doc!=null&&doc.status()!=Status.COMPLETE&&failure==Failure.NONE)failure=doc.status()==Status.NO_SOURCE_TEXT?Failure.NO_SOURCE:doc.status()==Status.OVERSIZE?Failure.LIMIT:Failure.PARTIAL;
        if(finalDecision==null)finalDecision=new SkillsReplay.Outcome(SkillsReplay.Decision.UNDECIDABLE,List.of("NO_VALID_DOCUMENT"),0,0,null);
        var measured=DictionaryBaselineHarness.measure(fixture.expected(),interpreted);
        String inputState=fixture.source().missing()?"NO_SOURCE":fixture.source().text().length()>RequirementsPolicy.MAX_INPUT_CHARACTERS?"OVERSIZE":"PRESENT";
        return new Row(item.id(),item.language(),item.population(),item.cohort(),item.gold(),item.unknownDependent(),item.safety(),method,round,
            failure.name(),inputState,doc==null?"UNAVAILABLE":doc.status().name(),item.verifiedEmpty(),finalDecision.decision(),finalDecision.unsupported(),finalDecision.unknownRequired(),finalDecision.mapping(),scoreRaw(fixture,raw,doc),rawSignature(raw,doc),measured.counts(),issues,trial);
    }
    private static QuoteIssues noIssues(){return new QuoteIssues(0,0,0);}
    Row dictionary(Case item){
        try { var doc=new DictionaryRequirementScanner(dictionary).scan(item.fixture().source());
            return evaluate(item,"DICTIONARY",0,doc,claims(doc,item.fixture().source()),noIssues(),null,true,Failure.NONE);
        } catch(RuntimeException failure) {return evaluate(item,"DICTIONARY",0,null,List.of(),noIssues(),null,true,Failure.CONTRACT);}
    }
    private Row minimal(Case item){
        var source=item.fixture().source();var scanned=new DictionaryRequirementScanner(dictionary).scan(source);
        if(scanned.groups().isEmpty())return evaluate(item,"MINIMAL_EXTRACTOR",0,scanned,List.of(),noIssues(),null,false,Failure.NONE);
        NodeDTO first=scanned.groups().getFirst();while(first instanceof GroupDTO group)first=group.children().getFirst();
        var minimal=new RequirementDocumentDTO(scanned.schemaVersion(),"synthetic-minimal-v1",source.sourceItem(),source.revision(),source.digest(),
            first.complete()?Status.COMPLETE:Status.PARTIAL,List.of(first));
        return evaluate(item,"MINIMAL_EXTRACTOR",0,minimal,claims(minimal,source),noIssues(),null,false,Failure.NONE);
    }
    Row annotated(Case item){
        var doc=item.fixture().annotated();var raw=claims(doc,item.fixture().source());var labels=item.fixture().expected().leaves();var goldClaims=new ArrayList<Claim>();
        for(int i=0;i<raw.size();i++){var c=raw.get(i);var label=labels.get(i);goldClaims.add(new Claim(c.name(),c.kind(),label.strength(),label.role(),c.evidence(),c.constraints()));}
        return evaluate(item,"GOLD_REPLAY",0,doc,goldClaims,noIssues(),null,false,Failure.NONE);
    }
    Row decodedGold(Case item){
        var decoded=ModelProtocol.decode(scripted(item.fixture()),item.fixture().source());
        return evaluate(item,"GOLD_DECODER_REPLAY",0,decoded.document(),decoded.rawClaims(),decoded.issues(),null,false,decoded.failure());
    }
    private static Pin mockPin(Provider provider){return new Pin(provider,provider==Provider.ANTHROPIC?"claude-haiku-5-5":"qwen3:14b",null,provider==Provider.OLLAMA?"Q4_K_M":null,null,false,provider==Provider.ANTHROPIC?"medium":null,null,provider==Provider.OLLAMA?0d:null,provider==Provider.OLLAMA?7L:null,4096,1000,1,100_000,BigDecimal.ZERO);}
    private Row model(Case item,Provider provider,int round,Budget budget){
        String scriptedContent=scripted(item.fixture());
        if(provider==Provider.ANTHROPIC&&item.id().equals("alternative")&&round==2) {
            // Deliberately lose the satisfied Java alternative; the false exclusion must remain visible.
            var object=(ObjectNode)JSON.readTree(scriptedContent);
            var group=object.path("groups").get(0);var lostAlternative=group.path("children").get(1);
            object.putArray("groups").add(lostAlternative);scriptedContent=JSON.writeValueAsString(object);
        }
        if(provider==Provider.OLLAMA&&item.id().equals("mandatory")&&round==3) {
            var object=(ObjectNode)JSON.readTree(scriptedContent);object.put("status","PARTIAL");scriptedContent=JSON.writeValueAsString(object);
        }
        final String content=scriptedContent;var calls=new int[]{0};
        // Pre-built synthetic reply script is transport-side test data. The request itself contains only source text and frozen prompt.
        Trial trial=ModelProtocol.run(mockPin(provider),budget,request->{
            int attempt=++calls[0];
            if(item.id().equals("mandatory")&&round==2&&attempt==1)return new Reply(Failure.TIMEOUT,null,Usage.unavailable(),null);
            if(item.id().equals("preferred")&&round==3&&provider==Provider.ANTHROPIC)return new Reply(Failure.REFUSAL,null,Usage.unavailable(),null);
            if(item.id().equals("alternative")&&round==3&&provider==Provider.OLLAMA)return new Reply(Failure.NONE,"{malformed",Usage.unavailable(),null);
            return new Reply(Failure.NONE,wrap(provider,content),Usage.unavailable(),null);
        },item.fixture().source(),round);
        return evaluateTrial(item,trial);
    }
    Row transportTrial(Case item,Pin pin,Budget budget,ReplayTransport transport,int round){
        return evaluateTrial(item,ModelProtocol.run(pin,budget,transport,item.fixture().source(),round));
    }
    Row failedTrial(Case item,Pin pin,int round,Failure reason){
        return evaluateTrial(item,new Trial(pin,round,reason,null,List.of()));
    }
    Row failedOutcome(Row row,Failure reason){
        return new Row(row.id(),row.language(),row.population(),row.cohort(),row.gold(),row.unknownDependent(),row.safety(),row.method(),row.round(),
            reason.name(),row.inputState(),row.extractionStatus(),row.verifiedEmpty(),SkillsReplay.Decision.UNDECIDABLE,row.unsupported(),row.unknownRequired(),row.mapping(),
            row.raw(),row.rawSignature(),row.javaCounts(),row.quoteIssues(),row.transport());
    }
    Row evaluateTrial(Case item,Trial trial){
        String method=trial.pin().provider().name();int round=trial.round();
        if(trial.failure()!=Failure.NONE)return evaluate(item,method,round,null,List.of(),noIssues(),trial,false,trial.failure());
        var decoded=ModelProtocol.decode(trial.extraction(),item.fixture().source());
        return evaluate(item,method,round,decoded.document(),decoded.rawClaims(),decoded.issues(),trial,false,decoded.failure());
    }
    static String wrap(Provider provider,String content){
        var node=JSON.createObjectNode();
        if(provider==Provider.ANTHROPIC){node.put("stop_reason","end_turn").put("role","assistant");node.putArray("content").addObject().put("type","text").put("text",content);}
        else{node.put("done",true).put("done_reason","stop");node.putObject("message").put("role","assistant").put("content",content);}
        return JSON.writeValueAsString(node);
    }
    private String scripted(CaseDTO item){
        var document=item.annotated();var object=JSON.createObjectNode().put("status",document.status().name());var children=object.putArray("groups");
        var labels=item.expected().leaves().iterator();for(var group:document.groups())children.add(scriptNode(group,labels));return JSON.writeValueAsString(object);
    }
    private ObjectNode scriptNode(NodeDTO node,Iterator<DictionaryBaselineHarness.LeafDTO> labels){
        var object=JSON.createObjectNode().put("complete",node.complete());
        if(node instanceof GroupDTO group){object.put("operator",group.operator().name());var children=object.putArray("children");for(var child:group.children())children.add(scriptNode(child,labels));return object;}
        var leaf=(RequirementDocumentDTO.LeafDTO)node;var label=labels.next();object.put("kind",leaf.kind().name()).put("name",leaf.name()).put("evidence",leaf.evidence().text());
        if(leaf.section()==null)object.putNull("section");else object.put("section",leaf.section().text());
        if(leaf.strengthEvidence()==null)object.putNull("strengthEvidence");else object.put("strengthEvidence",leaf.strengthEvidence().text());
        object.put("strength",label.strength()).put("role",label.role());var constraints=object.putArray("constraints");for(var c:leaf.constraints())constraints.addObject().put("kind",c.kind().name()).put("evidence",c.evidence().text());return object;
    }
    Map<String,Object> run(Path root) throws Exception {
        var cases=load(root);var rows=new ArrayList<Row>();var budgets=new EnumMap<Provider,Budget>(Provider.class);
        for(var p:Provider.values())budgets.put(p,new Budget(cases.size()*6,cases.size()*6L*104_096,BigDecimal.ZERO));
        for(var item:cases){rows.add(dictionary(item));rows.add(annotated(item));rows.add(minimal(item));}
        for(int round=1;round<=3;round++)for(var item:cases)for(var provider:Provider.values())rows.add(model(item,provider,round,budgets.get(provider)));
        var output=new LinkedHashMap<String,Object>();output.put("scope","SYNTHETIC_ONLY_SCRIPTED_REPLAY_NO_INFERENCE");output.put("protocol",VERSION);output.put("prompt",PROMPT);
        output.put("inputHashes",Map.of("development",DictionaryBaselineHarness.sha(root.resolve(DictionaryBaselineHarness.CORPUS)),"example",DictionaryBaselineHarness.sha(root.resolve(EXAMPLE)),"schema",DictionaryBaselineHarness.sha(root.resolve("src/main/resources/extraction/schema-v4.json")),"modelSchema",DictionaryBaselineHarness.sha(root.resolve("src/test/resources/requirements/model-comparison-quotes-v2.json")),"dictionary",DictionaryBaselineHarness.sha(root.resolve("src/main/resources/requirements/dictionary-b-v1.json")),"v2Rules",DictionaryBaselineHarness.sha(root.resolve("src/main/resources/skills/scoring-rules-v2.json")),"v59",DictionaryBaselineHarness.sha(root.resolve("src/main/resources/db/migration/V59__automatic_skills_exclusion.sql"))));
        output.put("promptSha256",java.util.HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(PROMPT.getBytes(java.nio.charset.StandardCharsets.UTF_8))));
        output.put("referenceBaseline","82bf33aebbd144ef4317d0bc761417302ba068ae");
        output.put("versions",Map.of("scanner",RequirementsPolicy.SCANNER,"dictionary",dictionary.version(),"matcher",RequirementsPolicy.approvedB().version(),"strength",RequirementLexicons.STRENGTH_VERSION,"constraints",RequirementLexicons.CONSTRAINT_VERSION,"v2Formula",SkillMatchPolicy.VERSION,"v2Extraction",SkillMatchPolicy.EXTRACTION_VERSION));
        output.put("caseManifest",cases.stream().map(c->Map.of("id",c.id(),"sourceRevision",c.fixture().source().revision(),"sourceDigest",c.fixture().source().digest(),"inventoryRevision",c.fixture().inventory().revision(),"evaluationDate",c.frozen().date().toString(),"freshness",c.frozen().freshness(),"population",c.population(),"cohort",c.cohort())).toList());
        output.put("schedule","controls once, then rounds 1–3 in case order, Anthropic followed by Ollama; no actual inference");
        output.put("distinctVacancies",cases.size());output.put("developmentOnly",cases.stream().filter(c->c.population().equals("DEVELOPMENT_32")).count());output.put("language",cases.stream().collect(Collectors.groupingBy(Case::language,Collectors.counting())));
        output.put("aggregate",ComparisonMetrics.report(rows));output.put("budgets",budgets.entrySet().stream().collect(Collectors.toMap(e->e.getKey().name(),e->e.getValue().receipt())));output.put("trials",rows);
        output.put("limitations",List.of("No owner-labelled real cases, no model inference, no measured provider cost or latency.","Each synthetic model response is scripted from fixture annotations before the replay request. No quality comparison or winner.","V2 mapping reuses evidence-supported targets/floors, preserves independent groups and unresolved OR members. Unsupported groups remain visible unless a separate proven blocker exists. No new concept receives a numeric assessment.","V59 freshness is a frozen synthetic state, not a database authorization or freshness query."));return output;
    }
}
