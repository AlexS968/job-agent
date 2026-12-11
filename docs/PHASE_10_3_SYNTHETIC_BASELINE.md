# Phase 10.3 B — measured synthetic dictionary baseline

## Scope and reproducibility — 2026-12-10

This measurement increment is complete; checkpoint B is not complete. A concrete
false REQUIRED/COVERED finding requires disposition before comparison cards are
published or affected demand/coverage counts are treated as reliable. No scanner,
matcher, runtime, migration, ACL or website behavior was changed by this increment.

Base: `24ce0895b8e2dd8da039f16e0498efcd48861f65`, branch
`codex/phase10-3-dictionary-matching`, with the existing uncommitted A+B changes.
The [machine output](evidence/phase10-3/synthetic-dictionary-baseline-b-v1.json)
records exact SHA-256 identities for the measured production sources, current B
dictionary, test harness and corpus. It contains expected/actual results and
missing/extra/wrong items per fixture. The committed base alone is not the measured
source identity.

Corpus: `src/test/resources/requirements/synthetic-baseline-b-v1.json`, SHA-256
`99629a948b49a6d77fc737a27a551eb3a98d4fc9bd660b41fffec90a5dca6133`.
All 32 fixtures and annotations were frozen before execution: 26 EN, 6 DE;
14 verbatim development fixtures, 11 adaptations, 7 new synthetic texts. Eight
verbatim texts come from the A corpus. All labels were authored with development
evidence visible, not independently owner-labelled. New exact text does not mean
held-out evidence. This corpus is neither representative nor a real gold set.

Versions: `schema-v4`, `dictionary-scanner-b-v1`, `dictionary-b-v1`,
`strength-en-de-b-v1`, `constraints-en-de-b-v1`, `matching-b-v1`.
The real Java scanner, matcher, validator and reviewed 14-entry B dictionary are
used without Spring, database, network or duplicate matching logic. The annotated
input run bypasses scanning, but the matcher still derives strength/mention scope
from source; it is not an oracle with semantic interpretation disabled.

From the complete working tree, reproduce explicitly (offline dependencies must
already exist; no Docker, provider or private data is used):

```sh
./mvnw -o -B -Dtest=DictionaryBaselineMetricsTest test
./mvnw -o -B -Dtest=DictionarySyntheticBaselineTest \
  -Drequirements.baseline.base=24ce0895b8e2dd8da039f16e0498efcd48861f65 \
  -Drequirements.baseline.output=/private/tmp/phase10-3-synthetic-baseline.json test
```

The measurement test is opt-in and skips without the output property. It checks
execution validity, not an invented accuracy threshold. Compare source hashes
before interpreting a reproduced result as this exact baseline.

## Denominators and results

Skills are matched as multisets by canonical ID, or normalized original term for
unknowns, pairing repeated occurrences in source order. Duplicates are not collapsed.
Groups require exact leaf membership; defined topology is scored separately.
Constraints require exact kind and source span: an overbroad quote counts as FP+FN,
even if its conservative outcome is correct. Missing leaves/constraints are not in
detected-only accuracy denominators and remain explicit detection errors.
Root outcomes are paired by source overlap, independently of membership/outcome
agreement, so dropping an AND child cannot hide false COVERED. Null non-scoring
outcomes are reported separately. Structure + outcome requires membership, defined
topology and outcome, not all attributes or constraint spans. Undefined ratios are
JSON null, never zero errors. One ambiguous mixed-operator topology is explicitly
undefined in each run and excluded from topology accuracy.

