package com.alexs.jobagent.evaluation.requirements;

import com.alexs.jobagent.evaluation.requirements.dto.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.*;
import com.alexs.jobagent.evaluation.requirements.service.*;
import java.util.List;
import java.util.Map;

final class ContractFixtures {
    static SourceDTO source(String text) { return new SourceDTO("synthetic-public-source", "revision-1", text); }
    static QuoteDTO quote(String source, String text) { int start = source.indexOf(text); return new QuoteDTO(start, start + text.length(), text); }
    static LeafDTO leaf(SourceDTO source, String name) {
        return new LeafDTO(Kind.TECHNOLOGY, name, quote(source.text(), source.text()), null, null, List.of(), true);
    }
    static RequirementDocumentDTO doc(SourceDTO source, NodeDTO... nodes) {
        return new RequirementDocumentDTO(RequirementsPolicy.SCHEMA, "synthetic-extractor-v1", source.sourceItem(), source.revision(), source.digest(), Status.COMPLETE, List.of(nodes));
    }
    static SkillDictionary dictionary() { return ProposedSkillDictionary.create(); }
    static InventoryDTO inventory(SkillDictionary dictionary, String name, Level level) {
        return new InventoryDTO("inventory-1", Map.of(dictionary.resolve(name).orElseThrow(), CapabilityDTO.level(level)));
    }
    static MatchResultDTO match(RequirementDocumentDTO document, SourceDTO source, InventoryDTO inventory) {
        return new RequirementMatcher(dictionary(), RequirementsPolicy.proposed()).match(document, source, inventory);
    }
}
