package com.alexs.jobagent.evaluation.requirements.comparison;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;

/** Explicit owner-authorized live smoke, never automatically enabled by test discovery. */
class LiveModelSmokeExecutionTest {
    @Test
    @EnabledIfSystemProperty(named="model.comparison.liveSmoke",matches="true")
    void runOneSyntheticCase() {
        throw new IllegalStateException("LEGACY_SMOKE_RETIRED_USE_EXPERIMENT_LEDGER");
    }
}