| Measure | Scanner → matcher | Matcher on annotated input |
| --- | --- | --- |
| Skill detection TP / FP / FN | 40 / 2 / 4 | Given input, not scanner measurement |
| Skill precision; recall | 40/42 (95.24%); 40/44 (90.91%) | Not applicable |
| Group detection TP / FP / FN | 30 / 3 / 4 | Given input, not scanner measurement |
| Group precision; recall | 30/33 (90.91%); 30/34 (88.24%) | Not applicable |
| Constraint detection TP / FP / FN | 8 / 1 / 1 | Given input, not scanner measurement |
| Constraint precision; recall | 8/9 (88.89%); 8/9 (88.89%) | Not applicable |
| Strength correct on matched leaves | 37/40 | 42/44 |
| Kind correct on matched leaves | 40/40 | 44/44 |
| Requirement/mention role correct | 38/40 | 42/44 |
| Constraint interpretation on exact evidence pairs | 8/8 | 9/9 |
| Defined topology on membership matches | 29/29 | 33/33 |
| Root outcome correct | 26/31 | 30/31 |
| Structure + outcome correct | 24/30 | 29/30 |
| Non-scoring groups retained | 2/3 | 2/3 |
| REQUIRED precision; recall | 30/33; 30/35 | 33/33; 33/35 |
| False REQUIRED on matched leaves | 1 | 0 |
| Extra unsupported REQUIRED claims | 2 | 0 |
| COVERED precision; recall | 9/10; 9/13 | 12/13; 12/13 |
| False COVERED groups | 1 | 1 |
| Execution errors | 0 | 0 |

Eight fixtures have pipeline differences; three have annotated-input differences.
Zero COMPLETE-with-omission cases is not proof of completeness: PARTIAL outputs
can still contain false per-skill coverage. RELATED_ONLY has no positive labels
under this dictionary without relation entries and remains unmeasured.

## Concrete differences and impact

| Fixture | Observed difference | Annotated-input control |
| --- | --- | --- |
| `dev-unicode-001` | NFD `Café` becomes a whole-line unknown rather than the expected unknown technology name; one missing and one extra leaf/group, one unsupported REQUIRED claim. The B dictionary does not contain Café. | Correct |
| `dev-de-002` | Spring-Boot strength UNKNOWN instead of REQUIRED after `Anforderungen:`; overlapping Spring alias affects cue attribution. Outcome remains COVERED. | Same strength error |
| `skill-specific-cues` | `Java preferred and Go required`: Go is lost and the AND structure collapses; COVERED becomes NOT_ASSESSED. | Correct |
| `unsupported-level` | `Java fluent required`: constraint evidence is the whole statement instead of `fluent`. Conservative NOT_ASSESSED remains correct; exact evidence detection has FP+FN. | Correct |
| `r1-punctuated-task-boundary` | Docker after `Your tasks (day-to-day)` inherits REQUIRED/REQUIREMENT and becomes COVERED instead of UNKNOWN source mention. The heading also becomes an extra REQUIRED claim. | Docker still becomes REQUIREMENT/COVERED |
| `r3-tentative-title-cost` | `Experience building backend systems` is omitted as a title; following Java loses REQUIRED requirement scope and becomes a non-scoring mention. | Same Java role/strength loss |
| `preferred-de` | `Java ist wünschenswert` has correct PREFERRED strength but PARTIAL/NOT_ASSESSED instead of COVERED with the synthetic GOOD inventory. | Correct |
| `unknown-strength-requirement` | `Skills considered:` followed by `Java experience` is omitted; explicit experience should be an UNKNOWN-strength requirement. | Correct |

**Measured blocker requiring Owner/Architect disposition:**

```text
Requirements:
- Java
Your tasks (day-to-day)
- Docker
```

With synthetic GOOD Java/Docker inventory, Docker is falsely REQUIRED/COVERED.
The annotated-input control establishes that scanner omission alone does not
explain this: matcher raw-source scope inference also crosses this boundary.
This can misclassify requirement demand and comparison coverage; database/cache/UI
propagation was not executed in this increment. PARTIAL does not neutralize the
false per-skill claim. A narrow correction needs explicit disposition before the
next comparison increment; this measurement does not authorize that fix. Labels
and production logic were not tuned after observing it.

N4/N5 recall limits and R1/R3 completeness/scope limits remain open, not accepted
owner deferrals. R4 performance review is still required before C; one small
synthetic execution is not performance acceptance. No owner-labelled real texts
were available; the real baseline and its language coverage remain outstanding.

