package com.alexs.jobagent.evaluation.requirements.comparison;

import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.*;

/** Fixed experiment schedule, immutable plan, durable paid reservations and create-only trial results. */
final class ExperimentRunner {
    record TrialResult(String key,String requestSha256,String phase,ModelComparisonRunner.Row row,LiveModelTransport.Receipt receipt,LiveModelTransport.RunningModel runningModel){}
    record Plan(String phase,String datasetSha256,String promptVersion,String promptSha256,String schemaSha256,
                Map<String,String> sourceHashes,LiveModelTransport.LocalModel localModel,int localContext,int rounds,List<Map<String,Object>> cases){}
    record Result(Plan plan,ExperimentBudget.Totals ledger,List<TrialResult> trials,Map<String,Object> metrics){}
    private final ModelComparisonRunner runner=new ModelComparisonRunner();
    private final ExperimentBudget ledger; private final LiveModelTransport.Exchange exchange;private final java.util.function.Supplier<String> key;
    ExperimentRunner(ExperimentBudget ledger,LiveModelTransport.Exchange exchange,java.util.function.Supplier<String> key){this.ledger=ledger;this.exchange=exchange;this.key=key;}
    Result execute(Path root,Path output,PrivateGoldReplay.Dataset dataset,String phase,int rounds,LiveModelTransport.LocalModel metadata)throws IOException {
        boolean main=phase.equals("MAIN");if(main && (rounds!=3||dataset.cases().size()!=30)||!main&&(!phase.equals("PREPARATION")||rounds!=1||dataset.cases().size()!=2))throw new IOException("SCHEDULE_INVALID");
        output=ExperimentFiles.privateDirectory(output);var sizes=dataset.cases().stream().map(c->EvaluationSizing.size(c.fixture().source().text())).toList();
        int context=main?sizes.stream().mapToInt(EvaluationSizing.Size::localContext).max().orElseThrow():0;
        if(context>metadata.nativeContext()||sizes.stream().anyMatch(s->s.localContext()>metadata.nativeContext()))throw new IOException("CONTEXT_LIMIT");
        var identities=new ArrayList<Map<String,Object>>();for(int i=0;i<dataset.cases().size();i++){
            var c=dataset.cases().get(i);identities.add(Map.of("ordinal",i+1,"id",c.id(),"sourceRevision",c.fixture().source().revision(),"sourceSha256",c.fixture().source().digest(),"size",sizes.get(i)));}
        var plan=new Plan(phase,dataset.sha256(),PROMPT_VERSION,sha(PROMPT),sha(SCHEMA_TEXT),sourceHashes(root),metadata,context,rounds,List.copyOf(identities));
        byte[] manifest=ExperimentFiles.canonical(plan);String planSha=ExperimentFiles.sha(manifest);
        // Single process owns a run directory. The ledger also serializes across different run directories.
        try(var lock=FileChannel.open(output.resolve("run.lock"),Set.of(StandardOpenOption.CREATE,StandardOpenOption.WRITE,LinkOption.NOFOLLOW_LINKS),java.nio.file.attribute.PosixFilePermissions.asFileAttribute(java.nio.file.attribute.PosixFilePermissions.fromString("rw-------")));var ignored=lock.lock()){
            ExperimentFiles.ensure(output.resolve("plan.json"),manifest);
            var finished=output.resolve("experiment-report.json");
            if(Files.exists(finished,LinkOption.NOFOLLOW_LINKS)){byte[] report=Files.readAllBytes(finished);if(!JSON.readTree(report).path("plan").equals(JSON.readTree(manifest)))throw new IOException("IMMUTABLE_PLAN_MISMATCH");return JSON.readValue(report,Result.class);}
            if(main){
                var planned=new ArrayList<ExperimentBudget.Reservation>();
                for(int round=1;round<=rounds;round++)for(int i=0;i<dataset.cases().size();i++){
                    var pin=EvaluationSizing.cloud(sizes.get(i));var request=ModelProtocol.request(pin,dataset.cases().get(i).fixture().source().text());
                    String slot=String.format(Locale.ROOT,"anthropic-%02d-%d",i+1,round);
                    planned.add(new ExperimentBudget.Reservation(ledgerKey(phase,dataset.sha256(),slot),phase,sha(planSha+"\n"+request.body()),pin.reservedUsdPerAttempt()));
                }
                ledger.checkMainPlan(planned);
            }
            var trials=new ArrayList<TrialResult>();var rows=new ArrayList<ModelComparisonRunner.Row>();
            // Baseline is deterministic and separately recorded; no gold replay row is substituted.
            for(int i=0;i<dataset.cases().size();i++){
                var c=dataset.cases().get(i);var row=runner.dictionary(c);rows.add(row);ExperimentFiles.ensure(output.resolve(String.format(Locale.ROOT,"baseline-%02d.json",i+1)),ExperimentFiles.canonical(row));
            }
            for(int round=1;round<=rounds;round++)for(int i=0;i<dataset.cases().size();i++){
                var item=dataset.cases().get(i);var size=sizes.get(i);
                for(var provider:List.of(Provider.OLLAMA,Provider.ANTHROPIC)){
                    var pin=provider==Provider.ANTHROPIC?EvaluationSizing.cloud(size):EvaluationSizing.local(size,metadata,main?context:size.localContext());
                    var result=trial(output,planSha,phase,dataset.sha256(),item,i+1,round,pin,metadata);trials.add(result);rows.add(result.row());
                    if(Thread.currentThread().isInterrupted())throw new IOException("EXPERIMENT_INTERRUPTED");
                }
            }
            var result=new Result(plan,ledger.totals(),List.copyOf(trials),ComparisonMetrics.report(rows));
            ExperimentFiles.ensure(output.resolve("experiment-report.json"),JSON.writeValueAsBytes(result));return result;
        }
    }
    private TrialResult trial(Path output,String planSha,String phase,String datasetSha,ModelComparisonRunner.Case item,int ordinal,int round,Pin pin,LiveModelTransport.LocalModel metadata)throws IOException{
        String slot=String.format(Locale.ROOT,"%s-%02d-%d",pin.provider().name().toLowerCase(Locale.ROOT),ordinal,round);
        String ledgerKey=ledgerKey(phase,datasetSha,slot);
        var request=ModelProtocol.request(pin,item.fixture().source().text());String requestSha=sha(planSha+"\n"+request.body());
        var resultPath=output.resolve(slot+".result.json");var marker=output.resolve(slot+".started.json");
        if(Files.exists(resultPath,LinkOption.NOFOLLOW_LINKS)){
            return verifiedTrial(resultPath, slot, requestSha, phase, item.id(), round, pin.provider());
        }
        if(Files.exists(marker,LinkOption.NOFOLLOW_LINKS)){
            var prior=JSON.readTree(Files.readAllBytes(marker));if(!requestSha.equals(prior.path("requestSha256").asText()))throw new IOException("TRIAL_MARKER_MISMATCH");
            return unavailable(resultPath,slot,requestSha,phase,item,pin,round,Failure.UNCERTAIN);
        }
        // Reserve before issuing the request. A crash before local marker creation still leaves a global paid reservation.
        Failure admission = reserveTrial(pin, ledgerKey, phase, requestSha);
        if (admission != Failure.NONE) {
            return unavailable(resultPath, slot, requestSha, phase, item, pin, round, admission);
        }
        ExperimentFiles.write(marker,JSON.writeValueAsBytes(Map.of("requestSha256",requestSha,"provider",pin.provider(),"round",round,"reservedUsd",pin.reservedUsdPerAttempt())));
        var transport=new LiveModelTransport(pin,exchange,pin.provider()==Provider.ANTHROPIC?key:()->null);
        var budget=new Budget(1,(long)pin.maxInputTokens()+pin.outputTokens(),pin.reservedUsdPerAttempt());
        var row=runner.transportTrial(item,pin,budget,transport,round);var raw=transport.rawResponse();
        if(raw!=null)ExperimentFiles.write(output.resolve(slot+".response.json"),raw);
        LiveModelTransport.RunningModel running = null;
        if (pin.provider() == Provider.OLLAMA && transport.receipt() != null
                && Integer.valueOf(200).equals(transport.receipt().httpStatus())) {
            running = observedModel(metadata, pin);
            if (running == null || running.context() == null) {
                row = runner.failedOutcome(row, Failure.CONTEXT_LIMIT);
            }
        }
        var result=new TrialResult(slot,requestSha,phase,row,transport.receipt(),running);ExperimentFiles.write(resultPath,JSON.writeValueAsBytes(result));return result;
    }
    private static TrialResult verifiedTrial(Path path, String slot, String requestSha, String phase,
                                             String itemId, int round, Provider provider) throws IOException {
        var stored = JSON.readValue(Files.readAllBytes(path), TrialResult.class);
        if (!stored.key().equals(slot) || !stored.requestSha256().equals(requestSha)
                || !stored.phase().equals(phase) || !stored.row().id().equals(itemId)
                || stored.row().round() != round || !stored.row().method().equals(provider.name())) {
            throw new IOException("TRIAL_RESULT_MISMATCH");
        }
        return stored;
    }

