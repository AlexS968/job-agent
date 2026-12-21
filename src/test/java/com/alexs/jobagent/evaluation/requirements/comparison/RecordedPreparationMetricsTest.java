package com.alexs.jobagent.evaluation.requirements.comparison;

import java.nio.file.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.JSON;

/** Recompute additive raw semantic strength counters from immutable synthetic trial receipts, without inference. */
class RecordedPreparationMetricsTest {
    @Test @EnabledIfSystemProperty(named="model.comparison.recordedPreparation",matches="true")
    void replayRecordedSynthetic()throws Exception {
        var root=Path.of(".").toAbsolutePath();var dataset=ExperimentInputs.synthetic(root);var runner=new ModelComparisonRunner();
        Path input=ExperimentFiles.privateDirectory(Path.of(System.getenv("MODEL_COMPARISON_RECORDED_PREPARATION")));
        var report=JSON.readValue(Files.readAllBytes(input.resolve("experiment-report.json")),ExperimentRunner.Result.class);
        if(!report.plan().phase().equals("PREPARATION")||!report.plan().datasetSha256().equals(dataset.sha256()))throw new IllegalStateException("RECORDED_SYNTHETIC_IDENTITY");
        var rows=new ArrayList<ModelComparisonRunner.Row>();for(var item:dataset.cases())rows.add(runner.dictionary(item));
        for(var result:report.trials()){
            var row=result.row();var item=dataset.cases().stream().filter(c->c.id().equals(row.id())).findFirst().orElseThrow();
            var updated=runner.evaluateTrial(item,row.transport());
            if(row.outcome().equals("CONTEXT_LIMIT"))updated=runner.failedOutcome(updated,ModelProtocol.Failure.CONTEXT_LIMIT);
            if(!updated.outcome().equals(row.outcome())||updated.visibility()!=row.visibility()||!updated.javaCounts().equals(row.javaCounts()))throw new IllegalStateException("RECORDED_RESULT_CHANGED");
            rows.add(updated);
        }
        ExperimentFiles.write(input.resolve("additive-semantic-metrics.json"),JSON.writeValueAsBytes(Map.of("sourceReportSha256",ExperimentFiles.sha(Files.readAllBytes(input.resolve("experiment-report.json"))),"metrics",ComparisonMetrics.report(rows))));
    }
}