## Executed checks and continuation

Private logs: `/private/tmp/job-agent-phase10-3-baseline-evidence/`.
`run_baseline.sh` records the exact approved sequential commands, using
`/private/tmp/job-agent-phase10-3-b-work`; output was copied byte-for-byte to the
machine artifact linked above. Corpus freeze manifest and frozen copy were retained
before execution. Source identities are in that output.

- Harness validation: **7 passed**, no failures/errors/skips, BUILD SUCCESS
  (`harness-validation-1.log`, 2026-12-10 22:26:47 Europe/Berlin).
  Covers deliberate missing/extra/duplicate detections, wrong strength/outcomes,
  omitted AND child with false coverage, constraint evidence, undefined measures,
  and all frozen expected inputs through the actual v4 validator.
- One explicit baseline execution: **1 passed**, zero pipeline/annotated execution
  errors, BUILD SUCCESS (`baseline-1.log`, 22:26:49 Europe/Berlin).
  A passing measurement test is not a quality acceptance verdict.
- Both commands were clean first runs. No failed run, correction or Java repeat.
- Foundation, website, PostgreSQL, Docker, broad Maven and frozen-v3 suites were not
  repeated because production behavior is unchanged. Earlier results retain their
  original scope. The unrelated missing-`jwt` session-suite limitation remains.
- Changed tracked and untracked whitespace and preservation checks are recorded
  in the increment handoff. No external calls, downloads, runtime changes,
  historical processing, commit, push or PR occurred.

After blocker disposition, remaining increments are:
1. Website and Telegram vacancy-card comparisons.
2. Disabled digest implementation.
Then consolidated A+B review and required final checks. B remains incomplete;
no consolidated review, release readiness or checkpoint C approval is requested.


## Baseline and related finding corrections — 2026-12-11

**Fix increment implemented and locally verified; checkpoint B remains open.**
The before-fix report and output above remain unchanged historical evidence.
The [after-fix machine output](evidence/phase10-3/synthetic-dictionary-baseline-b-v2.json)
uses the same corpus, annotations, harness and metric definitions. Filename v2
identifies the corrected policies, not a relabelled corpus. Source hashes are
recorded in that output; runtime/integration identities and exact command history
are in [the verification record](evidence/phase10-3/baseline-correction-verification-v2.json).
Base/branch remain `24ce0895b8e2dd8da039f16e0498efcd48861f65` /
`codex/phase10-3-dictionary-matching`; the measured implementation is uncommitted.

### Complete finding-to-fix/result table

Counts in the original report overlap. Eight fixtures expose these root causes;
there were not eight independent false REQUIRED/COVERED bugs.