    private LiveModelTransport.RunningModel observedModel(LiveModelTransport.LocalModel metadata, Pin pin) {
        try {
            return LiveModelTransport.inspectRunning(exchange, metadata, pin.context());
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return null;
        } catch (IOException | RuntimeException invalid) {
            return null;
        }
    }

    private Failure reserveTrial(Pin pin, String ledgerKey, String phase, String requestSha) throws IOException {
        if (pin.provider() != Provider.ANTHROPIC) {
            return Failure.NONE;
        }
        try {
            boolean reserved = ledger.reserve(ledgerKey, phase, requestSha, pin.reservedUsdPerAttempt());
            return reserved ? Failure.NONE : Failure.UNCERTAIN;
        } catch (IOException failure) {
            if ("EXPERIMENT_BUDGET_EXHAUSTED".equals(failure.getMessage())) {
                return Failure.BUDGET;
            }
            throw failure;
        }
    }

    private TrialResult unavailable(Path path,String slot,String hash,String phase,ModelComparisonRunner.Case item,Pin pin,int round,Failure reason)throws IOException {
        var result=new TrialResult(slot,hash,phase,runner.failedTrial(item,pin,round,reason),null,null);ExperimentFiles.write(path,JSON.writeValueAsBytes(result));return result;
    }
    private static String ledgerKey(String phase,String datasetSha,String slot){return phase.toLowerCase(Locale.ROOT)+"-"+datasetSha.substring(0,32)+"-"+slot;}
    private static String sha(String value){return ExperimentFiles.sha(value.getBytes(StandardCharsets.UTF_8));}
    static Map<String,String> sourceHashes(Path root)throws IOException {
        // Pin both evaluation code and actual versioned production contracts used by the pure bridge.
        var hashes=new TreeMap<String,String>();var prefixes=List.of("src/test/java/com/alexs/jobagent/evaluation/requirements/comparison","src/test/java/com/alexs/jobagent/evaluation/requirements/baseline","src/main/java/com/alexs/jobagent/evaluation/requirements","src/main/java/com/alexs/jobagent/skills/scoring","src/main/java/com/alexs/jobagent/skills/service/SkillScoreRefresh.java","src/main/resources/requirements/dictionary-b-v1.json","src/main/resources/skills/scoring-rules-v2.json","src/main/resources/extraction/schema-v4.json","src/main/resources/db/migration/V59__automatic_skills_exclusion.sql","src/test/resources/requirements/model-comparison-quotes-v2.json");
        for(String prefix:prefixes){var path=root.resolve(prefix);if(Files.isDirectory(path)){try(var files=Files.walk(path)){for(var file:files.filter(Files::isRegularFile).filter(f->f.toString().endsWith(".java")).toList())hashes.put(root.relativize(file).toString(),ExperimentFiles.sha(Files.readAllBytes(file)));}}else hashes.put(prefix,ExperimentFiles.sha(Files.readAllBytes(path)));}return Map.copyOf(hashes);
    }
}
