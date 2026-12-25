package com.alexs.jobagent.evaluation.requirements.comparison;

import java.nio.file.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.JSON;

/** Explicit offline private diagnostic and replay; never invokes either provider. */
class FinalReviewExecutionTest {
    @Test @EnabledIfSystemProperty(named="model.comparison.finalReviewPrivate",matches="true")
    void replayOriginalAndCorrected() {
        try {
            ExperimentPreparationExecutionTest.outsideCI();
            Path input=Path.of(System.getenv("MODEL_COMPARISON_PRIVATE_ROOT"));
            var old=ExperimentInputs.privateInput(input.resolve("private-gold-replay-v1.private.json"),System.getenv("MODEL_COMPARISON_ORIGINAL_SHA256"));
            var corrected=ExperimentInputs.privateInput(input.resolve("private-gold-replay-v2.private.json"),System.getenv("MODEL_COMPARISON_CORRECTED_SHA256"));
            for(int i=0;i<old.cases().size();i++)if(!old.cases().get(i).id().equals(corrected.cases().get(i).id())||old.cases().get(i).gold()!=corrected.cases().get(i).gold())throw new IllegalStateException("OWNER_LABEL_CHANGED");
            Path output=ExperimentFiles.privateDirectory(Path.of(System.getenv("MODEL_COMPARISON_FINAL_REVIEW_OUTPUT")));
            var source=JSON.readTree(Files.readAllBytes(input.resolve("sources.private.json")));
            var extension=JSON.readTree(Files.readAllBytes(input.resolve("extension-sources-v2.private.json")));
            var fidelity=new SourceFidelityDiagnostics().inspect(source,extension,old,corrected);
            var prior=new PrivateGoldReplay().replay(old);var next=new PrivateGoldReplay().replay(corrected);
            var oldAnalysis=new PrivateEvaluationAnalysis().analyze(old);var newAnalysis=new PrivateEvaluationAnalysis().analyze(corrected);
            var budget=new ExperimentBudget(input.resolve("experiment-budget-v1")).totals();
            assertEquals(old.cases().size(), fidelity.cases().size());
            assertEquals(old.cases().size(), prior.aggregate().cases());
            assertEquals(corrected.cases().size(), next.aggregate().cases());
            ExperimentFiles.write(output.resolve("source-fidelity.json"),JSON.writeValueAsBytes(fidelity));
            ExperimentFiles.write(output.resolve("original-replay.json"),JSON.writeValueAsBytes(Map.of("inputSha256",old.sha256(),"result",prior)));
            ExperimentFiles.write(output.resolve("corrected-replay.json"),JSON.writeValueAsBytes(Map.of("inputSha256",corrected.sha256(),"result",next)));
            ExperimentFiles.write(output.resolve("original-analysis.json"),JSON.writeValueAsBytes(oldAnalysis));
            ExperimentFiles.write(output.resolve("corrected-analysis.json"),JSON.writeValueAsBytes(newAnalysis));
            ExperimentFiles.write(output.resolve("gate.json"),JSON.writeValueAsBytes(Map.of("originalInputSha256",old.sha256(),"correctedInputSha256",corrected.sha256(),"promptVersion",ModelProtocol.PROMPT_VERSION,"promptSha256",ExperimentFiles.sha(ModelProtocol.PROMPT.getBytes(java.nio.charset.StandardCharsets.UTF_8)),"schemaSha256",ExperimentFiles.sha(ModelProtocol.SCHEMA_TEXT.getBytes(java.nio.charset.StandardCharsets.UTF_8)),"currentLedger",budget,"correctedMainReservation",newAnalysis.ninetyReservation(),"originalAggregate",prior.aggregate(),"correctedAggregate",next.aggregate())));
        } catch(Exception failure){throw new IllegalStateException("FINAL_REVIEW_PRIVATE_FAILED");}
    }
}
