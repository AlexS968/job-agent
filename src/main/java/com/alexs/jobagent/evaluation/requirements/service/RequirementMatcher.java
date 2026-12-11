package com.alexs.jobagent.evaluation.requirements.service;

import com.alexs.jobagent.evaluation.requirements.dto.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.*;
import java.util.*;

/** No I/O. Matching is derived again for each supplied inventory/dictionary/policy revision. */
public final class RequirementMatcher {
    private static final List<Outcome> OR_ORDER = List.of(Outcome.GAP, Outcome.RELATED_ONLY, Outcome.NOT_ASSESSED, Outcome.COVERED);
    private static final List<Outcome> AND_ORDER = List.of(Outcome.GAP, Outcome.NOT_ASSESSED, Outcome.RELATED_ONLY, Outcome.COVERED);
    private final SkillDictionary dictionary;
    private final RequirementsPolicy policy;
    private final RequirementLexicons lexicons;
    public RequirementMatcher(SkillDictionary dictionary, RequirementsPolicy policy) {
        this.dictionary = Objects.requireNonNull(dictionary); this.policy = Objects.requireNonNull(policy);
        this.lexicons = new RequirementLexicons(dictionary);
    }
    public static Outcome combine(Operator operator, Outcome left, Outcome right) {
        Objects.requireNonNull(operator); Objects.requireNonNull(left); Objects.requireNonNull(right);
        var order = operator == Operator.OR ? OR_ORDER : AND_ORDER;
        int a = order.indexOf(left), b = order.indexOf(right);
        return order.get(operator == Operator.OR ? Math.max(a, b) : Math.min(a, b));
    }
    public MatchResultDTO match(RequirementDocumentDTO document, SourceDTO source, InventoryDTO inventory) {
        new RequirementContractValidator().validate(document, source);
        var results = document.groups().stream().map(n -> matchNode(n, source, inventory)).toList();
        var summary = new EnumMap<Strength, Map<Outcome, Integer>>(Strength.class);
        for (Strength strength : Strength.values()) {
            var counts = new EnumMap<Outcome, Integer>(Outcome.class);
            for (Outcome outcome : Outcome.values()) counts.put(outcome, 0);
            summary.put(strength, counts);
        }
        for (var result : results) if (!result.displayOnly()) summary.get(result.strength()).merge(result.outcome(), 1, Integer::sum);
        int incomplete = (int) results.stream().filter(GroupResultDTO::incomplete).count();
        return new MatchResultDTO(document.sourceDigest(), document.extractionVersion(), inventory.revision(), dictionary.version(), RequirementLexicons.STRENGTH_VERSION,
                RequirementLexicons.CONSTRAINT_VERSION, policy.version(), results, summary, incomplete,
                document.status() != Status.COMPLETE || incomplete > 0, document.status());
    }
    private GroupResultDTO matchNode(NodeDTO node, SourceDTO source, InventoryDTO inventory) {
        if (node instanceof LeafDTO leaf) return matchLeaf(leaf, source, inventory);
        var group = (GroupDTO) node;
        var children = group.children().stream().map(n -> matchNode(n, source, inventory)).toList();
        var eligible = children.stream().filter(c -> !c.displayOnly()).toList();
        var strengths = eligible.stream().map(GroupResultDTO::strength).distinct().toList();
        Strength strength = strengths.size() == 1 ? strengths.getFirst() : Strength.UNKNOWN;
        boolean incomplete = !RequirementContractValidator.complete(group);
        if (eligible.isEmpty()) return result(group, strength, null, true, incomplete, children, "DISPLAY_ONLY", null);
        if (incomplete) return result(group, strength, Outcome.NOT_ASSESSED, false, true, children, "INCOMPLETE_GROUP", null);
        if (group.operator() == Operator.OR && eligible.size() != children.size()) {
            return result(group, strength, Outcome.NOT_ASSESSED, false, false, children, "MIXED_DISPLAY_ONLY_ALTERNATIVES", null);
        }
        Outcome outcome = eligible.getFirst().outcome();
        for (int i = 1; i < eligible.size(); i++) outcome = combine(group.operator(), outcome, eligible.get(i).outcome());
        return result(group, strength, outcome, false, false, children, "GROUP_" + group.operator().name(), null);
    }
    private GroupResultDTO matchLeaf(LeafDTO leaf, SourceDTO source, InventoryDTO inventory) {
        var strength = lexicons.strength(leaf, source);
        if (lexicons.sourceMention(leaf, source)) return result(leaf, Strength.UNKNOWN, null, true, !leaf.complete(), List.of(), "SOURCE_MENTION", null);
        if (strength.negated()) return result(leaf, strength.strength(), Outcome.NOT_ASSESSED, true, !leaf.complete(), List.of(), "NEGATED_REQUIREMENT", null);
        var known = dictionary.resolve(leaf.name());
        if (known.isPresent()) {
            var prior = new HashSet<>(dictionary.predecessors(known.get())); prior.retainAll(inventory.skills().keySet());
            if (!inventory.confirmedRemaps().getOrDefault(known.get(), Set.of()).containsAll(prior)) {
                return withLineage(leafResult(leaf, strength.strength(), Outcome.NOT_ASSESSED, "INVENTORY_REMAP_REQUIRED", null), dictionary.lineageFor(known.get()));
            }
        } else {
            var old = dictionary.historicalAliases(leaf.name());
            if (!old.isEmpty()) {
                var lineage = old.stream().flatMap(id -> dictionary.lineageFor(id).stream()).distinct().toList();
                return withLineage(leafResult(leaf, strength.strength(), Outcome.NOT_ASSESSED, "PUBLIC_ALIAS_REMAP_REQUIRED", null), lineage);
            }
        }
        if (known.isPresent() && dictionary.definition(known.get()).kind() != leaf.kind()) {
            return leafResult(leaf, strength.strength(), Outcome.NOT_ASSESSED, "DICTIONARY_KIND_MISMATCH", null);
        }
        if (policy.displayOnly().contains(leaf.kind())) return result(leaf, strength.strength(), null, true, !leaf.complete(), List.of(), "DISPLAY_ONLY", null);
        if (!leaf.complete()) return leafResult(leaf, strength.strength(), Outcome.NOT_ASSESSED, "INCOMPLETE_REQUIREMENT", null);
        if (leaf.kind() == Kind.UNKNOWN || leaf.kind() == Kind.EXPERIENCE) return leafResult(leaf, strength.strength(), Outcome.NOT_ASSESSED, "UNMAPPED_REQUIREMENT", null);
        var resolved = dictionary.resolve(leaf.name());
        if (resolved.isEmpty() || dictionary.definition(resolved.get()).kind() != leaf.kind()) return leafResult(leaf, strength.strength(), Outcome.NOT_ASSESSED, "UNRECOGNIZED_TERM", null);
        SkillId id = resolved.get(); CapabilityDTO owned = inventory.skills().get(id);
        Level level = owned == null ? Level.NOT_ASSESSED : owned.level();
        if (leaf.kind() == Kind.CERTIFICATION || leaf.kind() == Kind.EDUCATION) {
            if (owned == null || owned.qualificationConfirmed() == null) return leafResult(leaf, strength.strength(), Outcome.NOT_ASSESSED, "QUALIFICATION_EVIDENCE_MISSING", null);
            if (!owned.qualificationConfirmed()) return leafResult(leaf, strength.strength(), Outcome.GAP, "QUALIFICATION_NOT_HELD", null);
            return constraints(leaf, strength.strength(), owned, Outcome.COVERED);
        }
        if (leaf.kind() == Kind.LANGUAGE) {
            boolean explicit = leaf.constraints().stream().anyMatch(c -> c.kind() == ConstraintKind.LANGUAGE_LEVEL);
            if (!explicit) return leafResult(leaf, strength.strength(), Outcome.NOT_ASSESSED, "LANGUAGE_MINIMUM_MISSING", level);
            return constraints(leaf, strength.strength(), owned == null ? CapabilityDTO.level(Level.NOT_ASSESSED) : owned, Outcome.COVERED);
        }
        if (level == Level.NOT_ASSESSED || level == Level.NONE) {
            if (leaf.constraints().isEmpty() && related(id, inventory)) return leafResult(leaf, strength.strength(), Outcome.RELATED_ONLY, "CURATED_RELATION_ONLY", level);
            return leafResult(leaf, strength.strength(), level == Level.NONE ? Outcome.GAP : Outcome.NOT_ASSESSED, "DIRECT_LEVEL_" + level.name(), level);
        }
        Outcome base = level.ordinal() >= policy.minimumLevel().ordinal() ? Outcome.COVERED : Outcome.GAP;
        return constraints(leaf, strength.strength(), owned, base);
    }
    private GroupResultDTO constraints(LeafDTO leaf, Strength strength, CapabilityDTO owned, Outcome base) {
        boolean unknown = false;
        for (var constraint : leaf.constraints()) {
            var check = lexicons.check(constraint, owned);
            if (check == RequirementLexicons.Check.FAILED) return leafResult(leaf, strength, Outcome.GAP, "CONSTRAINT_FAILED", owned.level());
            unknown |= check == RequirementLexicons.Check.UNKNOWN;
        }
        if (base == Outcome.GAP) return leafResult(leaf, strength, base, "BELOW_PROPOSED_THRESHOLD", owned.level());
        return leafResult(leaf, strength, unknown ? Outcome.NOT_ASSESSED : base,
                unknown ? "CONSTRAINT_UNMAPPED_OR_MISSING" : "DIRECT_EVIDENCE", owned.level());
    }
    private boolean related(SkillId requested, InventoryDTO inventory) {
        for (var relation : dictionary.relations()) {
            if (!dictionary.canonical(relation.requested()).filter(requested::equals).isPresent()) continue;
            var canonical = dictionary.canonical(relation.possessed());
            CapabilityDTO owned = canonical.map(inventory.skills()::get).orElse(null);
            if (owned != null && owned.level().ordinal() >= Level.BASIC.ordinal()) return true;
        }
        return false;
    }
    private static GroupResultDTO withLineage(GroupResultDTO result, List<SkillDictionary.LineageDTO> lineage) {
        return new GroupResultDTO(result.requirement(), result.strength(), result.outcome(), result.displayOnly(), result.incomplete(),
                result.children(), result.reason(), result.actualLevel(), lineage);
    }
    private static GroupResultDTO leafResult(LeafDTO leaf, Strength strength, Outcome outcome, String reason, Level level) {
        return result(leaf, strength, outcome, false, !leaf.complete(), List.of(), reason, level);
    }
    private static GroupResultDTO result(NodeDTO node, Strength strength, Outcome outcome, boolean displayOnly,
            boolean incomplete, List<GroupResultDTO> children, String reason, Level level) {
        return new GroupResultDTO(node, strength, outcome, displayOnly, incomplete, children, reason, level, List.of());
    }
}
