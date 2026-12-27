package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.ConstraintDTO;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import com.alexs.jobagent.evaluation.requirements.service.RequirementsPolicy;
import com.alexs.jobagent.skills.llm.AdvisoryOccurrences.Context;
import com.alexs.jobagent.skills.llm.AdvisoryOccurrences.Grounded;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.List;
import java.util.Set;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Validate the provider's structures and evidence without inferring vacancy semantics. */
public final class AdvisoryContract {
    static final String SINGLE = "SINGLE";
    static final String ROLE = "role";
    static final String UNSPECIFIED = "UNSPECIFIED";
    public enum Role {
        QUALIFICATION, RESPONSIBILITY, TECH_STACK, EXAMPLE, UNKNOWN;

        static Role parse(JsonNode node) {
            if (!node.isString()) return null;
            for (Role role : values()) {
                if (role.name().equals(node.asString())) return role;
            }
            return null;
        }
    }

    static final String FIELD = "importance";
    static final String QUOTE = "importanceQuote";
    static final String TERMS = "terms";
    private static final String GROUPS = "groups";
    private static final String COMPLETE = "complete";
    private static final Set<String> ROOT_FIELDS = Set.of(COMPLETE, GROUPS);
    static final Set<String> DIRECTIONS = Set.of("REQUIRED", "PREFERRED", UNSPECIFIED);
    static final Set<String> OPERATORS = Set.of(SINGLE, "OR", "AND");
    static final Set<String> KINDS = Set.of("TECHNOLOGY","COMPETENCY","LANGUAGE","EDUCATION","CERTIFICATION");
    static final JsonMapper JSON = JsonMapper.builder().enable(tools.jackson.core.StreamReadFeature.STRICT_DUPLICATE_DETECTION)
        .enable(tools.jackson.databind.DeserializationFeature.FAIL_ON_TRAILING_TOKENS).build();
    public record Term(String name, String kind, QuoteDTO evidence, QuoteDTO section, QuoteDTO strengthEvidence,
                       List<ConstraintDTO> constraints) {}
    static final String OPEN = "openAlternative";
    static final String INCOMPLETE = "OR_INCOMPLETE";
    @com.fasterxml.jackson.annotation.JsonInclude(com.fasterxml.jackson.annotation.JsonInclude.Include.NON_NULL)
    public record Group(String operator, List<Term> terms, String importance, QuoteDTO importanceQuote,
                        Boolean openAlternative, Boolean incomplete, Role role) {
        boolean open() { return Boolean.TRUE.equals(openAlternative); }
        boolean unresolved() { return Boolean.TRUE.equals(incomplete); }
        String effectiveOperator() { return open() ? "OR" : operator; }
    }
    /** Only for UNKNOWN_ROOT_FIELD, termCount counts discarded root fields and groupIndex is -1. */
    public record Diagnostic(int groupIndex,Integer termIndex,String reason,String operator,Integer termCount) {}
    public record Decoded(List<Group> groups, boolean complete, int rejectedGroups,List<Diagnostic> diagnostics) {}

