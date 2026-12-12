# Skill-match v2.0 implementation addendum

This Architect disposition supplements the approved specification. The scale, constants and acceptance vectors retain their published definitions.

- **MG-1–7, FM-10.** Activation is an explicit account action, “Enable new skill matching”. Confirmations can precede activation and need not cover every skill. Before activation show legacy comparisons. After activation use only confirmed v2 facts. An inventory write is immediately visible and invalidates affected current projections. Show Pending until the existing batch produces a calculation for the current inventory, overrides, source and formula. Preserve immutable historical snapshots and sealed legacy requests. Activation initiates no acquisition.
- **SC-6/7, AD-1–4.** For required qualifications, confirmed met gives MET, confirmed unmet gives BLOCKER, insufficient evidence gives UNKNOWN. An established expired certificate counts as unmet. This derives a state without recording a numeric owner level. Preferred qualifications never block. Academic Bachelor, Master and Doctorate form an ascending ladder. Keep type and field separately. Vocational and other qualifications fall outside that ladder. Require established compatible type, sufficient level and matching field where named. Unresolved field or international equivalence gives UNKNOWN with a reason.
- **RQ-3.** Required years below 1, from 1 to below 3, from 3 to below 5, and from 5 map respectively to targets 1, 2, 3 and 4. Years never change the worded floor or default floor. Keep the note and omit owner years.
- **RQ-5.** Required soft skills need explicit mandatory wording and an observable criterion tied to the skill. Generic communication, teamwork and leadership descriptions stay preferred. Preserve the quote and classification reason.
- **RQ-2/6.** Recognize canonical names first, including CI/CD. A bare slash is ambiguous. Explicit alternatives include “Java or Kotlin” and “one of Java/Kotlin”. Preserve unresolved wording. For “Java or Kotlin required; Java preferred”, keep one required group, enrich the Java alternative with its evidence and deduplicated target. Complex overlapping groups that cannot be represented faithfully require a concrete topology report.
- **FM-5/8.** Without required items, coverage and potential are null and the section is Insufficient data. Score is null if no P/M is assessed, otherwise it is the preferred basket score.
- **RK-3/4.** Count each assessed P with fulfilment 1 once. Count distinct visible vacancies across the union of a vacancy's unknown required skills for impact. Count distinct visible vacancies per skill for What to assess, ordered by required then preferred counts. Numeric potential precedes null. Vacancy ID is the final tie-breaker.
- **EX-8.** Store dated owner overrides separately. Target changes preserve the floor. Reject promotions violating RQ-5 with an actionable explanation. Changes lead to a new calculation; show Pending while it is outstanding.
- **SC-1–7, EX-1–8.** The alphabetical inventory uses row-local editing, recovery and expandable history. Keep pending request identity and payload on retry. Frequency counts distinct Interested vacancies and explicitly represents partial evidence. The reported original unconfirmed write has no established transport or database cause.

## Architect-approved correction clarifications

- **MG-6, FM-10, EX-8:** write CAS and calculation dependency freshness are separate.
  All canonical alternatives, including unassessed skills and classifications,
  participate in freshness. Source-context-valid retained requirements may support
  explicitly labelled pending priorities; they cannot supply a current score.
  Legacy calculations without dependency provenance require recalculation without
  implying capture staleness. Activation is account-wide; overrides are shared
  account/vacancy/source-context corrections with origin and ALL DECIDE audit.
- **RK-1–4, EX-1–8:** shared actionable observations preserve independent eligibility
  and account/profile authorization, rather than inheriting Telegram channel list
  membership. Other website observations remain accessible, sort after actionable
  sections in Skill match, and do not contribute to active priorities. Missing
  skills evidence alone means Insufficient data. Explicit chronological sorting
  remains chronological.
- **RQ-2/3/6:** worded-floor provenance is independent from a years-derived target.
  Independently mandatory Java survives an unresolved overlapping preferred OR;
  the concrete unsupported topology is documented in the handoff without a new
  grouping/double-counting rule.
- **SC-1–7, EX-7/8:** classification is not assessment confirmation. Explicit zero
  opens a contextual draft and requires Save in both interfaces. System-generated
  Telegram explanations are localized; source quotations remain unchanged.

These clarifications change no approved level definition, formula coefficient or
mandatory vector. The connected PostgreSQL-backed browser and final-state suite
are recorded in SKILL_MATCH_HANDOFF.md; production and owner acceptance remain
separate.