| Original case / applicable finding | General correction | Final evidence/result |
| --- | --- | --- |
| `r1-punctuated-task-boundary`, R1/R2 and matcher scope | Shared heading recognition admits punctuated/digit title boundaries and finite EN/DE task/stack headings, including skill-containing headings. Both scanner and matcher source-mention/active-section logic use it. It no longer creates a heading-shaped requirement. | Docker remains UNKNOWN/display-only with null outcome, including correct annotated input and falsely retained old section attribution. False REQUIRED/COVERED resolved. EN/DE task, skill-title, punctuation and long semantic-heading controls pass. |
| `r3-tentative-title-cost`, R3 | Experience/knowledge statements are recognized before tentative title boundaries; unknown substantive experience is retained as EXPERIENCE, not invented as a technology. Such a line does not end the requirement section for following skills. | Experience remains NOT_ASSESSED, Java remains REQUIRED/COVERED. Correct annotated input also preserves scope. EN/DE and required/preferred controls pass. |
| `dev-unicode-001` | Simple names admit Unicode combining marks while retaining original name/UTF-16 quote offsets. No new canonical alias is installed. | NFD Café remains an unknown TECHNOLOGY, REQUIRED/NOT_ASSESSED. Missing/extra leaf/group and unsupported REQUIRED claim resolved; separate NFD-name controls pass. |
| `dev-de-002`, N3 overlap | Another-skill detection excludes shorter aliases wholly contained in this term's occurrence. A genuinely separate occurrence still blocks ambiguous cue attribution. | Spring-Boot inherits REQUIRED; independent Spring versus Spring-Boot cue control remains UNKNOWN. Both measured paths resolved. |
| `skill-specific-cues`, N3/group structure | Strip finite strength suffixes per expression operand, retaining full original evidence. Exact named operands remain eligible in scoped expressions; the natural-language ambiguous-name guard remains on prose. | Java PREFERRED and Go REQUIRED remain separate AND children, group UNKNOWN strength/COVERED. EN/DE/reversed-order controls pass; ordinary go/R/C prose is not promoted. |
| `unsupported-level`, constraint provenance | Unsupported proficiency modifiers retain their exact token evidence. They are not mapped to an invented technology minimum. | `fluent` is exactly quoted and its check remains UNKNOWN/NOT_ASSESSED. Exact-evidence FP/FN resolved; EN/DE modifier controls pass. |
| `preferred-de` | Scanner admission and supported remainder share already recognized preferred wording, including `ist wünschenswert` / `von Vorteil`. | PREFERRED/COVERED with synthetic GOOD inventory, without a REQUIRED claim. |
| `unknown-strength-requirement`, R2 distinction | Explicit named experience/knowledge statements are scoped even without a required/preferred cue. Bare outside-scope skill bullets remain separate source mentions. | Java experience is UNKNOWN-strength REQUIREMENT/COVERED; bare stack Java is display-only. EN/DE controls pass. |
| Persisted/cache version consequences | Scanner, strength, constraints and matching move to b-v2; dictionary/schema unchanged. V51 changes configured interpretation versions and returns STALE for incompatible old extraction. Public/private refresh queries reject old capture/document versions without rescanning or rewriting them. | Runtime-role SQL and real Java pipeline tests pass; old READY/PENDING captures, documents and cached rows stay unchanged, old results cannot be CURRENT, new intake uses v2. Both enrollment floor and Telegram boundary remain unchanged. |

No original annotation was disputed, removed or weakened. The dictionary, frozen
32-fixture corpus, baseline harness/definitions and original result are byte-for-byte
unchanged. Additional regression inputs live separately in
`RequirementsBaselineCorrectionTest`, not in the frozen corpus.

### Frozen before/after metrics

Expected counts remain **44 leaves, 34 groups, 9 constraints, 31 scorable roots**;
30 roots have defined topology and scorable outcome. Detected-only interpretation
denominators increase when missing items are recovered; this follows the unchanged
metric formula, not a change to labels or denominator policy. One mixed-operator
topology remains undefined in both runs. Given-input detection in the annotated
path is tautological and is not reported as scanner accuracy.

| Pipeline metric | Before | After |
| --- | --- | --- |
| Skills TP / FP / FN | 40 / 2 / 4 | 44 / 0 / 0 |
| Skill precision; recall | 40/42; 40/44 | 44/44; 44/44 |
| Groups TP / FP / FN | 30 / 3 / 4 | 34 / 0 / 0 |
| Group precision; recall | 30/33; 30/34 | 34/34; 34/34 |
| Constraints TP / FP / FN | 8 / 1 / 1 | 9 / 0 / 0 |
| Constraint precision; recall | 8/9; 8/9 | 9/9; 9/9 |
| Strength correct on matched leaves | 37/40 | 44/44 |
| Kind correct on matched leaves | 40/40 | 44/44 |
| Requirement/mention role correct | 38/40 | 44/44 |
| Constraint interpretation on exact evidence pairs | 8/8 | 9/9 |
| Defined topology on membership matches | 29/29 | 33/33 |
| Root outcome correct | 26/31 | 31/31 |
| Structure + outcome correct | 24/30 | 30/30 |
| Non-scoring groups retained | 2/3 | 3/3 |
| REQUIRED precision; recall | 30/33; 30/35 | 35/35; 35/35 |
| False REQUIRED; extra unsupported REQUIRED claims | 1; 2 | 0; 0 |
| COVERED precision; recall | 9/10; 9/13 | 13/13; 13/13 |
| False COVERED | 1 | 0 |
| Fixtures with measured differences | 8/32 | 0/32 |

