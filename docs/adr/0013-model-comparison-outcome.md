# ADR 0013 — Model comparison outcome and proposed skill discovery direction

Status: proposed (historical evaluation recommendation).
The owner accepted the completed experiment and the independent reviewer
confirmed closure of M1–M4 and the revised statistical conclusions.
Scope: Phase 10.3 evaluation outcome. The original proposal below predates the separate production decision.

## Context

The completed cloud/local comparison used 30 distinct vacancies, 90 scheduled
attempts per model, and a dictionary control. The original evidence is
immutable. The strict v4 contract accepted only two of 180 model documents.
A separate offline skill-only comparison recovered usable names without
relaxing the production exclusion rule.

The final methodological correction found byte-identical repeated Qwen
extraction texts, a selection effect from eight vacancies with no observable
Qwen result, and self-contribution bias in the expanded reference. The primary
analysis uses 22 matched vacancies, a single Qwen output and the mean of Claude
over the same 59 observable round IDs. Five thousand paired vacancy bootstrap
resamples use seed 1032026. The reported discovery intervals are approximate
and apply to the 22 paired vacancies; importance has smaller effective samples. On the independent original reference, Qwen minus
Claude discovery recall is +0.68 pp, approximate 95% CI [-6.41, +7.60] pp and F1 is -3.39 pp, approximate 95% CI [-10.67, +3.75] pp.
On the shared-additions sensitivity, recall is +3.09 pp, approximate 95% CI [-4.35, +10.19] pp and F1 is
-0.24 pp, approximate 95% CI [-8.31, +7.62] pp. These data do not establish semantic superiority of
either provider. The union-derived reference is descriptive evidence.

Claude returned 88/90 parseable outputs vs Qwen 61/90 and recorded median latency
5.412 s vs 116.223 s. The Claude reported estimate of USD 0.1277172 covers 89
usage receipts; one timeout has unknown usage and the invoice is unverified.
Local hardware and energy use were unmeasured.

## Proposed decision

- Prefer Claude Haiku 5.5 as the candidate for a future, explicitly approved
  skill-suggestion workflow. Suggestions require human examination and
  approval before dictionary admission. Existing dictionary aliases remain
  authoritative until a reviewed version update.
- Keep the existing Skills v2 calculation and access, freshness and exclusion
  predicates authoritative. No model output from this study is permitted to
  establish a mandatory exclusion or automatically change the inventory.
- Before any future controlled experiment, separately propose a simpler output
  contract and deterministic Java evidence placement with explicit uncertainty,
  logical alternatives and independent group validity. Investigate the exact
  source representation and bounded evaluation scanner behavior. BUG-010
  distinguishes DictionaryRequirementScanner from active Skills v2
  ScoringRequirements, which has a different implementation and does
  not share the same 2,048-character stop guard.
- Qwen3 14B remains a local evaluation option. Its lower availability and longer
  latency in this environment do not justify selecting it for an operational
  workflow on present evidence. No hardware-independent conclusion is implied.

## Consequences and verification boundary at the time of the study

The experimental milestone is complete and independently reviewed.
At the time, the owner prioritized production integration next, subject to
a separate design and acceptance decision. The expanded reference remains
descriptive: it was built from source-supported observed claims and retains
unresolved evidence. Additional paid inference, architecture changes and
production rollout require separate owner authorization and acceptance.
No production integration, source capture change, automatic dictionary
enrichment, provider credential change or new infrastructure is included.

See [corrected comparative report](../MODEL_COMPARISON_REPORT.md).

## Follow-up — 2026-12-25

The owner subsequently approved production advisory integration separately.
This ADR remains proposed. The [case study follow-up](../MODEL_COMPARISON_REPORT.md#production-follow-up--2026-12-25)
links the implementation evidence for #146–149. The [production handoff](../PRODUCTION_LLM_HANDOFF.md)
describes the separate Claude contract, controlled admission, owner-reviewed
discovery, V63 vocabulary and versioned reinterpretation. Deterministic
Skills v2 remains pinned. The experimental Claude/Qwen adapters and evaluation
scanner remain test-only. The historical estimates do not measure that deployment.
