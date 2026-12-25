package com.alexs.jobagent.evaluation.requirements.comparison;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.fail;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;

/** Reject even an explicit attempt to use the retired, pre-ledger entry point. */
class LiveModelSmokeExecutionTest {
    @Test
    @EnabledIfSystemProperty(named="model.comparison.liveSmoke",matches="true")
    void runOneSyntheticCase() {
        fail("LEGACY_SMOKE_RETIRED_USE_EXPERIMENT_LEDGER");
    }
}
