package com.alexs.jobagent.skills.command;

import static org.junit.jupiter.api.Assertions.*;
import java.util.List;
import org.junit.jupiter.api.Test;

class SkillsStoredRepairOperatorTest {
    private static SkillsStoredRepairOperator.SourceDTO source(String id) {
        return new SkillsStoredRepairOperator.SourceDTO(id,"a".repeat(64),"1");
    }
    @Test void freezeRejectsUnboundedOrAmbiguousScopeAndIdentities() {
        assertDoesNotThrow(()->SkillsStoredRepairOperator.validate(new SkillsStoredRepairOperator.FreezeDTO("owner","alex-de",List.of(source("1")))));
        for (String id:new String[]{"0","-1","01","9223372036854775808"}) {
            assertThrows(IllegalArgumentException.class,()->SkillsStoredRepairOperator.validate(
                new SkillsStoredRepairOperator.FreezeDTO("owner","alex-de",List.of(source(id)))));
        }
        assertThrows(IllegalArgumentException.class,()->SkillsStoredRepairOperator.validate(
            new SkillsStoredRepairOperator.FreezeDTO("owner","alex-de",List.of(source("1"),source("1")))));
        assertThrows(IllegalArgumentException.class,()->SkillsStoredRepairOperator.validate(
            new SkillsStoredRepairOperator.FreezeDTO("owner","ALL",List.of(source("1")))));
        assertThrows(IllegalArgumentException.class,()->SkillsStoredRepairOperator.validate(
            new SkillsStoredRepairOperator.FreezeDTO("owner","alex-de",java.util.stream.IntStream.rangeClosed(1,201).mapToObj(i->source(""+i)).toList())));
    }
    @Test void commandRejectsBatchOrCollectionFlagsAndDuplicates() {
        for (String[] args:new String[][]{{"--mode=scheduled-batch"},{"--freeze=x","--report=y","--freeze=z"},{"--freeze=x"}}) {
            assertThrows(IllegalArgumentException.class,()->SkillsStoredRepairOperator.options(args));
        }
    }
}
