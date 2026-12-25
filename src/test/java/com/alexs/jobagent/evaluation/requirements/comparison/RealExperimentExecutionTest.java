package com.alexs.jobagent.evaluation.requirements.comparison;

import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import static com.alexs.jobagent.evaluation.requirements.comparison.ExperimentPreparationExecutionTest.*;

/** Future entry point. The owner must explicitly approve the frozen pair, reconciliation and transfer. */
class RealExperimentExecutionTest {
    @Test @EnabledIfSystemProperty(named="model.comparison.realExperiment",matches="true")
    void runApprovedPrivateExperiment(){
        try {
            outsideCI();var dataset=ExperimentInputs.privateInput(env("MODEL_COMPARISON_PRIVATE_INPUT"),System.getenv("MODEL_COMPARISON_INPUT_SHA256"));
            ExperimentInputs.ownerGate(dataset,env("MODEL_COMPARISON_OWNER_RECONCILIATION"),System.getenv("MODEL_COMPARISON_OWNER_RECONCILIATION_SHA256"));
            var ledger=new ExperimentBudget(env("MODEL_COMPARISON_LEDGER"));var exchange=LiveModelTransport.http();var metadata=LiveModelTransport.inspectLocal(exchange);
            if(!"bdbd181c33f2ed1b31c972991882db3cf4d192569092138a7d29e973cd9debe8".equals(metadata.digest()))throw new IllegalStateException("LOCAL_MODEL_DRIFT");
            var runner = new ExperimentRunner(ledger, exchange, LiveModelTransport::keychainKey);
            var report = runner.execute(Path.of(".").toAbsolutePath(), env("MODEL_COMPARISON_EXPERIMENT_OUTPUT"),
                dataset, "MAIN", 3, metadata);
            assertEquals(180, report.trials().size());
            assertEquals(180L, report.trials().stream().map(ExperimentRunner.TrialResult::key).distinct().count());
        }catch(Exception invalid){throw new IllegalStateException("REAL_EXPERIMENT_EXECUTION_FAILED");}
    }
}
