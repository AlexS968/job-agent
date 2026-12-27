# Skills table and matching v2.0 — local implementation handoff

> Historical record. Phase 10.3 — CLOSED. See the [production operator guide](PRODUCTION_LLM_HANDOFF.md) for current behavior.

Base: merge 64521a8d1df993ce9ed8eb45b14cb7a423001127 (PR #120), including 676fc6cdb3ae6cc2a4542f059b3c469bc5239646. Branch: codex/skills-ui-scoring-v2. The two normative documents were transferred by content; see SKILL_MATCH_ADDENDUM.md for the Architect's rule dispositions. The older checked-out documentation branch has unrelated owner edits and remains in place. The isolated UI prototype remains separate.

## Review map

- The protected page, skills handlers and presentation tests are in infra/page. The compact inventory uses alphabetical SQL pagination, the distinct Interested sample, evidence completeness and an editable H/S classification. The row contains its editor and expandable history. The old proficiency receipt format remains on its original write path.
- V57__versioned_skill_assessments.sql adds an account revision, journal, current v2 assessments, immutable calculation snapshots and narrowly granted functions. Original V1–V55 files remain intact. V56 exists as an isolated prototype; the merged tree contains no V56. We did not inspect any deployed database. The tested upgrade starts from V55. A database carrying an independently applied V56 requires its actual Flyway history and definitions to be reconciled before using this upgrade.
- The Java scoring package contains the versioned constants, deterministic requirement extraction, specialist qualification decisions and calculator. SkillScoreRefresh runs from the existing batch. A pending or expired result cannot substitute for a current calculation. A malformed supplementary row is deferred while later eligible rows can proceed. Account activation, assessments and dated overrides retain separate exact request identities. The page and Telegram use the stored result. Existing non-skill browse admission still applies.
- The draft table and local recovery layout were adapted. The draft theory/practice scale, draft V56 and nonzero-score fallback were replaced. Unknown and zero remain distinct. No automatic mapping of legacy or prototype scale values is part of the migration.

## Owner confirmation

1. Sign in, open Skills, select the desired scope and open Edit beside a skill. Review the original level and its scale. Expand Level definitions if needed.
2. Choose a v2 level explicitly. Legacy NONE suggests 0, BASIC suggests 1/2, GOOD suggests 2/3 and EXCELLENT suggests 3/4. Use the factual editor for language, certificate or education. Save and wait for confirmation beside that row. History records the write. A prior uncertain save can be reopened and retried with its original payload.
3. Select **Enable new skill matching** when ready to switch the account. Individual assessments do not switch it. Unconfirmed skills remain unassessed. After switching or editing, the page shows Pending until the existing batch has produced a calculation for the current inputs.

## What was observed

The previous UI had a global unresolved-request state and a detached editor. Those behaviors explain the recovery and focus symptoms. There is no receipt or HTTP trace establishing why the owner's original save went unconfirmed. In the local Chrome scenario the synthetic endpoint persisted a request, returned 503 and recognized the same request after reload. The editor displayed Saved only after the confirmed receipt. This scenario establishes recovery from that failure mode.

| Check | Result and coverage |
|---|---|
| Offline Maven and real local PostgreSQL | 121 Surefire cases and 21 BatchStartupIT cases passed on the integrated revision. The final Java repeat passed 30 cases across SkillMatchCalculatorTest, SkillsPipelineIT and SkillsRefreshIsolationTest after changes to explanations, override accumulation and per-row error isolation. These runs overlap. |
| T1–T14 | All 14 vectors including T2b/c, T3b, T5b/c and T6b passed in eight calculator/extractor test methods. Additional assertions cover the empty baskets, years boundaries, qualification decisions and deduplication. |
| PostgreSQL runtime and migration | Final group: 8/8. Covered a V55 synthetic upgrade with a pre-existing assessment, zero implicit conversions, real writer replay, explicit activation, full precision ordering, reader and worker privilege boundaries, distinct profile union and stale stored-card rejection. The Java pipeline additionally checked old and new calculation snapshots side by side. |
| Website and Telegram | Node presentation and session-client tests 76/76; Python page handler, comparison, permissions and Telegram tests 69/69. The five Telegram comparison tests were repeated after the final explanation rendering edit. |
| Actual Chrome | 32 synthetic skills, 20+12 alphabetical pages, row-local edit, Save/Cancel, history, committed write with lost confirmation, reload/retry and explicit activation. A 375px viewport and a representative scored vacancy with expanded evidence passed. Chrome used the production presentation code with a local synthetic HTTP service. Real persistence was tested separately in PostgreSQL. |

Browser evidence: [table](evidence/skill-match-v2/skills-table.png), [editor](evidence/skill-match-v2/skills-editor.png), [scored vacancy](evidence/skill-match-v2/scored-vacancy.png).

## Failure and correction record

Initial migration fixture parsing exposed a stray delimiter; the corrected migration ran against PostgreSQL. Permission-contract tests exposed identifiers outside the existing release parser's grammar; function/table names were corrected. Presentation assertions inherited from the earlier scalar editor were updated, including a separate exact legacy retry. Chrome initially failed to reach the isolated loopback fixture; the browser DNS rules were corrected. The 375px check then exposed a 430px mode selector; constraining the control's grid track fixed the overflow. Later successful results cover these corrections.

## Limits for independent review

- RQ-5/6: observable criteria and aliases are deterministic and finite. Ambiguous slash wording and overlapping groups that cannot be represented without double counting are retained as unresolved evidence. No new dictionary entries, provider requests or historical acquisition were added.
- EX-1–8: Telegram is a bounded rendering; fuller evidence and editing use the protected website. Its explicit-zero link opens a draft for owner confirmation. Check the interaction on the Telegram client as part of later authorized acceptance. English specialist reason codes and some technical state names can still appear in translated details.
- MG-4: suggestions are displayed beside the explicit selector. The owner chooses and saves each assessment, including NONE. There is no bulk migration.
- RK-3/4: the primary ranking and priority counts share the existing Telegram-visible selection. Website observations outside that population need product review if they are expected to contribute to assessment-impact counts. The local DB test established full-precision ordering. The complete cross-profile union-of-overlaps ranking matrix was not independently exercised.
- This is synthetic local verification. Original owner write causality, PR CI/Sonar, production schema history, released artifacts, live matching and owner acceptance remain unverified. Digest delivery remains disabled.

## Architect-approved correction pass — final local evidence

This section supersedes the earlier implementation's population, global-freshness,
localization and disconnected-browser limitations. Earlier runs and screenshots
remain historical evidence; they are not represented as final-source results.
Base and branch remain unchanged. V58 is additive; V1–V57 remain byte-identical.
The approved calculator and numerical coefficients were preserved.

### Population and freshness contracts

The shared actionable population is an explicit SQL contract, not a call to
`telegram_selection`: authorized account/profile, current source/input context,
post-boundary first observation, compatible independent admission/eligibility,
not expired/unavailable, not conclusively excluded and no latest Not interested.
Missing skills capture does not itself exclude an otherwise actionable vacancy.
The website ranks every actionable observation. Channel-specific Telegram list
membership can be narrower. Other website observations remain accessible and
appear only in Other observations under Skill match; they do not increase active
assessment priorities. Chronological views preserve chronological ordering.

Account revision remains the write CAS. Calculation freshness instead validates
all canonical source dependencies, including unassessed alternatives,
classification, current source/context, dated source-scoped overrides and policy
identity. Unrelated assessment writes leave unaffected calculations current.
Current actions read the authoritative write revision before sealing; a sealed
uncertain payload is never rebased. Classification invalidates extraction where
importance can change. Old snapshots without dependency provenance remain stored
and require recalculation; this alone does not make their capture stale.
Retained requirements may support labelled pending priorities only with valid
source/context and extraction/classification provenance. They never supply an old
score as a current score. Refresh alternates recent and durable oldest-work lanes;
only the old lane advances its persistent cursor, including failed attempts.

### Finding disposition

| Finding | Implemented correction / evidence | Main files |
|---|---|---|
| F1 | Explicit shared population; Others last; independent exclusions retained; actual 602 shared vs 2 Telegram members fixture | V58, handler, app, SQL tests |
| F2 | Absent capture NO_EVIDENCE; non-READY status retained; source mismatch STALE; eligible READY/no-calculation PENDING; non-actionable not recommended | V58, SQL tests, page/Telegram copy |
| F3 | Independent floor provenance survives years and duplicate mentions; good + 5 years retains target 4/floor 3; level 2 MINOR | ScoringRequirements, calculator tests, SkillsPipelineIT |
| F4 | Per-canonical dependencies, shared-source override identity, insert-time race checks, immutable coexistence, retained priorities and progress under failure | V58, SkillScoreRefresh, SkillsRefreshService, SQL/isolation tests |
| F5 | Account/vacancy/source-context override shared DE/AT; original profile retained in journal; ALL DECIDE required | V58, SQL tests, app |
| F6 | EN/DE/RU system notes, eligibility, qualification facts/reasons, effects and points; quotes unchanged | telegram_browsing, test_comparisons |
| F7 | Required unknowns before preferred; OR-aware item effects, contextual links; zero is an explicit unsaved draft | refresh projection, app, Telegram, SQL/Node/browser tests |
| F8 | Explicit Skill match; implicit activation default; persisted explicit chronological choice; filtering and ordering before and after paging | handler, app, SQL/Node/browser tests |
| F9 | Editor position shares the real active/retained inventory population and A–Z order; no injected duplicate row | V58, SQL/browser tests |
| F10 | Separate classification pointer/journal; no false assessment confirmation or suppressed suggestion | V58, app, SQL/browser tests |
| N1 | Versioned JSON word targets, CEFR and classification defaults consumed by Java and SQL under the same policy identity | scoring-rules-v2.json, SkillMatchPolicy, V58 |
| C1–C2 | Real extraction → persisted MINOR/yellow and SEVERE/orange; good/expert/years and floor cases | calculator tests, SkillsPipelineIT |
| C3–C4 | Persisted pending priorities, overlapping vacancy unions, DE/AT/All distinct counts, Telegram member order and actionability | SQL integration tests |
| C5 | Mandatory Java retained for “Java required; Java or Kotlin preferred”; unresolved preferred overlap reported, not double counted | ScoringRequirements, calculator tests |
| C6 | Final-source broad selected Maven/startup and full affected Python/Telegram/SQL suites; source manifest for each run | external verification receipts |
| C7 | Canonical app columns/helpers and exact runtime function grants; fixture-only app grants removed; GRANT OPTION/default-privilege boundaries checked | V58, skills_permissions, release ACL grammar, SkillsPipelineIT |
| C8 | Bounded local EXPLAIN ANALYZE on 602 observations, 600 stored derivations, 200 stale; actual Java selection query included | SQL volume test, retained private plans |

**Concrete unresolved topology (RQ-2/6):** mandatory `{Java}` overlaps preferred
`OR{Java,Kotlin}`. Scoring both would award Java twice; discarding the standalone
would erase independently established mandatory evidence. The required Java stays
assessable/scored. The preferred relationship and its quotations remain unresolved,
without invented flattening or a second contribution. Conversely a required
`OR{Java,Kotlin}` plus preferred Java retains the required group and enriched Java
evidence without a duplicate preferred contribution.

### Connected browser evidence

Chrome loaded the production page and called the production handler through a
loopback bridge backed by an isolated PostgreSQL database. The bridge replaces
only the Data API transport and synthetic authentication context; real statements
execute under the page reader/writer roles. Canonical migration/operator grants
are used. No live Cognito, Data API, Telegram or production acceptance is claimed.

The fixture contains 32 actual dictionary skills, two alphabetical pages, a legacy
assessment and representative immutable calculation records. It verifies immediate
row adjacency of the inline editor, Save/Cancel, history, classification-only then
explicit migration confirmation, account activation, persistence on reload,
committed write with lost response and exact UUID replay, explicit-zero draft
without a write until Save, current-head correction despite an older unaffected
calculation snapshot, scored explanation, explicit chronological sorting and a
375px viewport. Java persistence/projection integration separately verifies the
calculator-to-stored-result path; browser seed records do not substitute for it.

### Failure and correction history

The retained execution directory contains every failed/pre-final run and repeat.
Failures included copy permissions, a Java shadowed package name, Flyway placeholder
parsing, PostgreSQL generated-expression immutability, deduplication, SQL alias
ambiguity, runtime-role fixture setup, allowed-role GRANT OPTION, oldest-cursor
fairness, explicit source/input fixture identity, DOM fixture dataset support and
browser synthetic-session expiry. Each was corrected and followed by affected
checks. The connected browser additionally exposed a real stale-CAS activation
button: new activation now reads current inventory authority before sealing its
request; exact retries remain immutable. The volume check exposed repeated
population evaluation in refresh selection; materializing shared inputs reduced
that measured query substantially. Final results below postdate those edits.

The owner's original unconfirmed save still has no retained HTTP/receipt trace
establishing its cause. Reproduced local lost-confirmation recovery is evidence for
that failure mode, not a claim about the original incident.

### Remaining gates and limitations

- Development-informed synthetic fixtures are not real owner-labelled gold or R4
  acceptance. Query timings are local measurements, not production throughput or
  a guarantee for larger datasets. Deterministic recall and unsupported topology
  limits remain visible for disposition; no dictionary expansion was used.
- Versioned sources and historical snapshots are preserved; no acquisition,
  historical rescan/backfill, paid output invalidation or implicit level conversion.
- PR CI/Sonar and exact release artifact/image security checks remain later gates.
  No remote gate result is claimed here. Production role memberships, actual
  Flyway history (including any prototype V56), deployment and owner acceptance
  require their own authorized release review.
- BUG-001/003 real-data observation requirements remain outstanding. Checkpoint C,
  real gold, recall-limit and R4 dispositions are unchanged. Digest stays disabled;
  the existing narrow queue policy artifact is preparation only, not installed.
- Telegram live interaction and owner confirmation remain required. No merge,
  release or checkpoint-B completion is asserted by this implementation handoff.

### Final-source execution results

Tested input identity: `e00e3a883a7b71367e37332abd6164d54aee9e8235bb9be35a7568ea4b8584aa`. All nine sequential stages below completed
with exit 0 on this exact frozen source. Only documentation/evidence receipts were
added afterwards. The source manifest and commands are retained with this handoff.
No failed/pre-fix result is included in this final-pass table.

| Stage | Final result |
|---|---|
| Java preflight | 33/33 |
| SQL preflight | 10/10 |
| Broad affected offline Maven | 260/260 Surefire + 21/21 BatchStartupIT, zero skips |
| Full Website Node | 92/92, zero skips |
| Full Website Python | 271/271, including all 13 real JWT/session cases and complete PostgreSQL main module |
| Full PostgreSQL reverse | 123/123, fresh isolated database |
| Full Telegram Python | 101/101 |
| ACL/operator/release/packaging contracts | 103/103 |
| Actual PostgreSQL-backed Chrome | Passed, 32 dictionary entries and connected save/recovery flow |

These suites overlap and are not added into a misleading unique-test total.
Environment/imports and existing local-image inspection passed earlier; no images
or dependencies were downloaded. PostgreSQL uses `--pull=never`; Testcontainers
uses the actual LocalImagesOnlyPullPolicy; Maven uses `-o`. Real local DynamoDB
backs session tests. Fixture containers are cleaned up. The unchanged frozen
synthetic baseline was not rerun: measured scanner/matcher/corpus files are
byte-identical and prior measured evidence is preserved. New v2 extractor and
calculator regressions ran in the named suites. No remote Sonar or CI was invoked.

Evidence: [results](evidence/skill-match-v2-correction/verification.json),
[source manifest](evidence/skill-match-v2-correction/tested-source-manifest.json),
[commands](evidence/skill-match-v2-correction/commands.txt),
[query plans](evidence/skill-match-v2-correction/volume-plans.txt),
[table](evidence/skill-match-v2-correction/skills-table.png),
[inline editor](evidence/skill-match-v2-correction/skills-editor.png),
[scored vacancy](evidence/skill-match-v2-correction/scored-vacancy.png).

Final reverse-order volume timings (ranking / priorities / actual refresh selection): 1613.308 / 2771.380 / 485.946 ms. Dataset: 602 observations, 600 derivations, 200 stale; local synthetic, one bounded query measurement per path. Initial refresh selection was 149872.8 ms before shared population/freshness materialization. Full plans are retained; this does not close R4.

### Final fixture-only repeat and transfer receipts

After the complete sequential run, screenshot inspection found that the browser
fixture had labelled every synthetic entry TECHNOLOGY, including Leadership.
Only the two browser fixture files changed: interpersonal examples now use
COMPETENCY, with explicit Soft and Unclassified assertions. The final connected
browser repeated successfully in 14.678 seconds. Production Java/SQL/page/Telegram
sources remained byte-identical to the complete-run manifest; the other eight
stages therefore retain their applicability. This is a separate affected repeat,
not a claim that the complete suite reran after those fixture edits. The updated
screenshots and [fixture receipt](evidence/skill-match-v2-correction/browser-fixture-repeat.json)
identify the tested delta. [Full runner](evidence/skill-match-v2-correction/verification-runner.py)
and [affected repeat runner](evidence/skill-match-v2-correction/browser-repeat-runner.py)
retain the exact local environment/resource commands.

The first guarded transfer stopped before copying because one target Java file
carried a verified intermediate hash rather than the first-transfer hash. It
matched three retained manifests; its copy was preserved before reconciliation.
No unknown owner edit was overwritten. The whitespace driver also initially
treated no-index diff status 1 as a failure despite empty diagnostic output; the
corrected check accepts the documented difference status and still rejects every
whitespace diagnostic/error. Tracked and untracked checks passed. Final target
parity and preservation receipts are under /private/tmp/skills-v2-correction.

## Architect publication disposition — 2026-12-12

The owner supplied the affected independent re-review and authorized publication
preparation. The Reviewer reported F1–F10 and N1 resolved, C1–C8 addressed
(C8 measured, not closed), no blocking source defects in the affected scope,
and readiness for local commit and PR. This records that review and disposition;
it is not a new independent audit or release authorization.

Non-blocking observations O1–O8 are carried in [the bug register](BUGS.md#skills-matching-v20--accepted-publication-follow-ups-2026-12-12).
They do not reopen this correction pass or trigger additional pre-PR suites.
O7 records the current DECISIONS default (skill matching); explicit chronological
sorting remains available. It is not a claim that chronological order is the
default. O8 clarifies that the browser used 32 synthetic dictionary entries in
real isolated PostgreSQL, not 32 entries in the production dictionary; its scored
cards were seeded, with Java calculation/persistence covered separately.

GitHub CI/Sonar must run on the published commit. Release artifacts/security,
production role and Flyway-history reconciliation (including any independent V56),
performance/R4 disposition, live Telegram and owner acceptance remain open.
Checkpoint B/C, real gold, recall limits and BUG-001/003 remain open. No account
activation or digest delivery activation is authorized by publication.

## CI portability correction — 2026-12-12

Base: `2f9f3b285466e8f3d25200822abd566f9f0565c2`, branch
`codex/skills-ui-scoring-v2`. CI run 49016882390 failed when the volume test tried
to create its macOS-only default evidence directory on Linux. Only test/fixture
paths changed; application logic and migration files remain unchanged.

- The volume test now uses `tempfile.mkdtemp` when
  `SKILLS_CORRECTION_EVIDENCE` is absent. An explicit override still selects the
  exact requested directory. Assertions and write-error propagation are unchanged.
- Both executable browser fixtures derive their repository location from their
  own file. The Node runner accepts `SKILLS_BROWSER_PYTHON` (default `python3`),
  `SKILLS_BROWSER_CHROME` (standard macOS Chrome or `google-chrome` on other
  platforms), and `SKILLS_BROWSER_EVIDENCE` (default unique OS temp directory).
  It passes the selected evidence directory to Python; screenshots, container
  receipts and SQL errors use that directory. No Alex-specific paths remain in
  the current executable fixtures. Historical evidence runners retain their
  original command paths as dated receipts.

Final-source checks, executed sequentially using existing local PostgreSQL with
`--pull=never`, real SDK imports and no downloads/external API calls:

| Check | Result |
|---|---|
| Python AST and Node `--check` | PASS |
| Volume test, `SKILLS_CORRECTION_EVIDENCE` unset | 1/1, 9.592 s; nonempty plans file in OS temp |
| Full `infra.page.test_sql_integration`, explicit evidence override | 123/123, 182.321 s; nonempty plans file at override |
| Connected 32-skill browser from a different cwd, configurable Python/Chrome, evidence unset | PASS, 14.594 s; all three screenshots and container receipt written |
| `git diff --check` | PASS |

Exact commands, source hashes and output paths are retained in
`/private/tmp/job-agent-ci-portability/{verify.py,tested-source.json,receipt.json}`;
per-stage logs are in the same directory. Tested source identity:
`893e6013cc968d1f41fe81b8255b18cf47fb98c3a07e77aa994c347595fbcecf`.
Only this documentation note was added after those source-guarded runs. There
were no local test failures in this correction pass. No unrelated Java, Telegram
or reverse-order suites were repeated because their execution logic is unchanged.
Local verification ran on macOS, not a Linux runner; a subsequent GitHub CI run
is still required before claiming that the remote failure is resolved. No
production operations, commits or pushes occurred; digest remains disabled.

## PR #121 Sonar maintainability / coverage correction — 2026-12-12

Base: `10e7ab92cd427d278adb83eb6123821704bd7a04`, branch
`codex/skills-ui-scoring-v2`; owner-confirmed remote run 49020060735 reported
79.8% new-code coverage (80% required), A reliability/security/maintainability
ratings, and the 15 targeted HIGH maintainability findings. This pass does not
claim a replacement remote analysis.

| Targeted finding(s) | Correction |
|---|---|
| S3776 ScoringRequirements.extract | Explicit line context, logical separator tracking and coherent target/floor/years/language constraint interpretation |
| S3776 ScoringRequirements.deduplicate | Group/term indexing, standalone redundancy and overlap classification separated from snapshot assembly |
| S3776 SkillMatchCalculator.calculate | Ordered basket aggregation, contribution projection and section selection; formulas unchanged |
| S3776 SkillScoreRefresh.next | Load owner/dependency/override evidence, derive assessment/projection/validity and persist a complete calculation snapshot |
| S3776 SkillScoreRefresh.overridden / qualification | Group/target correction and factual certificate/education interpretation separated, without changing scope or floors |
| Six S1192 literals | Named default/explicit provenance and overrides/importance/level/expiry keys |
| Three S3973 locations | Explicit braces for classification and projection loops/conditionals |

Public signatures, transaction ownership and the order of JDBC operations remain
unchanged. All seven SQL text blocks and the complete formula-constant block were
compared with the base and are unchanged. No policy/version change is needed for
this behavior-preserving refactor. Historical snapshot/receipt semantics and
applied migrations are untouched. No suppression, threshold, exclusion or
dependency/configuration change was introduced.

Retained prior JaCoCo XML identified uncovered education interpretation, weak
certificate/override branches and policy classification/error handling. New
SkillMatchPolicyTest, ScoringRequirementsTest and SkillScoreRefreshTest cover
vocabulary validation, deterministic defaults, exact evidence offsets, years/floor
provenance, negation, observable soft criteria, unresolved dependencies, certificate
expiry/validity, academic type/level/field, language facts, accumulated corrections,
OR-aware effects, no-work, rejected saves and failed inserts. The refresh unit
fixture replaces only JDBC transport; it does not pretend to validate SQL races
or authorization. Existing SkillsPipelineIT validates real PostgreSQL persistence,
roles and transaction behavior; SkillsRefreshIsolationTest preserves isolation.

Final command (existing local images inspected once, offline and actual no-pull):
```sh
TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy \
TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 \
./mvnw -o -B \
  -Dtest=SkillMatchPolicyTest,ScoringRequirementsTest,SkillScoreRefreshTest,SkillMatchCalculatorTest,SkillsPipelineIT,SkillsRefreshIsolationTest \
  test org.jacoco:jacoco-maven-plugin:0.8.15:report
```

Final result: **48 passed, 0 failures/errors/skips**, including all preserved
T1–T14/subcase assertions. Source identity:
`9a710b1dfd0fd64e56e72c956843e3e719c13fb23926e4d14a04a42039f8ee41`. Each selected class ran on the final edited Java source.
A fresh JaCoCo execution file was used; earlier execution data was archived.

| Entire affected source file, including nested classes | Lines | Branches |
|---|---|---|
| SkillScoreRefresh.java | 222/222 (100.0%) | 122/131 (93.13%) |
| SkillMatchPolicy.java | 27/29 (93.1%) | 25/26 (96.15%) |
| SkillMatchCalculator.java | 96/98 (97.96%) | 109/121 (90.08%) |
| ScoringRequirements.java | 201/202 (99.5%) | 184/201 (91.54%) |

This is the six-class focused test scope and whole-file local JaCoCo coverage,
not Sonar's PR/new-code coverage or a full-project coverage claim. Resource
loading/identity failure paths in SkillMatchPolicy remain partly uncovered;
tests do not manufacture broken packaged resources just to execute those lines.
Exact commands, manifests, final XML/HTML report and failures are retained under
`/private/tmp/job-agent-pr121-sonar/` (report: `work/target/site/jacoco/`).

Execution history: the first attempt failed compilation because a short JDBC
lambda was ambiguous between callback/extractor overloads; an explicit void block
fixed it. The next 48-test pass predates the final coherent context-record cleanup
and remains separate evidence. All 48 tests and JaCoCo were repeated after that
cleanup; earlier execution data was not merged. Documentation was added only
after the final source-guarded run. Tracked/untracked whitespace and guarded
source transfer are recorded with the final receipt.

Request affected independent review of these refactors, regression tests and
coverage evidence. New remote Sonar analysis must confirm new-code coverage
>=80% and resolution of the targeted HIGH issues; no local Sonar result is
claimed. No broader suites were repeated: UI/Python/Telegram, migrations and
release behavior are byte-identical. All existing B/release/C/activation gates,
real-gold/R4/recall and BUG-001/003 observations remain open; digest stays disabled.
No production/external calls, downloads, commits, pushes or PR actions occurred.

## PR #121 final Sonar annotation correction — 2026-12-12

Base `c41615050fbc5f8c663fd783127ce41e4079c0e3`, branch
`codex/skills-ui-scoring-v2`; initially clean. The owner supplied verified remote
new-code coverage 95.6% PASS, Reliability C FAIL, security/maintainability A and
27 open issues. Read-only GitHub metadata confirmed this PR head. A complete
Sonar REST issues/search read with pullRequest=121, resolved=false and ps=100
returned pagination total 27 and all 27 records; annotation limits were not used.
The downloaded inventory and exact issue mapping remain in
`/private/tmp/job-agent-pr121-final-sonar/{issues.json,issue-to-change.json}`.

### Issue-to-change mapping (base lines)

| Issue | Rule | Location | Correction |
|---|---|---|---|
| AaJsH82j2JiwiDhI6q79 | S1659 | ScoringRequirements.java:91 | Separate each reported declaration while preserving initializer values/order. |
| AaJsH82j2JiwiDhI6q7- | S1659 | ScoringRequirements.java:188 | Separate each reported declaration while preserving initializer values/order. |
| AaJsH82j2JiwiDhI6q7_ | S1659 | ScoringRequirements.java:189 | Separate each reported declaration while preserving initializer values/order. |
| AaJsH82j2JiwiDhI6q8A | S3358 | ScoringRequirements.java:262 | Use mergedFloor branches preserving explicit-floor precedence. |
| AaJsH82j2JiwiDhI6q8B | S3358 | ScoringRequirements.java:262 | Use mergedFloor branches preserving explicit-floor precedence. |
| AaJsH86L2JiwiDhI6q8C | S1659 | SkillMatchCalculator.java:88 | Separate each reported declaration while preserving initializer values/order. |
| AaJsH86O2JiwiDhI6q8F | S9358 | SkillScoreRefresh.java:219 | Move the fact/level choice inside the single JsonNode.path operation. |
| AaJr7VXNXRVGonqd72m7 | S6213 | QualificationEvidence.java:21 | Rename the restricted record parameter to held; qualification rules unchanged. |
| AaJr7VSbXRVGonqd72me | S6397 | ScoringRequirements.java:27 | Replace jahre[n]? with equivalent jahren?. |
| AaJr7VSbXRVGonqd72mf | S6353 | ScoringRequirements.java:27 | Replace [0-9] with ASCII-equivalent \d under unchanged (?iu), without UNICODE_CHARACTER_CLASS. |
| AaJr7VSbXRVGonqd72mg | S6353 | ScoringRequirements.java:27 | Replace [0-9] with ASCII-equivalent \d under unchanged (?iu), without UNICODE_CHARACTER_CLASS. |
| AaJr7VSbXRVGonqd72mh | S6353 | ScoringRequirements.java:30 | Replace [0-9] with ASCII-equivalent \d under unchanged (?iu), without UNICODE_CHARACTER_CLASS. |
| AaJr7VSbXRVGonqd72mi | S6353 | ScoringRequirements.java:30 | Replace [0-9] with ASCII-equivalent \d under unchanged (?iu), without UNICODE_CHARACTER_CLASS. |
| AaJr7VSbXRVGonqd72mr | S1659 | ScoringRequirements.java:235 | Separate each reported declaration while preserving initializer values/order. |
| AaJsH86L2JiwiDhI6q8D | S3398 | SkillMatchCalculator.java:55 | Move resolve into its sole consumer, Totals; algorithm and enum ordering unchanged. |
| AaJr7VXMXRVGonqd72m4 | S1659 | SkillMatchCalculator.java:70 | Separate each reported declaration while preserving initializer values/order. |
| AaJr7VXJXRVGonqd72m3 | S3358 | SkillMatchPolicy.java:24 | Use equalsIgnoreCase branches preserving native/none Unicode case behavior. |
| AaJr7VXJXRVGonqd72my | S1659 | SkillMatchPolicy.java:52 | Separate each reported declaration while preserving initializer values/order. |
| AaJr7VXJXRVGonqd72mz | S1659 | SkillMatchPolicy.java:53 | Separate each reported declaration while preserving initializer values/order. |
| AaJr7VXJXRVGonqd72m0 | S1659 | SkillMatchPolicy.java:54 | Separate each reported declaration while preserving initializer values/order. |
| AaJr7VXJXRVGonqd72m1 | S1659 | SkillMatchPolicy.java:55 | Separate each reported declaration while preserving initializer values/order. |
| AaJr7VXJXRVGonqd72m2 | S1659 | SkillMatchPolicy.java:56 | Separate each reported declaration while preserving initializer values/order. |
| AaJr7VXQXRVGonqd72nD | S1172 | SkillScoreRefresh.java:37 | Remove unused cursor from scoring overloads and update internal callers; persistent SQL progress is unchanged. |
| AaJsH86O2JiwiDhI6q8E | S2583 | SkillScoreRefresh.java:63 | Typed ResultSetExtractor<Optional<Work>>; empty selection returns no Step before callback/attempt mutation. |
| AaJr7VXQXRVGonqd72nE | S1659 | SkillScoreRefresh.java:276 | Separate each reported declaration while preserving initializer values/order. |
| AaJr7VXpXRVGonqd72nO | S135 | SkillsRefreshService.java:87 | Use explicit active/legacy scope branches instead of break plus continue in the scope loop. |
| AaJr7VXpXRVGonqd72nN | S1141 | SkillsRefreshService.java:98 | Extract scored/comparison attempts; preserve transaction calls, cancellation, counters and failure tracking. |

### Behavioral preservation and checks

The no-work state is Optional.empty from an explicitly typed JDBC extractor,
not a nullable Work hidden by JDBC nullability analysis. It still returns null
Step to terminate the existing caller loop. Only present Work can invoke the
selected callback or update the attempted set. The now-removed cursor parameter
never participated in SQL selection: the existing persistent refresh-progress
record remains authoritative. Callback positions still support failed-attempt
tracking and oldest/recent lane progress. Helpers preserve the existing absolute
deadline, transaction boundaries, partial counters and cancellation propagation.
No assessment, snapshot, CAS, receipt or authorization rule changes.

All seven SkillScoreRefresh SQL text blocks, their bind order, primitive policy
values and the coefficient list were preserved. Policy identities/resources and
migrations are unchanged. The Python volume fixture now locates the actual typed
production query; it does not copy SQL or weaken assertions. Regex shorthand
changes deliberately retain (?iu), not (?U); ASCII-only digit recognition and
Unicode case behavior are covered by explicit EN/DE/Arabic-Indic/fullwidth cases.

Final tested source identity:
`ce281107bb0f7bbd6b89bf951b6da7bdb63b2b0fde7cf58a55897c30a51ac39a`. All code hashes remained stable during execution.
Only this documentation note was added after the guarded run.

```sh
TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy \
TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 \
./mvnw -o -B \
  -Dtest=SkillMatchPolicyTest,ScoringRequirementsTest,SkillScoreRefreshTest,SkillMatchCalculatorTest,SkillsPipelineIT,SkillsRefreshIsolationTest,ScheduledBatchServiceTest \
  test org.jacoco:jacoco-maven-plugin:0.8.15:report

PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 \
SKILLS_CORRECTION_EVIDENCE=/private/tmp/job-agent-pr121-final-sonar/sql-evidence \
/private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python -m unittest \
  infra.page.test_sql_integration.SqlIntegrationTest.test_skill_match_volume_population_and_query_plans -v
```

Results: **62/62 Java**, zero failures/errors/skips; **1/1 PostgreSQL** volume
case passed. Includes T1–T14/subcases, empty-selection side-effect checks, normal
selection, explicit loop termination/no progress, failure isolation, oldest-lane
progress, real pipeline persistence and scheduled primary-work isolation.
A fresh isolated target directory supplied clean JaCoCo data. No failing local
execution or affected repeat was needed in this pass. Existing local PostgreSQL
and Ryuk only; actual LocalImagesOnlyPullPolicy and Python --pull=never; no image
or dependency downloads. Python used real installed SDK imports.

| Full affected source including nested classes; seven-test-class scope | Lines | Branches |
|---|---|---|
| SkillsRefreshService.java | 96.4% | 67.62% |
| SkillScoreRefresh.java | 100.0% | 93.13% |
| SkillMatchPolicy.java | 93.94% | 96.15% |
| QualificationEvidence.java | 100.0% | 92.31% |
| SkillMatchCalculator.java | 97.98% | 90.08% |
| ScoringRequirements.java | 99.52% | 91.46% |

Local whole-file JaCoCo is not Sonar PR/new-code coverage or a full-project run.
The 95.6% remote result belongs to the base analysis, not these uncommitted edits.
The next remote analysis must confirm Reliability A and issue resolution; no
local static inspection is reported as a successful Sonar run. No suppressions,
threshold/exclusion changes, product changes or migrations. Tracked/untracked
whitespace, preservation and final target parity are recorded in the final
receipt under the same evidence directory.

Request affected independent review of the Optional/JDBC contract, loop/failure
refactor, semantic regex equivalence and annotation fixes. All B/release/C, real
gold/R4/recall, BUG-001/003 and live acceptance gates remain unchanged. Digest is
disabled. The only external operations were the requested read-only GitHub/Sonar
inventory; no production/provider operations, remote writes/analysis invocation,
commit, push, PR, deployment or activation occurred.

## Skills Save authorization configuration correction — 2026-12-13

Branch `codex/fix-skills-save-config`; base
`ad6a302fc2af155f990bafaf9fb7482d9cf6a812` (merged PR #122). The worktree was clean.
Initial checkout was the previous CI branch; local main was stale and the required
merge object absent. One approved `git fetch origin main` obtained the exact base;
the new branch was created from verified origin/main. Local main and unrelated
worktrees/files were not reset or overwritten.

**Cause and correction.** The page environment advertises writes through
PAGE_FEEDBACK_ENABLED, but aws_lambda_function.vacancy_feedback lacked it. The
POST /feedback handler checks this flag before either legacy or v2 skill SQL.
The sole production change is:
```hcl
PAGE_FEEDBACK_ENABLED = tostring(var.enable_vacancy_feedback)
```
inside the feedback Lambda environment. The existing toggle/opt-in conditions,
CUSTOM cookie authorizer, session/CSRF, owner/profile/account boundaries, protected
SQL functions, exact receipts, retry/CAS and history remain unchanged. No handler,
UI, IAM, database privilege, migration, activation or digest changes. BUG-009 stays
open for release/owner acceptance. The old original unconfirmed-write incident is
not retroactively claimed successful.

**Connected regression.** New infra/page/test_feedback_configuration.py extracts
the actual feedback resource's environment and resolves its declared simple HCL
references using synthetic inputs. It does not import the old test class's flag
setup or inject any absent flag; patch.dict(clear=True) removes inherited flags.
It invokes the real page.handler POST route with a synthetic verified authorizer
context and mocks only Data API transport. It is a strict fixture evaluator for
the current declarations, not a Terraform/provider interpreter or deployed-state
probe. Terraform's own fmt parser checks the modified file.

- Red: before wiring, the new positive test failed all four legacy/v2 × account
  foundation on/off subcases: expected 201, actual 403. No alternative runtime
  environment was supplied.
- Green: 6/6 new configuration methods passed. They verify SQL/secret/actor inputs,
  validated 201 receipt, identical sealed retry parameters with a 200 replay,
  unchanged request input, false/missing flags and invalid/expired owner rejection
  without SQL, and mismatch receipt -> 503. A mutation removes only the real
  writer declaration and reproduces /config offering editing while Save returns
  403. The actual route/integration still binds POST /feedback to the protected
  writer. No real owner assessment or pending request was used.
- Final focused run: **21/21**, zero failures/errors/skips, 0.035 s test time.
  Selected new configuration tests, the 8 existing Skills handler tests, existing
  session/CSRF denial cases and 5 affected release identity/plan/grant contracts.
  No stubs/dependency installs. Existing real SDK/PyJWT environment was reused.
- `terraform fmt -check -diff infra/terraform/vacancy_page.tf`: PASS.
  Tracked/new-file whitespace and source-preservation checks: PASS.

Exact final command list, source manifest and red/final logs:
`/private/tmp/job-agent-skills-save-config/{verify.py,results.json,tested-source.json,red-regression.log,focused.log}`.
Tested source identity:
`e31f746f7b5f7a0765c076514cbd9509fb3290849a87b51c0e9a000f24ae8588`.
The last fixture edit retained the same confirmed revision on exact replay; all
21 focused tests were repeated afterward. Only documentation was updated after
the guarded final check. The intentional red
run is preserved separately; there was no unexpected local test failure. Full
application/SQL suites, Maven, Docker, scans, builds, Terraform init/plan/apply and
production/API calls were not repeated or run. The only external operation was
the authorized Git read above. No commit/push/PR/deployment occurred.

**Release and acceptance.** Publish through normal PR/main CI and the existing
release pipeline. For this isolated delta, actual components() classification is
infrastructure-only, and unchanged plan_scope accepts the synthetic feedback
environment update without permission changes. Reuse unchanged runtime archives
and the existing Java image; no Java task replacement or migration is expected.
No actual production baseline/plan was read here: review the real saved plan and
stop on unrelated pending artifacts/resources or permissions rather than silently
expanding authorization. Expected change is the feedback Lambda environment.
After authorized rollout, the owner retries the original retained request, waits
for confirmed success, reloads and checks History. Do not create a replacement ID,
automatically replay a real pending write or declare the original Save successful
before that acceptance.

**Separate next task retained:** owner-reported BatchStartupIT 496 seconds in main
CI run 49105871525. First instrument each child JVM scenario/duration/exit status
without secrets; then propose measured optimization. See the separate follow-up
in CI_PARALLELIZATION_HANDOFF.md. No startup instrumentation, tuning or sharding
is included in this fix. Existing B/C, real-gold/R4/BUG and activation gates remain
unchanged, and digest stays disabled. Request affected independent review of the
one-line environment wiring and the connected configuration/handler regression.

## Skills editor lifecycle and assessment export — 2026-12-13

Uncommitted frontend increment on `codex/skills-ui-export`, from verified merged
`origin/main` `680d7b28884f63de64371c7bb0f48f21acb5a666` (PR #123 included).
Local main was left unchanged. One approved fetch obtained that base. No owner
files, isolated drafts or other worktrees were copied, reset or removed.

### Behavior and evidence boundary

- A complete validated Save/replay receipt updates the row, closes only the
  initiating editor generation, focuses its Edit button and reports a short
  confirmation outside the editor. A subsequent best-effort assessment read can
  refresh the row; failure is reported separately from the confirmed write.
- Cancel clears the editor host and row state. Leaving Skills closes the editor;
  returning preserves the selected inventory page without restoring a completed
  editor. Closing never deletes or retries a retained request. A late response
  cannot close a newer editor. Failed/unconfirmed writes retain entered values
  through their sealed payload and keep the existing exact recovery path.
- Busy state follows actual reads/writes/export, not disabled buttons. Even an
  unreadable retained record cannot leave a finished operation looking busy.
- Source inspection established that the previous success path deliberately
  left the editor open, navigation retained its state, and all disabled buttons
  used a wait cursor. The reported original manual-Cancel failure was not
  independently reproduced or assigned an invented cause. Current Cancel and
  navigation behavior passed in Chrome. This increment does not prove that the
  owner's historical unconfirmed write succeeded; PR #123's missing writer flag
  and its separate post-release owner acceptance remain distinct evidence.

### Complete export contract

The action is **Copy Skills assessments**. Its visible notice is **Vacancy
frequency is not included.** The owner explicitly approved assessment-only export.
“Complete” means every inventory row with these seven columns, not every screen
column: Skill / Task, Kind, Classification, Confirmed level, Confirmed fact,
Confirmation status, Legacy value. Retained inactive identities are included by
using inventory, even when the visible screen is demand or a later page. Explicit
zero, no v2 confirmation, confirmed Not assessed, specialist facts and original
legacy scales remain distinct. Unconfirmed local requests are not exported as
confirmed values and are never modified/replayed by export.

HTML and TSV/plain-text clipboard representations are built only after traversal
and revision checks succeed; a complete downloadable UTF-8 TSV is also offered.
Clipboard denial reports “Prepared”, not “Copied”. HTML is escaped and potential
spreadsheet formulas are prefixed safely in both representations. Embedded TSV
quotes/newlines are escaped. No executable links or markup are generated from data.

Each bounded inventory page must match scope/action/offset, schema, dictionary
version, legacy inventory revision, v2 revision and activation state. The client
follows actual nextOffset, rejects missing/backward/skipped offsets, duplicate
identities, read failures and mixed revisions, and makes a final first-page
revision/identity check. No partial file is offered after failure. Session, owner,
scope and export-generation fences prevent stale publication. API revisions are
optimistic consistency evidence; this is not a long-lived database snapshot.

Existing API limits remain explicit: page size at most 20, offsets through 1000
(at most 51 data pages, plus one final read), and an 8 MiB local output safety
limit. If the inventory cannot be fully traversed within that API contract, the
client refuses export rather than silently truncating. Larger inventories need a
separately agreed backend continuation contract. **Frequency export is deferred**:
it needs a backend snapshot/revision contract covering the Interested sample,
source/evidence completeness and profile union, rather than only assessment heads.
No Python, SQL, IAM, Terraform, Telegram, migration, API or vacancy-selector change
was made for this increment. Java artifacts can be reused; release is through the
existing reviewed pipeline, with the changed website archive and no expected
migration or new API resource. No release was executed.

### Focused checks and execution history

Evidence directory: `/private/tmp/job-agent-skills-ui-export`.

- Real SDK/JWT and SQL harness imports: passed in the existing isolated Python
  environment. No SDK/JWT stub or dependency installation.
- Initial two-file Node run: 77/77. New tests initially exposed fixture mistakes
  (the fake retained an old read function; a test tried to open a non-present
  export skill). Failures are retained in `node-second.log` and `node-third.log`;
  fixture routing/setup were corrected without weakening assertions.
- Final production-source Node run: **99/99**, zero failures/skips, 0.496 s
  (`node --test infra/page/tests/*.test.js`, `node-final-2.log`). Covers editor
  generations/focus, row updates, exact retained recovery, zero/legacy/specialist
  export values, inactive rows, HTML/formula safety, clipboard fallback, read and
  revision failures, duplicate/loop/missing pagination, API limit and session/scope
  changes. DOM/clipboard fakes are explicitly unit-test transports, not browser
  acceptance.
- Real Chrome + isolated PostgreSQL: final **PASS**, `browser-5.log`. The unchanged
  Python bridge invokes production handler/SQL under runtime reader/writer roles
  with 32 synthetic dictionary entries. Existing `postgres:17.11-alpine` image ID
  `sha256:25a89970a83255ae96484d709005bb35aa71f7455f941bc1634514f31c5d5c62`;
  harness `JOB_AGENT_TEST_NO_PULL=1` enforces `--pull=never`; no downloads.
  Browser: inline adjacency, visible controls, A–Z 20+12 pages, failure/Cancel,
  retained UUID/payload, lost confirmation/reload/exact retry, focus after replay,
  navigation/return, stale response preserving a newer editor, History,
  explicit-zero persistence after reload and 375px layout all passed.
  It copied all 32 rows as actual HTML + TSV, verified 224 HTML data cells and
  downloaded byte-identical complete TSV after simulated clipboard denial.
  A rejected second-page read offered no partial download. Error/late-response
  injection is confined to the browser fixture; normal persistence uses real SQL.
- Browser runs 1/2 failed on fixture assumptions: Review this save is not offered
  when the retained row is already visible (Edit is), and returning to Skills
  preserves page 2. Run 3 truthfully fell back to download when the headless tab
  lacked focus; bringing the tab to front allowed actual clipboard verification.
  Run 4 passed; run 5 added actual fallback-file verification. Application source
  is byte-identical across successful runs 4/5. One syntax check used the wrong
  cwd and was immediately repeated successfully from the repository. A diagnostic
  localhost probe was denied by sandbox networking and yielded no browser result;
  the authorized runner's own diagnostics established the outcome instead.
- Commands/source manifests, final preservation and whitespace receipts are in
  `COMMANDS.txt`, `browser-5-source.json` and `final-receipt.json`. Tracked/untracked
  whitespace and JS syntax checks passed. No unrelated Java/Python/Telegram suites,
  builds or scans were repeated. No production, AWS, provider, Telegram or owner
  assessment calls, commits, pushes, PRs or deployment. Digest remains disabled.

Screenshots: `browser-5/skills-table.png`, `browser-5/skills-editor.png`,
`browser-5/skills-export.png`. Browser output: `browser-5/skills-assessments.html`,
`browser-5/skills-assessments.tsv`, `browser-5/downloads/skills-assessments.tsv`.
Native Word/Excel paste/import has **not** been checked. Browser clipboard MIME,
safe content and actual download were checked; do not describe them as native-app
acceptance. Remote CI/Sonar, affected independent review and deployment/owner live
acceptance remain outstanding. Other Phase 10.3/release/activation gates and the
recorded startup-test instrumentation follow-up are unchanged.

## Frontend follow-up — Skills exclusion selector and U2/U4 (2026-12-13)

Same branch/base and prior editor/export work preserved. The owner approved the
Backend/Architect selector contract and explicitly authorized coordination. No
Python, SQL, Telegram, migration, IAM or Terraform source was edited in this
frontend worktree. Backend changes remain owned by
`codex/skills-vacancy-exclusion`; see its `docs/SKILLS_EXCLUSION_CONTRACT.md`.
The earlier assessment-only export scope and Frequency/cursor deferrals remain.

| Item | Implementation / focused evidence |
| --- | --- |
| Selector | Visible **Normal / Excluded by Skills**, initial NORMAL; sends `skills=NORMAL|EXCLUDED`. Added to the existing selection/reload contract; selection/profile/filter changes reset offset. Existing sort choices and `status=EXCLUDED` remain independent. No post-pagination card filtering. |
| Counts | Render server `skillsCounts.normal`, `.excluded` and selected `total`; validate echoed selection and count/total consistency. Empty partitions keep counts; absent/inconsistent metadata fails visibly rather than fabricating zero. Counts are cleared on replacement reads/session end. |
| Fencing | Existing list request/owner/session/selection fencing retained. New selection-context generation fences Details across selector/profile/filter changes. It deliberately does not cancel reads of still-visible cards merely because Next started. Detached cards cannot publish late evidence. |
| Reasons | Cards use `skillsExclusion`; non-current/missing evidence remains truthful. Protected exact/card reads carry the original decimal-string `expectedCalculationId`, including comparison pagination. Numeric IDs are rejected without coercion. |
| Updated/context | UPDATED is explicitly labelled as current evidence, not the old exclusion reason. Changed sources/revisions or CONTEXT_CHANGED trigger a protected exact-card refetch; the refreshed card offers fresh Details without substituting old evidence. Changed calculation identity during more-evidence pagination clears the old panel and requests reopening instead of mixing pages. |
| U2 | After a fully validated confirmed write/replay, invalidate the prepared export URL/download/status only if its generation still matches the generation captured when this write started. A late response cannot clear a newer export; uncertain/rejected writes do not claim confirmation. Covers assessment/classification/activation/override receipts without altering them. |
| U4 | Confirmed language/certificate/education facts use **Not applicable — see confirmed fact** in the numeric-level export column. Truly unassessed and explicit zero remain distinct. |

### Final-source verification and corrections

Evidence root: `/private/tmp/job-agent-skills-ui-export-followup`.

- **Node 109/109 PASS**, zero skips/failures (`node-final.log`): all four existing
  frontend test files, including real session/read-recovery consumers. Added
  selector/status/sort/offset/count, late selection, decimal-string rejection,
  UPDATED/CONTEXT_CHANGED, comparison-page identity, U2 and fact-based U4 tests.
  Existing list/session fixtures were updated with actual server count fields;
  no production flag was silently injected or authorization assertion removed.
- Initial Node failures due to the newly required response metadata were fixed
  in fixture envelopes. One genuine correction to the first frontend draft was
  needed: fencing every Details response by list-request number also blocked
  still-visible cards while Next was pending. A separate selection-context fence
  restored that existing behavior. `node-red.log` and `node-1.log` retain failures;
  subsequent clean runs cover the corrected application source.
- Approved heavy scope: one image inspection, then two sequential real Chrome /
  isolated PostgreSQL scenarios. Existing postgres:17.11-alpine image
  `sha256:25a89970a83255ae96484d709005bb35aa71f7455f941bc1634514f31c5d5c62`;
  `JOB_AGENT_TEST_NO_PULL=1`, no downloads, existing real SDK/PyJWT environment.
- **32-row inventory/export browser PASS** (`browser-inventory-1.log`), including
  the previous editor/clipboard/fallback/recovery checks plus confirmed-write
  invalidation of the prepared export. It used the real combined handler/V59
  contract; the unchanged Python inventory bridge remains backend-owned code.
- **Selector browser PASS** (`browser-selector-4.log`): actual page handler and
  runtime-role PostgreSQL statements, not an unrelated mocked HTTP dataset.
  NORMAL88002 / EXCLUDED88001, both counts1+1, selected total, preserved OLDEST and
  independent status, protected current Details, late authenticated read fencing,
  replacement calculation UPDATED, changed-source exact refetch and final
  NORMAL2 / EXCLUDED0 empty partition all passed. Backend's isolated-only fixture
  controls use `X-Scenario-Key: local-skills-only`; no production assessment exists.
- Earlier selector attempts are preserved: run1 read counts before DOM readiness;
  run2 held the transport promise and blocked the deliberate single-read queue;
  run3 tried holding Response.json, but read-recovery materializes text and creates
  a new Response. The final fixture holds an already completed authenticated read
  after that real recovery boundary. These are fixture corrections, not changes
  to session/retry/transport behavior or suppressed failures.
- Source manifests: `overlay-source.json` through `overlay-source-4.json` identify
  frontend and byte-identical backend inputs separately. The isolated integration
  copy is not the tracked frontend repository; backend files were never copied
  into this worktree. `final-receipt.json` records final identities, whitespace and
  unrelated-file preservation. `COMMANDS.txt` and per-run logs retain exact checks.
  No broad Java/Maven/PostgreSQL module, Python/Telegram suite, scan or remote CI
  rerun was performed for this frontend follow-up.

Screenshots: `browser-selector-4/{excluded-skills-details,updated-skills-reason,
changed-source-recovery}.png`; the inventory screenshots remain under
`browser-inventory-1`. Native Word/Excel acceptance remains unperformed.

### Integration / release limits

The browser result establishes the frontend contract against the exact recorded
backend overlay, not a future V59 revision. Backend reported an ongoing X1–X8
correction pass (including migration guards/NULL-source and release instructions).
Those findings are not closed by frontend checks. Check its final receipt and
repeat only affected integration if runtime contracts change. Independent affected
review, normal PR/main CI/Sonar and separately authorized coordinated deployment
remain required. The selector must not ship ahead of a compatible handler/schema;
missing count projection is a visible read error, not an unfiltered fallback.
Use Backend/Architect's corrected rollout order rather than inferring it here.
No deployment, activation, real owner writes, collection, AWS/provider/Telegram
calls, commit, push or PR. Digest remains disabled. Larger-inventory cursor and
Frequency export remain separately scoped backend enhancements.

### Owner-resumed pinned integration — 2026-12-13

This supersedes only the preceding pending-backend integration status. The owner
resumed frontend work and pinned the reviewed backend at
`/Users/alex/.codex/worktrees/skills-vacancy-exclusion/job-agent`, receipt
`docs/evidence/skills-exclusion-review/receipt.json`, source identity
`30270b916d4a31d2393e302d3450f5ddc09ddef6a1f5cd0fe6aadfaf67bed49a`.
Every one of its 14 source-manifest hashes was verified before and after the
checks. The backend worktree was read-only; its files were copied byte-identically
only into the isolated integration tree. No further UI behavior correction was
needed during resumption: the existing complete frontend diff was preserved.

Authoritative final evidence:

- **109/109 Node PASS** remains applicable: application and Node-test source hashes
  are unchanged. Full affected frontend files, including session/read-recovery
  consumers, ran in `node-final.log`; no result from a pre-fix Node run is counted.
- **Inventory/export real browser PASS**, `browser-inventory-pinned.log`: 32-row
  production UI / real handler / runtime-role PostgreSQL; Save/replay closes the
  editor, focus, Cancel, reload/navigation, failed/uncertain recovery, late response,
  history, explicit zero, multi-page HTML/TSV clipboard and byte-identical download,
  U2 confirmed-write export invalidation and 375px layout.
- **Selector real browser PASS**, `browser-selector-pinned.log`: NORMAL/EXCLUDED,
  server counts/selected totals, unchanged OLDEST/status, late authenticated result,
  protected current and UPDATED evidence, changed-source exact refetch without old
  evidence substitution, and empty excluded results. This result uses all 14
  backend files from the exact owner-approved manifest, not just runtime files.
- The previously authorized candidate run also completed successfully; its runtime
  hashes matched this backend but eight test/renderer dependencies were still from
  the earlier overlay. It remains supplementary evidence only. Both final browser
  scenarios were repeated after refreshing the complete pinned manifest. Logs
  `browser-inventory-final.log` / `browser-selector-final.log` are not substituted
  for the two `*-pinned.log` receipts.
- Real SDK/PyJWT environment reused; no installs/stubs. Two sequential isolated
  PostgreSQL containers, existing image and `--pull=never`; no broad SQL, Java,
  Telegram or benchmark rerun. No backend defects were observed in these scenarios.
  Backend's accepted-deferred R2 remains separately recorded, not resolved here.

Final frontend source identity (seven source/test files):
`77c29add48d93e4009beb7865ba0d9b0c001bd4b33969f8559e9c506be4f5055`.
Manifest/commands, per-run logs, post-run preservation/whitespace and final receipt:
`/private/tmp/job-agent-skills-ui-export-followup/{pinned-overlay-manifest.json,
pinned-backend-receipt.json,COMMANDS.txt,final-receipt.json}`.
Screenshots are under `browser-selector-pinned` and `browser-inventory-pinned`.
All prior evidence and failed attempts remain preserved.

Frontend changes remain uncommitted on `codex/skills-ui-export`, base
`680d7b28884f63de64371c7bb0f48f21acb5a666`. Tracked/untracked whitespace and final
source/preservation guards passed. No backend file edits, commit/push/deploy,
production assessment, collection, AWS/provider/Telegram calls or digest activation.
Request narrow independent review of selector/Details fencing and U2/U4 plus the
preserved editor/export changes. Normal remote CI/Sonar, compatible coordinated
release and owner live acceptance remain separate gates. Frequency/cursor and
native Word/Excel acceptance retain their explicit previous limitations.


### F1 only — recover from a failed changed-context Details refresh (2026-12-13)

`refreshCurrentCard` now handles its own read failure in the visible card Details
container and resets `loaded=false`, allowing close/reopen to retry. The error
includes that retry instruction. Existing owner/session/profile/selection and
connected-card fencing is checked before starting and before any result/error
publication; late replies cannot update a replaced card. No other review finding
or backend file was changed.

One new focused production-JavaScript regression follows actual Details → More
comparison evidence → CONTEXT_CHANGED → failed exact-card refresh. Red reproduced
the stuck “Reading the current vacancy…” state. Green verifies a visible read error,
no perpetual loading text, and a successful new read after close/reopen.

Command: `node --test --test-name-pattern='Details refresh read failure remains
visible and reopening retries' infra/page/tests/presentation.test.js`.
Result: **1/1 PASS**, zero skips/failures; syntax and tracked/untracked whitespace
PASS. Logs/source/preservation receipt: `/private/tmp/job-agent-skills-ui-export-f1`.
No full Node/browser/SQL suites or benchmarks were repeated, as requested. Prior
109/109 and browser PASS remain historical evidence for pre-F1 source, not a claim
of a new consolidated run. Backend remains exactly
`30270b916d4a31d2393e302d3450f5ddc09ddef6a1f5cd0fe6aadfaf67bed49a`.
Updated frontend source identity: `4d91476c5974f3f6afd5049e51485deeb25bef937b08b7d31d4ada4c11d696c4`.
Only app.js, its presentation test and this handoff changed in this correction;
all previous uncommitted work remains preserved. No commit/push/deploy. Other
review findings and release/acceptance limits are unchanged.

## PR #124 CI fixture corrections and local full-run preparation — 2026-12-13

Worktree `skills-ui-exclusion-integration/job-agent`, branch
`codex/skills-ui-exclusion-integration`, HEAD
`fcd1d0ba7e171a641dd1f3d340215f892238a640`; initial tree clean. The original
frontend/backend worktrees and accepted receipts were not changed.

| CI cause | Correction | Focused evidence |
| --- | --- | --- |
| Seven Java migration-count assertions still expected57 | Exact expectations now58 after V59 (the version sequence has no V56). Data, idempotency/repeat and retained-upgrade assertions remain. | Six targeted Surefire methods + BatchStartupIT.emptyDatabaseAndRepeatStart: **7 tests, 0 failures/errors/skips**, offline verify BUILD SUCCESS, 23.629s. |
| Shared comparison test referenced removed COMPARISONS_SQL | Execute handler.filtered_vacancy_sql with actor and real statement parameters under job_agent_page_reader; assert both returned vacancies, compact CURRENT projection, protected detail parity, source mismatch and denied low-level function access. Fixture installs canonical reader.GRANTS/feedback.READ_COLUMNS because roles are created after migrations. No manual broadened production grant or retired code restored. | Final single-case projection run **1/1 PASS**, 3.605s. |
| Digest change expected STALE | Expected NO_EVIDENCE: current source revision no longer has matching captured evidence. Earlier stale-policy/strength, account-isolation and grant-revocation checks remain unchanged. | Freshness/isolation case passed in the initial two-case run; its final body is unchanged since that pass. |

Execution/failure history is retained in `/private/tmp/job-agent-pr124-ci`:
`focused-sql.log` has one PASS (freshness) and one ERROR (projection fixture's
parameter regex matched SQL POSIX `[:alpha:]`). `focused-sql-repeat.log` records
its corrected binder then missing reader view grants. Installing the exact
existing operator contracts resolved that fixture-only problem.
`focused-sql-final.log` is the clean projection PASS; `focused-maven.log` is the
seven-method Maven PASS. This is affected per-case verification, not one invented
clean combined two-case run. No production-runtime defect was identified in these
paths. No Maven/SQL broad suite or benchmark was run for this correction.

New runner: `infra/tests/local_full.py`; instructions/CI parity and configurable
existing cache paths: `docs/LOCAL_FULL_VERIFICATION.md`. The tests directory is
already non-runtime in the real release classifier, so the tool does not add
runtime components/candidate builds to this correction. No classifier, workflow,
IAM, database migration or product code was changed.

Three cheap runner control-flow tests passed after final edits: group failure
continues independent work; missing prerequisites/budget produce BLOCKED/SKIPPED
without execution; zero-exit empty/skipped suites are not misreported successful.
Main/generated guard AST and wrapper shell syntax passed. `--prepare-only`
verified real SDK/JWT pins, Java21, Node24.10.0, Chrome, Terraform1.17.1 and existing
provider/Linux session archive inputs. Read-only image inspection found all needed
local image tags. Bootstrap source/version attestation remains part of its future
run; presence alone is not claimed equivalent to the CI image build.

**FULL RUN NOT EXECUTED.** The Architect must authorize it separately after review.
The runner logs all groups, real exit codes/counts, before/after source identity,
independent failures and a final PASS/FAIL/BLOCKED/SKIPPED table. Missing prerequisites,
unexpected skips, drift, timeout, cleanup failure or incomplete execution give a
nonzero overall exit. Credentials are excluded; no pulls/installs or release
publication occur. See the instructions for separate GitHub/Sonar/artifact gates.
Current focused results do not establish remote PR CI or Sonar success.
