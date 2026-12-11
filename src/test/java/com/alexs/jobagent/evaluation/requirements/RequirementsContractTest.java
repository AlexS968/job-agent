package com.alexs.jobagent.evaluation.requirements;

import static org.junit.jupiter.api.Assertions.*;
import static com.alexs.jobagent.evaluation.requirements.ContractFixtures.*;
import com.alexs.jobagent.evaluation.requirements.dto.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.*;
import com.alexs.jobagent.evaluation.requirements.service.*;
import java.util.*;
import org.junit.jupiter.api.Test;

import com.alexs.jobagent.evaluation.requirements.exception.RequirementValidationException;
import tools.jackson.databind.json.JsonMapper;

class RequirementsContractTest {
    private final RequirementContractValidator validator = new RequirementContractValidator();
    private final JsonMapper json = new JsonMapper();
    @Test void strictRoundTripAndSchemaResourceRemainSeparateFromV3() throws Exception {
        var source = source("Java required"); var document = doc(source, leaf(source, "Java"));
        assertEquals(document, validator.parse(json.writeValueAsString(document), source));
        try (var schema = getClass().getResourceAsStream("/extraction/schema-v4.json")) {
            var tree = json.readTree(Objects.requireNonNull(schema));
            assertFalse(tree.path("additionalProperties").asBoolean());
            assertEquals(64, tree.path("properties").path("groups").path("maxItems").asInt());
            assertFalse(tree.path("$defs").path("leaf").path("additionalProperties").asBoolean());
        }
        assertNotNull(getClass().getResource("/extraction/schema-v3.json"));
    }
    @Test void extraMissingDuplicateTrailingAndInvalidEnumInputsAreRejected() {
        var source = source("Java"); String valid = json.writeValueAsString(doc(source, leaf(source, "Java")));
        for (String invalid : List.of(valid.replaceFirst("\\{", "{\"extra\":1,"), valid + " {}",
                valid.replace("\"COMPLETE\"", "\"INVENTED\""), valid.replace("\"schemaVersion\":", "\"schemaVersion\":\"schema-v4\",\"schemaVersion\":"),
                valid.replace("\"complete\":true", "\"complete\":1"), valid.replace("\"sourceItem\"", "\"unexpectedSource\""))) {
            assertThrows(RequirementValidationException.class, () -> validator.parse(invalid, source));
        }
    }
    @Test void sourceRevisionDigestAndOriginalUnicodeQuoteAreStrictlyBound() {
        var source = source("Cafe\u0301 Java");
        var good = leaf(source, "Java"); assertEquals(doc(source, good), validator.validate(doc(source, good), source));
        var changed = new SourceDTO(source.sourceItem(), "revision-2", source.text());
        var document = doc(source, good);
        assertThrows(RequirementValidationException.class, () -> validator.validate(document, changed));
        var nfcQuote = new LeafDTO(Kind.TECHNOLOGY, "Java", new QuoteDTO(0, source.text().length(), "Café Java"), null, null, List.of(), true);
        var bad = doc(source, nfcQuote);
        assertThrows(RequirementValidationException.class, () -> validator.validate(bad, source));
    }
    @Test void nameConstraintAndStrengthQuotesCannotPointElsewhere() {
        var source = source("Java. Five years elsewhere");
        var evidence = quote(source.text(), "Java"); var elsewhere = quote(source.text(), "Five years");
        for (var leaf : List.of(new LeafDTO(Kind.TECHNOLOGY, "Kotlin", evidence, null, null, List.of(), true),
                new LeafDTO(Kind.TECHNOLOGY, "Java", evidence, null, elsewhere, List.of(), true),
                new LeafDTO(Kind.TECHNOLOGY, "Java", evidence, null, null, List.of(new ConstraintDTO(ConstraintKind.YEARS, elsewhere)), true))) {
            var document = doc(source, leaf);
            assertThrows(RequirementValidationException.class, () -> validator.validate(document, source));
        }
    }
    @Test void validAndOverFlatOrAndInvalidNestingAreDistinguished() {
        var source = source("Java Go"); var java = leaf(source, "Java"); var go = leaf(source, "Go");
        var or = new GroupDTO(Operator.OR, List.of(java, go), true);
        assertNotNull(validator.validate(doc(source, new GroupDTO(Operator.AND, List.of(java, or), true)), source));
        for (var node : List.of(new GroupDTO(Operator.OR, List.of(), true),
                new GroupDTO(Operator.OR, List.of(or, java), true), new GroupDTO(Operator.AND, List.of(new GroupDTO(Operator.AND, List.of(java), true)), true),
                new GroupDTO(Operator.OR, Collections.nCopies(17, java), true))) {
            var document = doc(source, node);
            assertThrows(RequirementValidationException.class, () -> validator.validate(document, source));
        }
    }
    @Test void partialGroupsCannotBeAdvertisedAsCompleteAndMissingTextIsNotZeroRequirements() {
        var source = source("Java"); var partial = new GroupDTO(Operator.OR, List.of(leaf(source, "Java")), false);
        var invalid = doc(source, partial);
        assertThrows(RequirementValidationException.class, () -> validator.validate(invalid, source));
        var incomplete = new RequirementDocumentDTO(RequirementsPolicy.SCHEMA,"synthetic-v1",source.sourceItem(),source.revision(),source.digest(),Status.PARTIAL,List.of(partial));
        assertNotNull(validator.validate(incomplete, source));
        assertThrows(RequirementValidationException.class, () -> validator.validate(doc(source), source));
        var empty = source(null); var scanned = new DictionaryRequirementScanner(dictionary()).scan(empty);
        assertEquals(Status.NO_SOURCE_TEXT, scanned.status()); assertTrue(scanned.groups().isEmpty());
    }
    @Test void outputUtf8AndNodeBoundsAreRealNotJustCharacterBounds() {
        var source = source("Java");
        String overBytes = "é".repeat(RequirementsPolicy.MAX_OUTPUT_BYTES / 2 + 1);
        assertThrows(RequirementValidationException.class, () -> validator.parse(overBytes, source));
        var tooMany = new RequirementDocumentDTO(RequirementsPolicy.SCHEMA,"synthetic-v1",source.sourceItem(),source.revision(),source.digest(),Status.COMPLETE,
                Collections.nCopies(65, leaf(source,"Java")));
        assertThrows(RequirementValidationException.class, () -> validator.validate(tooMany, source));
    }
    @Test void dtoCollectionsAreDefensivelyCopied() {
        var source = source("Java"); var children = new ArrayList<NodeDTO>(); children.add(leaf(source,"Java"));
        var group = new GroupDTO(Operator.AND, children, true); children.clear();
        assertEquals(1, group.children().size());
        assertThrows(UnsupportedOperationException.class, () -> group.children().clear());
    }
    @Test void directDtosCannotBypassTheUtf8OutputBoundOrInvalidSourceMetadata() {
        var source=source("Java "+"x".repeat(1800));var leaf=leaf(source,"Java");
        var group=new GroupDTO(Operator.OR,Collections.nCopies(8,leaf),true);
        var document=new RequirementDocumentDTO(RequirementsPolicy.SCHEMA,"synthetic-v1",source.sourceItem(),source.revision(),source.digest(),Status.COMPLETE,Collections.nCopies(64,group));
        var failure=assertThrows(RequirementValidationException.class,()->validator.validate(document,source));
        assertEquals("OUTPUT_TOO_LARGE",failure.getMessage());
        var scanner=new DictionaryRequirementScanner(dictionary());
        var bad=new SourceDTO("", "revision-1", null);
        assertThrows(RequirementValidationException.class,()->scanner.scan(bad));
    }

    @Test void quotesCannotPromoteEmbeddedOrDifferentTechnologyNames() {
        for (String text : List.of("JavaScript","C++","Java_identifier","Java\u0301")) {
            var source=source(text);var name=text.startsWith("C")?"C":"Java";
            var document=doc(source,leaf(source,name));
            assertThrows(RequirementValidationException.class,()->validator.validate(document,source));
        }
    }

    @Test void oversizeRefusalDoesNotInventADigestOrHashAnUnacceptedInput() {
        var source=source("Java ".repeat(20001));
        var result=new DictionaryRequirementScanner(dictionary()).scan(source);
        assertEquals(Status.OVERSIZE,result.status());assertNull(result.sourceDigest());
        assertEquals(result,validator.parse(json.writeValueAsString(result),source));
        var matching=match(result,source,new InventoryDTO("inventory-1",Map.of()));
        assertNull(matching.sourceDigest());assertTrue(matching.groups().isEmpty());assertTrue(matching.additionalRequirementsUnknown());
    }

}
