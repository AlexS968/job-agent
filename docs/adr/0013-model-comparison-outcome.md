# ADR 0013 — Model comparison outcome and proposed skill discovery direction

**Status: Proposed** · Phase 10.3

The recommendation was to consider Claude first for skill suggestions
and require human approval for dictionary changes. The owner accepted
the study and later approved a separate production design. This ADR
records the original proposal. See the [follow-up](#follow-up--2026-12-25)
for details of the rollout.

## Context

Job Agent needed a way to identify skills beyond its dictionary while
keeping the existing rules for excluding postings.

The experiment compared Claude Haiku 5.5 and a local Qwen3 14B model
against a dictionary baseline on 30 real job postings. Each model had
90 scheduled attempts. Across all 180 attempts, only two responses
passed every check in the experimental v4 contract.
A separate offline analysis recovered skill names from the saved responses
without changing the original evidence or the production exclusion rules.

### Availability and response time

| Measure | Claude Haiku 5.5 | Qwen3 14B |
| --- | ---: | ---: |
| Attempts with parseable evidence | 88/90 | 61/90 |
| Median recorded response time | 5.412 s | 116.223 s |

The estimated Claude API cost was USD 0.1277172 across 89 usage receipts.
Usage for one timed-out request was unknown. The estimate was not verified
against an invoice. Local hardware and energy use were unmeasured.

### Skill discovery

Eight postings had no observable Qwen output for the primary comparison.
Excluding those postings may have introduced selection bias.

For all 26 postings with multiple retained Qwen responses, the extracted
text was identical byte for byte across runs, although the provider
response envelopes differed.

The corrected analysis gave equal weight to the 22 matched postings.
Across 59 rounds with results from both models, it counted Qwen once per
posting and averaged Claude’s metrics over the matched rounds for that
posting.

Differences are Qwen minus Claude in percentage points (pp). The second
reference adds only skills supported by the text and found by both models.

| Reference | Metric | Difference (pp) | Approx. 95% confidence interval (pp) |
| --- | --- | ---: | ---: |
| Original independent annotations | Recall | +0.68 | [-6.41, +7.60] |
| Original independent annotations | F1 | -3.39 | [-10.67, +3.75] |
| With shared additions | Recall | +3.09 | [-4.35, +10.19] |
| With shared additions | F1 | -0.24 | [-8.31, +7.62] |

All four intervals include zero. Neither comparison established a clear
advantage in skill discovery. The paired bootstrap used 5,000 resamples
of postings with seed 1032026. These intervals apply only to the 22 matched
postings. Some measures of required versus preferred skills used fewer
postings.

The expanded reference could reward a model for matching skills it alone
contributed. It also retained unresolved evidence. The
[evaluation report](../MODEL_COMPARISON_REPORT.md) uses it for descriptive
purposes only.

## Proposed decision

- **Use Claude Haiku 5.5 as the first candidate for skill suggestions.**
  Claude responded faster and returned parseable evidence more often
  in this setup. Require separate approval before rollout. Keep Qwen3 14B
  as a local evaluation option. Performance on other hardware remains unknown.
- **Keep dictionary changes under human review.** Require approval for
  each proposed addition. Existing aliases remain authoritative until
  a reviewed dictionary update takes effect.
- **Keep Skills v2 in control.** Preserve its scoring, access, freshness
  and exclusion rules. Model output from the study must never trigger a
  mandatory exclusion or automatically change the skills inventory.
- **Propose a simpler contract before another controlled experiment.**
  Have Java locate the supporting text deterministically. Preserve
  uncertainty and logical alternatives, and validate each complete group
  independently.
- **Investigate how the source text is represented and how the evaluation scanner handles it.**
  As documented in [BUG-010](../BUGS.md#bug-010--flat-vacancy-representation-can-reduce-skill-evidence),
  the evaluation scanner, `DictionaryRequirementScanner`, can stop when
  a segment exceeds 2,048 Java UTF-16 code units. Production Skills v2
  uses `ScoringRequirements`, a separate implementation without that guard.

## Consequences and verification boundary at the time of the study

Claude reviewed the revised statistical conclusions and confirmed that
all four review findings (M1–M4) had been addressed. The owner chose
production integration as the next priority. Further paid inference,
architecture changes and rollout required separate owner authorization
and acceptance.

The experiment made live model calls through test code. It introduced
no production model integration, changes to source capture, automatic
dictionary updates, provider credential changes or new infrastructure.

## Follow-up — 2026-12-25

By the time this follow-up was recorded on December 25, 2026, the owner
had separately approved an advisory workflow using Claude.

The [implementation history](../MODEL_COMPARISON_REPORT.md#production-follow-up--2026-12-25)
covers PRs #146–149 and subsequent changes. The [operator guide](../PRODUCTION_LLM_HANDOFF.md)
describes the production contract, the controls on which requests can
run, owner review of suggestions, the dictionary expansion in migration
V63 and versioned interpretation of stored evidence.

Skills v2 continues to use its pinned dictionary for ranking and exclusion.
The experimental Claude and Qwen adapters and the evaluation scanner
remain in test code. The study’s estimates describe the experimental
configurations and cannot establish how the deployed extractor performs.
