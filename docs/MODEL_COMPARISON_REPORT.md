# Measuring Before Shipping: Evaluating LLM Skill Extraction on Real Job Postings

Phase 10.3 | Experimental evaluation completed | Independent technical review
confirmed M1–M4 closed | Owner accepted results

## Executive summary

Job Agent needs to identify relevant skills from employer vacancy descriptions
and compare evidence with an existing Skills inventory. A wrong mandatory
requirement can hide a suitable vacancy. Before adding model-driven extraction to
the live pipeline, we measured two LLM configurations against a deterministic
dictionary baseline using a frozen, bilingual real-vacancy corpus.

- Designed and executed a reproducible, budget-bounded comparison on 30 real
  English/German vacancy descriptions: 180 scheduled model attempts and 30
  dictionary control records.
- Claude Haiku 5.5 returned parseable evidence in 88/90 attempts (97.78%)
  versus Qwen3 14B in 61/90 (67.78%). Median recorded response time was 5.412 s
  versus 116.223 s. Claude's estimated reported API cost was about USD 0.13.
- On the independent original skill reference, vacancy-level recall was
  48.46% Claude versus 49.14% Qwen (22 matched vacancies). The difference
  of +0.68 percentage points had an approximate 95% paired confidence interval
  of [-6.41, +7.60] pp. No detectable discovery-quality advantage is established.
- Only 2/180 responses passed the full application contract. Offline diagnostics
  exposed source representation, fail-fast validation and repeated-output bias.
  Correcting the evaluation method changed the strength of the conclusion.
- Claude is the stronger operational candidate in this experiment. A simpler
  production contract and owner-reviewed discovery followed in a separate
  implementation. Automatic LLM-driven exclusion remains unsupported.

## 1. Business problem and research questions

The application already discovers public vacancy observations, evaluates
deterministic role and eligibility rules, compares requirements against assessed
Skills and exposes traceable results in the website and Telegram. The dictionary
has deliberate scope limits. LLM extraction could identify additional useful
skills without assigning unsupported facts or overlooking an eligible vacancy.

The evaluation asks three distinct questions:

1. Can the model identify source-supported professional skills, including
   concepts outside the frozen dictionary, and preserve required/preferred
   strength, alternatives and uncertainty?
2. Can Java reconstruct valid source evidence, interpret requirements and match
   supported skills against an existing inventory under the deterministic rules?
3. Does the complete validated path reach a correct Skills-only application
   decision without false exclusions, within bounded latency and spend?

A model's raw skill name is not an application decision. The independent
reference checks extraction, the direct and decoder gold replays diagnose
downstream interpretation, and the actual Skills v2 control compares visibility
under its current rule set. Qualification evidence, unknown assessments,
freshness and owner decisions remain separate.

## 2. Experimental design and frozen references

The private dataset contained 30 distinct real vacancy descriptions, 15 English
and 15 German. The corpus was independently annotated before model predictions.
Original descriptions, source revisions, owner assessments, exact response
bytes, provider usage, prompt/schema versions, decisions and reservation
receipts are hash-sealed outside Git. Only public vacancy-description content
was sent to the models; no private owner inventory, CV or personal assessment
was included in the prompt.

| Configuration | Controlled settings |
| --- | --- |
| Claude Haiku 5.5 | Anthropic Messages API, medium effort, thinking disabled, no temperature or seed, standard-only service tier |
| Ollama Qwen3 14B | Local Q4_K_M model, 32,768-token context, thinking disabled, temperature 0, seed 7 |
| Dictionary baseline | Frozen dictionary, deterministic evaluation scanner, one run per vacancy |

Both models received the same versioned extraction prompt and semantic output
contract. Each provider had three scheduled rounds per vacancy, an 8,192
generated-token limit and a 300-second timeout. There were no automatic inference
retries. Those settings are part of the evaluated protocol, not proposed
production limits. The experiment ran separately from production execution.

The independent original skill-only reference contains 494 canonical
vacancy/concept pairs. The provider-blind adjudication produced an expanded
865-pair reference and a sensitivity reference of 569 pairs (original 494 plus
75 source-supported additions discovered by both models). The original
reference was preserved unchanged. The expanded reference, which is influenced
by observed outputs and provisional source review, is descriptive evidence.
Frames and mapping rules were frozen before unblinding; later evaluation
corrections were performed exclusively on retained files.