    public static String sha(String text) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8))); }
        catch (NoSuchAlgorithmException missing) { throw new IllegalStateException("SHA256_UNAVAILABLE",missing); }
    }

    /** Mask obvious contact fields while retaining UTF-16 offsets; never accept a quote touching a mask. */
    public static String publicDescription(String text) {
        return AdvisoryPrivacy.mask(text);
    }

    static final class ContractFailure extends IllegalArgumentException {
        final String reason;
        ContractFailure(String reason) {
            super(reason);
            this.reason = reason;
        }
    }

    private static final String OPERATOR = "operator";
    private static final String NAME = "name";
    private static final String KIND = "kind";
    private static final String EVIDENCE = "quote";
    private static final String CUE = "cue";
    private static final String INVALID_FIELDS = "INVALID_FIELDS";
    private static final String INVALID_GROUP = "GROUP_INVALID";

    public Decoded decode(String content, SourceDTO source) {
        if (source.text().length() > RequirementsPolicy.MAX_INPUT_CHARACTERS) throw new ContractFailure("SOURCE_BOUND");
        var root = document(content);
        var batch = new Batch(new AdvisoryEvidence(source.text()), root.size() - ROOT_FIELDS.size());
        int index = 0;
        for (var input : root.path(GROUPS)) batch.accept(input, index++);
        return batch.finish(root.path(COMPLETE).asBoolean());
    }

    private static JsonNode document(String content) {
        if (content == null || content.getBytes(StandardCharsets.UTF_8).length > AdvisoryConfiguration.MAX_RESPONSE_BYTES) {
            throw new ContractFailure("DOCUMENT_BOUND");
        }
        try {
            var root = JSON.readTree(content);
            validateRootFields(root);
            if (!root.path(COMPLETE).isBoolean() || !root.path(GROUPS).isArray()) {
                throw new ContractFailure("DOCUMENT_VALUE_TYPE");
            }
            if (root.path(GROUPS).size() > RequirementsPolicy.MAX_GROUPS) {
                throw new ContractFailure("DOCUMENT_GROUP_BOUND");
            }
            return root;
        } catch (tools.jackson.core.JacksonException malformed) {
            throw new ContractFailure("DOCUMENT_JSON_INVALID");
        }
    }

    private static void validateRootFields(JsonNode root) {
        if (root == null || !root.isObject()) throw new ContractFailure(INVALID_FIELDS);
        for (String name : root.propertyNames()) {
            if (!ROOT_FIELDS.contains(name) && !isScalar(root.get(name))) {
                throw new ContractFailure(INVALID_FIELDS);
            }
        }
    }

    private static boolean isScalar(JsonNode value) {
        return value.isString() || value.isNumber() || value.isBoolean() || value.isNull();
    }

    private static void fields(JsonNode node, Set<String> allowed) {
        if (node == null || !node.isObject() || !allowed.containsAll(node.propertyNames())) {
            throw new ContractFailure(INVALID_FIELDS);
        }
    }

    private record Input(int index, String operator, int count) {
        Diagnostic diagnostic(Integer term, String reason) {
            return new Diagnostic(index, term, reason, operator, count);
        }
    }

    private static final class Batch {
        private final AdvisoryEvidence evidence;
        private record Proposal(Input input, Context context, List<Grounded> terms, QuoteDTO quote) {}
        private final AdvisoryOccurrences occurrences = new AdvisoryOccurrences();
        private final List<Proposal> proposals = new ArrayList<>();
        private final List<Group> groups = new ArrayList<>();
        private final List<Diagnostic> diagnostics = new ArrayList<>();
        private final Set<Integer> rejected = new HashSet<>();
        private final List<Diagnostic> splits = new ArrayList<>();
        private int nodes;
        private int bytes = 2;
        private boolean partial;

        Batch(AdvisoryEvidence evidence, int discardedFields) {
            this.evidence = evidence;
            if (discardedFields > 0) {
                diagnostics.add(new Diagnostic(-1, null, "UNKNOWN_ROOT_FIELD", null, discardedFields));
            }
        }

        private static String string(JsonNode node, String key) {
            if (!node.path(key).isString()) throw new ContractFailure("INVALID_STRING");
            return node.get(key).asString();
        }

        private static Input metadata(JsonNode group, int index) {
            fields(group, Set.of(OPERATOR, TERMS, FIELD, QUOTE, OPEN, ROLE));
            String operator = string(group, OPERATOR);
            int size = group.path(TERMS).size();
            if (!OPERATORS.contains(operator) || !group.path(TERMS).isArray() || size == 0
                    || size > RequirementsPolicy.MAX_CHILDREN) throw new ContractFailure(INVALID_GROUP);
            if (group.has(OPEN) && !group.get(OPEN).isBoolean()) throw new ContractFailure(INVALID_GROUP);
            if (group.path(OPEN).asBoolean(false) && "AND".equals(operator)) {
                throw new ContractFailure(INVALID_GROUP);
            }
            return new Input(index, operator, size);
        }

        void accept(JsonNode raw, int index) {
            try {
                var input = metadata(raw, index);
                var terms = terms(input, raw.get(TERMS));
                if (terms.isEmpty()) {
                    rejected.add(index);
                    return;
                }
                var context = context(input, raw);
                occurrences.register(context, terms);
                proposals.add(new Proposal(input, context, terms, provenance(input, raw)));
            } catch (ContractFailure invalid) {
                rejected.add(index);
                diagnostics.add(new Diagnostic(index, null, invalid.reason, null, null));
            }
        }

        private List<Grounded> terms(Input input, JsonNode children) {
            var terms = new ArrayList<Grounded>();
            for (int i = 0; i < children.size(); i++) {
                try {
                    terms.add(term(input, children.get(i), i));
                } catch (ContractFailure invalid) {
                    partial = true;
                    diagnostics.add(input.diagnostic(i, invalid.reason));
                }
            }
            return terms;
        }

        private Grounded term(Input input, JsonNode child, int index) {
            fields(child, Set.of(NAME, KIND, EVIDENCE, CUE));
            String kind = string(child, KIND);
            if (!KINDS.contains(kind)) throw new ContractFailure("INVALID_KIND");
            var quote = evidence.quote(string(child, EVIDENCE));
            var occurrence = evidence.occurrence(quote, string(child, NAME));
            var cue = child.hasNonNull(CUE) ? AdvisoryEvidence.cue(quote, string(child, CUE)) : null;
            if (child.hasNonNull(CUE) && cue == null) diagnostics.add(input.diagnostic(index, "WARNING_CUE_DROPPED"));
            return new Grounded(occurrence, new Term(occurrence.text(), kind, quote, null, cue, List.of()), index);
        }

        private QuoteDTO provenance(Input input, JsonNode raw) {
            if (!raw.hasNonNull(QUOTE)) return null;
            try {
                var quote = evidence.quote(string(raw, QUOTE));
                if (quote.text().length() <= 200) return quote;
            } catch (ContractFailure invalid) {
                diagnostics.add(input.diagnostic(null, "IMPORTANCE_" + invalid.reason));
                return null;
            }
            diagnostics.add(input.diagnostic(null, "IMPORTANCE_QUOTE_BOUND"));
            return null;
        }

        private Context context(Input input, JsonNode raw) {
            Role role = Role.parse(raw.path(ROLE));
            if (role == null) {
                problem(input, "INVALID_ROLE");
                role = Role.UNKNOWN;
            }
            var value = raw.path(FIELD);
            String importance = value.isString() ? value.asString() : "";
            if (!DIRECTIONS.contains(importance)) {
                problem(input, "INVALID_IMPORTANCE");
                importance = UNSPECIFIED;
            }
            if (role != Role.QUALIFICATION && !UNSPECIFIED.equals(importance)) {
                problem(input, "ROLE_IMPORTANCE_CONFLICT");
            }
            boolean open = raw.path(OPEN).asBoolean(false);
            String operator = open && input.count() > 1 ? "OR" : input.operator();
            return new Context(role, importance, operator, open, input.count());
        }

        private void problem(Input input, String reason) {
            partial = true;
            diagnostics.add(input.diagnostic(null, reason));
        }

        private void normalize(Proposal proposal) {
            var input = proposal.input();
            var context = proposal.context();
            boolean multi = SINGLE.equals(input.operator()) && input.count() > 1;
            if (multi) {
                splits.add(input.diagnostic(null, context.open() ? "OPEN_SINGLE_NORMALIZED" : "SINGLE_SPLIT"));
            }
            boolean split = multi && !context.open();
            if (split) partial = true;
            collect(proposal, split);
        }

        private void collect(Proposal proposal, boolean split) {
            var input = proposal.input();
            var terms = new ArrayList<Term>();
            boolean conflict = proposal.terms().stream().anyMatch(occurrences::conflicting);
            if (conflict) problem(input, "OCCURRENCE_CONFLICT");
            for (var item : proposal.terms()) {
                if (!occurrences.first(item, proposal.context())) {
                    partial = true;
                    diagnostics.add(input.diagnostic(item.index(), "DUPLICATE_TERM"));
                } else {
                    terms.add(item.term());
                    if (split) emit(proposal, List.of(item.term()), occurrences.conflicting(item), true);
                }
            }
            if (terms.isEmpty()) rejected.add(input.index());
            else if (!split) emit(proposal, terms, conflict, false);
        }

        private void emit(Proposal proposal, List<Term> terms, boolean conflict, boolean split) {
            var context = proposal.context();
            boolean lost = terms.size() < context.count();
            boolean singleton = terms.size() == 1 && !context.open() && !SINGLE.equals(context.operator());
            boolean incomplete = lost || singleton || conflict;
            if (!split && incomplete) problem(proposal.input(), "INCOMPLETE_GROUP");
            Role role = conflict ? Role.UNKNOWN : context.role();
            String importance = !incomplete && role == Role.QUALIFICATION ? context.importance() : UNSPECIFIED;
            boolean choice = context.open() || incomplete && "OR".equals(context.operator());
            String operator = terms.size() == 1 ? SINGLE : context.operator();
            var quote = UNSPECIFIED.equals(importance) ? null : proposal.quote();
            add(proposal.input(), new Group(operator, List.copyOf(terms), importance, quote, choice, incomplete, role));
        }

        private void add(Input input, Group group) {
            int length = JSON.writeValueAsBytes(group).length;
            int next = nodes + 1 + group.terms().size();
            int total = bytes + length + (groups.isEmpty() ? 0 : 1);
            if (groups.size() >= RequirementsPolicy.MAX_GROUPS || next > RequirementsPolicy.MAX_NODES
                    || length > 16_000 || total > 140_000) {
                rejected.add(input.index());
                diagnostics.add(input.diagnostic(null, total > 140_000 ? "DOCUMENT_BOUND" : "GROUP_BOUND"));
                return;
            }
            groups.add(group);
            bytes = total;
            nodes = next;
        }

        Decoded finish(boolean complete) {
            proposals.forEach(this::normalize);
            boolean valid = complete && !groups.isEmpty() && rejected.isEmpty() && !partial;
            var retained = new ArrayList<>(splits);
            diagnostics.stream().limit(128).forEachOrdered(retained::add);
            retained.sort(java.util.Comparator.comparingInt(Diagnostic::groupIndex));
            return new Decoded(List.copyOf(groups), valid, rejected.size(), List.copyOf(retained));
        }
    }
}
