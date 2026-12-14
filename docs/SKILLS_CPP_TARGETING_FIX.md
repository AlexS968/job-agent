# Skills C++ and initial-screening correction — uncommitted handoff

2026-12-13. Branch `codex/skills-cpp-targeting-fix`; clean starting main and fetched
`origin/main`: `e5d5147869f95500ace75a1aee1dcab871103bbe`. Worktree:
`/Users/alex/.codex/worktrees/skills-cpp-targeting-fix/job-agent`.
No uncommitted changes from another executor were copied. The owner-supplied
`SKILLS_CURRENT_PROCESSING_20261213.md` was read in the original repository as
context; its private operational inputs were not imported or replayed.

## Result and boundaries

The private scorer recognizes two-digit C++ standard suffixes, including C++14
and C++17, as C++. Symbol boundaries prevent a C prefix from being invented for
C++ or C#. An exact `About You` heading establishes required applicant skills;
explicit preferred cues, negation and alternatives retain their existing priority.
No employer, title or source-ID exception exists. The supplied NinjaOne excerpt
is reproduced synthetically; no live source was fetched. C# is absent from the
production dictionary: the boundary test supplies a synthetic C# entry and does
not add a production skill. Formulas, floors, qualifications and dictionary remain
unchanged; the public capture/scanner version is unchanged. Wider text recognition
remains future LLM work.

Website CURRENT/HISTORICAL browsing, including status ALL and both Skills
partitions, removes only current-source/current-policy `NOT_CANDIDATE` rows before
Skills counts, totals, all sorts and pagination. The current initial policy is
`himalayas-java-backend-v1` for Himalayas and `java-backend-candidate-v3` otherwise,
matching Telegram. REVIEW, missing and wrong-policy assessments are not rejections.
Telegram already applies this admission rule; its production SQL was not changed.
Owner DECISIONS history and authorized exact recovery remain accessible under
existing restrictions. Missing-current-source admission is not reintroduced.
`skills=NORMAL|EXCLUDED`, defaults, response fields and Details source guard remain
unchanged. Excluded by Skills is still a separate view, not a bypass of admission.

V60 clones unchanged scoring constants under `skill-requirements-v2.2`, advances
SQL dependency/context checks and requires the writer's explicit
`requirement_snapshot.extractionVersion`. Java declares that marker and refuses
an SQL policy mismatch. Thus old v2.1 results, including an old writer borrowing
new SQL dependencies during a migration-first window, cannot be fresh. Old rows
and owner events remain immutable and retained. Formula version remains v2.0.
Migration definition replacements assert expected predecessor anchors; function
ACLs and historical migrations are preserved.

`SkillsRefreshService.refreshStoredUntil(namespace, profile, sourceIds, deadline)`
is an explicit repair entry point, not an automatic job or HTTP endpoint. It reads
only existing READY retained text through the existing authorized/actionable
population, matching current source/digest, active account, scope and inventory
fences. It accepts a frozen set of 1–200 positive source IDs and a deadline no more
than 60 seconds ahead. The deadline is checked between calculations; an in-flight
SQL statement can exceed it. Each calculation has its own transaction. Errors stop
the call; earlier committed immutable calculations remain available. No capture,
legacy/public refresh, progress rewrite, activation, download or provider is called.
The ordinary recalculation population remains unfiltered by Skills exclusion.

## Executed focused verification

All commands ran in this worktree. `PY` below denotes the existing local interpreter
`/private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python`.
PostgreSQL was real isolated `postgres:17.11-alpine`; Testcontainers used cached
`testcontainers/ryuk:0.14.0`. No image pull/build, cloud operation or benchmark ran.
Logs are preserved in `/private/tmp/job-agent-skills-cpp-targeting-fix-evidence/`;
the checked-in JSON receipt records command results and SHA-256 identities.

1. Before production edits:

   `./mvnw -o -B -Dtest=ScoringRequirementsTest test`

   Exit 1: 9 tests, 2 failures. The exact About You example was PREFERRED rather
   than REQUIRED. The second failure exposed missing C# in the proposal fixture;
   a test-only C# definition corrected that fixture. Log `baseline.log`.

2. After correction:

   `TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 ./mvnw -o -B '-Dtest=ScoringRequirementsTest,SkillMatchCalculatorTest,SkillMatchPolicyTest,SkillScoreRefreshTest,SkillsPipelineIT#boundedStoredCppRepairUsesRealExtractionAndPreservesPrimaryAndOwnerHistory' test`

   Exit 1: all 30 unit tests passed; the new PG method errored on a test query
   treating a JSON return as a SQL column. Log `focused-java.log`.