### Statistical unit and missingness

The returning Qwen extraction bytes were identical in every vacancy with two
or more retained responses (26/26). This applies to extracted text, not the
distinct original provider-envelope bytes. Claude produced three distinct
extraction texts in 27 vacancies and two in the remaining three. Qwen had no
observable primary output in eight vacancies.

The primary comparison uses **22 matched vacancies** (59 jointly observable
vacancy-round IDs). For each vacancy Qwen is counted once, and Claude metrics
are averaged across the same observable round IDs. Dictionary is measured once
per vacancy. Every vacancy has equal weight in the macro means; undefined
metrics are omitted from that metric's eligible denominator. Operational
availability continues to use all 90 scheduled attempts per model.

Approximate 95% paired percentile bootstrap intervals for Qwen-minus-Claude
differences use 5,000 vacancy resamples with fixed seed 1032026. Means show
their effective per-method sample sizes; paired n identifies the number of
vacancies contributing both defined metrics to the difference. These intervals
are exploratory and conditional on jointly observable vacancies, not a
population-wide equivalence test.

## Flow sketches

Evaluation: the strict document/Skills replay and the exploratory skill-only
comparison use the same immutable returned extraction evidence. The statistical
unit for the corrected comparison is a vacancy.

```mermaid
flowchart TD
  A[Authorized frozen evaluation case] --> B[Dictionary scanner]
  A --> C[Historical Claude and Qwen trials]
  C --> D[Immutable response bytes and extraction text]
  D --> E[Exact quote resolution and v4 validation]
  B --> F[Java matcher]
  E --> F
  G[Independent frozen gold] --> F
  A --> H[Skills v2 control]
  F --> I[Evaluation-only v2 supported mapping]
  I --> J[Strict Skills-only decision metrics]
  H --> J
  G --> J
  D --> K[Independent skill name and scope diagnostics]
  B --> K
  G --> L[Primary independent reference]
  K --> M[Blind adjudicated additions]
  L --> N[Shared-additions sensitivity]
  M --> N
  K --> O[Matched vacancy comparison and bootstrap]
  L --> O
  N --> O
  M --> P[Expanded union descriptive metrics]
  K --> Q[90-attempt operational outcomes per model]
```

Production follow-up (2026-12-25). The evaluation runner has no connection
to the production flow. Only the pinned deterministic branch controls ranking
and Skills exclusion. A changed advisory projection can reuse stored evidence
without another model call.

```mermaid
flowchart TD
  A[Retained source] --> B[ScoringRequirements with pinned v2 dictionary]
  B --> C[SkillScoreRefresh and SkillMatchCalculator]
  U[Authorized assessments and corrections] --> C
  C --> D[Freshness and mandatory blocker checks]
  D --> E[Ranking and Skills exclusion on website and Telegram]
  A --> F[Eligible capture and controlled paid admission]
  F --> G[Claude advisory extraction]
  G --> H[Validated stored evidence]
  H --> I[Versioned Java interpretation]
  U --> I
  V[V63 advisory dictionary and approved extensions] --> I
  I --> J[Advisory comparison and unknown skills]
  J --> K[Owner review]
  K -->|Approve skill or alias| V
```

## 3. Corrected skill-discovery results

### Primary independent reference (494 pairs)

