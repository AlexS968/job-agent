package com.alexs.jobagent.evaluation.requirements.comparison;

import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.JSON;

/** Explicit preparation-only commands; ordinary discovery cannot cause inference or private reads. */
class ExperimentPreparationExecutionTest {
    @Test @EnabledIfSystemProperty(named="model.comparison.privateAnalysis",matches="true")
    void analyzePrivateLocally(){
        try {
            outsideCI();var input=ExperimentInputs.privateInput(env("MODEL_COMPARISON_PRIVATE_INPUT"),System.getenv("MODEL_COMPARISON_INPUT_SHA256"));
            var report=new PrivateEvaluationAnalysis().analyze(input);
            assertEquals(input.cases().size(), report.caseReports().size());
            var output = ExperimentFiles.privateDirectory(env("MODEL_COMPARISON_ANALYSIS_OUTPUT"));
            ExperimentFiles.write(output.resolve("private-analysis.json"), JSON.writeValueAsBytes(report));
        }catch(Exception invalid){throw new IllegalStateException("PRIVATE_ANALYSIS_FAILED");}
    }
    @Test @EnabledIfSystemProperty(named="model.comparison.preparationSmoke",matches="true")
    void liveSyntheticOnly(){
        try {
            outsideCI();Path root=Path.of(".").toAbsolutePath();var dataset=ExperimentInputs.synthetic(root);
            var ledger=new ExperimentBudget(env("MODEL_COMPARISON_LEDGER"));ledger.initializePrior(env("MODEL_COMPARISON_PRIOR_SMOKE"),"093df31f3fc68c6bb679510f31cb0407961ef36d1ca5bde09cbb41caa8c39c02");
            var exchange=LiveModelTransport.http();var metadata=LiveModelTransport.inspectLocal(exchange);
            if(!"bdbd181c33f2ed1b31c972991882db3cf4d192569092138a7d29e973cd9debe8".equals(metadata.digest()))throw new IllegalStateException("LOCAL_MODEL_DRIFT");
            var runner = new ExperimentRunner(ledger, exchange, LiveModelTransport::keychainKey);
            var report = runner.execute(root, env("MODEL_COMPARISON_EXPERIMENT_OUTPUT"), dataset, "PREPARATION", 1, metadata);
            assertEquals(4, report.trials().size());
            assertEquals(4L, report.trials().stream().map(ExperimentRunner.TrialResult::key).distinct().count());
        }catch(Exception invalid){throw new IllegalStateException("PREPARATION_SMOKE_FAILED");}
    }
    static Path env(String name){return Path.of(System.getenv(name));}
    static void outsideCI(){if(System.getenv("CI")!=null||System.getenv("GITHUB_ACTIONS")!=null)throw new IllegalStateException("EXPERIMENT_CI_FORBIDDEN");}
}
