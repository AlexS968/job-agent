package com.alexs.jobagent.evaluation.requirements.comparison;

import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;

/** Explicit future owner-authorized entry point, skipped in normal test discovery. */
class PrivateGoldReplayExecutionTest {
    @Test
    @EnabledIfSystemProperty(named = "model.comparison.privateReplay", matches = "true")
    void replayPrivateDataset() {
        // Environment paths avoid exposing private filenames in the Maven command or system properties.
        try {
            var summary = PrivateGoldReplay.execute(Path.of(System.getenv("MODEL_COMPARISON_PRIVATE_INPUT")),
                Path.of(System.getenv("MODEL_COMPARISON_PRIVATE_OUTPUT")), true);
            assertEquals(30, summary.cases());
            assertEquals(summary.cases(), summary.languages().values().stream().mapToLong(Long::longValue).sum());
        } catch (PrivateGoldReplay.InvalidInput invalid) { throw invalid; }
        catch (RuntimeException invalid) { throw new PrivateGoldReplay.InvalidInput(0, "execution", "IO_OR_CONFIGURATION"); }
    }
}
