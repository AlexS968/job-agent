package com.alexs.jobagent.evaluation.requirements.comparison;

import java.io.IOException;
import java.math.BigDecimal;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.node.ObjectNode;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.*;
import static org.junit.jupiter.api.Assertions.*;

class ExperimentPreparationTest {
    @TempDir Path temp;
    private static final String DIGEST="a".repeat(64),TEXT="C++ required";
    private static final String CONTENT="""
      {"status":"COMPLETE","groups":[{"kind":"TECHNOLOGY","name":"C++","evidence":"C++ required","section":null,"strengthEvidence":"required","strength":"REQUIRED","role":"REQUIREMENT","constraints":[],"complete":true}]}
      """;
    private Path dir(String name)throws IOException{return Files.createDirectory(temp.resolve(name),PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));}
    private ExperimentBudget ledger()throws Exception{
        var ledger=new ExperimentBudget(dir("ledger"));var prior=temp.resolve("prior.json");byte[] bytes=JSON.writeValueAsBytes(Map.of("scope","SYNTHETIC_ONLY_LIVE_SMOKE","results",List.of(Map.of("provider","ANTHROPIC","budget",Map.of("attempts",1,"reservedUsd",LiveModelTransport.RESERVED)))));
        Files.write(prior,bytes);ledger.initializePrior(prior,ExperimentFiles.sha(bytes));ledger.initializePrior(prior,ExperimentFiles.sha(bytes));return ledger;
    }
    @Test void promptSizingAndDistinctInputOutputContextErrors()throws Exception{
        assertTrue(PROMPT.contains("A short non-empty description is valid source text."));assertTrue(PROMPT.contains("Never request additional information."));
        var shortSize=EvaluationSizing.size(TEXT);var longSize=EvaluationSizing.size("ä".repeat(5000));
        assertEquals(12,shortSize.sourceBytes());assertEquals(10000,longSize.sourceBytes());assertEquals(16384,shortSize.localContext());assertEquals(32768,longSize.localContext());
        assertTrue(longSize.cloudReservation().compareTo(new BigDecimal("0.01"))<0);
        String oversized = "x".repeat(100000);
        assertThrows(IllegalArgumentException.class, () -> EvaluationSizing.size(oversized));
        var local=new LiveModelTransport.LocalModel(DIGEST,"Q4_K_M",40960,null,"0.40.19");assertThrows(IllegalArgumentException.class,()->EvaluationSizing.local(longSize,local,16384));
        var pin=EvaluationSizing.cloud(shortSize);var response=(ObjectNode)JSON.readTree(ModelComparisonRunner.wrap(Provider.ANTHROPIC,CONTENT));response.put("model",pin.model()).put("stop_reason","max_tokens");response.putObject("usage").put("input_tokens",100).put("output_tokens",8192);
        var transport=new LiveModelTransport(pin,(r,n)->new LiveModelTransport.HttpResult(200,JSON.writeValueAsBytes(response)),()->"synthetic-not-a-real-key");
        assertEquals(Failure.OUTPUT_LIMIT,transport.exchange(ModelProtocol.request(pin,TEXT)).failure());assertEquals("OUTPUT_LIMIT",transport.receipt().transportCode());
        assertEquals(Failure.MALFORMED,ModelProtocol.decode("```json\n"+CONTENT+"\n```",new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO("id","rev",TEXT)).failure());
    }
    @Test void fiveMinuteTimeoutIsPermittedForBothProvidersAndRejectsAboveBound(){
        var size=EvaluationSizing.size(TEXT);var local=new LiveModelTransport.LocalModel(DIGEST,"Q4_K_M",40960,null,"0.40.19");
        for(var pin:List.of(EvaluationSizing.cloud(size),EvaluationSizing.local(size,local,EvaluationSizing.SMALL_CONTEXT))){
            assertEquals(300_000,pin.timeoutMillis());assertEquals(300_000,ModelProtocol.request(pin,TEXT).timeoutMillis());
            var provider = pin.provider();
            var model = pin.model();
            var digest = pin.localDigest();
            var quantisation = pin.quantisation();
            var context = pin.context();
            var effort = pin.effort();
            var runtime = pin.runtimeVersion();
            var temperature = pin.temperature();
            var seed = pin.seed();
            int output = pin.outputTokens();
            int input = pin.maxInputTokens();
            var reservation = pin.reservedUsdPerAttempt();
            assertThrows(IllegalArgumentException.class, () -> new Pin(provider, model, digest, quantisation,
                context, false, effort, runtime, temperature, seed, output, 300_001, 0, input, reservation));
        }
        assertTrue(PROMPT.contains("Return independent requirements as separate root groups."));
        assertTrue(PROMPT.contains("Explicit local preference overrides broader section context."));
    }
    @Test void sourceFidelityCountsUtf16SegmentsAndActualScannerTruncation()throws Exception{
        var item=ExperimentInputs.synthetic(Path.of(".").toAbsolutePath()).cases().getFirst();
        var diagnostic=new SourceFidelityDiagnostics();
        String text="C++ required;\r\n"+"😀".repeat(1025)+";Java required";
        assertEquals(2050,SourceFidelityDiagnostics.maxSegment(text));
        var result=diagnostic.scan(item,text,"Synthetic position");
        assertEquals("TRUNCATED",result.status());assertEquals("MAX_QUOTE_SEGMENT",result.termination());assertEquals(2050,result.terminationSegmentLength());
        assertTrue(result.v2Required()>=1);
    }
    @Test void durableBudgetCountsOldSmokeAndRefusesDuplicateAndOverspend()throws Exception{
        var ledger = ledger();
        var hash = "b".repeat(64);
        var otherHash = "c".repeat(64);
        var firstAmount = new BigDecimal("0.01");
        var extraAmount = new BigDecimal("0.001");
        var overspend = new BigDecimal("0.99");
        var mainAmount = new BigDecimal("0.005");
        assertEquals(1, ledger.totals().attempts());
        assertTrue(ledger.reserve("prep-1","PREPARATION",hash, firstAmount));assertFalse(ledger.reserve("prep-1","PREPARATION",hash, firstAmount));
        assertThrows(IOException.class,()->ledger.reserve("prep-1","PREPARATION",otherHash, firstAmount));
        var restarted=new ExperimentBudget(temp.resolve("ledger"));assertEquals(2,restarted.totals().attempts());assertTrue(restarted.reserve("prep-2","PREPARATION",hash,new BigDecimal("0.02")));
        assertThrows(IOException.class,()->restarted.reserve("prep-3","PREPARATION",hash, extraAmount));
        assertThrows(IOException.class,()->restarted.reserve("main-1","MAIN",hash, overspend));
        for(int i=1;i<=90;i++)assertTrue(restarted.reserve("main-"+i,"MAIN",hash, mainAmount));
        assertThrows(IOException.class,()->restarted.reserve("main-91","MAIN",hash, mainAmount));assertEquals(93,restarted.totals().attempts());
    }
    private static LiveModelTransport.HttpResult response(Provider provider){
        var obj=(ObjectNode)JSON.readTree(ModelComparisonRunner.wrap(provider,CONTENT));obj.put("model",provider==Provider.ANTHROPIC?"claude-haiku-5-5":"qwen3:14b");
        if(provider==Provider.ANTHROPIC)obj.putObject("usage").put("input_tokens",2000).put("output_tokens",100).put("service_tier","standard");else obj.put("prompt_eval_count",2000).put("eval_count",100);
        return new LiveModelTransport.HttpResult(200,JSON.writeValueAsBytes(obj));
    }
    @Test void runnerSeparatesDictionaryAndRawJavaOutcomeAndNeverRepeatsUncertainPaidTrial()throws Exception{
        var ledger=ledger();var directory=dir("run");var dataset=ExperimentInputs.synthetic(Path.of(".").toAbsolutePath());var model=new LiveModelTransport.LocalModel(DIGEST,"Q4_K_M",40960,null,"0.40.19");var cloud=new AtomicInteger();var local=new AtomicInteger();var currentContext=new AtomicInteger();
        LiveModelTransport.Exchange exchange=(request,limit)->{
            if(request.uri().equals(LiveModelTransport.ANTHROPIC)){cloud.incrementAndGet();return response(Provider.ANTHROPIC);}
            if(request.uri().equals(LiveModelTransport.OLLAMA)){currentContext.set(local.incrementAndGet()==1?16384:32768);return response(Provider.OLLAMA);}
            return new LiveModelTransport.HttpResult(200,JSON.writeValueAsBytes(Map.of("models",List.of(Map.of("name","qwen3:14b","digest",DIGEST,"context_length",currentContext.get())))));
        };
        var runner=new ExperimentRunner(ledger,exchange,()->"synthetic-not-a-real-key");var root=Path.of(".").toAbsolutePath();
        var result=runner.execute(root,directory,dataset,"PREPARATION",1,model);assertEquals(Set.of("DICTIONARY","ANTHROPIC","OLLAMA"),result.metrics().keySet());assertEquals(2,cloud.get());assertEquals(2,local.get());assertEquals(3,ledger.totals().attempts());
        assertEquals(SkillsReplay.Decision.EXCLUDE,result.trials().get(0).row().visibility());
        var resumed=runner.execute(root,directory,dataset,"PREPARATION",1,model);assertEquals(4,resumed.trials().size());assertEquals(2,cloud.get());
        // Simulate process interruption after reservation, before durable response receipt.
        Files.delete(directory.resolve("experiment-report.json"));Files.delete(directory.resolve("anthropic-02-1.result.json"));
        var recovered=runner.execute(root,directory,dataset,"PREPARATION",1,model);assertEquals("UNCERTAIN",recovered.trials().getLast().row().outcome());assertEquals(2,cloud.get());assertEquals(SkillsReplay.Decision.UNDECIDABLE,recovered.trials().getLast().row().visibility());
    }
    @Test void rawSemanticStrengthCountsAreIndependentOfJavaRolesAndInterpretation()throws Exception{
        var runner=new ModelComparisonRunner();var cases=runner.load(Path.of(".").toAbsolutePath());
        var item=cases.stream().filter(c->c.fixture().expected().leaves().stream().anyMatch(l->l.role().equals("DISPLAY_ONLY"))).findFirst().orElseThrow();
        var row=runner.annotated(item);var labels=item.fixture().expected().leaves();var raw=row.raw().counts();
        for(String strength:List.of("REQUIRED","PREFERRED","UNKNOWN"))assertEquals(labels.stream().filter(l->l.strength().equals(strength)).count(),raw.getOrDefault("semanticExpected_"+strength,0L));
        var report=ComparisonMetrics.summary(List.of(row));assertTrue(report.containsKey("rawSemanticStrength"));
        var unavailable=runner.failedTrial(item,LiveModelTransport.cloudPin(),1,Failure.MALFORMED);
        assertEquals(labels.size(),unavailable.raw().counts().get("missing").intValue());
        for(String strength:List.of("REQUIRED","PREFERRED","UNKNOWN"))assertEquals(labels.stream().filter(l->l.strength().equals(strength)).count(),unavailable.raw().counts().getOrDefault("semanticMissing_"+strength,0L));
    }
    @Test void privateDiagnosisReusesLexiconAndBaselineOnSyntheticFixture()throws Exception{
        var dataset=ExperimentInputs.synthetic(Path.of(".").toAbsolutePath());var report=new PrivateEvaluationAnalysis().analyze(dataset);
        assertEquals(2,report.cases());assertEquals(39L,report.counters().get("allLeaves"));assertTrue(report.counters().get("requiredNullStrengthEvidence")>0);assertEquals(2, report.context32768Sufficient());assertEquals(1,report.context16384Sufficient());
        assertEquals(2,report.dictionaryBaseline().get("plannedTrials"));
    }
}