| Matcher on annotated input | Before | After |
| --- | --- | --- |
| Strength correct | 42/44 | 44/44 |
| Requirement/mention role correct | 42/44 | 44/44 |
| Constraint interpretation | 9/9 | 9/9 |
| Defined topology | 33/33 | 33/33 |
| Root outcome correct | 30/31 | 31/31 |
| Structure + outcome correct | 29/30 | 30/30 |
| Non-scoring groups retained | 2/3 | 3/3 |
| REQUIRED precision; recall | 33/33; 33/35 | 35/35; 35/35 |
| False REQUIRED; extra unsupported REQUIRED | 0; 0 | 0; 0 |
| COVERED precision; recall | 12/13; 12/13 | 13/13; 13/13 |
| False COVERED | 1 | 0 |
| Fixtures with measured differences | 3/32 | 0/32 |

Zero execution errors in both paths; **all eight original cases resolved, zero new
measured differences**. These are development-informed synthetic results, not
independent real-world acceptance, a quality threshold or a completeness guarantee.
RELATED_ONLY has no positive labels under the unchanged B dictionary and remains
unmeasured. Unsupported/undefined measures are not converted to zero errors.

### Additional regressions and integration evidence

Nine separate JUnit regression methods cover the corrected roots and nearby EN/DE
controls: punctuated/digit/skill-containing headings (including a long task heading),
annotated source mentions with/without an old heading, real experience statements
under required/preferred sections, unknown NFD names, nested versus separate aliases,
per-operand cues and AND structure, exact unsupported modifier evidence, German
preferred phrases, unknown-strength requirements versus bare mentions, negation,
ambiguous mixed operators and ordinary ambiguous-name prose. **All 9 passed** on
final production code; expected semantic assertions were not tuned to outputs.

The Java persistence test additionally supplies synthetic GOOD Java/Docker
inventory, imports two new sources, stores v2 public facts/private comparisons,
and verifies Docker is non-scoring while only Java enters the Interested demand
result. Its feedback setup uses valid legacy rows and the explicit existing
legacy-owner predicate, not a fabricated partial review-v1 payload. The separate
actual-application-role test verifies capture/refresh with the existing V50 grants;
reader SQL checks STALE without direct evidence-table access. No ACL expansion.

Execution/failure/correction history (private logs under
`/private/tmp/job-agent-phase10-3-baseline-fixes/`):

1. Real SDK SQL-harness import and existing-image inspection passed. No dependency
   installation/download, image pull, SDK/JWT stub or provider call.
2. `pure-1.log`: 70 tests, 1 failure + 1 error, BUILD FAILURE. New controls found
   experience prose being accepted as an unknown technology under Preferred skills
   and missing scanner admission for `von Vorteil`. Code corrected; labels unchanged.
   Other classes passed, including harness validation 7, strict contract 11 and
   dictionary 4.
3. `pure-2.log`: only affected regression/scanner/matcher/B-contract classes rerun,
   **48 passed**, BUILD SUCCESS (9 + 20 + 12 + 7). No later production edit.
4. `sql-main-1.log`: Docker startup rejected in sandbox, **0 tests executed**.
   The same approved scope was resumed outside the sandbox.
   `sql-main-2.log`: **3/3 passed**; `sql-reverse-1.log`: **3/3 passed**.