3. `JOB_AGENT_TEST_NO_PULL=1 PYTHONPATH=infra/telegram PY -B -m unittest infra.page.test_skills_exclusion_sql.SkillsExclusionSqlTest infra.page.test_skills_targeting_sql.SkillsTargetingSqlTest -v`

   Exit 1: existing 21 tests passed; 3/4 new tests passed. One new test attempted
   an UPDATE of immutable calculation history and was correctly rejected by SQL.
   Replaced with a separate old-writer INSERT. Log `focused-sql.log`.

4. `PYTHONPATH=infra/telegram PY -B -m unittest infra.page.test_skills_exclusion_handler infra.page.test_skills_permissions infra.page.test_handler infra.telegram.test_browsing infra.telegram.test_comparisons infra.telegram.test_worker -v`

   Exit 0: 103 tests passed, including configuration-to-handler behavior, failure
   handling, browsing, comparisons and worker interactions. Log `focused-handlers.log`.

5. `TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 ./mvnw -o -B '-Dtest=SkillsPipelineIT#boundedStoredCppRepairUsesRealExtractionAndPreservesPrimaryAndOwnerHistory' test`

   Exit 0: 1 real PG/application test passed. Actual extraction -> persisted
   mandatory C++14 -> confirmed level 0 -> SQL exclusion. Frozen-source repair
   processes only its requested source and is idempotent; original source/input/
   evaluation identities, retained capture and owner events remain unchanged.
   Log `focused-pipeline-repeat.log`.

6. `JOB_AGENT_TEST_NO_PULL=1 PYTHONPATH=infra/telegram PY -B -m unittest infra.page.test_skills_targeting_sql.SkillsTargetingSqlTest -v`

   Exit 0: all 5 corrected/new tests passed, including all sorts/counts/pages,
   REVIEW and wrong-policy retention, Telegram admission, old-result invalidation,
   old-writer rejection, preservation of Interested/events/calculations/vacancies,
   authorized history/exact recovery and separate Skills Excluded.
   Log `focused-targeting-repeat.log`.

`git diff --check`: exit 0. Loader-only discovery using the exact page CI discovery
pattern found all five new SQL cases; no tests executed by that check. Normal CI
already runs `python3 -m unittest discover -s infra/page -p 'test_*.py' -v`.
Failed runs are retained as development evidence, not relabeled successful.
The 30 successful unit cases and 21 existing SQL cases were not needlessly rerun.
Existing volume plans/timings are historical evidence for their recorded sources;
none were repeated or claimed to measure this correction or production latency.

## Review, release and stored-only repair order — not executed

1. Independent review of this uncommitted diff and receipt; make only required
   corrections, then obtain approval for one full local run. No independent review
   or complete local run is claimed here. Owner then publishes; normal CI must pass.
2. Agree the single release and production repair explicitly. Retain the current
   capture ceiling and account activation. Freeze authorized scope/source IDs with
   READY stored text and record read-only preflight counts and immutable-history
   digests. Do not equate every old pending item with an eligible repair target:
   NOT_CANDIDATE and owner-rejected rows can remain outside the existing population.
3. Pause old scoring executions for the coordinated release. Apply V60 before the
   new Java writer and updated page consumer; deploy consumers in that release.
   V60 does not change response shapes. During the window, old calculations become
   stale/pending, rather than continuing to justify exclusion. Old V59 renderer
   evidence stays historical; this task did not rerun browser acceptance for V60.
4. From an approved application/operator context, call only the stored repair entry
   point, once per authorized profile and frozen chunk. Example typed invocation:

   ```java
   skillsRefreshService.refreshStoredUntil(namespace, profile, frozenSourceIds,
       Instant.now().plusSeconds(45));
   ```

   Namespace/profile/IDs must come from the approved read-only freeze, not this
   document. Never launch normal scheduled collection as a repair shortcut. The
   method exists and is locally tested; a cloud operator invocation is not supplied
   or executed by this task and must be agreed before use. Bound each call to 200
   sources and enforce an outer operator timeout for in-flight SQL. Stop on errors;
   rerun the same frozen set safely after diagnosis. Already-current results skip.
5. Reconcile only the frozen set: new v2.2 freshness, original history intact,
   truthful pending/unavailable states, initial NOT_CANDIDATE hidden from normal
   counts/pages, Skills Excluded counts/reasons, preferred/OR retention. Resume
   agreed scoring after reconciliation. No recapture of the 11 missing-evidence
   observations from the owner's supplied historical freeze is authorized here.
6. Owner performs stepwise live website and Telegram acceptance. Skills is not
   accepted by this handoff. Browser integration remains a separate release gate.

Recovery: preserve V60 and immutable rows; pause the repair/writer and diagnose.
Do not reverse the policy pointer to v2.1 to make wrong results fresh. Prefer a
reviewed forward correction. An old writer under V60 cannot establish freshness;
its presence causes pending/stale availability, not valid exclusion. Any consumer
rollback is an explicit release decision; do not delete captures, assessments,
Interested/owner decisions or history. No automatic activation is introduced.

