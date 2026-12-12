# Skill match scoring v2 — implementation task

Status: ready for implementation; the phase/release placement is decided by the owner and the Architect.
Source of truth: [SKILL_MATCH_SPEC.md](SKILL_MATCH_SPEC.md) (v2.0, approved by the owner on 2026-12-11). This task is a short brief, not a copy of the spec.

## Outcome

Replace the current skill-vs-vacancy comparison with the scheme in the specification: owner levels 0–4 plus a separate `NOT_ASSESSED`, requirement extraction with required/preferred/mentioned importance, eligibility states, the v2.0 score formula, section-based ranking, explanations for the website and Telegram, and a confirmation-based migration of the legacy `NONE/BASIC/GOOD/EXCELLENT/NOT_ASSESSED` data.

## Rules for this task

1. Read AGENTS.md, then the whole specification. Behavior, rule IDs, constants and test vectors in the specification are binding. Implementation structure, naming, schema and prompts are yours, within the existing architecture and ADRs.
2. The specification supersedes any earlier skill-level, coefficient or mapping proposal in the repository. If an existing document or ADR conflicts with it, do not edit the older document silently: list the conflict (file, section, impact) in the report and apply the specification.
3. Do not look for hidden meaning to relax a rule. If something is ambiguous or cannot be implemented as written, stop that part, report the exact rule ID and the question, and continue the independent parts. Do not invent coefficients, mappings or levels.
4. Keep every constant of the formula (coefficients, weights, caps, thresholds, default levels) in one versioned configuration, not scattered in code.
5. Legacy data, history and comparisons must not be modified, deleted or recomputed. New levels must never be written without an explicit owner action. Test the migration on a copy of data.
6. Implement the 14 test vectors (T1–T14) as automated tests and make them pass. Add focused tests for the other rule IDs where behavior is non-trivial (RQ-2, RQ-7, AD-2, RK-1, MG-3).
7. Do not claim features that were not verified (for example Telegram delivery or production migration). Mark anything not executed as not executed.

## Handoff

Follow the existing workflow: leave all changes uncommitted; no commit, push, PR or merge. Report concisely in English:

- changed areas and files;
- every deviation from the specification by rule ID, with the reason (or "none");
- test vector results and the checks actually run;
- open questions and limitations;
- the exact steps the owner needs for the migration confirmation wizard.

The Reviewer then audits against section 9 of the specification.