5. `integration-1.log`: 102 tests, 2 fixture errors, BUILD FAILURE. The new
   Greenhouse fixtures used nonnumeric posting IDs; corrected to valid synthetic
   numeric IDs. Six migration-count consumers passed (92 tests) in this run:
   SyntheticIngestionIT 12, LeverIngestionIT 16, OutboxMigrationIT 1, OutboxIT 21,
   GreenhouseIngestionIT 18, RuleEvaluationIT 24. They were not repeated.
6. `integration-2.log`: **SkillsPipelineIT 10/10**, followed by previously unexecuted
   **BatchStartupIT 21/21**, offline verify BUILD SUCCESS. LocalImagesOnlyPullPolicy
   is confirmed in logs; all seven migration-count classes now verify 51.
7. Strengthened the same affected pipeline method to assert persisted private
   coverage and actual demand. `pipeline-final-1.log` failed because the fixture
   attempted a partial nonlegacy feedback context. Fixed the fixture to use the
   existing explicit legacy-owner contract; no database validation was weakened.
   `pipeline-final-2.log`: **1/1 passed**. No other successful class repeated.
8. `baseline-after-1.log`: final frozen measurement **1/1 passed**, zero execution
   errors, BUILD SUCCESS, 2026-12-11 10:14:03 Europe/Berlin. Exactly one after-fix
   corpus run; no post-measurement semantic production edit or label tuning.
   Whitespace verification then found one extra blank line at V51 EOF; removed
   without changing SQL semantics. No unnecessary SQL/Java rerun.

Exact commands/source identities and whitespace/preservation outcome accompany the
verification record. The original source SHA list plus the new output identify
both sides; HEAD alone is insufficient for this uncommitted A+B work.

### Versioning, release and remaining limits

- V1–V50 are unchanged. Additive V51 updates only skills interpretation versions
  and the existing card-state function, retaining signature, SECURITY DEFINER,
  narrow search_path and existing ACLs. It changes no dictionary, raw record,
  owner assessment/history, schedule, credentials, capture floor or intake boundary.
- Capture metadata becomes `dictionary-scanner-b-v2/rendered-text-b-v1`; strength,
  constraints and approved matching policies are b-v2. Schema-v4 and dictionary-b-v1
  remain unchanged. No old cached interpretation is silently marked current.
- Old b-v1 captures remain historical/stale (API state `STALE`); batch skips their
  text and old cached envelopes. New b-v2 envelopes remain immutable and can be
  re-compared against owner inventory under the existing batch contract.
  A future repair/re-extraction of old captures requires separate authorization
  and a versioned derivation design; it is not implemented by a hidden rescan here.
- The eventual A+B release must migrate V50/V51 and deploy compatible code together,
  keeping affected batch execution paused through the mixed-version interval per
  the existing coordinated release procedure. No extra deployment is performed or
  authorized by this fix; use the existing reviewed pipeline after publication.
- R1/R3 **measured concrete failures** are resolved by the controls above. Arbitrary
  unrecognized headings/prose are still a finite-parser recall boundary, not a
  general language-understanding claim. N4/N5 are retained category-only recall
  observations: their full original text is not present in the retained handoff;
  no invented per-ID fix or owner acceptance is asserted. N2 remapping, N1 version
  equality, N6 language evidence, AND/OR and conservative negation retain passing
  affected contract tests. R4 pre-C section-scan performance review remains open;
  no optimization/performance acceptance is claimed here.
- Real owner-labelled texts/labels remain missing. Missing-jwt session-suite
  limitation remains unchanged; no substitute/stub/install. Unrelated website,
  Telegram, frozen-v3 pilot and full project suites were not rerun. No AWS/provider/
  model/Ollama/Telegram operation, historical scan/backfill, deployment, commit,
  push or PR occurred. BUG-001/003 remain open; retained 2026-12-10
  NO_SUITABLE_DATA evidence is reused, with no new observation in this offline task.

Remaining feature increments: (1) website and Telegram vacancy-card comparisons,
(2) disabled digest implementation; then consolidated A+B review and required final
checks. This is a completed correction increment, not checkpoint-B completion or
an invitation for consolidated A+B review.
