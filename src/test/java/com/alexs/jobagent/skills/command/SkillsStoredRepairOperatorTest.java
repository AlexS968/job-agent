package com.alexs.jobagent.skills.command;

import static org.junit.jupiter.api.Assertions.*;
import java.nio.file.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.json.JsonMapper;

class SkillsStoredRepairOperatorTest {
    @TempDir Path directory;
    private static final JsonMapper JSON=new JsonMapper();
    private static SkillsStoredRepairOperator.SourceDTO source(String id) {
        return new SkillsStoredRepairOperator.SourceDTO(id,"a".repeat(64),"1");
    }
    private static SkillsStoredRepairOperator.FreezeDTO freeze(List<SkillsStoredRepairOperator.SourceDTO> sources) {
        return new SkillsStoredRepairOperator.FreezeDTO("owner","alex-de",sources);
    }
    @Test void freezeRejectsInvalidScopeAndHistoryIdentityBeforeDatabaseAccess() {
        var valid=freeze(List.of(source("1")));
        assertDoesNotThrow(()->SkillsStoredRepairOperator.validate(valid));
        var invalid=new ArrayList<SkillsStoredRepairOperator.FreezeDTO>();
        invalid.add(null);
        for (String namespace:Arrays.asList(null,"","x".repeat(257))) {
            invalid.add(new SkillsStoredRepairOperator.FreezeDTO(namespace,"alex-de",valid.sources()));
        }
        for (String profile:Arrays.asList(null,"ALL")) {
            invalid.add(new SkillsStoredRepairOperator.FreezeDTO("owner",profile,valid.sources()));
        }
        invalid.add(freeze(null));invalid.add(freeze(List.of()));
        invalid.add(freeze(Arrays.asList((SkillsStoredRepairOperator.SourceDTO)null)));
        invalid.add(freeze(List.of(source("1"),source("1"))));
        invalid.add(freeze(java.util.stream.IntStream.rangeClosed(1,201).mapToObj(i->source(""+i)).toList()));
        for (String id:Arrays.asList(null,"0","-1","01","a","1١","9223372036854775808","99999999999999999999")) {
            invalid.add(freeze(List.of(source(id))));
            invalid.add(freeze(List.of(new SkillsStoredRepairOperator.SourceDTO("1","a".repeat(64),id))));
        }
        for (String revision:Arrays.asList(null,"a".repeat(63),"A".repeat(64),"z".repeat(64))) {
            invalid.add(freeze(List.of(new SkillsStoredRepairOperator.SourceDTO("1",revision,"1"))));
        }
        for (var input:invalid) {
            assertThrows(IllegalArgumentException.class,()->SkillsStoredRepairOperator.validate(input));
        }
        var maximum=freeze(List.of(source(Long.toString(Long.MAX_VALUE))));
        assertDoesNotThrow(()->SkillsStoredRepairOperator.validate(maximum));
    }
    @Test void commandRejectsCollectionMissingAndRepeatedOptions() {
        String[][] invalid={{"--mode=scheduled-batch"},{"--freeze=x","--report=y","--freeze=z"},
            {"--freeze=x"},{"--report=y"},{"--freeze="},{"--freeze"},{}};
        for (String[] args:invalid) {
            assertThrows(IllegalArgumentException.class,()->SkillsStoredRepairOperator.options(args));
        }
        var options=SkillsStoredRepairOperator.options(new String[]{"--freeze=x","--report=y","--budget-seconds=30"});
        assertEquals("x",options.get("--freeze"));assertEquals("30",options.get("--budget-seconds"));
    }
    private Path input(String content) throws Exception {
        Path path=directory.resolve(UUID.randomUUID()+".json");Files.writeString(path,content);return path;
    }
    private Path validInput() throws Exception {
        return input(JSON.writeValueAsString(freeze(List.of(source("1")))));
    }
    private Path report() { return directory.resolve(UUID.randomUUID()+".report.json"); }
    private static String[] args(Path freeze,Path report,String budget) {
        return new String[]{"--freeze="+freeze,"--report="+report,"--budget-seconds="+budget};
    }
    @Test void invalidBudgetAndMalformedFreezeProduceFailureReceiptsWithoutPrivateText() throws Exception {
        for (String budget:List.of("0","61","bad")) {
            Path result=report();String[] command=args(validInput(),result,budget);
            assertEquals(1,SkillsStoredRepairOperator.run(command,Map.of()));
            assertEquals("FAILED",JSON.readTree(Files.readString(result)).path("status").asString());
        }
        for (String content:List.of("synthetic-private-broken-json","{}","x".repeat(65537))) {
            Path result=report();String[] command=args(input(content),result,"30");
            assertEquals(1,SkillsStoredRepairOperator.run(command,Map.of()));
            String written=Files.readString(result);
            assertFalse(written.contains("synthetic-private"));
            assertTrue(JSON.readTree(written).path("committedWritesUnknown").asBoolean());
        }
    }
    @Test void missingConfigurationIsReportedAndTheFreezeBoundIsInclusive() throws Exception {
        String raw=JSON.writeValueAsString(freeze(List.of(source("1"))));
        Path exact=input(raw+" ".repeat(65536-raw.length()));
        for (Map<String,String> environment:List.of(Map.<String,String>of(),Map.of("DB_URL","jdbc:postgresql://127.0.0.1/synthetic"),
            Map.of("DB_URL","jdbc:postgresql://127.0.0.1/synthetic","DB_USER","synthetic"),Map.of("DB_URL"," "))) {
            Path result=report();String[] command=args(exact,result,"30");
            assertEquals(1,SkillsStoredRepairOperator.run(command,environment));
            assertEquals("MISSING_DATABASE_CONFIG",JSON.readTree(Files.readString(result)).path("reason").asString());
        }
    }
    @Test void existingReportsAndFreezeInputsAreNeverOverwritten() throws Exception {
        Path frozen=validInput();Path existing=report();Files.writeString(existing,"prior receipt");
        String[] command=args(frozen,existing,"30");
        assertEquals(1,SkillsStoredRepairOperator.run(command,Map.of()));
        assertEquals("prior receipt",Files.readString(existing));
        String original=Files.readString(frozen);String[] same=args(frozen,frozen,"30");
        assertEquals(1,SkillsStoredRepairOperator.run(same,Map.of()));assertEquals(original,Files.readString(frozen));
        assertEquals(1,SkillsStoredRepairOperator.run(new String[]{"--unknown=x"},Map.of()));
    }
    @Test void inaccessibleInputAndReportPathsCannotClaimSuccess() throws Exception {
        Path result=report();String[] missing=args(directory.resolve("missing.json"),result,"30");
        assertEquals(1,SkillsStoredRepairOperator.run(missing,Map.of()));
        assertEquals("FAILED",JSON.readTree(Files.readString(result)).path("status").asString());
        String[] badReport=args(validInput(),directory.resolve("absent/report.json"),"30");
        assertEquals(1,SkillsStoredRepairOperator.run(badReport,Map.of()));
    }
}