R2 Unicode Details truncation and X6 stale-ranking alignment remain deferred in
BUGS.md. LLM, React, Frequency/export extensions, CI optimization and later cleanup
are outside this patch. No browser source files were edited.


## Post-review continuation — uncommitted

B1 updates both browser v2 fixture requirement snapshots to declare
`extractionVersion=skill-requirements-v2.2`; browser assertions are unchanged.
The existing activated-account normal-refresh Java IT exercises the NULL bigint[]
parameter path and is selected for focused real-PG verification. The concrete
[stored repair operator](SKILLS_STORED_REPAIR_OPERATOR.md) replaces the earlier
handoff limitation that no runnable adapter was supplied. It requires narrow
review before real use; no production run is authorized or claimed.

N1 and N3 are explicit live acceptance items in the operator handoff. N2 is an
accepted deferred recognition limitation in BUGS.md. R2/X6, LLM and cleanup are
unchanged. Focused results and the updated source receipt are below; earlier receipts/logs
retain their original source identities.


### Executed post-review focused checks — 2026-12-13

All checks below completed with exit 0. No failing/repeated check or second jar
build was necessary in this continuation. Evidence directory:
`/private/tmp/job-agent-skills-cpp-review-followup-20261213/`.
Every per-command JSON receipt records exact argv, worktree, elapsed time, real
exit code, log SHA-256 and the source hashes captured before execution.

1. `./mvnw -o -B -DskipTests package` — one offline jar build; 3.991 seconds.
   Tests were deliberately skipped in this packaging command and executed next.
   Artifact: `target/job-agent-0.1.0-SNAPSHOT.jar`.
2. `TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 ./mvnw -o -B '-Dtest=SkillsStoredRepairOperatorTest,SkillsPipelineIT#activatedAccountGetsNewSnapshotWhileLegacyComparisonRemainsUnchanged+boundedStoredCppRepairUsesRealExtractionAndPreservesPrimaryAndOwnerHistory+actualApplicationRoleCapturesAndRefreshesWithOnlyTheAdditiveContract' test`
   — 5/5 passed, 9.237 seconds, one real isolated PostgreSQL 17.11. The two
   existing normal-refresh methods exercise the new NULL bigint[] path after
   activation, including the canonical application-role grants. No duplicate test
   was added for that already-covered path.
3. `python3 -B -m unittest infra.batch.tests.test_repair_skills_stored -v`
   — 4/4 passed, 0.207 seconds. Real local child processes prove external timeout
   (launcher 124, killed child -9), child failure 7, child exit 0 without a valid
   report becoming launcher failure, and refusal to overwrite previous evidence.
4. `python3 -B /private/tmp/job-agent-skills-cpp-review-followup-20261213/check_b1.py`
   — static B1 verification passed, 0.049 seconds. Both named snapshot builders
   explicitly declare v2.2; both browser expectation files match main bytes.
   This is not a browser run. The script is retained and hashed with the evidence.

The packaged operator was invoked through the real Python launcher as
`job_agent_app`, using only the canonical pre-existing migration grant blocks.
A frozen synthetic source 2 / old calculation 2 became current calculation 3:
first launcher/JVM exit 0/0, `savedByThisCall=1`; identical retry exit 0/0,
`savedByThisCall=0`. Substituting allowed profile alex-at with that alex-de prior
calculation failed with exit 1/1 and PREVIOUS_CALCULATION_MISMATCH before another
calculation was inserted. The test verifies immutable old calculation bytes,
owner events, retained captures and primary identities remain intact. The source
outside the frozen set was not recalculated. The preferred C++17 result remained
unexcluded. Per-source receipts and launcher logs are retained under `operator/`.

The Java test creates its synthetic freeze from database identities; the auxiliary
read-only `skills_stored_freeze.sql` psql recipe is supplied for review and was
not independently executed in this focused pass. No production freeze or repair
was created or run. All post-review runtime/test source hashes still match those
captured before the successful checks; documentation was updated afterwards.

The previous receipt is preserved as `receipt-initial.json`. The updated receipt
includes every changed/new source file, exact command receipts and jar identity.
A review-followup patch contains only the delta from the prior handoff, while the
complete patch remains available separately. No staging, commit, push or deploy.

### Next checkpoint

Hand off this minimal follow-up and operator for narrow independent review.
Do not use the operator on real data before that review. The owner's latest
instruction explicitly defers the one full local run until after this review;
it has not started. That run must include Java IT, `test_sql_integration` and both
browser scenarios, preserve actual exit codes and source receipts, and stop to
analyze failures before retrying affected checks. The selector fixture currently
bootstraps the historical V59 suite; current-V60 browser evidence will require an
explicit current-schema test bootstrap before its seed, without weakening browser
assertions. No second fixture change is silently included in this B1-only patch.
N1/N3 live acceptance and N2/R2/X6 deferrals remain as documented. Skills has not
been accepted, and no live owner acceptance is claimed.
