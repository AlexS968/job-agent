package com.alexs.jobagent.evaluation.requirements.model;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind;
import java.text.Normalizer;
import java.util.*;

/** Immutable reviewed aliases and explicit lineage. No implicit/transitive related equivalence. */
public final class SkillDictionary {
    public record DefinitionDTO(SkillId id, Kind kind, List<String> aliases, String reviewReference) {
        public DefinitionDTO {
            Objects.requireNonNull(id); Objects.requireNonNull(kind); aliases = List.copyOf(aliases);
            if (aliases.isEmpty() || aliases.size() > 16 || aliases.stream().anyMatch(a -> a == null || a.isBlank() || a.length() > 80)
                    || reviewReference == null || reviewReference.isBlank()) throw new IllegalArgumentException("INVALID_DEFINITION");
        }
    }
    public record RelationDTO(SkillId requested, SkillId possessed, String reviewReference) {
        public RelationDTO {
            Objects.requireNonNull(requested); Objects.requireNonNull(possessed);
            if (requested.equals(possessed) || reviewReference == null || reviewReference.isBlank()) throw new IllegalArgumentException("INVALID_RELATION");
        }
    }
    public record LineageDTO(String action, Set<SkillId> from, Set<SkillId> to, String alias, String reviewReference) {
        public LineageDTO { from = Set.copyOf(from); to = Set.copyOf(to); }
    }
    private final String version;
    private final Map<SkillId, DefinitionDTO> definitions;
    private final Map<SkillId, SkillId> redirects;
    private final Set<SkillId> split;
    private final List<RelationDTO> relations;
    private final List<LineageDTO> history;
    private final Map<String, SkillId> aliases;

