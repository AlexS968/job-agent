package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.QuoteDTO;
import com.alexs.jobagent.skills.llm.AdvisoryContract.Role;
import com.alexs.jobagent.skills.llm.AdvisoryContract.Term;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

/** Resolve conflicts across the entire bounded response before emitting any direction. */
final class AdvisoryOccurrences {
    record Grounded(QuoteDTO span, Term term, int index) {}
    record Context(Role role, String importance, String operator, boolean open, int count) {}
    private record Claim(Context context, String kind, Set<QuoteDTO> members) {}

    private final Map<QuoteDTO, Claim> claims = new HashMap<>();
    private final Map<QuoteDTO, Integer> priorities = new HashMap<>();
    private final Set<QuoteDTO> conflicts = new HashSet<>();
    private final Set<QuoteDTO> emitted = new HashSet<>();

    void register(Context context, List<Grounded> terms) {
        var members = terms.stream().map(Grounded::span).collect(Collectors.toSet());
        for (var term : terms) {
            var claim = new Claim(context, term.term().kind(), members);
            priorities.merge(term.span(), priority(context), Math::max);
            var prior = claims.putIfAbsent(term.span(), claim);
            if (prior != null && !prior.equals(claim)) conflicts.add(term.span());
        }
    }

    boolean conflicting(Grounded term) {
        return conflicts.contains(term.span());
    }

    // Keep an occurrence inside its choice in preference to a competing standalone mention.
    private static int priority(Context context) {
        if (context.open() || "OR".equals(context.operator())) return 2;
        return "AND".equals(context.operator()) ? 1 : 0;
    }

    boolean first(Grounded term, Context context) {
        return priority(context) == priorities.get(term.span()) && emitted.add(term.span());
    }
}
