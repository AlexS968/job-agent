package com.alexs.jobagent.evaluation.requirements.baseline;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import java.nio.file.*;
import tools.jackson.databind.json.JsonMapper;

/** Opt-in measurement, not an accuracy threshold or a silently repeated CI quality gate. */
class DictionarySyntheticBaselineTest {
    @Test void writeOneExplicitlyRequestedMeasurement() throws Exception {
        String output=System.getProperty("requirements.baseline.output");
        Assumptions.assumeTrue(output!=null,"Use the documented explicit offline measurement invocation");
        String base=System.getProperty("requirements.baseline.base");assertNotNull(base);assertTrue(base.matches("[0-9a-f]{40}"));
        var result=new DictionaryBaselineHarness().run(Path.of(""),base);
        Path target=Path.of(output);Files.createDirectories(target.toAbsolutePath().getParent());
        Files.writeString(target,new JsonMapper().writerWithDefaultPrettyPrinter().writeValueAsString(result)+"\n");
        assertEquals(0,result.get("pipelineExecutionErrors"),"Measurement includes pipeline execution errors; inspect retained output");
        assertEquals(0,result.get("annotatedInputExecutionErrors"),"Measurement includes annotated-input execution errors; inspect retained output");
        assertEquals(32,result.get("cases"));
    }
}
