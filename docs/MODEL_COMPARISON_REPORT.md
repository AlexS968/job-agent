# Extracting technical skills from job postings with Claude and Qwen3

I built [Job Agent AI](../README.md), a Java application that runs on AWS,
to screen postings for my own job search.

## Executive summary

The study compared Claude Haiku 5.5 and a local Qwen3 14B model on 30 real job
postings in English and German. Job Agent already used a dictionary to
identify skills. I wanted to see what the models could find beyond that
dictionary and whether they could tell which skills an employer required.

Of 180 scheduled attempts, 18 timed out and only two produced responses
that passed every check in the experimental pipeline. The overall success
rate tells us little about how often a model identified a skill correctly.

A single failed check was enough for the validator to reject the entire response.
Of the 112 attempts classified as `CONTRACT`, 86 failed primarily because
the evidence for section headings did not meet the requirements.

An offline analysis checked each complete group of requirements in the
saved responses separately. It recovered
**225 valid claim occurrences from 41 rejected responses**.
A skill can appear more than once in that count.
[Section 6](#6-strict-validation-failures-and-recoverable-signal) explains
why some individually valid items still had to be left out.

Claude returned parseable evidence in 88 of 90 attempts (97.78%), compared
with 61 of 90 (67.78%) for Qwen. Median recorded response times were
5.412 seconds and 116.223 seconds respectively. The estimated Claude API
cost was about USD 0.13.

Did either model find more of the skills in the original annotations?
On the 22 postings with comparable results, mean recall was 48.46% for
Claude and 49.14% for Qwen. The approximate 95% confidence interval for
the difference of +0.68 percentage points ranged from −6.41 to +7.60.
The comparison showed no clear advantage in recall for either model.

Claude was the stronger operational candidate in this experiment.
The [production implementation](#production-follow-up--2026-12-25) uses
a simpler contract and keeps validated groups even when other groups fail.
I review unfamiliar skills before adding them to the advisory dictionary.
The evidence does not support letting a model exclude postings automatically.
Skills v2 still controls ranking and exclusion using deterministic rules
and a pinned dictionary.

## 1. Business problem and research questions

If Job Agent treats a preferred skill as mandatory, it can hide a posting
that I would have considered. The application collects public postings,
checks role and eligibility rules, and compares requirements with my skills
inventory. I can review the results and the reasons behind them on the
website and in Telegram.

The experiment followed a requirement from the job description through
to the decision about whether a posting stays visible.

1. Can the model identify skills supported by the text, including skills
   outside the dictionary? Can it preserve alternatives and distinguish
   required, preferred and uncertain requirements?
2. Can Java locate the supporting text, interpret the requirement and match
   it against the inventory using the existing rules?
3. Can the full pipeline make the right decision on skills alone without
   hiding suitable postings or exceeding the time and cost limits?

The evaluation compared extracted skills with an independently annotated
reference. Replaying the reference data directly and through the decoder
helped isolate errors later in the pipeline. The existing Skills v2 rules
provided a control for which postings would remain visible. The evaluation
tracked qualification evidence, unknown assessments, data freshness and
my own decisions separately.

## 2. Experimental design and frozen references

The private dataset consisted of 15 English and 15 German job postings.
All 30 were distinct and independently annotated before the models ran.
The prompts contained only public job descriptions. My CV, skills inventory
and personal assessments stayed out of the prompts.

The original descriptions, source revisions, assessments, exact response
bytes, provider usage records, prompt and schema versions, decisions and
budget reservation receipts are stored outside Git, with hashes for verification.

| Configuration | Controlled settings |
| --- | --- |
| Claude Haiku 5.5 | Anthropic Messages API, medium effort, thinking disabled, no temperature or seed, standard-only service tier |
| Ollama Qwen3 14B | Local Q4_K_M model, 32,768-token context, thinking disabled, temperature 0, seed 7 |
| Dictionary baseline | Frozen dictionary, deterministic evaluation scanner, one run per vacancy |

Both models received the same versioned prompt and had to follow the same
rules for representing requirements. The schedule called for three rounds
per posting for each model, with a limit of 8,192 generated tokens and a 300-second
timeout per attempt. There were no automatic retries. The experiment ran
separately from production with its own budget. These limits applied
only to the experiment. The dictionary scanner ran once per posting,
giving 30 control records.

### How the reference sets differ

The tables use “vacancy” for a job posting. A pair links one posting to one canonical skill concept. The original
annotations contained 494 such pairs. I kept that reference unchanged
for the primary comparison.

A review of additional predictions with provider identities hidden produced
two more sets for comparison.

- The **shared set** adds 75 posting–concept pairs supported by the
  source text and identified by both models, bringing the total to 569 posting–concept pairs.
- The **expanded set** contains 865 pairs. It reflects the models’ own
  predictions and a provisional review of the source text, so I use it
  only to describe what the review uncovered.

The evaluation frames and mapping rules were fixed before provider identities
were revealed. All later corrections used the saved files.

### Statistical unit and missingness

Repeated runs did not yield independent observations. For all 26 postings
with at least two retained Qwen responses, the extracted text was identical
byte for byte across runs, even though the provider response envelopes
differed. Claude produced three distinct extraction texts for 27 postings
and two for each of the remaining three.

Eight postings had no observable Qwen output for the primary comparison.
That left **22 matched postings** and 59 rounds in which both models had
observable results for the same posting. For each posting, the analysis counted
Qwen once and averaged Claude’s metrics over the matched rounds. Each posting
then carried equal weight in the mean. The dictionary contributed one
result per posting. Availability figures still use all 90 scheduled attempts
per model.

Each table reports the number of postings with a defined value for each
metric and method. The paired sample size counts only postings where the
metric was defined for both models. All differences use Qwen minus Claude,
in percentage points (pp).

The approximate 95% confidence intervals use a paired percentile bootstrap
with 5,000 resamples of postings and a fixed seed of 1032026. These
exploratory intervals apply to the postings with results from both models.
They cannot establish equivalence across the wider population.

## Flow sketches

### Evaluation

The strict document checks and the exploratory analysis of individual skills
used the same saved responses. Each posting carries equal weight in the comparison,
regardless of how many rounds produced results.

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

### Production

Production follow-up, 2026-12-25.

The evaluation runner is separate from the live system. Only the branch
using the pinned Skills v2 dictionary controls ranking and exclusion. The
advisory branch can update a comparison from stored evidence without calling
the model again.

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

Qwen’s mean recall was 0.68 pp higher and its F1 was 3.39 pp lower.
Both intervals include zero. Precision here measures agreement with the
original annotations. A model can identify a skill that the employer
mentioned but the annotator missed.

### Shared-additions sensitivity (569 pairs)

| Metric | Claude mean (vacancies) | Qwen mean (vacancies) | Dictionary mean (vacancies) | Paired n | Qwen − Claude (pp) | Approx. 95% CI (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| Reference precision | 72.63% (n=22) | 66.70% (n=22) | 100.00% (n=4) | 22 | -5.93 | [-16.11, +4.08] |
| Discovery recall | 53.49% (n=22) | 56.58% (n=22) | 1.10% (n=22) | 22 | +3.09 | [-4.35, +10.19] |
| Discovery F1 | 59.35% (n=22) | 59.11% (n=22) | 2.04% (n=22) | 22 | -0.24 | [-8.31, +7.62] |
| Outside dictionary precision | 69.35% (n=22) | 65.78% (n=22) | N/A (n=0) | 22 | -3.57 | [-13.53, +6.17] |
| Outside dictionary recall | 51.08% (n=22) | 55.12% (n=22) | 0.00% (n=22) | 22 | +4.04 | [-3.07, +11.09] |
| Outside dictionary F1 | 56.23% (n=22) | 57.50% (n=22) | 0.00% (n=22) | 22 | +1.26 | [-7.18, +8.99] |

Adding only the discoveries the models shared prevents either model from
getting credit for a reference item it alone contributed. The set still
depends on model output. Across the same 22 postings, the recall difference
rose to +3.09 pp and the F1 difference narrowed to −0.24 pp. Both intervals
still include zero.

### Expanded union (865 pairs, descriptive only)

| Metric | Claude mean (vacancies) | Qwen mean (vacancies) | Dictionary mean (vacancies) | Paired n | Qwen − Claude (pp) | Approx. 95% CI (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| Reference precision | 98.48% (n=22) | 99.68% (n=22) | 100.00% (n=4) | 22 | +1.20 | [-0.59, +3.80] |
| Discovery recall | 45.44% (n=22) | 53.20% (n=22) | 0.76% (n=22) | 22 | +7.77 | [-0.53, +16.29] |
| Discovery F1 | 59.51% (n=22) | 67.93% (n=22) | 1.44% (n=22) | 22 | +8.41 | [+0.63, +16.31] |

The expanded set gives Qwen an apparent F1 advantage of 8.41 pp. To see
why that result needs caution, consider which model contributed each new
pair and how often the models found it again. The next table counts each
matched round separately, so a single pair can appear several times.

| Source-supported addition contributor | Unique vacancy/concept pairs | Claude matched hits / opportunities | Qwen matched hits / opportunities |
| --- | --- | --- | --- |
| Claude Only | 177 | 201/358 (56.15%) | 0/358 (0.00%) |
| Qwen Only | 113 | 0/287 (0.00%) | 287/287 (100.00%) |
| Both | 75 | 155/213 (72.77%) | 213/213 (100.00%) |
| Neither | 6 | 0/12 (0.00%) | 0/12 (0.00%) |

Qwen reproduced its own additions in 287 of 287 opportunities. Claude
reproduced its own in 201 of 358. A model that repeats the same text can
consistently match additions it contributed to the reference itself.

There was another source of bias. The earlier triage hid provider names
but showed the strength labels the models had assigned. The raw claims
available for that review were also limited to those retained before the
decoder’s first rejection. These choices influenced which claims entered
the expanded set. Its high precision cannot tell us how often a model
invents a skill.

The earlier figures below count observations, giving more weight to
postings with more available rounds and counting identical Qwen outputs
repeatedly. I kept them for comparison with the corrected posting-level
analysis above. TP counts predictions that matched the reference.

| Reference | Claude TP / predicted / reference | Qwen TP / predicted / reference | Claude F1 | Qwen F1 |
| --- | --- | --- | --- | --- |
| original | 459/821/977 | 463/966/977 | 51.06% | 47.66% |
| shared | 614/821/1190 | 676/966/1190 | 61.06% | 62.71% |
| expanded | 815/821/1847 | 963/966/1847 | 61.09% | 68.47% |

## 4. Required/preferred classification and source-supported matching

The following results use the original independent reference. The number
of postings varies because some metrics require a particular type of label
or prediction.

| Metric | Claude mean (vacancies) | Qwen mean (vacancies) | Dictionary mean (vacancies) | Paired n | Qwen − Claude (pp) | Approx. 95% CI (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| Required precision | 47.23% (n=22) | 40.01% (n=22) | N/A (n=0) | 22 | -7.21 | [-18.79, +3.48] |
| Required recall | 46.18% (n=22) | 44.79% (n=22) | 0.00% (n=22) | 22 | -1.39 | [-13.19, +10.49] |
| Preferred precision | 53.16% (n=12) | 30.28% (n=16) | N/A (n=0) | 12 | -12.79 | [-35.33, +7.24] |
| Preferred recall | 41.03% (n=14) | 41.27% (n=14) | 0.00% (n=14) | 14 | +0.24 | [-17.86, +16.43] |
| Conditional binary accuracy | 98.81% (n=21) | 98.33% (n=19) | N/A (n=0) | 18 | -0.37 | [-3.47, +3.47] |
| Binary classification coverage | 95.47% (n=21) | 99.52% (n=19) | 0.00% (n=4) | 18 | +4.77 | [-0.59, +12.25] |
| Correct / all eligible | 94.28% (n=21) | 97.85% (n=19) | 0.00% (n=4) | 18 | +4.40 | [-1.85, +11.75] |

For preferred skills, precision could be calculated on 12 postings for
Claude and 16 for Qwen. Only 12 contributed to the paired difference.
Preferred recall used 14 matched postings. Binary accuracy and coverage
used 18 matched postings, with 21 contributing to Claude’s mean and 19
to Qwen’s.

A high accuracy rate among classified skills can hide missing labels.
Coverage shows how often the model supplied a binary classification.
The application also distinguishes unknown requirements, skills mentioned
in passing, negated requirements and alternatives. If an alternative is
unresolved, treating one of its members as a mandatory `BLOCKER` could
exclude a suitable posting.

Neither the original reference nor the shared additions gave a clear
advantage to either model in skill discovery. These results offer too
little evidence to let the model exclude postings automatically.

## 5. Dictionary control and source fidelity

| Population and reference | Named matches / in-dictionary expected | In-dictionary recall |
| --- | --- | --- |
| Matched 22/original | 6/51 | 11.76% |
| Matched 22/adjudicated | 6/62 | 9.68% |
| All 30/original | 8/72 | 11.11% |
| All 30/adjudicated | 8/85 | 9.41% |

The way the postings were stored affected the dictionary baseline.
Twenty of the 30 descriptions occupied a single physical line. The
evaluation scanner, `DictionaryRequirementScanner`, stops at the first
qualifying non-heading segment that exceeds 2,048 Java UTF-16 code units
after trimming. Sixteen descriptions hit that limit.

Both the Java audit and the experiment recorded 16 `TRUNCATED` and 14
`PARTIAL` documents. The segment limit accounted for all 16 stops.
For example, the synthetic text “Java required; Kotlin preferred” gives
the scanner two short segments. Flattening a longer description into one
oversized segment can stop the scanner before it reaches later requirements.
[BUG-010](BUGS.md#bug-010--flat-vacancy-representation-can-reduce-skill-evidence)
documents the investigation.

Across all 30 postings, the scanner returned 28 raw leaf items. Nine
occurrences matched dictionary names, yielding eight distinct named skill
predictions. The count excludes unresolved fallback text spanning a
whole line. The scanner found 8 of 72 expected
in-dictionary pairs in the original reference (11.11%) and 8 of 85 in
the expanded reference (labeled “adjudicated” in the table, 9.41%).

Those figures describe the v4 evaluation scanner with the frozen dictionary
and flattened input. Production Skills v2 uses `ScoringRequirements`, a
separate implementation without the same 2,048-unit stop condition.
Source layout can affect both implementations. Measuring its effect on
production would require a separate check.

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

The two successes tell us how often the full experimental v4 pipeline
completed. That pipeline had to receive a response, locate the exact
quotes in Java, validate the schema and requirement groups, map the
results and reach a Skills decision. The table includes 18 timeouts.
It cannot tell us how often the model identified an individual skill
correctly. Two complete responses also give us too little evidence to
set an exclusion policy.

### What the validator rejected

A separate offline check reproduced the original outcomes. Of the 112
attempts classified as `CONTRACT`, 86 had heading evidence as the
primary failure, 18 had term inclusion and eight had cue containment. Most of
the rejected documents available for inspection had more than one defect.
Normalizing the formatting alone recovered no additional complete groups
or documents.

### What survived a second check

A single failure was enough for the original validator to reject a response.
The offline check applied the same strict validation rules to each complete group of
requirements separately. This recovered **225 valid claim occurrences from
41 rejected responses**. Of those, 26 were missing from the raw claims
the decoder had retained before stopping.

Another 58 items passed their individual checks, but the groups they
belonged to failed validation. Accepting those items as separate requirements
could change the meaning of the posting. The count of 225 excludes those 58 items.

### Separate counts recorded as held

The table below does not break down the 225 recovered occurrences.
It shows a different count labeled `held` in the original results.
This report does not define which occurrences qualify as `held`.
The two rows for matched postings total 243 occurrences across both models.
The two rows for all observable results total 274.

| Population | Provider | Held occurrences | Vacancy/concept pairs | Unique concepts |
| --- | --- | --- | --- | --- |
| matched | Claude Haiku 5.5 | 55 | 41 | 41 |
| matched | Qwen3 14B | 188 | 68 | 68 |
| allObservable | Claude Haiku 5.5 | 79 | 54 | 54 |
| allObservable | Qwen3 14B | 195 | 68 | 68 |

The analysis kept unresolved occurrences and predictions that disagreed
with the source separate from confirmed discoveries and non-skill outputs.
Precision on the expanded set cannot establish a hallucination rate.

The findings led to a proposal for a simpler contract. Java would locate the
evidence in the source text, and the application could keep complete,
independently supported groups without requiring evidence for an entire
heading. The experiment evaluated the original contract. The production
changes came later.

## 7. Operational reliability, latency and estimated cost

| Method | Observable / scheduled | At least one supported skill | Strict COMPLETE | Timeouts | Median / p95 (s) | Reported estimated API USD |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | 88/90 (97.78%) | 87/90 (96.67%) | 2/90 (2.22%) | 1 | 5.412 / 12.293 | 0.1277172 |
| Qwen3 14B | 61/90 (67.78%) | 61/90 (67.78%) | 0/90 (0.00%) | 17 | 116.223 / 300.005 | 0 |
| Dictionary | 30/30 (100.00%) | 5/30 (16.67%) | 0/30 (0.00%) | 0 | N/A | 0 |

The availability figures include all 90 scheduled attempts per model.
Claude’s one recorded timeout occurred after 15.091 seconds, well before
the configured 300-second deadline. The cause is unknown.

The Claude API estimate covers 89 usage receipts. Usage for the remaining
attempt was unavailable, and the estimate has not been verified against
an invoice. Running Qwen locally incurred no model API charge. The study
did not measure hardware or energy costs, compare performance across
machines or record latency for the dictionary scanner.

Claude responded faster and returned parseable evidence more often in
this setup. The later production prompt was different, so these timings
and availability figures apply only to the configurations tested here.

## 8. Engineering decisions, limitations and transition

| Area | Status |
| --- | --- |
| Existing deterministic source rules, Skills v2 inventory, matching and exclusion | Implemented production functionality, unchanged by this evaluation |
| Evaluation-only runner, schema/quote decoder, mocked and explicit live transports, budget receipts, dual gold replay, metrics | Implemented in test code |
| Cloud/local experiment, private reference reconciliation, offline recovery and corrected matched analysis | Completed and reviewed. See the verification record in section 9 |
| Claude-based production extraction and advisory Skills matching | Delivered separately with controlled admission and bounded accounting (#146–147) |
| Human-reviewed unknown-skill suggestions and simplified extraction/Java evidence placement | Implemented separately, including V63 and versioned advisory interpretation (#148–149) |
| Automatic LLM-driven exclusion | Unsupported by current evidence |

Of the 494 pairs in the original annotations, **195 went undetected by
every method in every observable round**. Even the expanded reference
may omit requirements. Unresolved concepts and the way labels map to
skills can change measured precision.

The study covered 30 postings, with only 22 available for paired comparisons.
Missing results were systematic. Repeated Qwen outputs, the selection of
claims for review and the models’ contributions to the expanded reference
all affected the comparison. The dictionary was small, the source text
often occupied a single line and local compute costs were unknown.
Availability and agreement with independent annotations therefore need
to be read separately.

### Production follow-up — 2026-12-25

Updated through 2026-12-27.

I approved a separate design for production. The application can now keep
a validated group of requirements even when another group fails. I can
review the model’s suggestions alongside the source text. The existing
rules still decide which postings appear and how they rank.

- [PR #146](https://github.com/AlexS968/job-agent/pull/146) introduced
  Claude advisory extraction with controls on which requests could run
  and owner review of vocabulary changes.
  [PR #147](https://github.com/AlexS968/job-agent/pull/147) refined
  extraction from source text and the cumulative validation limit.
- [PR #148](https://github.com/AlexS968/job-agent/pull/148) expanded the
  advisory dictionary to 96 identities and 245 forms with migration V63.
  [PR #149](https://github.com/AlexS968/job-agent/pull/149) separated
  requirement importance from dictionary membership and introduced
  versions for the interpretation of stored evidence.
- [PR #150](https://github.com/AlexS968/job-agent/pull/150) updated how
  comparisons refresh. [PR #153](https://github.com/AlexS968/job-agent/pull/153)
  enabled role-aware V5.1 for regular weekday processing on 2026-12-27.

The [operator guide](PRODUCTION_LLM_HANDOFF.md) describes the deployed
configuration. [ADR 0013](adr/0013-model-comparison-outcome.md) records
the earlier recommendation and retains its proposed status.

The experiment used a different prompt, decoder and frozen vocabulary.
Its results cannot establish the accuracy of the deployed implementation.
No historical responses were regenerated or rescored for publication.

## 9. Synthetic reproduction and privacy

The public test harness lets you run the synthetic cases. Reproducing
the original measurements would also require the private dataset and
saved model responses. The real posting texts, source identifiers, profile
data, reference annotations, adjudication files, raw responses, private
outputs and credentials remain outside Git.

Synthetic examples and validation contracts:

- [Model comparison examples](../src/test/resources/requirements/model-comparison-example-v1.json)
- [Shared model quote contract](../src/test/resources/requirements/model-comparison-quotes-v2.json)
- [Private input schema and synthetic example](PRIVATE_GOLD_REPLAY.md)
- [Historical synthetic transport and smoke](LIVE_MODEL_SMOKE.md)

With Java 21 and the Maven dependencies already available locally, run
the following offline tests. They use mocks and synthetic data without
making paid calls or loading private records.

```sh
./mvnw -o -B -Dtest=ModelComparisonTest,DictionaryBaselineMetricsTest,SkillScoreRefreshTest test
```

The runner lives in test code and adds no production dependency or
runtime service. Ordinary test discovery makes no model calls. Live commands
require separate authorization, run locally and reject CI execution.
The private loader checks the supplied digest, file permissions and Git
ancestry. It creates new result files and never overwrites retained results.

### Verification record

The pre-cleanup PR snapshot was `adfacfe8229401c4551bc3a7886dc2037d153a3d`.
Later maintenance changed the published harness, so its file hashes differ
from those recorded in the original verification receipts.

The original offline run passed 121 tests across 14 classes. Of 58 synthetic
cases, 53 produced usable reference replay results and 40 mapped fully.
The run recorded 24/24 labeled binary decisions and no false or missed
synthetic exclusions. All 42 original dictionary control decisions remained
unchanged.

A later offline run passed 33 tests across five classes. It covered
transport controls, private data loading and replay, scanner behavior
and the preparation procedure in use at the time. These historical checks
were separate from the publication checks and normal CI.

The final methodology check covered all 180 model attempts, 30 baseline
records and the original evidence hashes. It also included 358 row-level
metric parity checks covering both the original and adjudicated
references.

I used Claude for a separate technical review of the experiment. In that
role, Claude checked the revised statistical conclusions and confirmed
that all four review findings (M1–M4) had been addressed. I accepted the
results.

The private evidence, earlier reports, calculation scripts and hash
receipts are stored separately. Publishing the study left production code,
configuration, data and deployments unchanged.
