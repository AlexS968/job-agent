package com.alexs.jobagent.evaluation.requirements.comparison;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.JSON;
import static org.junit.jupiter.api.Assertions.*;

class PrivateGoldReplayTest {
    @TempDir Path temp;
    private static ObjectNode example() throws Exception {
        try (var stream = PrivateGoldReplayTest.class.getResourceAsStream("/requirements/private-gold-example-v1.json")) {
            return (ObjectNode) JSON.readTree(stream.readAllBytes());
        }
    }
    private static ObjectNode first(ObjectNode root) { return (ObjectNode) root.path("cases").get(0); }
    private static ObjectNode source(ObjectNode item) { return (ObjectNode) item.path("source"); }
    private static ObjectNode gold(ObjectNode item) { return (ObjectNode) item.path("gold"); }
    private static ObjectNode tree(ObjectNode item) { return (ObjectNode) gold(item).path("groups").get(0).path("tree"); }
    private static void setText(ObjectNode item, String text) {
        source(item).put("text", text).put("sha256", new SourceDTO("test", "v1", text).digest());
    }
    private static ObjectNode quote(String text, String q) {
        int start = text.indexOf(q); return JSON.createObjectNode().put("text", q).put("start", start).put("end", start + q.length());
    }
    private static PrivateGoldReplay.Dataset load(ObjectNode root) { return new PrivateGoldReplay().load(JSON.writeValueAsBytes(root), false); }
    private static PrivateGoldReplay.Result replay(ObjectNode root) { return new PrivateGoldReplay().replay(load(root)); }
    private static void invalid(ObjectNode root, String reason) {
        var error = assertThrows(PrivateGoldReplay.InvalidInput.class, () -> load(root));
        assertTrue(error.getMessage().contains(reason), error.getMessage()); assertNull(error.getCause());
    }
    @Test void completeExampleReplaysBothPathsUsingVerifiedOffsets() throws Exception {
        var root = example(); var item = first(root); String text = "😀\nRequirements:\nC++ required.";
        setText(item, text); var group = (ObjectNode) gold(item).path("groups").get(0);
        group.set("anchor", quote(text, "C++ required.")); var leaf = tree(item);
        leaf.set("quote", quote(text,"C++ required.")); leaf.set("section", quote(text,"Requirements:")); leaf.set("strengthEvidence", quote(text,"required"));
        var result = replay(root); assertEquals(1, result.aggregate().direct().usable()); assertEquals(1, result.aggregate().decoder().usable());
        assertEquals(SkillsReplay.Decision.EXCLUDE, result.direct().getFirst().visibility());
        assertEquals(SkillsReplay.Decision.EXCLUDE, result.decoder().getFirst().visibility()); assertTrue(result.reconciliation().isEmpty());
    }
    @Test void rejectsBadOffsetMissingAndOverlappingQuoteAndIncompleteHeading() throws Exception {
        var root = example(); ((ObjectNode) tree(first(root)).path("quote")).put("start", 1); invalid(root,"QUOTE_OFFSET");
        root = example(); ((ObjectNode) tree(first(root)).path("quote")).put("text", "private-canary-absent"); invalid(root,"QUOTE_ABSENT");
        root = example(); var item = first(root); setText(item, "Requirements:\nC++ required. aaa");
        var leaf = tree(item); leaf.set("strengthEvidence", quote(source(item).path("text").asText(), "aa")); invalid(root,"QUOTE_AMBIGUOUS");
        root = example(); item = first(root); tree(item).set("section", quote(source(item).path("text").asText(),"Requirements")); invalid(root,"HEADING_LINE");
        root = example(); item = first(root); String text = "Requirements: C++ required."; setText(item,text);
        ((ObjectNode) gold(item).path("groups").get(0)).set("anchor",quote(text,"C++ required.")); leaf=tree(item);
        leaf.set("quote",quote(text,"C++ required.")); leaf.putNull("section"); leaf.set("strengthEvidence",quote(text,"required")); invalid(root,"INLINE_HEADING");
        ((ObjectNode) gold(item).path("groups").get(0)).set("anchor",quote(text,text)); leaf.set("quote",quote(text,text)); assertEquals(SkillsReplay.Decision.EXCLUDE,replay(root).decoder().getFirst().visibility());
    }
    @Test void checksDatasetAndFrozenProfileBeforeReplayWithoutLeakingCanary() throws Exception {
        var root=example(); first(root).put("annotationStatus","DRAFT-PRIVATE-CANARY");
        var error=assertThrows(PrivateGoldReplay.InvalidInput.class,()->load(root)); assertFalse(error.toString().contains("PRIVATE-CANARY"));
        var missing=example(); gold(first(missing)).remove("skillsVerdict"); invalid(missing,"FIELDS");
        var mismatch=example(); first(mismatch).put("profileRevision","other"); invalid(mismatch,"PROFILE_REVISION");
        var duplicate=example(); duplicate.withArray("cases").add(first(duplicate).deepCopy()); invalid(duplicate,"DUPLICATE_ID");
        var digest=example(); source(first(digest)).put("sha256","bad"); invalid(digest,"DIGEST");
        var malformed=example(); ((ObjectNode) malformed.path("profile").path("v2Assessments").path("C++")).putNull("level"); invalid(malformed,"INTEGER");
        var alias=example(); ((ObjectNode) alias.path("profile").path("v2Assessments")).putObject("PRIVATE-CANARY").put("level",0); invalid(alias,"UNKNOWN_ALIAS");
        var correction=example(); first(correction).withArray("corrections").addObject().put("sourceReference","wrong").put("sourceRevision","synthetic-r1").put("alternative","C++").put("target",3).putNull("importance"); invalid(correction,"SOURCE_BINDING");
        var absent=example(); ((ObjectNode) absent.path("profile").path("v2Assessments")).remove("C++");
        var row=replay(absent).direct().getFirst(); assertEquals(SkillsReplay.Decision.KEEP,row.visibility()); assertTrue(row.mapping().unknownDependentKeep());
    }
    private static ObjectNode many() throws Exception {
        var root=example(); var original=first(root).deepCopy(); var rows=root.putArray("cases");
        for (int i=0;i<30;i++) {
            var item=original.deepCopy(); item.put("id","synthetic-"+i).put("cohort",i<20?"INITIAL_20":"ADDED_10");
            String heading=i<15?"Requirements:":"Anforderungen:"; String cue=i<15?"required":"erforderlich";
            String requirement="C++ "+cue+"."; String text=heading+"\n"+requirement+"\nSynthetic case "+i;
            source(item).put("reference","synthetic-source-"+i).put("revision","r-"+i).put("language",i<15?"EN":"DE"); setText(item,text);
            ((ObjectNode)gold(item).path("groups").get(0)).set("anchor",quote(text,requirement));
            var leaf=tree(item); leaf.set("quote",quote(text,requirement)); leaf.set("section",quote(text,heading)); leaf.set("strengthEvidence",quote(text,cue)); rows.add(item);
        }
        return root;
    }
    @Test void gatesBothPathsWithThirtyCasesAndIndependentOwnerLabels() throws Exception {
        var root=many(); var result=replay(root); assertTrue(result.aggregate().usableThresholdMet()); assertTrue(result.aggregate().readyWithoutReconciliation());
        assertEquals(30,result.aggregate().direct().goldExcludes()); // Synthetic labels intentionally differ from the actual corpus.
        gold(first(root)).put("skillsVerdict","KEEP"); result=replay(root); assertTrue(result.aggregate().usableThresholdMet()); assertFalse(result.aggregate().readyWithoutReconciliation()); assertEquals(1,result.aggregate().decoder().falseExclusions());
        var partial=first(root); gold(partial).put("completeness","PARTIAL"); tree(partial).put("complete",false);
        result=replay(root); assertTrue(result.aggregate().usableThresholdMet()); assertEquals(29,result.aggregate().decoder().usable()); assertFalse(result.aggregate().readyWithoutReconciliation());
        partial=(ObjectNode)root.path("cases").get(1); gold(partial).put("completeness","PARTIAL"); tree(partial).put("complete",false);
        result=replay(root); assertFalse(result.aggregate().usableThresholdMet()); assertEquals(28,result.aggregate().direct().usable()); assertEquals(28,result.aggregate().decoder().usable());
    }
    @Test void preservesExplicitCorrectionClearingAndPrivateCohorts() throws Exception {
        var root=example(); var item=first(root); var edits=item.putArray("corrections");
        edits.addObject().put("sourceReference","synthetic-source-01").put("sourceRevision","synthetic-r1").put("alternative","C++").put("importance","PREFERRED").putNull("target");
        assertEquals(SkillsReplay.Decision.KEEP,replay(root).direct().getFirst().visibility());
        edits.addObject().put("sourceReference","synthetic-source-01").put("sourceRevision","synthetic-r1").put("alternative","C++").putNull("importance").put("target",3);
        assertEquals(SkillsReplay.Decision.EXCLUDE,replay(root).decoder().getFirst().visibility());
        var syntheticPrivate=many(); syntheticPrivate.put("scope","PRIVATE");
        for (var c:syntheticPrivate.path("cases")) source((ObjectNode)c).put("provenance","PRIVATE");
        assertEquals(30,new PrivateGoldReplay().load(JSON.writeValueAsBytes(syntheticPrivate),true).cases().size());
        source(first(syntheticPrivate)).put("language","DE");
        var error=assertThrows(PrivateGoldReplay.InvalidInput.class,()->new PrivateGoldReplay().load(JSON.writeValueAsBytes(syntheticPrivate),true));
        assertTrue(error.getMessage().contains("LANGUAGE_COUNT"));
    }
    @Test void reconcilesSharedInterpretationErrorsEvenWhenVisibilityAgrees() throws Exception {
        var root=example(); tree(first(root)).put("strength","PREFERRED");
        var result=replay(root); assertEquals(SkillsReplay.Decision.EXCLUDE,result.direct().getFirst().visibility());
        assertEquals(result.direct().getFirst().visibility(),result.decoder().getFirst().visibility());
        assertEquals(1,result.aggregate().direct().annotationInterpretationMismatches());
        assertEquals(1,result.aggregate().decoder().annotationInterpretationMismatches());
        assertEquals(1,result.aggregate().reconciliationRequired());
        assertTrue(result.reconciliation().stream().anyMatch(d->d.reason().equals("DIRECT_ANNOTATION_INTERPRETATION")));
        assertTrue(result.reconciliation().stream().anyMatch(d->d.reason().equals("DECODER_ANNOTATION_INTERPRETATION")));
    }
    @Test void preservesPrivateSeparationCreateOnlyAndNoPublicCaseData() throws Exception {
        var root=example(); var input=temp.resolve("example.json"); Files.write(input,JSON.writeValueAsBytes(root));
        var output=Files.createDirectory(temp.resolve("output"),PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
        PrivateGoldReplay.execute(input,output,false); var aggregate=Files.readString(output.resolve("aggregate.json"));
        assertFalse(aggregate.contains("synthetic-01")); assertFalse(aggregate.contains("C++ required"));
        assertEquals(PosixFilePermissions.fromString("rw-------"),Files.getPosixFilePermissions(output.resolve("private-replay.json")));
        assertTrue(Files.readString(output.resolve("private-replay.json")).contains("synthetic-01"));
        assertThrows(PrivateGoldReplay.InvalidInput.class,()->PrivateGoldReplay.execute(input,output,false));
        assertThrows(PrivateGoldReplay.InvalidInput.class,()->PrivateGoldReplay.execute(Path.of("src/test/resources/requirements/private-gold-example-v1.json").toAbsolutePath(),output,false));
    }
}