| Metric | Claude mean (vacancies) | Qwen mean (vacancies) | Dictionary mean (vacancies) | Paired n | Qwen − Claude (pp) | Approx. 95% CI (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| Reference precision | 55.41% (n=22) | 47.28% (n=22) | 100.00% (n=4) | 22 | -8.12 | [-17.45, +1.12] |
| Discovery recall | 48.46% (n=22) | 49.14% (n=22) | 1.23% (n=22) | 22 | +0.68 | [-6.41, +7.60] |
| Discovery F1 | 49.64% (n=22) | 46.26% (n=22) | 2.28% (n=22) | 22 | -3.39 | [-10.67, +3.75] |
| Outside dictionary precision | 50.72% (n=22) | 45.22% (n=22) | N/A (n=0) | 22 | -5.51 | [-14.34, +3.02] |
| Outside dictionary recall | 45.53% (n=22) | 46.89% (n=22) | 0.00% (n=22) | 22 | +1.36 | [-5.60, +8.26] |
| Outside dictionary F1 | 45.88% (n=22) | 43.90% (n=22) | 0.00% (n=22) | 22 | -1.98 | [-9.55, +5.02] |

The discovery-recall difference is +0.68 pp and the F1 difference is -3.39 pp
on 22 paired vacancies. Both approximate intervals include zero. Precision
relative to the original reference measures agreement with the known
annotations; unmatched predictions may include previously unlabelled skills
and are not proven unsupported simply by absence from gold.

### Shared-additions sensitivity (569 pairs)

| Metric | Claude mean (vacancies) | Qwen mean (vacancies) | Dictionary mean (vacancies) | Paired n | Qwen − Claude (pp) | Approx. 95% CI (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| Reference precision | 72.63% (n=22) | 66.70% (n=22) | 100.00% (n=4) | 22 | -5.93 | [-16.11, +4.08] |
| Discovery recall | 53.49% (n=22) | 56.58% (n=22) | 1.10% (n=22) | 22 | +3.09 | [-4.35, +10.19] |
| Discovery F1 | 59.35% (n=22) | 59.11% (n=22) | 2.04% (n=22) | 22 | -0.24 | [-8.31, +7.62] |
| Outside dictionary precision | 69.35% (n=22) | 65.78% (n=22) | N/A (n=0) | 22 | -3.57 | [-13.53, +6.17] |
| Outside dictionary recall | 51.08% (n=22) | 55.12% (n=22) | 0.00% (n=22) | 22 | +4.04 | [-3.07, +11.09] |
| Outside dictionary F1 | 56.23% (n=22) | 57.50% (n=22) | 0.00% (n=22) | 22 | +1.26 | [-7.18, +8.99] |

On this output-conditioned sensitivity, the recall difference is +3.09 pp
and the F1 difference is -0.24 pp (22 matched vacancies). Both intervals
include zero. This removes exclusive self-contributions while preserving
the original reference labels.

### Expanded union (865 pairs, descriptive only)

| Metric | Claude mean (vacancies) | Qwen mean (vacancies) | Dictionary mean (vacancies) | Paired n | Qwen − Claude (pp) | Approx. 95% CI (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| Reference precision | 98.48% (n=22) | 99.68% (n=22) | 100.00% (n=4) | 22 | +1.20 | [-0.59, +3.80] |
| Discovery recall | 45.44% (n=22) | 53.20% (n=22) | 0.76% (n=22) | 22 | +7.77 | [-0.53, +16.29] |
| Discovery F1 | 59.51% (n=22) | 67.93% (n=22) | 1.44% (n=22) | 22 | +8.41 | [+0.63, +16.31] |

Added-pair attribution and recovery in the repeated observation-level
matched view:

| Source-supported addition contributor | Unique vacancy/concept pairs | Claude matched hits / opportunities | Qwen matched hits / opportunities |
| --- | --- | --- | --- |
| Claude Only | 177 | 201/358 (56.15%) | 0/358 (0.00%) |
| Qwen Only | 113 | 0/287 (0.00%) | 287/287 (100.00%) |
| Both | 75 | 155/213 (72.77%) | 213/213 (100.00%) |
| Neither | 6 | 0/12 (0.00%) | 0/12 (0.00%) |

Qwen repeatedly rediscovers every available pair it uniquely contributed
in the matched observation population (287/287). Claude recovered 201/358
of its own contributions across those rounds. Expanded-reference measures
therefore reward self-contribution and repeated deterministic output.
Earlier provider-blind triage also selected raw claims retained before the
decoder's first rejection and exposed emitted strength options. That
selection influences the union reference. Its high conditional precision
is not a general semantic-accuracy or hallucination-rate estimate.

The earlier observation-level metrics are retained below as secondary
descriptive evidence. Their denominator repeats Qwen copies and weights
vacancies by available rounds, so the primary statistical conclusions use
the vacancy-level tables above.

| Reference | Claude TP / predicted / reference | Qwen TP / predicted / reference | Claude F1 | Qwen F1 |
| --- | --- | --- | --- | --- |
| original | 459/821/977 | 463/966/977 | 51.06% | 47.66% |
| shared | 614/821/1190 | 676/966/1190 | 61.06% | 62.71% |
| expanded | 815/821/1847 | 963/966/1847 | 61.09% | 68.47% |

## 4. Required/preferred classification and source-supported matching

Primary independent reference, vacancy-level comparison:

| Metric | Claude mean (vacancies) | Qwen mean (vacancies) | Dictionary mean (vacancies) | Paired n | Qwen − Claude (pp) | Approx. 95% CI (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| Required precision | 47.23% (n=22) | 40.01% (n=22) | N/A (n=0) | 22 | -7.21 | [-18.79, +3.48] |
| Required recall | 46.18% (n=22) | 44.79% (n=22) | 0.00% (n=22) | 22 | -1.39 | [-13.19, +10.49] |
| Preferred precision | 53.16% (n=12) | 30.28% (n=16) | N/A (n=0) | 12 | -12.79 | [-35.33, +7.24] |
| Preferred recall | 41.03% (n=14) | 41.27% (n=14) | 0.00% (n=14) | 14 | +0.24 | [-17.86, +16.43] |
| Conditional binary accuracy | 98.81% (n=21) | 98.33% (n=19) | N/A (n=0) | 18 | -0.37 | [-3.47, +3.47] |
| Binary classification coverage | 95.47% (n=21) | 99.52% (n=19) | 0.00% (n=4) | 18 | +4.77 | [-0.59, +12.25] |
| Correct / all eligible | 94.28% (n=21) | 97.85% (n=19) | 0.00% (n=4) | 18 | +4.40 | [-1.85, +11.75] |

Preferred precision uses 12 paired vacancies (Claude n=12, Qwen n=16).
Preferred recall uses 14 paired vacancies. Binary accuracy and coverage
use 18 paired vacancies (Claude mean n=21, Qwen mean n=19). The separate
coverage metric prevents missing labels from being interpreted as correct
classifications. Required and preferred strength, unknown, mention-only,
negated and alternative requirements retain distinct semantics.

No detectable discovery-quality advantage is established on the primary
or shared-additions references. The available results do not authorize a
new automatic exclusion decision. An unresolved OR alternative cannot
establish an independent mandatory BLOCKER.

## 5. Dictionary control and source fidelity

| Population and reference | Named matches / in-dictionary expected | In-dictionary recall |
| --- | --- | --- |
| Matched 22/original | 6/51 | 11.76% |
| Matched 22/adjudicated | 6/62 | 9.68% |
| All 30/original | 8/72 | 11.11% |
| All 30/adjudicated | 8/85 | 9.41% |

The evaluation DictionaryRequirementScanner stops scanning at the first
qualifying stripped non-heading segment longer than 2,048 Java UTF-16
code units. Of the 30 frozen descriptions, 20 were one physical line and
16 exceeded the scanner segment bound. The previously recorded Java
fidelity audit and the experiment's dictionary rows both report 16
TRUNCATED and 14 PARTIAL documents. All 16 audited stops were caused by
the segment guard.

The 8/72 original-reference in-dictionary recall (11.11%) and the
8/85 expanded-reference in-dictionary recall (9.41%) across all 30 cases
measure the evaluation scanner with the flat input representation and
frozen dictionary. Overall scanner recall cannot establish the quality
or completeness of the active production Skills path. The scanner
returned 28 raw leaves, nine recognized dictionary-name occurrences and
eight distinct named skill predictions across the cohort; unresolved
whole-line fallback text is not an independent named discovery.

DictionaryRequirementScanner belongs to the v4 evaluation/dictionary
path. The active production Skills v2 extractor is ScoringRequirements,
which uses a separate extraction implementation and does not have this
same 2,048-character scanner stop guard. Source representation can
affect both paths, but production impact requires its own verification.

Synthetic example: “Java required; Kotlin preferred” provides two short
segments. A single flattened segment longer than the guard can cause the
evaluation scanner to stop before processing the remaining requirements.
The example is fictional. It illustrates the source-fidelity
investigation in [BUG-010](BUGS.md#bug-010--flat-vacancy-representation-can-reduce-skill-evidence).

## 6. Strict validation failures and recoverable signal

| Original outcome | Model attempts |
| --- | ---: |
| CONTRACT | 112 |
| QUOTE | 27 |
| TIMEOUT | 18 |
| MALFORMED | 14 |
| LIMIT | 7 |
| SUCCESS | 2 |
| Total | 180 |

The raw model output, exact Java quote resolution, schema and group
validation, downstream mapping and final Skills decision are distinct
stages. The complete strict-document rate was 2/180. This rate measures
the full v4 protocol path and cannot be equated with raw semantic
skill accuracy. No application-level comparison based on that tiny
complete-document subset establishes a reliable exclusion policy.

The independent offline diagnostic reproduced the original outcomes and
found 86 primary contract failures caused by heading evidence, 18 by
term inclusion and eight by cue containment. Multiple defects occurred
in most inspectable rejected documents. Strict independent complete-group
inspection recovered 225 valid claim occurrences from 41 rejected
documents, including 26 absent from the original fail-fast raw prefix.
An additional 58 individually valid leaves in broken root groups could
not safely be accepted as independent requirements. Formatting-only
normalization produced no new valid intact group or complete document.

| Population | Provider | Held occurrences | Vacancy/concept pairs | Unique concepts |
| --- | --- | --- | --- | --- |
| matched | Claude Haiku 5.5 | 55 | 41 | 41 |
| matched | Qwen3 14B | 188 | 68 | 68 |
| allObservable | Claude Haiku 5.5 | 79 | 54 | 54 |
| allObservable | Qwen3 14B | 195 | 68 | 68 |

Unresolved occurrences and source-mismatched predictions remain separate
from confirmed discoveries and non-skill outputs. Expanded conditional
precision cannot support a hallucination-rate estimate. These diagnostics
led to a production contract proposal: retain source-grounded independent
groups, move deterministic evidence placement into Java and avoid
whole-heading requirements that discard usable content. The simplified
contract is not implemented or evaluated by this case study.

## 7. Operational reliability, latency and estimated cost

| Method | Observable / scheduled | At least one supported skill | Strict COMPLETE | Timeouts | Median / p95 (s) | Reported estimated API USD |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | 88/90 (97.78%) | 87/90 (96.67%) | 2/90 (2.22%) | 1 | 5.412 / 12.293 | 0.1277172 |
| Qwen3 14B | 61/90 (67.78%) | 61/90 (67.78%) | 0/90 (0.00%) | 17 | 116.223 / 300.005 | 0 |
| Dictionary | 30/30 (100.00%) | 5/30 (16.67%) | 0/30 (0.00%) | 0 | N/A | 0 |

All 90 scheduled attempts per provider remain in the availability
denominator. Claude had one recorded timeout after 15.091 s, before the
300-second configured deadline. Its cause is unknown. The reported API
cost covers 89 Claude usage receipts and is an estimate, with one attempt's
usage unavailable. It is not a verified bill. Qwen has zero model API
charge, but local hardware, energy cost and cross-machine performance were
not measured. The dictionary's latency was not instrumented.

Claude is the stronger operational candidate under these observed
conditions. The study does not demonstrate a universal quality advantage
for either LLM or prove the operational behavior of the later simplified
production prompt.

## 8. Engineering decisions, limitations and transition

| Area | Status |
| --- | --- |
| Existing deterministic source rules, Skills v2 inventory, matching and exclusion | Implemented production functionality, unchanged by this evaluation |
| Evaluation-only runner, schema/quote decoder, mocked and explicit live transports, budget receipts, dual gold replay, metrics | Implemented in test code |
| Cloud/local experiment, private reference reconciliation, offline recovery and corrected matched analysis | Completed, owner accepted, M1–M4 independently confirmed closed |
| Claude-based production extraction and advisory Skills matching | Delivered separately with controlled admission and bounded accounting (#146–147) |
| Human-reviewed unknown-skill suggestions and simplified extraction/Java evidence placement | Implemented separately, including V63 and versioned advisory interpretation (#148–149) |
| Automatic LLM-driven exclusion | Unsupported by current evidence |

Limitations include the 30-vacancy cohort and 22-vacancy paired subset,
systematic missing results, deterministic repeated Qwen extraction,
self-contribution and earlier-triage selection bias, unresolved concept
meaning, a small frozen dictionary, flat source layout and unmeasured
local compute cost. Of the original 494 annotated skill pairs, 195
were not found by any method in any observable round. The union is not
an exhaustive reference of employer requirements. Label and mapping
decisions can affect measured precision; independent truth and
availability must remain separately visible.

### Production follow-up — 2026-12-25

Updated through 2026-12-27.

The owner approved a separate production design. [PR #146](https://github.com/AlexS968/job-agent/pull/146)
introduced controlled Claude advisory extraction and owner-reviewed vocabulary
changes. [PR #147](https://github.com/AlexS968/job-agent/pull/147) refined
source-grounded extraction and the cumulative validation ceiling.
[PR #148](https://github.com/AlexS968/job-agent/pull/148) expanded the advisory
dictionary to 96 identities and 245 forms with V63.
[PR #149](https://github.com/AlexS968/job-agent/pull/149) separated importance
from dictionary membership and versioned the interpretation of stored evidence.
[PR #150](https://github.com/AlexS968/job-agent/pull/150) updated comparison refresh.
[PR #153](https://github.com/AlexS968/job-agent/pull/153) delivered role-aware V5.1
on 2026-12-27 and enabled it for regular weekday processing.
See the [implementation handoff](PRODUCTION_LLM_HANDOFF.md) and
[ADR 0013](adr/0013-model-comparison-outcome.md), which remains proposed.

The experiment used a different prompt, decoder and frozen vocabulary.
Its estimates cannot establish accuracy for the deployed implementation.
No historical responses were regenerated or rescored for publication.

## 9. Synthetic reproduction and privacy

The case study is published with the evaluation harness and synthetic
fixtures only. The real vacancy texts, source identifiers, profile data,
private gold and adjudication files, raw provider responses, private
output files and credentials remain outside Git. There is no model
execution in ordinary test discovery. Explicit local live commands are
independently gated, reject CI and require owner authorization. The
private loader verifies a supplied digest, file permissions and Git
ancestry; retained results are create-only. The runner is test code,
with no production dependency or new runtime service.

Synthetic examples and validation contracts:

- [Model comparison examples](../src/test/resources/requirements/model-comparison-example-v1.json)
- [Shared model quote contract](../src/test/resources/requirements/model-comparison-quotes-v2.json)
- [Private input schema and synthetic example](PRIVATE_GOLD_REPLAY.md)
- [Historical synthetic transport and smoke](LIVE_MODEL_SMOKE.md)

Use Java 21 and the existing Maven dependencies. The following focused
synthetic command uses mock/offline behavior; it does not enable any
private or paid execution.

```sh
./mvnw -o -B -Dtest=ModelComparisonTest,DictionaryBaselineMetricsTest,SkillScoreRefreshTest test
```

The pre-cleanup PR snapshot is `adfacfe8229401c4551bc3a7886dc2037d153a3d`.
The published test harness includes later maintenance changes. Its file hashes
are distinct from the original evidence receipts.

The historical 14-class offline run passed 121 tests. Its 58 synthetic
cases included 53 usable gold replay results, 40 fully mapped results,
24/24 labelled binary decisions, zero false or missed synthetic
exclusions and all 42 original dictionary control decisions unchanged.
The later five-class focused offline verification passed 33 tests and
covered transport controls, private loader/replay, scanner fidelity and
the then-current preparation protocol. Those are historical verified
source receipts; final publication checks and normal CI remain separate.

The final methodological correction verified all 180 model/30 baseline
records, original evidence hashes and 358 original/adjudicated per-row
metric parity checks. The independent reviewer confirmed closure of
M1–M4 and correctness of the revised statistical conclusions; the owner
accepted the completed study. No repeat inference or methodology
verification is required for publication. Test-source publication
verification and normal required CI still apply.

The private evidence, prior historical reports, reproducible calculation
scripts and hash receipts are retained separately. No production source,
configuration, data or deployment is changed by publishing this
evaluation.