    public SkillDictionary(String version, List<DefinitionDTO> definitions, List<RelationDTO> relations) {
        this(version, index(definitions), Map.of(), Set.of(), relations, List.of());
    }
    private SkillDictionary(String version, Map<SkillId, DefinitionDTO> definitions, Map<SkillId, SkillId> redirects,
            Set<SkillId> split, List<RelationDTO> relations, List<LineageDTO> history) {
        if (version == null || version.isBlank() || definitions.size() > 256) throw new IllegalArgumentException("DICTIONARY_BOUND_OR_VERSION");
        this.version = version; this.definitions = Map.copyOf(definitions); this.redirects = Map.copyOf(redirects);
        this.split = Set.copyOf(split); this.relations = List.copyOf(relations); this.history = List.copyOf(history);
        var indexed = new HashMap<String, SkillId>();
        for (var definition : definitions.values()) {
            if (split.contains(definition.id())) continue;
            var canonical = canonical(definition.id());
            if (canonical.isEmpty()) continue;
            for (String alias : definition.aliases()) {
                SkillId previous = indexed.putIfAbsent(normalize(alias), canonical.get());
                if (previous != null && !previous.equals(canonical.get())) throw new IllegalArgumentException("AMBIGUOUS_ALIAS");
            }
        }
        for (var relation : relations) if (!definitions.containsKey(relation.requested()) || !definitions.containsKey(relation.possessed())) {
            throw new IllegalArgumentException("UNKNOWN_RELATED_ID");
        }
        aliases = Map.copyOf(indexed);
    }
    private static Map<SkillId, DefinitionDTO> index(List<DefinitionDTO> definitions) {
        var result = new HashMap<SkillId, DefinitionDTO>();
        for (var d : definitions) if (result.putIfAbsent(d.id(), d) != null) throw new IllegalArgumentException("ID_REUSE");
        return result;
    }
    public static String normalize(String text) { return Normalizer.normalize(text, Normalizer.Form.NFC).toLowerCase(Locale.ROOT); }
    public String version() { return version; }
    public Map<String, SkillId> aliases() { return aliases; }
    public DefinitionDTO definition(SkillId id) { return definitions.get(id); }
    public List<LineageDTO> history() { return history; }
    public List<RelationDTO> relations() { return relations; }
    public Optional<SkillId> resolve(String alias) { return Optional.ofNullable(aliases.get(normalize(alias))); }
    public Optional<SkillId> canonical(SkillId id) {
        if (!definitions.containsKey(id)) return Optional.empty();
        SkillId current = id;
        for (int i = 0; i <= definitions.size(); i++) {
            if (split.contains(current)) return Optional.empty();
            if (!redirects.containsKey(current)) return Optional.of(current);
            current = redirects.get(current);
        }
        throw new IllegalStateException("CYCLIC_LINEAGE");
    }
    public Set<SkillId> predecessors(SkillId target) {
        var result = new HashSet<SkillId>(); var pending = new ArrayDeque<SkillId>(); pending.add(target);
        while (!pending.isEmpty()) {
            var current = pending.removeFirst();
            for (var event : history) if (!event.action().equals("ALIAS") && event.to().contains(current)) {
                for (var old : event.from()) if (!old.equals(target) && result.add(old)) pending.add(old);
            }
        }
        return Set.copyOf(result);
    }
    public Set<SkillId> historicalAliases(String alias) {
        String key = normalize(alias);
        return definitions.values().stream().filter(d -> d.aliases().stream().anyMatch(a -> normalize(a).equals(key)))
                .map(DefinitionDTO::id).collect(java.util.stream.Collectors.toUnmodifiableSet());
    }
    public List<LineageDTO> lineageFor(SkillId id) {
        var involved = new HashSet<>(predecessors(id)); involved.add(id);
        return history.stream().filter(e -> !Collections.disjoint(e.from(), involved) || !Collections.disjoint(e.to(), involved)).toList();
    }
    private void fresh(DefinitionDTO definition) {
        if (definitions.containsKey(definition.id())) throw new IllegalArgumentException("ID_REUSE");
    }
    private void active(SkillId id) {
        if (!canonical(id).filter(id::equals).isPresent()) throw new IllegalArgumentException("INACTIVE_ID");
    }
    private void review(String version, String reference) {
        if (version == null || version.isBlank() || version.equals(this.version) || reference == null || reference.isBlank()) throw new IllegalArgumentException("REVIEW_REQUIRED");
    }
    public SkillDictionary alias(String nextVersion, SkillId id, String alias, String reference) {
        review(nextVersion, reference); active(id);
        var d = definitions.get(id); var names = new ArrayList<>(d.aliases()); names.add(alias);
        var defs = new HashMap<>(definitions); defs.put(id, new DefinitionDTO(id, d.kind(), names, d.reviewReference()));
        var events = new ArrayList<>(history); events.add(new LineageDTO("ALIAS", Set.of(id), Set.of(id), alias, reference));
        return new SkillDictionary(nextVersion, defs, redirects, split, relations, events);
    }
    public SkillDictionary merge(String nextVersion, Set<SkillId> from, DefinitionDTO target, String reference) {
        review(nextVersion, reference); fresh(target);
        if (from.size() < 2) throw new IllegalArgumentException("MERGE_REQUIRES_MULTIPLE_IDS");
        var redirect = new HashMap<>(redirects);
        for (SkillId id : from) {
            active(id);
            if (definitions.get(id).kind() != target.kind()) throw new IllegalArgumentException("MERGE_KIND_CONFLICT");
            redirect.put(id, target.id());
        }
        var defs = new HashMap<>(definitions); defs.put(target.id(), target);
        var events = new ArrayList<>(history); events.add(new LineageDTO("MERGE", from, Set.of(target.id()), "", reference));
        return new SkillDictionary(nextVersion, defs, redirect, split, relations, events);
    }
    public SkillDictionary split(String nextVersion, SkillId from, List<DefinitionDTO> targets, String reference) {
        review(nextVersion, reference); active(from);
        if (targets.size() < 2) throw new IllegalArgumentException("SPLIT_REQUIRES_MULTIPLE_IDS");
        var defs = new HashMap<>(definitions); var ids = new HashSet<SkillId>();
        for (var target : targets) { fresh(target); if (!ids.add(target.id())) throw new IllegalArgumentException("ID_REUSE"); defs.put(target.id(), target); }
        var splits = new HashSet<>(split); splits.add(from);
        var events = new ArrayList<>(history); events.add(new LineageDTO("SPLIT", Set.of(from), ids, "", reference));
        return new SkillDictionary(nextVersion, defs, redirects, splits, relations, events);
    }
}
