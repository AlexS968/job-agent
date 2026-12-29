# Phase 10.3 checkpoint B — implementation record

> Historical record. Phase 10.3 — CLOSED. See the [production operator guide](../PRODUCTION_LLM_HANDOFF.md) for current behavior.

## Protected skills website increment — 2026-12-10

**Increment implemented and locally verified; checkpoint B remains incomplete.**
No consolidated A+B review, Git publication or release is requested by this record.
The earlier foundation and contract records below remain historical evidence.

### Delivered behavior and contracts

- Existing `GET /vacancies?view=skills` dispatch supports `inventory`, `demand`,
  `assessment`, and `history`, with explicit Germany/Austria/All profiles scope.
  Existing `POST /feedback` dispatch recognizes only `action=skills_inventory`;
  vacancy-feedback input/limits and the decisions-history route remain unchanged.
- Both endpoints call the exact exported parameterized `SKILLS_READ_SQL` and
  `SKILLS_WRITE_SQL` statements against V50's existing narrow definer functions.
  Issuer/subject come exclusively from the verified cookie-authorizer context.
  Live owner/profile capabilities are enforced in the database even with the
  old website account-foundation flag off. No account-table read, new grant,
  API Gateway route, CSP change or new packaged runtime file was introduced.
- Writes retain the existing same-origin/CSRF browser-session transport and
  `/feedback` POST authorizer. Every field is validated: exact object keys,
  canonical UUIDs, v4 request identity, finite bounded years, nullable typed
  evidence, existing levels, explicit CEFR/qualification evidence, 512-byte UTF-8
  note limit, version strings and unique sorted remap IDs. Body limit is 16,000
  UTF-8 bytes for this action; legacy vacancy feedback retains its 2,048-byte limit.
- Inventory defaults to demand-rank order; repeated demand shows the selected
  Interested sample, counting distinct vacancy identities once in All profiles.
  Processed evidence envelopes are not called complete extraction. Source mentions,
  negated requirements and display-only competencies are excluded from requirement
  demand; competencies do not receive proficiency controls.
- Category-specific editor controls cover technology levels/years/exact version,
  explicit CEFR evidence for languages, and explicit qualification confirmation.
  Generic proficiency never establishes a language/qualification assertion.
- History includes full saved evidence, years/version/proficiency, readable UTC
  dates and original remap identities. Retired assessed identities remain readable.
  Remapping shows conflicting old assessments, requires all prior pages to be
  read and an explicit target confirmation, and never copies a level automatically
  to a new identity or a split sibling.
- Save seals the complete canonical payload and UUID in issuer/owner-scoped
  sessionStorage before HTTP. Only one unresolved inventory request is prepared
  per owner in that browser session. Reload retains the exact original profile,
  expected revision, target, remap set and evidence. Retry never generates a new
  UUID or retargets the request. Cancellation of a draft writes nothing; closing
  an editor with a retained request does not discard it or undo a possible write.
- Success is shown only after a saved result confirms the UUID, skill, revision
  and full payload. Conflict, invalid input, authorization rejection and uncertain
  delivery remain distinct; retained requests are never silently replaced. A
  deliberate local discard is labelled as not undoing any server-side write.
  Owner/session fencing prevents late completion from clearing a newer owner's
  request or repainting their screen. Session end clears private skills DOM while
  retaining the sealed request for later authorized recovery.
- Edits change inventory/history and the existing pending marker only. They do
  not alter vacancy feedback, launch Java/ECS, acquire content or call a provider.
  The UI states that comparisons await the next successful existing evening batch;
  no old comparison is presented as current. Comparison-card rendering is outside
  this increment and is not exposed by the new skills GET action allowlist.
- Responses retain the 64,000-byte bound. Lists omit bulky `assessment.from` arrays;
  assessment/history fetch original complete remap sets separately. Dense history
  or predecessor pages return fewer complete rows with a truthful next offset,
  without dropping/truncating a saved row. The existing V50 offset range 0–1000
  is unchanged; the history UI reports its end honestly rather than offering an
  unsupported next offset. All database history remains retained.
- Skills list/assessment/history have independent read-recovery slots within the
  existing one-active-HTTP queue and budgets. Reloading the list does not cancel
  an editor/history read. Existing vacancy-card/history slot behavior is preserved.

### Exact files in this increment

- `infra/page/lambda/handler.py`
- `infra/page/lambda/app.js`
- `infra/page/lambda/index.html`
- `infra/page/lambda/style.css`
- `infra/page/lambda/read-recovery.js`
- `infra/page/test_skills_handler.py` (new)
- `infra/page/test_sql_integration.py` (four new website paths and exact-statement helpers)
- `infra/page/tests/presentation.test.js`
- `infra/page/tests/session-app.test.js`
- `infra/page/tests/read-recovery.test.js`
- `docs/PHASE_10_3_CHECKPOINT_B.md` (this dated record)

### Verification and execution history

Baseline remains `codex/phase10-3-dictionary-matching`, committed HEAD
`24ce0895b8e2dd8da039f16e0498efcd48861f65`. Prior work remains uncommitted.
Private evidence: `<local-evidence-root>/job-agent-phase10-3-website-evidence/`.
`execution-history.json` records exact commands, results, log hashes and the final
source identity. `transfer-receipt.json` and `verification.json` record guarded
transfer/preservation and tracked/untracked whitespace checks. `website.patch`
is the increment-only diff against the prior uncommitted foundation.

| Check | Result and limits |
| --- | --- |
| Real handler + website input/error/byte-bound tests + unchanged route/session permission contracts | **55 passed** (45 existing handler, 7 new skills handler, 3 static session-route contracts). Handler Data API transport is mocked; real SQL/role evidence is below. No live SDK request validation is claimed. |
| Existing browser-session/read-recovery/presentation tests plus skills controls, sealed reload/retry, errors, lineage, owner/session fencing and real session/CSRF client | **84 passed**. Real app/client code executes against synthetic DOM/HTTP; this is not physical-browser/mobile acceptance. |
| PostgreSQL main | Initially **8 passed, 1 fixture failure**. The unauthorized-read fixture used an unused STABLE projection which PostgreSQL could prune; changed it to execute/read the exact production statement. Affected permission test then **1/1 passed**. |
| Extended real merge/split check | Synthetic merge JSON quoting failed once, then was generated with `json.dumps`; affected remap test **1/1 passed**. Two-input merge conflicts and independently confirmed split targets are both exercised. |
| PostgreSQL reverse order | **9/9 passed**, clean single-container run after corrections. Four new website paths plus five affected foundation/website regressions. Real reader/writer roles, revocation/expiry, foreign namespace exclusion, complete history/response bounds and distinct demand are covered. |
| Concurrent writes | Same request UUID via two real PostgreSQL connections yields one history row and replay. Different UUIDs with the same expected revision yield one save and one conflict. Feedback remains untouched. A disposable database inside the same local container isolates committed concurrency fixtures and is dropped in `finally`. |
| Server-session lifecycle suite | Import attempt blocked: `ModuleNotFoundError: jwt` in the available SDK environment; system Python also lacks it. No dependency was installed and no SDK/JWT stub was substituted. Server-session implementation is unchanged; existing acceptance is reused, and current route contracts plus real browser-session/CSRF client were checked separately. Do not call this a fresh passing server-session suite. |
| Maven, foundation Java broad suites, scans, cloud or provider calls | Not run for this Python/JS increment. Java/V50/source-writer foundation is unchanged and its recorded successful checks are reused. |

Execution corrections also include moving skills state initialization before the
existing synchronous `selectView()` call after Node tests exposed its temporal
initialization error, and correcting a unit-test query fixture that accidentally
used the helper's trusted `owner` argument instead of an untrusted query field.
The failed logs are retained; only affected repeats were used after each fix.

### Preservation, remaining work and release boundary

Owner-authored documents, accepted S1/S2, frozen v3, pure contracts, Java foundation,
V1–V50, runtime/ACL contracts, batch deadlines, existing queue-policy artifact and
intake boundary were not changed by this increment. No legacy record was scanned,
repaired, backfilled or reevaluated. No AWS request, model/provider/Ollama call,
policy installation, deployment, image build/push, Terraform or Git publication
occurred. No new routes/services/resources or permissions are required here.

The next required B work remains website/Telegram vacancy comparison rendering,
fully disabled digest preparation/delivery machinery, measured synthetic baseline
and eventual owner-labelled real gold acceptance. N4/N5, R1/R3 and pre-C R4 remain
visible observations, not accepted deferrals. The inherited 1,000-offset history
view range and the lack of a fresh physical-browser/JWT lifecycle run are explicit
limits of this increment, not a claim that stored history was deleted or that those
checks passed. At actual B close, perform the agreed BUG-001/003 observation within
its approved access/scope; no new observation or bug closure occurred here.

A+B remain one eventual PR and coordinated release after complete B review. This
increment does not create an intermediate publication/deployment or activate C.


## Storage/refresh continuation — 2026-12-10

**Current status: tested storage/capture/Java-refresh unit implemented; B remains
incomplete. No consolidated A+B review, commit or release is requested yet.**
This dated section supersedes the earlier statements below that all V50/runtime
code remains private and untested. Earlier records are retained as execution history.
The foundation files were transferred individually after checks; no isolated
workspace was copied wholesale. UI/digest completion remains the next unit.

### Implemented foundation

- Additive **V50**: reviewed-file dictionary versions/lineage, prospective public
  evidence enrollment, immutable retained text and first scanner envelope, versioned
  public derivations, private inventory revisions/history/remap, comparison cache
  and refresh requests. Digest storage is reserved with delivery disabled; the
  digest claim/completion/notice-ledger implementation is not complete.
- The migration records the existing maximum source ID as the skills enrollment
  floor. Old source snapshots are not scanned, refetch/replay does not advance this
  floor, and source publication dates do not control admission. This is separate
  from, and never resets, `telegram_intake_boundary`.
- Capture is wired inside the real Greenhouse, Lever, Himalayas and acquired
  LinkedIn transaction paths. LinkedIn uses `linkedin:brightdata`; alerts/teasers
  are excluded. The supplementary write uses a real nested/savepoint transaction;
  its failure does not roll back the posting or cause another provider request.
  A missing capture is honestly NO_EVIDENCE, not an asserted successful extraction.
- Evidence offsets refer to the exact retained rendered scanner text. Original
  source snapshot/revision and content digest remain linked separately; offsets
  are not advertised as positions in the raw HTML.
- Pure Java scanning and matching run after DE/AT evaluation in the existing
  `ScheduledBatchService`, sharing its **24-minute absolute deadline**. The
  existing **10-minute collection** budget is unchanged. No 900-second CLI bound,
  new schedule, per-edit ECS invocation or fixed 50-comparison cutoff is used.
  Keyset traversal and the shared deadline bound work; remaining results stay pending.
- The first v4 envelope is retained unchanged. Dictionary/lexicon changes rederive
  from that envelope, without silently rescanning historical descriptions. Cache
  keys include namespace/profile/source and inventory/dictionary/policy/lexicon
  revisions. Live revision/access/source checks fence cache persistence. Inventory
  writes invalidate reads immediately; a successful later refresh makes them current.
- Read/demand/history/remap SQL is prepared behind exact definer functions. Distinct
  Interested vacancy identities are counted once in ALL scope. Authorization uses
  verified owner identity and live profile capabilities, including revoke/expiry.
  The website has not yet been wired to these functions.
- Detail cache nodes are flat and byte-bounded, with parent/index references,
  clipped-source-excerpt indicators and an explicit overall truncation flag.
  Public evidence and private inventory remain separate; list readers need only
  a compact comparison summary. Actual website/Telegram response/rendering checks
  still belong to the next unit.

### Narrow ACLs and queue artifact

- Reader: `public.skills_read(text,text,text,text,jsonb,text)` EXECUTE only.
- Writer: `public.skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb)`
  EXECUTE only. DECIDE is rechecked inside the assessment INSERT.
- App: exact new-table column privileges and
  `public.skills_refresh_scopes()` EXECUTE, matching V50. No direct account read
  and no ability to rewrite source text/history. Worker remains at its existing
  eight EXECUTEs, with no new direct table/column access in this foundation.
- `infra/page/skills_permissions.py` and `infra/release/acl.py` share additive
  contracts; protected operator upgrade requires schema **50** and does not
  bootstrap accounts or rotate credentials. Tests use actual production SQL.
- `infra/release/owner-policies/skills-digest-batch-send.json.template` permits
  only `sqs:SendMessage` to one explicitly substituted existing FIFO ARN. A complete
  private review artifact is retained at
  `<local-evidence-root>/job-agent-phase10-3-b-handoff/owner-installation/skills-digest-batch-send.json`
  for existing role `job-agent-p5a-batch-pipeline` and the existing Telegram FIFO.
  It was **not installed**. No Terraform resource, `plan_scope` or deploy-role
  authority changed. Digest activation remains separately approval-gated.

### Checks, corrections and source identity

All commands/logs and per-file SHA-256 identities are retained in
`<local-evidence-root>/job-agent-phase10-3-b-handoff/`. The command/result index is
`storage-execution-history.json`; final transfer identity is
`storage-transfer-receipt.json`. New/untracked whitespace is included.

| Check | Result |
| --- | --- |
| Real Python/SDK harness import | Python 3.12 environment; boto3 1.43.123, botocore 1.43.127; import passed; no SDK stub substituted. |
| Initial three new SQL/runtime-role tests | 3/3 passed. |
| PostgreSQL main: three B paths plus reader filters/permissions, website shared reasons, Telegram Back and exact retry | 8/8 passed in one isolated local PostgreSQL container. |
| Same eight tests, exact reverse order | 8/8 passed in a fresh isolated container. Digest test excluded because that feature is not implemented. |
| Offline Maven affected DB/source-writer set | 151 passed, then 21 `BatchStartupIT` checks passed; BUILD SUCCESS. Includes all seven migration-count classes, updated to 50. |
| Frozen v3 validator/policy | 31 + 4 passed in the earlier run; unaffected and not repeated after the Flyway fix. |
| Focused pipeline/executor repeat | 6 `SkillsPipelineIT` + 7 `ScheduledBatchServiceTest` passed; BUILD SUCCESS. The executor class was an explicitly approved expansion. |
| Final affected pipeline checks | Seven pipeline cases passed after lineage/projection/app-role corrections; seven passed again after removing the artificial comparison cap. One additional targeted 26-source/52-comparison case is recorded separately. No unrelated class rerun. |
| Himalayas capture assertion | One existing fault-test method passed with explicit two-source B-capture assertion. |
| ACL/operator/release-flow contracts | 7/7 passed, including three new permission tests. Operator/AWS calls are mocked; this is not live IAM or real-SDK request validation. |

Corrections and execution deviations:

1. Initial Docker/Maven attempts inside the filesystem sandbox could not reach
   the Docker socket; the first Maven attempt also hit Mockito self-attachment
   restrictions. Runs were repeated outside the sandbox with existing images,
   actual `LocalImagesOnlyPullPolicy` and an already-installed Byte Buddy agent.
   No image/dependency downloads or production calls occurred.
2. Direct PostgreSQL accepted V50 but Flyway rejected `$dictionary${...}` as a
   placeholder. Added a newline between the dollar-quote delimiter and JSON.
   The 151 affected DB tests were repeated; the 35 already-passing v3 tests were not.
3. A local generator asserted 20 app grants while the exact migration had 19;
   corrected the count before generating the shared contract.
4. The PostgreSQL main run overlapped the tail of Maven startup checks, contrary
   to the intended sequential scheduling. They used separate isolated containers.
   Subsequent heavy checks were sequential; no production state was involved and
   no successful broad run was repeated solely to conceal that deviation.
5. The draft's 50-comparison cutoff could defer AT work despite available budget.
   Removed it in favour of the existing absolute deadline/keyset and added the
   explicit 26-source/52-comparison regression.

`DictionaryRequirementScanner` S1/S2, pure B contracts and the six owner documents
remain unchanged. Applied V1–V49 are byte-identical. No Sonar/live IAM/production
acceptance or labelled real-corpus baseline is claimed. `SqsEvaluationIT` and the
LinkedIn service unit-test constructor fixtures were updated and compiled but not
rerun; their constructor-only changes supply the new dependency. Source-writer
integration and the actual scheduled executor path were executed as listed.

### Exact continuation boundary

Finish step 2 before requesting the single A+B review:

1. Wire strict existing-route API dispatch to the tested SQL; validate all payload
   fields, canonical remap input, CSRF/session/authorization, stale writes and sealed
   reload/exact-retry payloads. Complete edge-case/concurrency fixtures rather than
   claiming the current storage tests cover every UI/API scenario.
2. Build the protected inventory/history/remap editor and demand view. Preserve
   owner-shared inventory, selected-profile/ALL distinct counts and truthful
   pending/stale state. No new API Gateway route or automatic historical scanning.
3. Add compact website and Telegram comparison, with actual response-size and
   renderer tests. Preserve reasons, Back/Next, counters and working-message recovery.
4. Complete disabled digest preparation/notice ledger/claim/completion, revocation,
   fencing, independent delivery and audited uncertain-outcome resolution. The
   current digest table and queue policy artifact alone do not implement delivery.
5. Execute the previously approved remaining digest/SQL/runtime paths and relevant
   affected UI/integration checks; repeat only checks justified by those changes.
6. Produce the measured synthetic baseline and retain real gold acceptance as
   outstanding. N4/N5, R1/R3 recall/completeness limits and R4 pre-C performance
   review remain open; the pipeline tests are not a real labelled baseline.
7. At actual B close, perform the agreed BUG-001/003 bounded observation using
   retained evidence/access. No new observation was performed at this partial
   boundary; retained NO_SUITABLE_DATA remains dated, not a new PASS.

No intermediate PR or deployment. The eventual coordinated A+B release still needs
one reviewed application artifact, V50 migration and compatible code/archives via
one reviewed pipeline plan/apply. Coordinate the real batch so no old-code intake
is relied on to create B evidence in a migration-to-deployment gap; do not repair
that gap by historical scanning. That release sequence and digest installation
require their later authorization. No production writes, model/provider calls,
Git commit/push or PR creation occurred here.

## Earlier B progress record (retained; current state is above)


Status: **INCOMPLETE — not ready for the consolidated A+B review, commit or release.**
This is a continuation record, not an accepted scope reduction or a separate A PR.
A+B remain one eventual PR; checkpoint C has not started. The unverified runtime
and V50 drafts are retained outside the repository and must not be deployed.

## Baseline and preservation

- Worktree: `<workspace>/job-agent-main`.
- Branch: `codex/phase10-3-dictionary-matching`.
- Committed base: `24ce0895b8e2dd8da039f16e0498efcd48861f65`.
- The six owner documents, the owner-updated A handoff and existing gold template
  were verified against the initial B SHA-256 manifest and preserved unchanged.
- Accepted S1/S2 scanner implementation, A schema, validator, synthetic corpus
  and frozen v3 implementation are unchanged by this partial B patch.
- V49 remains the highest repository migration. V50 was free at inspection; a
  private V50 draft is not an implemented or tested repository migration.

Private evidence directory: `<local-evidence-root>/job-agent-phase10-3-b-handoff/`.
The isolated implementation workspace is `<local-evidence-root>/job-agent-phase10-3-b-work`.
Its files are not all release-ready; do not copy it wholesale onto the worktree.

## Implemented and locally tested pure contracts

| Item | Implementation and evidence |
| --- | --- |
| N2 | Inventory retains old skill IDs and assessments. Explicit confirmation produces a new revision and immutable remap event without copying a level to split siblings. Matcher returns NOT_ASSESSED with lineage until required prior assessments are explicitly remapped. Merge conflicts and split behaviour are tested before/after confirmation. This service is pure; persisted history, authorization, CAS and exact retry are still outstanding. |
| N3 | Strength interpretation uses the skill's clause, validated quote offsets and applicable section. Disjoint strength evidence and cues attached to another skill cannot assert REQUIRED. Constructed v4 fixtures cover isn't required, curly-apostrophe isn't required, not strictly required, nicht unbedingt erforderlich, no longer required, not a must, separate clauses and mixed preferred/required siblings. These finite rules are not a general natural-language scope guarantee. |
| N1 | Different version strings produce NOT_ASSESSED; equal supported explicit versions may satisfy a constraint. No generic compatibility ordering or conversion. |
| N6 | LANGUAGE needs explicit comparable employer/owner proficiency evidence. Generic BASIC/GOOD/EXCELLENT does not establish language coverage; a missing employer minimum stays NOT_ASSESSED. |
| R2 | Bare known-skill bullets outside a requirements section are display-only source mentions and excluded from requirement summary denominators. A genuine unknown-strength requirement remains assessable. Persisted demand and UI separation are not implemented yet. |

Policy identities: `dictionary-scanner-b-v1`, `strength-en-de-b-v1`,
`constraints-en-de-b-v1`, `matching-b-v1`. Schema remains `schema-v4`.
Legacy `proposed()` remains an A-fixture convenience, not a frozen old matcher.
The separate frozen v3 extraction/pilot implementation is untouched.

### Exact incremental B files

All paths below are relative to the repository. A's existing untracked files are
preserved and are additional to this B-only list.

- `src/main/java/com/alexs/jobagent/evaluation/requirements/dto/InventoryDTO.java`
- `src/main/java/com/alexs/jobagent/evaluation/requirements/dto/MatchResultDTO.java`
- `src/main/java/com/alexs/jobagent/evaluation/requirements/model/SkillDictionary.java`
- `src/main/java/com/alexs/jobagent/evaluation/requirements/service/InventoryRemapService.java`
- `src/main/java/com/alexs/jobagent/evaluation/requirements/service/RequirementLexicons.java`
- `src/main/java/com/alexs/jobagent/evaluation/requirements/service/RequirementMatcher.java`
- `src/main/java/com/alexs/jobagent/evaluation/requirements/service/RequirementsPolicy.java`
- `src/test/java/com/alexs/jobagent/evaluation/requirements/RequirementsBContractTest.java`
- `docs/PHASE_10_3_CHECKPOINT_B.md` (this progress record).

The B-only patch against the initial uncommitted A tree is retained privately as
`b-contracts-only.patch`; Git's HEAD diff alone cannot distinguish A from B because
A is not committed yet. `start-hashes.json` and the transfer receipt preserve that
boundary. Do not stage a private evidence directory or any private gold texts.

## Owner dispositions recorded during B

These answers supersede earlier unanswered-choice wording, without altering the
owner's existing documents in this partial transfer.

1. Inventory saves immediately; Java comparison stays pending/stale until the next
   successful existing evening batch. The local schedule is MON–FRI at 19:00
   Europe/Berlin; weekend and failed-batch delays are accepted. No new schedule,
   always-on service or ECS invocation per edit is approved.
2. Conditional digest runs after the evening batch, Europe/Berlin, with no promise
   of an exact delivery hour. Delivery remains disabled until review and explicit
   release authorization.
3. Only synthetic data is currently available. A real privately owner-labelled
   baseline is outstanding. The existing gold template remains in the repository;
   `gold-labelling-packet.json` in the private evidence directory provides 20 empty
   slots (at least eight German), provenance/label fields and handling instructions.
   There are no real source texts or owner labels in that packet.
4. Preparation of a narrow batch-role `sqs:SendMessage` grant to the existing
   Telegram FIFO was approved for review. No installation or AWS action was
   authorized. The current release controller rejects batch-role policy changes;
   do not widen `plan_scope` or deploy-role authority. An owner-managed installation
   artifact and its separate activation prerequisite remain to be implemented.

The actual scheduled Java executor has a 24-minute overall deadline and an existing
10-minute collection substep. Do not treat a different CLI's 900-second budget as
this executor's budget or silently change deadlines while integrating refresh.

## Executed checks and source identity

From the isolated workspace, in order:

```sh
docker image inspect postgres:17.11-alpine testcontainers/ryuk:0.14.0 softwaremill/elasticmq-native:1.7.1 --format '{{.RepoTags}} {{.Id}}'
./mvnw -o -B -Dtest=RequirementsBContractTest,RequirementsContractTest,DictionaryRequirementScannerTest,RequirementMatcherTest,SkillDictionaryTest test
```

- All three existing local images were present. Inspection did not start containers
  or download images.
- Maven: **54 tests, zero failures, zero errors, zero skipped; BUILD SUCCESS**.
- Counts: B contracts 7; strict contracts 11; scanner 20; matcher 12; dictionary 4.
- Test manifest: `contract-run-1-source.json`; log: `contract-run-1.log`.
- Tested draft: `B-CONTRACT-R1`; aggregate pure-source SHA-256:
  `4f67ec3cc79bdd191f0a5452571cd3b9cc5993356c57958ed447cd3bedb04070`.
- The transferred pure Java files must match that exact per-file manifest. No
  assertion is made that the later private runtime drafts were compiled/tested.
- No test failure occurred in this recorded run. No affected repeat was needed.
- The approved PostgreSQL main/reordered runs and final Maven integration run have
  **not run**: their B tests and integration are unfinished. This is not a pass or
  an environment failure. No SDK stub validation is claimed.
- N7: `ExtractionOutputValidatorTest`, `ExtractionPolicyTest`, all source-writer,
  database, runtime-role, website, Telegram, digest and migration-count integration
  paths were **not rerun** after these B edits. Earlier results remain dated.
- Whitespace results are recorded in the private `verification.json` after transfer,
  including explicit checks of untracked A/B source and documentation files.

## Remaining B implementation and checks

The storage/authorization/end-to-end increment exceeded a safely verifiable unit.
Following AGENTS.md's early-stop rule, expansion stopped rather than claiming an
unverified B feature complete. None of the following is an owner-accepted deferral:

1. Finalize and test additive storage, immutable raw evidence versus versioned
   derivations, dictionary lineage loading and exact narrow runtime/operator grants.
   The private V50 draft has unresolved repository/schema mismatches (including
   missing derived-version columns), query ordering and input-validation work.
   Do not migrate it or copy it to the repository as a completed migration.
2. Wire future-only capture into LinkedIn acquired-content, Himalayas, Greenhouse
   and Lever transaction paths, with savepoint-isolated failures and replay safety.
   There is no enrollment/backfill of historical descriptions. Preserve existing
   corrected-intake boundary and review-v1 decision context.
3. Add deadline-bounded Java refresh to the existing successful batch, versioned
   owner-private caches and honest pending/stale reads. Fence inventory revision
   changes and refresh completion. No new provider/acquisition submissions.
4. Implement protected existing-route API dispatch, namespace/profile authorization,
   demand (Interested distinct vacancy union), inventory/history/remap editor and
   sealed pending/reload/exact retry. No new API Gateway route or IAM expansion.
5. Add compact website/Telegram comparison with bounded evidence projections and
   unchanged navigation, full reason sets, counters and working-message recovery.
6. Implement disabled digest preparation/claim/completion, daily identity, notice
   ledger, revocation/fencing, uncertainty handling, audited resolution and narrow
   owner-managed queue permission artifact. Never overwrite the browsing message
   or blindly resend an uncertain Telegram delivery.
7. Complete the synthetic dictionary baseline with separate extraction/strength/
   matching denominators, and retain N4/N5 and R1/R3 recall/completeness limits.
   The seven B test methods are not a labelled real-corpus baseline. R4 performance
   review remains required before C; no performance guarantee is asserted.
8. Write/run the four agreed B SQL tests plus existing affected tests, their reverse
   order, `SkillsPipelineIT`, all affected source writers and seven migration-count
   consumers in the approved offline/no-pull sequence. Prior group authorization
   is recorded; do not invent per-edit approvals or claim these checks completed.
9. At actual B close, perform the required BUG-001/003 bounded observation using
   retained evidence/access within the approved scope. No fresh observation was
   made here. Retained 2026-12-10 evidence remains NO_SUITABLE_DATA; both bugs stay
   open, without new acceptance, historical acquisition or manufactured examples.

No AWS/provider/model/Telegram calls, production/database mutation, migration,
image build/push, deployment, Git commit/push or PR occurred in this partial work.
A+B still need a consolidated independent review after B is complete; no review or
release readiness is requested for this progress record.


## Measured synthetic dictionary baseline — 2026-12-10

This appended record supersedes the earlier outstanding synthetic-measurement
item only; it does not rewrite the prior contract, foundation or website evidence.
Checkpoint B remains incomplete. See [the measured report](../PHASE_10_3_SYNTHETIC_BASELINE.md)
and its linked machine artifact for exact denominators, per-fixture errors,
source SHA-256 identities, invocation and limitations.

Added three test-only Java baseline classes, one frozen 32-case EN/DE corpus,
one machine-readable result and the report. Annotations were frozen before
execution: corpus SHA-256
`99629a948b49a6d77fc737a27a551eb3a98d4fc9bd660b41fffec90a5dca6133`.
14 verbatim development fixtures, 11 adaptations and 7 new synthetic texts are
all development-informed; none is independent real owner-labelled gold.

Executed once each, offline and without Docker/network: harness validation
**7 passed**; explicit baseline **1 passed**, both clean BUILD SUCCESS with
zero execution errors. Measurement success is not behavioral acceptance.
Pipeline skill TP/FP/FN = 40/2/4; group TP/FP/FN = 30/3/4; root outcomes
26/31 correct. Eight fixtures differ. Annotated-input matcher outcomes are
30/31 correct, with three fixtures differing. One false COVERED remains in
both paths; pipeline also has one false REQUIRED and two extra unsupported
REQUIRED claims. No production code or expected labels were tuned afterward.

**Blocker for disposition before publishing comparison cards/using affected
counts as reliable:** `r1-punctuated-task-boundary` makes Docker below
`Your tasks (day-to-day)` a REQUIRED/COVERED requirement instead of a source
mention. Correct annotated input still exposes the matcher scope error.
This task reports the error, not authorization or implementation of its fix.

N4/N5, R1/R3 recall/completeness limits and R4 pre-C performance review remain
open. Real owner labels are missing. The unrelated missing-jwt session check
was not repaired. No other foundation/website/runtime suite was repeated.
At actual B close, BUG-001/003 observation is still required; no fresh private
evidence or acceptance was collected by this synthetic-only task.

After blocker disposition: (1) website/Telegram vacancy-card comparisons,
(2) disabled digest, then consolidated A+B review and required final checks.
No B completion or review/release readiness is claimed.


## Baseline/review correction increment — 2026-12-11

**Implemented and locally verified; B remains incomplete.** The eight concrete
baseline error cases are resolved, including matcher source-mention scope on
correct annotated input. See [the appended finding/result report](../PHASE_10_3_SYNTHETIC_BASELINE.md#baseline-and-related-finding-corrections--2026-12-11)
for the complete finding-to-fix table, exact before/after denominators, additional
regressions, failure/correction history and [verification record](../evidence/phase10-3/baseline-correction-verification-v2.json).
Prior evidence above is preserved as dated history, not rewritten as newly passed.

The original 32-fixture corpus, annotations, harness/definitions and before-output
are unchanged. One final after-fix run: skill TP/FP/FN **44/0/0**, group **34/0/0**,
constraints **9/0/0**, pipeline and annotated-input root outcomes **31/31**.
False REQUIRED, extra unsupported REQUIRED and false COVERED are all **0**;
no remaining or new measured differences. Synthetic-only, development-informed;
not real gold, completeness or performance acceptance.

Changes: scanner/scoped lexicons, policy versions, exact capture-version filtering
in repositories, additive V51 card-state/config update, affected Java/SQL tests and
seven exact migration-count assertions. Schema/dictionary, V1–V50, owner documents,
accepted S1/S2 invariants, review-v1, namespaces, raw evidence and website behavior
are preserved. V51 never scans/rewrites old captures or moves either boundary;
old versions remain stored/stale (`STALE`), and only compatible new captures are
processed. Eventual release must pair V50/V51 and compatible code under the existing
coordinated rollout; no production action is performed by this increment.

Checks: harness/strict-contract/dictionary **7/11/4** passed in the first pure run;
affected correction/scanner/matcher/B-contract repeat **48/48**; SQL main/reverse
**3/3 + 3/3**; six migration-count consumers **92 passed**; SkillsPipelineIT **10/10**;
BatchStartupIT **21/21**; strengthened pipeline method **1/1**; final frozen
measurement **1/1**. Initial pure controls, nonnumeric source fixture and invalid
partial feedback fixture failed and were corrected; sandbox Docker startup ran
zero tests before approved execution outside sandbox. Successful unrelated suites
were not repeated; command/source/whitespace details are in the linked record.

N4/N5 category-only recall observations are not silently closed or called accepted;
R4 performance review remains pre-C. Real gold is still missing. Missing-jwt remains
unresolved. BUG-001/003 reuse retained NO_SUITABLE_DATA evidence, no fresh reads.
No code for C, model/provider calls, AWS, historical processing, deployment,
commit/push/PR or consolidated A+B review request.

Remaining: website/Telegram vacancy-card comparisons; disabled digest; then
consolidated A+B review and required final checks, with real gold acceptance open.


## Vacancy comparison presentation increment — 2026-12-11

**Implemented and locally verified; checkpoint B remains open.** No consolidated
A+B review, commit, publication or deployment is requested. The previous A+B,
website, baseline and correction evidence above is preserved as dated history.

### Shared persisted comparison and narrow server contract

- Additive **V52** introduces the private, bounded
  `skills_comparison_view(text,text,bigint,boolean,integer,integer,integer)` helper.
  It is SECURITY DEFINER with a narrow search_path and PUBLIC EXECUTE revoked;
  runtime callers receive no new function/table/column privileges. Existing
  `skills_read` and `telegram_review_screen` retain their signatures and grants.
- Both clients consume the same saved Java root-group counts/outcomes. Renderers
  do not implement matching, threshold evaluation, aggregation of child coverage,
  percentages or a suitability score. Required, preferred and unknown strength
  remain distinct. GAP, NOT_ASSESSED and RELATED_ONLY remain distinct. Partial
  extraction and incomplete groups never imply full-vacancy coverage.
- Live actor/profile/source checks and inventory/dictionary/policy/strength/
  constraint versions fence reads. Source revision must match the source snapshot;
  derived public versions must match configuration. V51's incompatible b-v1
  captures remain STALE. Missing evidence, missing text, oversize text, failed
  processing, pending comparison, stale extraction and changed source context have
  explicit non-current states; absent comparison is never rendered as zero gaps.
- Compact website summaries use one bounded secondary Data API statement for the
  returned page only (`COMPARISONS_SQL`, executed verbatim by a reader-role test),
  calling the existing authorized `skills_read` with internal `card_summary` action.
  No full inventory/history/detail payload is fetched for summary cards. The base
  vacancy query adds only the selected source ID; it is removed from the item
  after comparison attachment. Read failure retains the vacancy/decision controls
  with UNAVAILABLE and a constant diagnostic, without logging private payloads.
- Existing `GET /vacancies?view=skills&action=card` supports detail pages with
  explicit vacancy/source IDs and one selected profile; ALL and mismatched source
  identities are rejected/not current. Detail responses preserve original flat
  node indices, parent references, AND/OR operators, constraints, original clipped
  excerpts, group/leaf outcomes and display-only mentions. Current owner-assessed
  level/years/version/language/qualification fields are joined only for the bounded
  detail rows against the same current inventory. Notes/full inventories are not
  exported. No new assessment or inferred capability is created by this join.
- The comparison identity hashes source/profile/namespace and every persisted
  comparison revision/version plus completion identity. Website detail pages with
  differing identities cannot be combined. Only the card action admits offsets
  through the existing 1024-node representation; other APIs retain their 1000
  offset bound. Page limit stays 20, and all byte limits remain unchanged.
- The shared detail projection is bounded to 24,000 UTF-8 bytes; the website's
  inline card additionally respects actual ASCII-escaped serialization with a
  22,000-byte comparison budget and truthful returned next offset. Compact pages
  retain all 20 cards in the dense non-ASCII test. Omitted detail nodes carry page/
  truncation/unavailable flags rather than an invented complete result.
- Telegram attaches the same projection inside its existing protected screen path.
  The current OWNER/profile grant is rechecked. Any old private comparison in a
  stored receipt card is removed before authorization and fresh attachment; a
  revoked grant cannot preserve it. Existing process/claim/fencing, source-context
  validation, callbacks and feedback contracts remain authoritative and unchanged.
  Summary status is retained; Details uses a bounded preview and a safe website
  evidence link when more nodes exist. The approved keyboard is unchanged.

### Website and Telegram behavior

Website cards show three strength partitions with the saved outcome counts, plus
explicit freshness and incomplete-evidence wording. Existing Details exposes proof,
AND/OR meaning, parent references, conditions, assessed values and further detail
pages. A missing/stale/failed read does not hide the vacancy. Inventory write
attempts conservatively invalidate visible comparison panels and fence older
asynchronous results. Paging errors, identity changes and non-current replies clear
old counts. Owner/session/profile changes cannot repaint from a late detail reply.
The existing 409 recovery render path preserves saved decision/reasons and renders
comparison state from the refreshed card. Pagination/filter/profile, sealed pending
writes, history and existing routes remain unchanged.

Telegram uses fixed EN/DE/RU UI copy, original source excerpts, HTML escaping and
bounded UTF-16 output. Current/pending/stale/missing/failed states remain visible.
Source mentions are explicitly non-scoring; assessment absence is not a proven gap.
Back/Next, counters, selected profile, multiple reasons, saved confirmation and
ordinary-Start working-message recovery are preserved. Tests combine comparison
with the three retained rich Card Facts examples in all three locales without
exceeding 3500 rendered UTF-16 units. Callback data remain within 64 bytes.

Synthetic actual-renderer examples: [comparison-render-examples.json](../evidence/phase10-3/comparison-render-examples.json).
Website text comes from the actual renderer using the existing test DOM; Telegram
HTML/keyboards come from `render_screen`. This is not real browser, physical-phone,
production, real owner-inventory or real gold acceptance.

### Files

- `infra/page/lambda/{handler.py,app.js,style.css}`.
- `infra/telegram/telegram_browsing.py`.
- `src/main/resources/db/migration/V52__vacancy_comparison_presentation.sql`.
- `infra/page/{test_comparison_handler.py,test_sql_integration.py}`.
- `infra/page/tests/{presentation.test.js,fixtures/comparison.json}`.
- `infra/telegram/test_comparisons.py`.
- Seven existing Java migration-count consumers: BatchStartupIT,
  SyntheticIngestionIT, LeverIngestionIT, OutboxMigrationIT, OutboxIT,
  GreenhouseIngestionIT and RuleEvaluationIT (only expected count 51 -> 52).
- This appended checkpoint record and synthetic examples/execution evidence.

No new runtime module or asset needs packaging: the modified page/worker files
already belong to both Terraform and release-controller archive lists. No route,
IAM, deployment authority, infrastructure resource, matching policy, extractor,
batch deadline/schedule, dictionary, V1–V51 or capture boundary was changed.

### Verification and failure/correction history

Private logs/scripts/commands: `<local-evidence-root>/job-agent-phase10-3-comparisons/`.
[Public verification index](../evidence/phase10-3/comparison-verification.json) records
source hashes, exact approved heavy commands and log outcomes. Early failure logs
are retained; no passing broad baseline/foundation suite was repeated by habit.

- Initial SDK environment no longer imported botocore. Its failed handler import
  is retained. After explicit owner approval, an isolated venv installed only the
  seven repository/CI-pinned SDK dependencies with SHA-256 verification. Real
  imports report boto3 **1.43.123**, botocore **1.43.127**, Python **3.12**.
  System Python and the old venv were not modified. JWT/crypto were not installed.
- Initial existing Node presentation/session/read-recovery run: **77/77 passed**.
  With two added comparison controls, **78/79 passed**; one new test referenced an
  absent test traversal helper. Corrected the helper; focused comparison controls
  passed. Final comparison/paging/late-owner-profile/409 controls: **6/6 passed**
  (five new controls plus one existing salary-comparison control selected by name).
- First real-SDK handler group: **54/56 passed**; two new fixtures omitted the
  verified issuer environment. Corrected fixtures, not production authorization.
  Final new handler checks **5/5 passed**; after the card-only offset change,
  affected new/existing skills handler checks **12/12 passed**. Twenty non-ASCII
  summaries fit the actual response without reducing card count. Dense detail
  trimming preserves status and the actual next offset.
- Real-SDK offline Telegram group: **35/35 passed**. After final rendering changes,
  focused browsing/comparison run **24/24 passed**. Final pure comparison renderer
  tests **3/3 passed**, including nine rich-card/locale combinations. Transport and
  AWS clients in unit tests are mocks, not live API or real-SDK wire validation.
  The small existing SDK-client argument test uses a mock factory; it is not an
  operator integration check. Actual authorization evidence is PostgreSQL below.
- PostgreSQL main **6/9 passed** initially; three new fixtures used a placeholder
  that also altered VALUES. Corrected the synthetic builder. Subsequent fixture
  controls hit the existing account capability and navigation-context CHECKs;
  corrected fixtures to obey them, without weakening checks or grants. A valid
  TESTER fixture also required an expiry; supplied a one-hour test-only expiry.
- Corrected reverse PostgreSQL sequence: **9/9 passed**: three new shared/freshness/
  size/screen tests, V51 stale reader, Back, counters, shared reasons, exact retry
  and Start recovery. They execute real functions under runtime roles, including
  the exact batch statement, unknown/TESTER denial and profile revocation. No
  renderer mock substitutes for this SQL evidence.
- Added a stored-receipt comparison-removal guard: focused SQL **1/1 passed**.
  The card-only 1024-node tail guard initially failed migration parsing because
  CASE needed parentheses (zero tests executed); fixed syntax. The next dense
  1024-node fixture correctly exceeded the unchanged cache-byte CHECK; split the
  dense 201-node case from a valid small 1024-node tree instead. Final shared and
  freshness tests passed, followed by final size/tail/screen/revocation **1/1**.
  All three affected final read paths are covered; no byte bound was increased.
- Offline Maven migration-count run: **92 + 21 passed**, BUILD SUCCESS, all seven
  consumers verify 52. This preceded the final private guard/card-offset changes;
  final DDL was then applied and executed by the focused PostgreSQL checks.
  No unrelated Maven, dictionary baseline or model suite was repeated.
- Ordinary preparation corrections: preserved earlier log filenames after a
  collision; supplied URLSearchParams to the example-render test DOM. Neither
  changed runtime contracts. Final whitespace and preservation checks cover
  changed tracked and untracked files and are recorded in the handoff.

### Release and remaining work

A+B still need their single consolidated review after B is finished. The eventual
coordinated pipeline release must include pending V50/V51/V52 and compatible Java,
page and worker artifacts, with existing safe migration/rollout ordering. This
increment performs no deployment, image build/push, Terraform, collection,
historical scan/backfill/reevaluation, model/provider/Ollama/AWS/Telegram call,
Git commit/push or PR. The authorized SDK dependency installation is the only
package-access operation; no paid service or runtime dependency was added.

Accepted baseline corrections, frozen v3, corpus/annotations/before-after results,
owner documents, inventory/history/remap and all other A+B work are preserved.
Real owner-labelled gold, pre-C R4 performance review and N4/N5 recall observations
remain open without implied acceptance. Earlier missing-jwt session-suite evidence
remains outstanding; that suite was not rerun or replaced by a stub. BUG-001/003
retain their recorded NO_SUITABLE_DATA evidence; no fresh private observation was
performed in this offline increment. Checkpoint B is not complete.

**Next feature increment: disabled digest implementation.** Then consolidated A+B
review and required final checks, with real gold acceptance still outstanding.


## Disabled conditional digest — 2026-12-11

**Implemented and locally verified; delivery remains disabled.** This section
supersedes earlier statements that digest delivery bookkeeping is unfinished.
It does not declare checkpoint B complete or request its consolidated review.
No production state, IAM installation or live delivery is inferred from tests.

### Owner dispositions and eligibility

- Sample: union of distinct Interested vacancies across the owner's currently
  authorized profiles, independent of the Telegram profile currently open.
  A skill needs evidence from at least **two distinct vacancies**. Cross-profile
  duplicates count once. No legacy owner attribution is invented for notifications.
- Include active canonical technology/language/education/certification identities
  from prospective captured **REQUIREMENT** evidence and CURRENT comparisons only.
  Mentions and competencies are excluded; absent/stale extraction is not an empty
  successful extraction. Current capture/input revisions, inventory and policy
  versions, live profile grants, active owner and Telegram identity are rechecked.
- A notice is held per namespace/canonical skill/reopening epoch. New postings for
  the same unchanged unassessed identity do not repeat it, even on a later day.
  An explicit assessed-to-unassessed transition or new canonical ID permits a new
  notice. NONE is an assessment, not an unassessed technology. Language and formal
  qualifications require their specific fields rather than generic proficiency.
- After the existing evening batch, Europe/Berlin; no exact hour, extra schedule,
  per-edit task or service. Existing one-digest-per-Berlin-day identity is retained.
  Selection is at most 12 skills to bound the actual message, with an explicit
  remaining-items notice; leftovers remain eligible on a later day. This is a
  transport bound, not a claim that extraction or the sample is complete.

### Durable preparation, queue and Telegram delivery

- New additive **V53** extends reserved delivery storage and adds notice, queue
  attempt, send-attempt, actual-send-day and immutable resolution ledgers. V1–V52,
  all capture boundaries, source evidence and assessments remain unchanged.
- App preparation commits before one SQS API submission. Each queue attempt has
  a durable claim and a bounded request timeout; missing acknowledgement remains
  UNCERTAIN. Reconciliation retains the same digest/generation and uses the FIFO
  deduplication identity. An SQS acknowledgement never sets Telegram SENT.
- Worker accepts a small exact versioned UUID-only private envelope, using the
  existing four browse functions. Process/claim/reconcile/complete acquire the
  existing account lock; active worker claims cannot be stolen. An unarmed expired
  claim can recover, whereas an armed expired claim becomes UNCERTAIN. The 60-second
  lease is operational fencing, not an expiry of skills or an arbitrary product TTL.
- Live authorization, selected evidence and revisions are checked before ARM.
  A confirmed ARM authorizes one separate sendMessage; it never edits or cleans
  up the working message. Completion alone records SENT and consumes notices.
  Exact completion replay cannot resend. Unknown HTTP/completion outcomes hold
  notices and block automatic duplication; proven non-execution may recover.
  Permanent rejection releases the held notice without fabricating delivery.
- One actual-send-day reservation also covers an older prepared job delivered
  later, preventing two sends on the same Berlin day. Invalidated preparation is
  cancelled and its notices released; its preparation-day identity remains used,
  so replacement preparation may wait for a later eligible batch/day. There is
  no exact-time promise and no automatic uncertain-send retry.
- Protected migrator-only `skills_digest_resolve(request_uuid, delivery_uuid,
  claim_uuid, resolution, evidence_reference, message_id)` accepts only
  CONFIRMED_DELIVERED (positive confirmed message ID) or CONFIRMED_NOT_SENT (NULL
  message ID), with a nonempty <=512-character evidence reference. It seals the
  full payload, records session_user and preserves immutable history. Exact replay
  returns its result; changed payload conflicts. NOT_SENT rotates generation,
  fencing old completions, and lets a later batch recover. Runtime roles cannot
  call this function. Do not hand-edit rows, reset UNCERTAIN on a timeout alone,
  or treat the operator's declaration as transport evidence.
- Three independent defaults remain off: database `digest_enabled`, Java
  `jobagent.skills.digest.enabled=false`, and absent/false worker
  `SKILLS_DIGEST_DELIVERY_ENABLED`. Disabled worker processing does not fetch a
  token or deliver. No migration enables any flag.
- The service receives the actual existing **24-minute absolute deadline** and
  uses bounded DB/queue calls only with sufficient time. The 10-minute collection
  budget is unchanged. Digest failure cannot undo COMPLETE vacancy processing.

### Scope, permissions and artifacts

Changed files are listed exactly in
`<local-evidence-root>/job-agent-phase10-3-digest/files.json`. Main additions are V53,
`SkillsDigestRepository`, `SkillsDigestService`, `telegram_digest.py` and focused
Java/Python tests. Existing scheduled-batch wiring, explicit release/Terraform
worker archive lists, skills ACL contract and migration-count fixtures are updated.
No API route, resource, deploy authority, plan_scope or activation config is added.
The worker retains exactly eight EXECUTEs and no new direct table/column access.
App's former raw digest-table grants are revoked in favor of only `skills_digest_next()`
and `skills_digest_queued(uuid,uuid,text)`. Operator schema minimum is now 53.

The previously retained owner-installation artifact for role
`job-agent-p5a-batch-pipeline` permits only `sqs:SendMessage` on
`arn:aws:sqs:us-east-1:<account-id>:job-agent-p5a-telegram.fifo`. Code requires no
batch token/SSM access or additional queue action. The artifact and its template
are unchanged and **not installed**. These retained identifiers are not a fresh
AWS verification. SQS client uses the existing enabled SQS bean; activation must
also supply the existing FIFO URL through the digest-specific property.

### Verification and execution history

Full commands, failures, corrections and per-file identities are retained in
`<local-evidence-root>/job-agent-phase10-3-digest/`; `execution-history.json` is the index.
Tests use synthetic data, real local PostgreSQL and real SDK imports with mocked
external transports. They do not establish live SQS, Telegram or IAM acceptance.

- Python: 59 worker/digest/browsing/working-message checks passed during wiring.
  Final changed digest/ACL/packaging/grant checks: **19/19** (including 13 digest
  transport/render/dispatch tests). Operator preparation: **11/11**, real SDK
  import, mocked AWS calls. Boto3 1.43.123 / botocore 1.43.127 in the previously
  authorized isolated Python 3.12 environment; no dependencies installed here.
- Real SQL/runtime roles: four new digest tests passed, five existing comparison,
  Back, retry and ordinary-Start paths passed; the complete **9/9 reverse-order**
  sequence passed in another isolated container. Affected two-test repeats after
  stronger assertions also passed, covering empty/foreign sample, no app column
  grants, expired/revoked access, lost queue acknowledgement, confirmed non-send,
  permanent rejection and protected delivered/non-delivered resolution.
- Offline Maven: **105 Surefire + 21 BatchStartupIT = 126 passed**, no failures,
  errors or skips. Includes five new digest transaction/failure tests, scheduled
  batch deadline/isolation and all seven affected migration-count classes. Real
  LocalImagesOnlyPullPolicy, existing PostgreSQL/Ryuk/ElasticMQ images, no pull.
  SqsEvaluationIT's constructor consumer was test-compiled but its suite was not
  rerun; unrelated passing suites and the frozen baseline were not repeated.
- Corrected ordinary local failures: initial operator import needed infra/page on
  PYTHONPATH; V53 JSON containment needed an explicitly parenthesized JSON operand;
  new fixtures used the wrong context column, a disallowed NULL evidence string,
  and an empty aggregate assertion. Existing validation was preserved, fixtures
  corrected and only affected checks repeated. One original setup-failure log was
  overwritten by a rerun; its exact safe error is preserved in the history index.
- Final tracked/untracked whitespace and guarded transfer evidence are recorded
  in `transfer-receipt.json`; no wholesale workspace copy or Git publication.

### Later activation prerequisites — not executed

1. Architect disposition and single consolidated A+B review, required final
   checks, owner publication and coordinated pipeline release of pending
   V50–V53 plus compatible Java/page/worker archives. Keep delivery disabled
   through migration/rollout; do not activate C, rescan or backfill old vacancies.
2. Separately authorize the exact owner-managed SendMessage policy installation
   on the existing batch role/FIFO, verify deployed identities and current ACLs
   (two app functions, eight worker EXECUTEs, no raw digest-table grants).
3. Explicit owner authorization for the three delivery flags and digest FIFO URL,
   with existing SQS client enabled. Verify active owner/link, live profile grants,
   future evidence and comparisons; preserve schedule, credentials and boundaries.
   No enabling side effect is included in this implementation.
4. Controlled owner acceptance after an existing evening batch with a genuinely
   qualifying sample; no fabricated Interested decisions. Check one bounded
   separate digest, language and existing `#skills` website navigation link,
   unchanged browsing binding, daily/notice ledger,
   no duplicate wake-up/send and truthful queued versus delivered status. If no
   qualifying sample exists, record that gap. Resolve uncertainty only using the
   protected audited function with actual evidence; no blind sends or resets.

### Architect readiness checklist

- Implemented and focused-local-verified: pure contracts/baseline corrections;
  prospective storage/refresh; protected inventory/history/remap/demand website;
  website/Telegram comparisons; now disabled digest machinery.
- Not performed: consolidated A+B independent review/final release checks,
  policy installation, activation, real transport or owner delivery acceptance.
- Still unresolved without implied acceptance: real owner-labelled gold, R4
  pre-C performance review, N4/N5 recall observations and missing-jwt session-suite
  coverage. No SDK/JWT stub was substituted or session-suite pass invented.
- BUG-001/003 retain recorded NO_SUITABLE_DATA evidence and their actual
  observation/acceptance requirements. No new private historical access, provider
  collection, bug closure or production observation occurred here. At actual B
  close, the agreed bounded observation remains required within its own approval.
- Owner documents, frozen v3, original corpus/annotations/measurement, accepted
  S1/S2, tested A+B work and previous execution history are preserved. Architect
  decides readiness for the single A+B review; this increment does not close B.


## Consolidated review corrections B-01–B-06 — 2026-12-11

**Implementation correction pass, uncommitted; checkpoint B remains open.** The
owner-supplied B-01–B-06 specification governs this pass. B-05 was tested as a
hypothesis, not presumed to be a defect. This is not merge/release readiness or an
independent review verdict. Prior A+B, owner documents and original measurements
are preserved.

| Finding | Correction / hypothesis result | Main files | Affected checks | Remaining limits |
| --- | --- | --- | --- | --- |
| B-01 | Lever composes documented combined description, headed list items and closing content. Greenhouse removes one entity envelope before rendering, keeping already-HTML content and escaped literals from being decoded twice. Exact rendered capture remains the offset/digest authority. | `LeverSourceAdapter`, `GreenhouseSourceAdapter`, `RequirementsPolicy`, `ProviderSkillsCaptureTest`, `SkillsPipelineIT`, V54 | Three provider fixtures, existing Lever/Greenhouse adapters, real adapter → ingestion → persisted source/capture/scanner path, confirming plain LinkedIn and HTML Himalayas controls; final 19-test affected repeat passed. | Documented synthetic provider formats, not newly collected/live samples. Old omitted content is not repaired. |
| B-02 | Primary collection/acquisition/evaluation records COMPLETE before supplementary work. Refresh isolates global scope reads, per-scope inventory/page reads and individual payload failures; failures defer to a later batch rather than repeat paid acquisition. Cancellation/interruption propagates while primary completion remains durable. Absolute deadline is checked before config/scopes reads as well as work loops. | `ScheduledBatchService`, `SkillsRefreshService`, `ScheduledBatchServiceTest`, `SkillsRefreshIsolationTest`, `SkillsPipelineIT` | Primary failure tests retained; same-slot retry does not acquire again; bad scope and malformed payload do not stop following eligible work; recovery, cancellation, deadline and safe Logback diagnostics; final 5 isolation tests and exact budget IT passed. | Global configuration/scope discovery failure defers that refresh; failed work remains recoverable on a later eligible batch. No new schedule/retry timing. |
| B-03 | ALL uses the existing shared `skills_actor(...,'DECIDE')` rule in the actual INSERT too, requiring concrete DE and AT grants in the same owner namespace. CAS, sealed retry identity and history are unchanged. | V54, `test_sql_integration.py` | Real writer-role production API SQL: ALL save/replay, changed-payload conflict, partial/revoked/expired AT grant denial; existing retry/history/remap and authorization tests passed. | ALL intentionally requires both concrete grants; it is not permission for any one available profile. No ACL expansion. |
| B-04 | Single-owner product behavior is explicit: existing unique owner index plus a defensive preparation guard; testers do not become digest recipients. `QUEUE_UNCERTAIN` distinguishes unknown queue acknowledgement from confirmed QUEUED and armed Telegram UNCERTAIN. Preparation/recovery/cancel/claim/completion consumers accept the new nonterminal queue state coherently. | V54, digest/runtime SQL tests | Unique second-owner insertion rejection, queue uncertainty without SENT notices, subsequent fenced claim/ARM and uncertain Telegram completion, old digest concurrency/retry/expiry/audited resolution tests; reverse6 passed. | Single owner only; no multi-owner iteration/redesign. Queue wake-up recovery is safe/idempotent; uncertain Telegram send still requires audited resolution. Delivery and policy installation remain disabled. |
| B-05 | **No incorrect source-selection difference reproduced.** Website card/skills projection and Telegram choose greatest source ID matching the vacancy's current content digest, not fetched_at order. Association/content edits invalidate evaluation inputs and honestly move admission to ASSESSMENT until a current input is persisted. An explicit stale source ID returns CONTEXT_CHANGED. | New two-source PostgreSQL fixture in `test_sql_integration.py`; no production selection change | Actual website SQL under reader, actual protected skills read, Telegram admission/card; two associated snapshots, reversed fetched_at, changed content, refreshed inputs and stale explicit identity. Corrected fixture and reverse6 passed. | Synthetic DB fixture; not a new production observation. Existing context/identity validation was preserved. |
| B-06 | Negated leaves retain explicit evidence/reason and their legacy NOT_ASSESSED diagnostic but are display-only and excluded from assessable partitions/group folds. They remain NEGATED public facts, outside demand. Website/Telegram show a distinct negation label rather than a source-mention label. Genuine unknown-strength requirements remain assessable. | `RequirementMatcher`, page `app.js`, Telegram `telegram_browsing.py`, `NegatedCoverageTest`, presentation/renderer tests and pipeline checks | Standalone EN/DE, complete mixed AND, conservative mixed alternatives/incomplete groups, genuine unknown requirements, persisted NEGATED facts and current UI labels. Node 55/55; Python 17/17; frozen baseline unchanged. | A diagnostic outcome on a display-only row is not a coverage partition or suitability claim. No new semantic knowledge/dictionary entries. |

### Provider evidence and prospective version compatibility

The approved bounded documentation read retrieved only the public
[Lever Postings API schema](https://github.com/lever/postings-api#posting-fields)
and [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html).
Lever documents `description` as combined opening/body, `lists[{text,content}]`
as separate sections and `additional` as closing HTML; plain alternatives are
fallbacks, not extra duplicated sections. Greenhouse documents entity-encoded
editor HTML. New fixtures are explicitly synthetic instances of these formats.
No posting API, email, acquisition, redirect or private-text read occurred.

Capture is now `dictionary-scanner-b-v2/rendered-text-b-v2`; the scanner itself
remains b-v2. Matching is **matching-b-v3** because assessable summary semantics
changed; strength/constraint/dictionary identities remain b-v2/b-v2/b-v1.
Additive **V54** updates only the necessary function bodies/configuration/status
constraint, asserting expected rewrite cardinality/postconditions. All V1–V53
bytes remain unchanged and no grants are broadened.

Old immutable rendered-text-b-v1 captures/documents and caches remain stored and
read as stale. Java selection only refreshes supported new captures, so changing
an inventory or replaying an unchanged source does not silently rescan old text.
New genuinely observed source snapshots use the complete capture contract. No
historical source, description, assessment or paid v3 output is rewritten or
reprocessed. An old cached/prepared digest cannot pass current policy freshness;
no migration enables delivery or resets a capture/intake boundary.

### Verification, failures and exact evidence

Full commands, snapshots, safe diagnostics, logs and final transfer hashes:
`<local-evidence-root>/job-agent-phase10-3-review-fixes/` (`execution-history.json`,
`files.json`, `transfer-receipt.json`). Only explicit task files are transferred.
No wholesale copy of the isolated workspace or publication occurs.

- Main SQL: 13/14 initially passed; one invalid B-05 fixture failed. The fixture
  assumed an UPDATE could refresh an already invalidated/deleted input. Corrected
  to assert ASSESSMENT then persist a current input; B-05 passed. Independent
  reordered run **6/6 passed**. All use real local PostgreSQL and exact production
  statements/runtime roles, `--pull=never`, cleanup and the existing real SDK venv.
- Initial Maven testCompile failed on one missing enum import in a new fixture.
  The next 207-test run had four failures and one fixture error: historical V51
  replay leaked an old projection; an old batch assertion contradicted B-02;
  Mockito restubbing invoked its previous throwing stub; negation expectations
  needed consistency with the retained diagnostic contract. Corrected with
  affected repeats, without weakening authorization or changing frozen labels.
- An intermediate negation variant returned NULL root outcomes (27/31 on each
  path). Its measurement remains in private `baseline-after.json`. Retaining the
  legacy diagnostic while separating assessable partitions restored 31/31; no
  frozen label was changed to obtain this result.
- A subsequent 55-test repeat had one accidentally modified neighboring German
  preferred assertion; its original file was restored. The affected 12-test
  repeat and pending **21 BatchStartupIT** tests passed. The six other required
  migration-count classes passed in the initial executable run.
- Final B-02 deadline change: isolation **4/4** passed, but the first method filter
  omitted `IsHonest` and did not run the intended IT. Corrected exact selector
  subsequently ran **1/1 budget IT** successfully. Safe-log assertions then ran
  **5/5 isolation tests**; no exception text/private payload is logged.
- Final B-01 plain entity/one-envelope control: **19/19** provider/adapter/persistence
  tests passed. Final Node presentation **55/55**, Python comparison/digest
  renderer/transport **17/17** passed (external transports explicitly mocked).
- Offline Maven only, real `LocalImagesOnlyPullPolicy`, existing local images;
  no dependency/image download or Docker image build. All initially failing
  classes have affected passing evidence. No single clean full release-suite
  pass is claimed; that suite follows the affected independent re-review.
- Final source coverage: all scanner/matcher/validator changes were measured
  before the final budget-only guard/provider-entity refinements; those later
  changes received their affected checks above. Unrelated suites, JWT/session
  lifecycle, remote CI/Sonar and live IAM/SQS/Telegram were not rerun or claimed.
- Whitespace includes tracked diff and all new/untracked text, with preservation
  receipt recorded after transfer. Original owner/frozen evidence is unchanged.

### Frozen measurement (identical definitions and denominator)

New measurement: [B-01–B-06 frozen baseline](../evidence/phase10-3/b01-b06-frozen-baseline.json).
Existing b-v1/b-v2 reports and both corpus files are untouched. Compare with the
previous corrected b-v2 report, not by replacing the original poorer before-fix
measurement. Corpus SHA-256 remains
`99629a948b49a6d77fc737a27a551eb3a98d4fc9bd660b41fffec90a5dca6133`.

| Metric | Previous corrected b-v2 | After this pass |
| --- | --- | --- |
| Fixtures / EN / DE | 32 / 26 / 6 | 32 / 26 / 6 |
| Skill TP / FP / FN | 44 / 0 / 0 | 44 / 0 / 0 |
| Group TP / FP / FN | 34 / 0 / 0 | 34 / 0 / 0 |
| Required strength correct / false / unsupported | 35 / 0 / 0 | 35 / 0 / 0 |
| Constraint interpretation correct | 9 / 9 | 9 / 9 |
| Pipeline root outcomes correct | 31 / 31 | 31 / 31 |
| Annotated-input root outcomes correct | 31 / 31 | 31 / 31 |
| False COVERED, both paths | 0 | 0 |

Every frozen count/difference is unchanged; no new baseline error was introduced.
The baseline does not itself measure negated summary partitions: those have the
separate B-06 regressions above. Provider/regression fixtures remain separately
identified and are not added to the 32-case denominator. This development-informed
synthetic result is not independent real-world or owner-labelled gold acceptance.

### Affected re-review and remaining boundaries

Request one affected independent re-review of B-01–B-06, V54, directly affected
capture/cache/version/authorization/refresh/digest/summary contracts and regression
evidence; do not repeat a whole-project audit. Checkpoint B stays open. No merge,
release, live-delivery readiness or owner acceptance is asserted.

Carry forward real owner-labelled gold, pre-C R4 performance review, N4/N5 and
existing recall-limit dispositions, missing-jwt session coverage, and live digest
acceptance. BUG-001/003 retain the 2026-12-10 NO_SUITABLE_DATA observation and their
bounded suitable-new-data acceptance requirements; no fresh private/production
read is authorized or performed by this offline task. No checkpoint C, provider/
Ollama call, AWS/Telegram operation, collection/backfill/reevaluation, policy
installation, Terraform, deployment, image publication, Git commit/push or PR.


## Capture separation N-01/N-02 and stored-card verification — 2026-12-11

**Uncommitted correction pass; checkpoint B remains open.** This section
supersedes B-01's use of the composed/decoded text as primary `listing.description`.
The complete skills capture/rendering remains accepted; it now has its own input.
No merge/release readiness, production observation or independent verdict is claimed.

| Item | Disposition | Exact implementation scope | Verification and limitations |
| --- | --- | --- | --- |
| N-01 | Primary Lever `description` and Greenhouse `content` again pass through exactly as before B-01. Separately composed/decoded input is used only by skills capture. | `SkillsCaptureInputDTO`; Lever/Greenhouse listing DTOs, adapters and ingestion services; `SkillCaptureService`; provider/pipeline fixtures | Actual adapter → ingestion → persistence tests use explicit pre-B-01 primary descriptions, not two runs of the new adapter as a reference. Source snapshots, raw/content digests, rule revision, evaluation-input identity/currentness, stored evaluation row, frozen-v3 input and applicable context are preserved. |
| N-02 | Bounded supplementary composition produces explicit OVERSIZE/UNAVAILABLE input rather than making an otherwise valid Lever page malformed. No partial text is labelled COMPLETE. | Bounded Lever composition; typed capture status; existing repository status/error fields and null-text refresh selection | One page with oversized, unavailable and valid postings persists all three primary vacancies; captures become OVERSIZE, FAILED/CAPTURE_INPUT_UNAVAILABLE and successful evidence respectively. Unsupported null-text evidence is not repeatedly interpreted as an empty successful extraction. |
| B-05 residual | Existing claim/context fencing rejects a real pre-change stored receipt after source/content/evaluation identity changes; no production fix was necessary. | SQL regression using actual process/receipt/claim functions and worker role; shared comparison-row fixture helper | Pending DETAILS receipt initially contains CURRENT comparison. Later source/evaluation changes keep the old source cache independently CURRENT, but the old receipt claim returns STALE without a screen. Audit receipt/fingerprint remain retained; feedback count stays zero. This is a stored-card test, not only fresh card generation. |

### Representation and boundaries

- Listing DTOs retain their original primary fields and compatible constructors.
  Adapters provide a separate `SkillsCaptureInputDTO` (CONTENT, OVERSIZE or
  UNAVAILABLE). The existing constructors preserve description-only programmatic
  input behavior; production provider adapters supply the complete explicit input.
  Provider parsing is not duplicated in ingestion or the DTOs.
- Lever's supplementary input includes description/plain fallback, headed list
  contents and additional/plain fallback. Greenhouse's supplementary input removes
  the one outer entity envelope before the existing renderer. No new heading
  normalization is introduced. Exact retained rendered text remains the source
  digest/evidence-offset basis. LinkedIn/Himalayas still use their existing string
  capture entry point and retain equivalent behavior.
- Capture checks prospective enrollment and existing immutable capture before
  persistence/rendering. Reobserving unchanged historical payloads does not create
  a source revision, enroll evidence, rescan or create another evaluation. Eligible
  genuinely new sources separately demonstrate complete rendered text and valid
  evidence offsets. No historical text/source repair or acquisition is performed.
- The DTO/composer is bounded by the existing one-million-character raw capture
  bound; retained rendered text still has the existing 100,000-character bound.
  Source HTTP's existing four-million-byte response bound and primary field/envelope
  validations remain unchanged. No oversized partial text is silently retained as
  complete. Malformed supplementary fields become unavailable rather than a false
  claim that the source had no requirements.
- Repository persistence reuses existing OVERSIZE/FAILED/error_category fields and
  existing UPDATE permissions, avoiding a new INSERT-column grant. FAILED captures
  without retained source text are excluded from interpretation retries; failed
  interpretation with retained text remains recoverable as before.
- No migration is necessary. **V1–V54 are byte-identical** to the protected task
  snapshot. Capture remains `dictionary-scanner-b-v2/rendered-text-b-v2`; scanner,
  matching/strength/constraint identities and frozen-v3 contracts are unchanged.
  No paid output/cache invalidation or new source revision is manufactured.

### Preservation reference and normal metadata behavior

The Lever reference explicitly stores only its original HTML description despite
raw lists/additional. The Greenhouse reference explicitly stores entity-encoded
content. A later observation is first exercised through those pre-B-01 DTO values,
then through the actual changed adapter at that same later observation time.
The adapter's primary field is independently asserted equal to the explicit
reference; eligible new sources also assert exact primary description strings.

Two pre-existing operational effects are kept rather than suppressed to make
assertions pass:

1. New date/provenance observation evidence can change a review-context hash even
   when raw content is unchanged. The new adapter is compared with the explicit
   pre-B-01 later-observation control, including its exact resulting context hash.
   Capture enrichment introduces no additional identity change.
2. A deliberately invoked cache-current evaluation probe refreshes `refreshed_at`
   even without a new evaluation. Immediately after ingestion, the full input row
   including that timestamp is asserted unchanged. After the cache probe, every
   identity/freshness field is compared, `created=0` and `alreadyCurrent=1` are
   asserted, and the complete evaluation row/revision/frozen input remain unchanged.
   The housekeeping timestamp is not represented as an evaluation identity.

These refinements correct over-broad fixture expectations; they do not weaken
production context validation or change observation/evaluation behavior.

### Final-source verification and execution history

Evidence and exact commands: `<local-evidence-root>/job-agent-phase10-3-capture-separation/`
(`run_checks.sh`, affected continuation scripts, `execution-history.json`,
`files.json`, `transfer-receipt.json`, incremental `capture-separation.patch`).
All work is transferred by explicit file list after protected hashes are checked.

- Whole affected Java classes: ProviderSkillsCaptureTest, LeverSourceAdapterTest,
  GreenhouseSourceAdapterTest, SkillsPipelineIT, LeverIngestionIT,
  GreenhouseIngestionIT, LinkedInEnrichmentIT, HimalayasIntakeIT,
  RuleEvaluationPolicyTest and ExtractionPolicyTest have passing evidence.
  Initial run: **141 tests, 139 passed / 2 preservation-fixture failures**.
  Whole SkillsPipelineIT repeated after fixture corrections: **15/15 passed**.
  Final removal of an unnecessary heading trim plus its regression repeated all
  directly affected Lever adapter/capture/ingestion/pipeline classes:
  **42/42 passed**. Across the ten classes, 142 cases have passing evidence;
  this is not claimed to be one clean 142-case invocation.
- First fixture correction separated normal observation provenance from enrichment.
  A subsequent whole-class repeat still had two assertions treating a cache probe's
  `refreshed_at` as immutable; fixed as described above, then the whole class passed.
  Failures/logs are retained rather than erased. No primary runtime behavior was
  changed to accommodate those assertions.
- PostgreSQL **6/6 main + 4/4 reordered**, with exact production functions/runtime
  roles and a real retained receipt. No new SQL/runtime function was needed for
  stored-card fencing. Freshness, two-source, exact-retry and Back ACL paths remain
  covered. Python actual comparison renderer **4/4 passed**.
- Maven offline with real LocalImagesOnlyPullPolicy; PostgreSQL/Ryuk/ElasticMQ are
  existing local images. Python harness enforces `--pull=never`; real pre-existing
  SDK environment imports boto3 1.43.123 / botocore 1.43.127. External transports
  are explicit mocks. No dependency/image download or SDK/JWT stub was introduced.
- Scanner/matcher files and original corpus/annotations/measurement hashes are
  unchanged. The frozen baseline is therefore **reused, not rerun**. No whole
  project audit, broad release suite, remote CI/Sonar or live transport acceptance
  was performed. The required final suite follows independent confirmation.
- Tracked diff, changed-file final newline/trailing whitespace and all untracked
  text are checked; exact preservation/transfer counts are in the receipt.

### Affected re-review and remaining gates

Request one affected re-review of capture separation, explicit pre-B-01 preservation
references, prospective enrollment, size/unavailable failure isolation and the real
stored-card claim/render boundary. No duplicate whole-project audit is requested.
B remains open; no commit, push, PR, release or production action occurred.
Digest delivery remains disabled and the queue policy is not installed.

Carry all outstanding gates unchanged: real owner-labelled gold, pre-C R4,
N4/N5 and existing recall-limit dispositions, JWT/session verification,
BUG-001/003 suitable-new-data observation/acceptance (last retained result:
2026-12-10 NO_SUITABLE_DATA), consolidated final checks and live delivery/owner
acceptance. No provider/Ollama, AWS, Telegram, collection, backfill, historical
reevaluation, dependency installation, image publication or Terraform operation.

## Consolidated final verification — 2026-12-11

### Scope and source identity

The owner supplied the affected review disposition: B-01–B-06, N-01/N-02 and
stored-card residual resolved, with no identified code merge blocker at that
review. This execution is verification, not a second independent review. The
consolidated run found a new migration/ACL failure and two ordering-sensitive
fixtures; therefore it does **not** establish a clean final suite or merge readiness.
Checkpoint B remains open.

- Branch: `codex/phase10-3-dictionary-matching`.
- Base HEAD: `24ce0895b8e2dd8da039f16e0498efcd48861f65`.
- N-03: documented the Lever/Greenhouse compatibility constructors at their
  declarations as description-only inputs, not complete provider-specific skills
  capture. Both production adapters use the full constructors with explicit
  `skillsCaptureInput`. No constructor behavior changed.
- Frozen execution manifest: **600 files**, tracked and nonignored untracked,
  with SHA-256 and executable-mode checks before and after each command in both
  the owner worktree and isolated execution copy.
- Exact tested tree: `e88fba23b60ad2439e50b8d44ff660cb7b496eeae254c6a214638f17d4d19371`.
- Code/build/test/config identity:
  `4507e2bcd4b9749357e33b8ac14994f881d76e4f1bcc17288a3e6b563da42e43`.
- Evidence: `<local-evidence-root>/job-agent-phase10-3-final-verification/` contains
  `frozen-source.json`, `COMMANDS.txt`, `results.json`, individual command logs,
  `post-execution-identity.json` and the final documentation/preservation receipt.
  The checkpoint append was made after execution; it is a documentation-only
  difference from the tested tree, recorded separately in that final receipt.

### Commands and results on that exact source

All commands ran sequentially in the isolated `work/` copy. The Python executable
was `<local-evidence-root>/job-agent-phase10-3-comparisons/sdk-venv/bin/python` (`$PY` below).
No repository source changed during execution. No failing result was replaced by
an earlier increment's passing result.

| Check | Exact command / boundary | Result |
| --- | --- | --- |
| Local image prerequisite | `docker image inspect postgres:17.11-alpine testcontainers/ryuk:0.14.0 softwaremill/elasticmq-native:1.7.1 --format '{{.RepoTags}} {{.Id}}'` | Passed; existing images only. |
| Clean full Maven | `TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 ./mvnw -o -B clean verify` | BUILD SUCCESS: Surefire 375, zero failures/errors, one deliberate baseline skip; Failsafe 331, zero failures/errors/skips. All 78 expected test classes present. |
| Website Node | `node --test infra/page/tests/browser-session.test.js infra/page/tests/presentation.test.js infra/page/tests/read-recovery.test.js infra/page/tests/session-app.test.js` | 90/90 passed. |
| Entire website Python discovery, including PostgreSQL main | `PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 "$PY" -m unittest discover -s infra/page -p 'test_*.py' -v` | 242 runner entries: 240 passed, one ACL assertion failure, one module-loader error (`jwt` absent). PostgreSQL subset: 109/110 passed. |
| Entire PostgreSQL reverse order | `PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 PYTHONPATH="$PWD" "$PY" <local-evidence-root>/job-agent-phase10-3-final-verification/reverse_sql.py` | 107/110 passed; ACL failure plus two fixture-order failures. Reverse method order of the entire SqlIntegrationTest and DatabaseStartupTest, fresh isolated PostgreSQL. |
| Entire Telegram Python discovery | `PYTHONDONTWRITEBYTECODE=1 "$PY" -m unittest discover -s infra/telegram -p 'test_*.py' -v` | 98/98 passed. |
| ACL/packaging/release contracts | `PYTHONDONTWRITEBYTECODE=1 "$PY" -m unittest infra.page.test_skills_permissions infra.release.tests.test_core infra.release.tests.test_contracts -v` | 40/40 passed; no live IAM validation. |

The full Maven run includes all migration-count consumers, source writers,
adapters, SkillsPipelineIT, ScheduledBatchServiceTest, SkillsRefreshIsolationTest,
SqsEvaluationIT (10), ExtractionPilotIT (37, frozen v3), and BatchStartupIT (21).
Only DictionarySyntheticBaselineTest's explicitly opt-in measurement was skipped.
All 20 measured-source hashes still match the retained B-01–B-06 baseline receipt;
the unchanged frozen corpus/annotations and original outputs were reused rather
than rerun or relabelled.

### Failures, diagnosis and required corrections

1. **New ACL blocker, not an expectation to weaken.**
   `test_telegram_inherited_defaults_are_revoked_at_migration` fails in both orders.
   With the fixture's inherited function defaults, app, page reader and feedback
   writer retain EXECUTE on a `telegram_browse_%` function after migrations.
   V53's `$wrap$` block creates new SECURITY DEFINER browse wrappers and revokes
   PUBLIC only; inherited named-role EXECUTEs are not thereby removed. This is a
   demonstrated local migration contract defect under the tested defaults, not
   a claim about actual production ACLs. Preserve V1–V54. The smallest proposed
   runtime correction is an additive migration (V55 was free in this tree) that
   revokes unintended runtime-role EXECUTEs while preserving the worker's eight
   intended entry points, followed by affected ACL/re-review and final-source
   verification. Related newly created helper ACLs must be checked in that narrow
   correction. No migration or ACL assertion was changed in this verification pass.
2. **Order dependency:**
   `test_unified_list_uses_exact_input_identity_and_matching_source_status_counts`
   grants to `job_agent_page_reader` without creating that fixture role. Main order
   inherits the role from another test; reverse order fails. A focused isolated
   diagnostic reproduced `ERROR: role "job_agent_page_reader" does not exist`.
   It must establish its own synthetic role transactionally before grants.
3. **Order dependency:**
   `test_current_profiles_sources_pagination_and_reader_permissions` unconditionally
   creates `job_agent_page_reader`; reverse order encounters an existing role.
   The ownership/grant fixture needs isolation from previously created cluster-wide
   roles while retaining its initially unprivileged-reader checks. Do not paper
   over this by expanding permissions or removing its ownership/grant assertions.
4. **Environment block:** `test_sessions.py` cannot import `jwt`.
   This is one loader error, **13 actual session/JWT test methods not executed**,
   not 13 passing/skipped methods. No dependency was installed and no SDK/JWT stub
   was substituted. Full page discovery is failed, not green with a footnote.

The focused diagnostic used only a new local synthetic PostgreSQL container with
`--pull=never`; its script/log are retained as `diagnose_sql.py` and
`sql-diagnostic.log`. It repeated the affected fixture to expose the error hidden
by earlier TRUNCATE notices, not an external processing replay. No production
runtime correction was made: the new ACL defect is substantive and requires an
affected independent review. Passing Maven/Node/Telegram suites were not rerun. A local handoff-writer script
initially had a non-ASCII bytes-literal syntax error; it failed before any repository
write, was corrected to explicit UTF-8 encoding, and then rerun. No check result
was altered by that documentation-script correction.

### Environment, isolation and preservation

- Python 3.12.16; real boto3 1.43.123 / botocore 1.43.127. Installed cryptography
  51.0.0, cffi 2.1.1, pycparser 3.12 do not match the session CI lock's 50.0.2,
  2.0.0 and 2.23; PyJWT 2.15.1 is absent. A compatible approved environment is
  still needed for the blocked lifecycle checks. No stub or installation workaround.
- Existing `amazon/dynamodb-local:latest` was available: one temporary loopback
  container, `--pull=never`, 512 MiB/one CPU, synthetic credentials. All three
  conditional DynamoDB session-storage tests passed against that real local
  endpoint. This does not establish JWT/session lifecycle acceptance. The exact
  container was stopped in `finally`.
- PostgreSQL uses synthetic isolated containers and `--pull=never`; Java uses
  the actual LocalImagesOnlyPullPolicy, offline Maven, ElasticMQ and loopback/mock
  external transports. Inherited AWS/production/session/provider configuration
  was removed, metadata disabled, credential files `/dev/null`. SDK-based operator
  checks use mocked API responses; no real AWS/provider/Telegram calls occurred.
- Whitespace checked with `git diff --check` plus final-newline/trailing-whitespace
  checks of changed tracked and all untracked UTF-8 text. Pre-handoff result:
  **109 text files, 67 untracked paths, zero issues**; repeated after this append.
- All 600 frozen paths/bytes/modes matched before/after execution; V1–V54,
  frozen-v3 inputs, the 32-fixture corpus, measurements and owner documents remain
  preserved. This pass changed only the two N-03 declaration comments and this
  checkpoint append. Final receipts list those three paths explicitly.

### Outstanding gates, kept separate

- **Before merge:** correct the new ACL defect and the two isolated-test defects,
  obtain affected review of any runtime change, then run justified final-source
  checks. Resolve the real JWT/session environment gap without stubs. PR mandatory
  CI and actual Sonar Quality Gate remain required; no remote result is claimed.
- **Before release:** reviewed artifact/image security checks and the coordinated
  release through the existing pipeline; no artifact, migration, plan/apply or
  production authorization is created by this report.
- **Digest activation/live acceptance:** remains disabled; no owner-installation
  policy was installed. Preserve the existing queue permission/flags, single-owner,
  current-evidence, audited UNCERTAIN-resolution and owner delivery prerequisites.
- **Checkpoint C/product acceptance:** real owner-labelled gold, R4, N4/N5 and
  existing recall-limit dispositions remain outstanding without implied acceptance.
  Carry BUG-001/003 suitable-new-data observation/acceptance forward unchanged
  (last retained result: 2026-12-10 NO_SUITABLE_DATA); no new external observation
  was authorized or performed here.

**Verdict: consolidated verification BLOCKED; B remains open.** No commit, push,
PR creation, collection, backfill, provider/Ollama, AWS, live Telegram, deployment,
Terraform, policy installation or image publication occurred.

## Final-verification blocker correction — 2026-12-11

### Baseline, scope and disposition

Verified branch `codex/phase10-3-dictionary-matching`, HEAD
`24ce0895b8e2dd8da039f16e0498efcd48861f65`. All 600 retained files matched the
previous final-handoff manifest before editing (tree
`2fb0905368e64e0a15d7f48aab27029bd6e81186d8e7c63807f3450d24b51308`).
The failed logs, results, commands and source receipts from the preceding section
remain unchanged. This correction does not relabel those runs as passing.

| Failure | Root cause | Correction and focused evidence |
| --- | --- | --- |
| Website assertion / inherited-default migration assertion | V53 created new browse wrappers and private helpers with inherited named-role EXECUTE grants; revoking PUBLIC did not revoke those separate grants. | Additive V55 exact-signature ACL correction; fresh database, actual V54 upgrade, named/default/PUBLIC/parent grants, runtime denial, intended worker execution and effective-access assertions pass. |
| Unified-list fixture fails independently/reversed | It depended on another test to create the reader role **and** grant the existing review-feedback read columns. | Create its synthetic reader transactionally; apply exact `reader.GRANTS` and `feedback.READ_COLUMNS`, rollback all setup/data. Individually passed, then passed in both focused orders. |
| Reader ownership fixture fails reversed | Unconditional role creation in a shared cluster collided with previously created cluster-wide roles. | Run the actual unchanged ownership/grant assertions in a fresh isolated fixture cluster; no remapped runtime role, weakened initial-state assertion or superuser bypass of the tested grants. Individually passed, then passed in both focused orders. |
| Website import error / 13 session methods not executed | Real PyJWT was missing; it was separate from the SQL assertion failures. | Owner-authorized new Python 3.12 venv with canonical declared package versions; complete `infra.page.test_sessions`: **13/13 passed**. No SDK/JWT stub. Full website discovery remains pending after affected review. |

### V55 execution boundary and effective-access proof

Next free migration verified as V55; V1–V54 are byte-identical. New file:
`src/main/resources/db/migration/V55__skills_execution_boundaries.sql`, SHA-256
`9e8f52c784b6e862d40497aad77885ff285433830126e2a806212e3caf25aadb`.
No capture, dictionary, matcher, policy/cache identity or historical row changed.

- Exact contract: four public `telegram_browse_{process,reconcile,claim,complete}(jsonb)`
  wrappers, their four private `_v52(jsonb)` delegates, and the 18 directly related
  skills functions listed in `skills_permissions.EXECUTION_CONTRACT`. No wildcard
  privilege revocation and no unrelated object grants are changed.
- Owners retain execution. Intended callers: worker for the four public wrappers;
  page reader for `skills_read(text,text,text,text,jsonb,text)`; feedback writer for
  `skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb)`; app for
  `skills_refresh_scopes()`, `skills_digest_next()` and
  `skills_digest_queued(uuid,uuid,text)`. Other listed helpers/delegates are owner-only.
  The four legacy worker entry points remain untouched, preserving eight worker EXECUTEs.
- Remove PUBLIC and unintended direct grants, including grants to parent roles
  through which a runtime role inherits EXECUTE. Remove GRANT OPTION from the
  intended caller, preserving EXECUTE without delegation authority. Relevant
  function-owner default grants explain the defect; global/schema default ACLs
  themselves remain unchanged, as do memberships and unrelated function rights.
- An unintended runtime role owning a function or inheriting its owner/intended
  caller cannot be safely denied by revoking a child grant. V55 fails atomically
  with explicit `V55_UNEXPECTED_RUNTIME_OWNER` / `V55_INHERITED_EXECUTE`, retaining
  roles/memberships; it does not pretend a direct revoke solved effective access.
  Those two failure paths are tested against real prior-schema definitions.
- Real PostgreSQL tests execute all four wrappers as each unintended app/reader/writer
  role and require insufficient privilege. The authorized worker executes all four
  public wrappers (invalid synthetic envelopes are rejected by the real handlers),
  retains all eight entry points, and existing Back/retry/receipt/context paths pass.
- The actual release grant list is executed in PostgreSQL, then the actual release
  query must report all checks true. A reintroduced parent-role grant makes its
  `skills_execution_boundary` check false. Operator upgrade requires V55 and rejects
  a failed boundary. Release final verification therefore fails closed rather than
  adding a broad grant or silently normalizing unrelated permissions.
- `infra/release/acl.py` adds only the negative boundary predicate to its query;
  its additive grant list and IAM/setup/activation configuration remain unchanged.
  Tests of operator/release APIs use mocks; no live IAM or production ACL claim.

### Files and final-source evidence

Changed contracts/tests: `infra/page/skills_permissions.py`,
`infra/page/test_skills_permissions.py`, `infra/page/test_sql_integration.py`,
`infra/release/acl.py`, V55 above. Seven existing migration-count assertions now
expect 55: BatchStartupIT, SyntheticIngestionIT, LeverIngestionIT, OutboxMigrationIT,
OutboxIT, GreenhouseIngestionIT and RuleEvaluationIT. Their execution is explicitly
pending the post-review scoped Maven run; they are not reported as already passing.
This checkpoint append is the only post-test documentation difference.

Evidence directory: `<local-evidence-root>/job-agent-phase10-3-final-blockers/`.
`final-tested-source.json` identifies all 601 files, bytes and executable modes.
Final tested tree:
`1ad066a097820d85014b1e8cf5a3604b9fc377dda1f58443fe311434b67bc105`.
`final-focused-results.json` records commands, outcomes and this source identity;
`transfer-receipt.json` records the guarded transfer, final documentation-only
identity difference, whitespace and preservation checks. `task.patch` contains
only this correction relative to the already uncommitted A+B work, not a reset or
wholesale replacement of that work.

### Executed checks and correction history

- Owner approved one pre-review sequence, including isolated installation. Exact
  commands are retained in `run_pre_review.py` / `pre-review-results.json`.
  Installation: Python 3.12.16; PyJWT 2.15.1, cryptography 50.0.2, cffi 2.0.0,
  pycparser 2.23, boto3 1.43.123, botocore 1.43.127, jmespath 1.1.0,
  python-dateutil 2.9.0.post0, s3transfer 0.19.3, six 1.17.0, urllib3 2.8.0.
  Canonical inputs: `infra/page/session/requirements.txt`, `test-requirements.txt`
  and versions from `test-requirements.lock`. Native macOS arm64 wheels were
  installed only in `session-venv`; this is **not** Linux wheel/hash-lock validation.
  No global Python or production dependency declaration changed.
- Session/JWT: **13/13** on the real pinned packages. All session code/test dependency
  bytes remained unchanged through the final ACL edits; no ceremonial repeat.
- First PostgreSQL sequence: isolated ownership fixture **1/1**, focused ACL/upgrade/
  Back/retry/stored-card **6/6**. Unified-list fixture failed first with TRUNCATE
  notices obscuring the error, then with the precise `permission denied for table
  review_feedback`; added the exact missing production column-grants. Its separate
  affected repeat passed **1/1**. Logs of both failures are retained.
- Eight affected SQL cases then passed **8/8 main + 8/8 reverse**. Final tightening
  removes caller GRANT OPTION and seeds it in the regression; both entire focused
  orders were repeated on the final source: **8/8 + 8/8 passed**. These are focused
  eight-case runs, **not** the complete 112-case PostgreSQL module.
- Offline operator/ACL/packaging/controller/recovery: **103/103 passed** on the final
  source (`final-offline-contracts.log`). The first combined invocation had one
  helper import-path loader error; corrected execution with canonical
  `PYTHONPATH=$PWD/infra/page:$PWD`, no source workaround. The earlier cheap
  contract pass and failed invocation are retained separately.
- Local PostgreSQL only, actual runtime roles/functions and `--pull=never`; each
  isolated cluster is cleaned up. Credential/production endpoints removed,
  metadata disabled, synthetic credentials. No AWS/provider/Telegram calls.

### Reused evidence, next checks and review request

The previous clean Maven 705 executed passes plus one opt-in baseline skip,
Node 90/90, Telegram Python 98/98 and original measurements remain retained
**prior-source evidence**, not a new whole-tree green result. Application Java,
scanner/matcher/frozen-v3 code, corpus/annotations, Node, Telegram transport and
session source dependencies are byte-identical; per-file hashes are recorded in
the preservation receipt. SQL-consuming paths are covered by the focused tests
above and require the post-review affected final checks. The skipped opt-in
baseline produced no acceptance result and is not counted as executed acceptance.

Request independent affected re-review of V55, its 26-signature caller/owner/
inheritance/default/grant-option contract, negative release/operator checks and
isolated fixtures. Do not repeat the whole A+B audit.

Only after that review, execute the agreed scoped final-verification follow-up
(with grouped resource approval): complete Website Python with the real venv and
local DynamoDB, complete PostgreSQL main/reverse, affected ACL/operator/packaging
contracts, and the seven migration/startup consumers plus SkillsPipelineIT and
SkillsDigestServiceIT. Proposed commands are in `POST_REVIEW_COMMANDS.txt`; none
of that post-review sequence has been run or implicitly approved by this record.
No automatic repetition of all Java/Node/Telegram suites or unchanged baseline.

**B remains open. No clean consolidated/merge/release readiness is claimed.**
Carry PR mandatory CI/Sonar, release artifact/image security, real owner-labelled
gold, R4, recall-limit dispositions, BUG-001/003 observations (last retained
NO_SUITABLE_DATA), checkpoint-C decisions and live digest/activation acceptance
forward. The missing-JWT local import blocker is resolved; complete final page/
session verification in the new environment is still pending. Digest remains
disabled, policy not installed. No commit, push, PR, production action, historical
processing, collection, deployment, Terraform or image publication occurred.

## Scoped final verification after affected review — 2026-12-11

### Source and review follow-up

Branch `codex/phase10-3-dictionary-matching`; full HEAD
`24ce0895b8e2dd8da039f16e0498efcd48861f65`. All 601 paths matched the preceding
blocker-correction handoff before editing. The only test/code change in this pass
is N-04 in `infra/page/test_sql_integration.py`; V1–V55 and production behavior
remain unchanged. The owner-provided affected-review follow-up is recorded below.

- **N-04 resolved:** immediately after V55 and **before** any release/operator grants
  are reapplied, real `has_function_privilege` checks require EXECUTE for app on
  `public.skills_refresh_scopes()`, `public.skills_digest_next()`,
  `public.skills_digest_queued(uuid,uuid,text)`; reader on
  `public.skills_read(text,text,text,text,jsonb,text)`; writer on
  `public.skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb)`.
  The five results must be `t|t|t|t|t`. Existing negative effective-access checks,
  worker execution, eight entry-point checks and post-install guards remain intact.
  This shared assertion executes in both fresh-schema and V54-upgrade tests in
  both complete PostgreSQL orders, without an operator grant masking V55 behavior.
- **N-05 retained as non-blocking:** the affected review's diagnostic nit remains
  explicitly outstanding. No controller behavior or error handling was changed.
- **N-06 rollout prerequisite:** before an authorized production migration, obtain
  a bounded read-only review of actual runtime/migrator role memberships (including
  transitive inheritance), the exact affected function owners/ACLs, PUBLIC/direct
  and grant-option paths, and relevant owner/schema default privileges. Compare
  with the V55 intended-caller contract. Unexpected owner/allowed-caller inheritance
  needs reviewed disposition; do not silently alter memberships to force migration.
  This task neither authorized nor performed that production inspection.

Frozen execution tree:
`692addabb8d83fe689ed05e59e9eb83b5a98e183b1bc9a27ab2676cb5755ad7b`.
Code/build/test/config identity:
`48ee83996397fdfbef35e1cfae906b8dd316cb54294001d7c61e8ba2755eb4b5`.
`frozen-source.json` records all bytes/modes. Source checks before/after every
command matched both the owner worktree and isolated execution copy. The checkpoint
append is the sole post-test documentation difference, separately identified in
`final-handoff-receipt.json`; no passing result is attributed to later code edits.

### Approved commands and actual execution

Evidence directory: `<local-evidence-root>/job-agent-phase10-3-scoped-final/`.
Exact commands/environment/cleanup: `run_scoped.py`; results and durations:
`results.json`; discovered methods, Maven XML class accounting and N-04 executions:
`test-summary.json`. The owner approved this **scoped final** sequence explicitly;
it is not an extension inferred from the previous pre-review permission.

| Check | Actual final-source result |
| --- | --- |
| Full Website Python discovery (`-s infra/page -p 'test_*.py' -v`) | 258 passed; zero failures/errors/skips. Includes all 13 SessionTest/JwtTest methods and three real DynamoDB Local conditions tests. |
| PostgreSQL main, included in Website discovery | 112 passed, including startup helpers, both N-04 tests and previously failing fixtures. |
| Complete PostgreSQL reverse order | 112 passed; zero failures/errors/skips. Same complete SqlIntegrationTest/DatabaseStartupTest set, separate isolated database. |
| Scoped Maven Surefire | 112 tests, zero failures/errors/skips. |
| Scoped Maven Failsafe / BatchStartupIT | 21 tests, zero failures/errors/skips; BUILD SUCCESS. |
| ACL/operator/release/packaging/controller/recovery | 103 passed; zero failures/errors/skips. |

Maven selected exactly nine classes: all seven migration-count consumers
(SyntheticIngestionIT, LeverIngestionIT, OutboxMigrationIT, OutboxIT,
GreenhouseIngestionIT, RuleEvaluationIT and BatchStartupIT), plus SkillsPipelineIT
and SkillsDigestServiceIT. Maven XML, not filename assumptions, proves the executed
class set. No full 705-test repeat, Node repeat or Telegram transport repeat.

There were **no failed commands, corrective runtime edits or affected repeats**
in this final sequence. Earlier failing/full/focused runs remain retained under
the preceding evidence directories; none was relabelled as a clean final run.
No substantive defect or further affected re-review was needed in this pass.

### Environment, isolation and reused evidence

The existing isolated Python 3.12.16 environment uses the real declared packages:
PyJWT 2.15.1, cryptography 50.0.2, cffi 2.0.0, pycparser 2.23, boto3 1.43.123,
botocore 1.43.127 and the previously recorded pinned transitive closure. No SDK/JWT
stub, installation or download in this task. Native macOS execution is not Linux
wheel/hash-lock validation; mandatory CI remains separate.

One existing DynamoDB Local container used loopback, `--pull=never`, 512 MiB/one CPU,
synthetic credentials, bounded readiness and exact-container cleanup in `finally`.
PostgreSQL uses isolated synthetic containers with `--pull=never`; Java uses actual
LocalImagesOnlyPullPolicy, the existing images and offline Maven. External transports
are mocked/loopback, inherited production settings/credentials removed and metadata
disabled. Operator/release tests do not constitute live AWS/IAM validation.

`reused-evidence.json` contains exact prior/current identities and matching per-file
hashes: 241 Java application source files, 74 unchanged Java test/helper files,
19 Telegram files and eight Node presentation/test files. Prior evidence is reused
only for byte-identical unaffected paths. New database permission and migration
consumers are covered by the complete SQL orders and scoped Java repeat above;
prior/scoped Maven counts overlap and are **not added** as distinct acceptance.

The prior clean full Java run (705 executed passes plus one opt-in baseline skip),
Node 90/90, Telegram Python 98/98 and frozen-v3 evidence remain retained. All 20
measured-source hashes match the unchanged frozen synthetic baseline receipt.
No corpus, expected annotation or original measurement was edited; no baseline
rerun solely for ceremony. The earlier opt-in baseline skip is explicitly a
non-executed measurement, not passing acceptance. This scoped selection has zero
skips and does not select that measurement test.

### Preservation, whitespace and remaining gates

`git diff --check` and explicit final-newline/trailing-whitespace checks cover all
changed tracked and untracked UTF-8 text: **110 files, zero issues**.
The final receipt verifies all 601 paths, V1–V55, owner documents, frozen-v3,
corpus/annotations, measurements, disabled digest and the unchanged controller.
Only N-04 and this checkpoint append differ from the start-of-task manifest.

**Local scoped final verification PASSED; checkpoint B remains open.**
This is not PR CI/Sonar, merge authorization, release readiness or production proof.
Keep the gates separate:

- **Merge:** owner publication, required PR CI and actual Sonar Quality Gate;
  repository review dispositions remain recorded rather than inferred from tests.
- **Pre-release/rollout:** exact release artifact/image security checks, the existing
  coordinated pipeline/release authorization, and N-06 production read-only ACL/
  membership prerequisite before V55. No policy install, migration or deployment here.
- **Activation/live acceptance:** digest remains disabled and its owner-installation
  policy uninstalled; retain the existing activation, audited UNCERTAIN-resolution,
  live delivery and owner acceptance prerequisites.
- **Checkpoint C/product evidence:** real owner-labelled gold, R4, recall-limit
  dispositions and existing C decisions remain outstanding without implied acceptance.
  BUG-001/003 suitable-new-data observation/acceptance remains open; no new observation
  was made, and the last retained 2026-12-10 NO_SUITABLE_DATA evidence is carried forward.

No AWS/provider/Ollama, live Telegram, collection, historical processing, Terraform,
image publication, production action, commit, push or PR creation occurred.

## Deterministic final vacancy ordering — CI correction, 2026-12-11

### Diagnosis and correction

Verified branch `codex/phase10-3-dictionary-matching`, HEAD
`c32cdd0a3788482184d107ee2643b5efdee72082`; the initial working tree was clean.
The owner identified failing CI run
https://github.com/AlexS968/job-agent/actions/runs/48829888832 at this revision:
`test_unified_list_uses_exact_input_identity_and_matching_source_status_counts`
returned 701,703 where the contract requires 703,701. The actual source confirms
that ORDER BY existed only in the paginated LATERAL subquery. The outer facts and
review-context joins had no final ORDER BY; SQL does not guarantee their output
retains the subquery's order. No fresh GitHub status inspection/rerun was performed.

`publication_order(direction, outer=...)` now produces the same sort keys for both
query levels, using static `entries.` qualification only for final output.
`ordered_vacancy_sql()` applies that generator to both markers in default SQL and
`filtered_vacancy_sql()`. Inner ORDER BY/LIMIT/OFFSET and pre-pagination filters
remain intact; a final outer ORDER BY explicitly guarantees result order.

Existing semantics are unchanged: day NEWEST/OLDEST, NULLS LAST, timestamp priority
within the same day, timestamp direction, descending first-stored fallback for
unknown publication in both directions, and descending vacancy-ID ties. The outer
sort uses existing CTE fields; SELECT columns, totals/empty-page sentinel, source/
comparison identities, review-v1, freshness, URL/filter validation and reader
privileges are unchanged. Static row ordering is not a new frozen-membership
contract for separate requests made while the underlying dataset changes.

Direct joins were inspected for multiplication: source_item_facts and evaluation
inputs are primary-keyed by source/vacancy; enrichment work/evidence have unique
vacancy/source identities; candidate assessments are unique on source+policy.
Source, evaluation, card and feedback LATERAL selectors use LIMIT 1. The shared
vacancy_date_facts view starts from one vacancy row with scalar/limited lateral
facts; review_context_sql selects the one requested vacancy with equivalent
single-row lookups. No new join or deduplication workaround was needed.

### Regression scope and results

Changed files:
- `infra/page/lambda/handler.py`: shared qualified ordering and explicit final sort.
- `infra/page/test_handler.py`: default/dynamic/cohort query construction must end
  with the qualified ordering; stripping only `entries.` must reproduce the inner
  expression exactly. Both NEWEST and OLDEST retain inner LIMIT/OFFSET.
- `infra/page/test_sql_integration.py`: explicit equal first-storage timestamps in
  the original CI fixture; preserve its expected 703,701 IDs and authorization/
  freshness assertions. Extend the existing reader-role publication fixture with
  populated post-pagination source facts, both-direction page walks, distinct days/
  timestamps, timestamp/date-only precision, equal keys/ID ties, unknown/relative/
  conflicting publication fallback, filtered pages/totals and empty/beyond-end rows.
- This existing checkpoint record: evidence and remaining gates only.

The owner approved one sequential PostgreSQL/handler sequence. Existing real
Python environment, local PostgreSQL image, harness `--pull=never`, synthetic data,
actual production SQL under reader permissions and exact-container cleanup only.
Inherited production settings/credentials removed; no live external transports.

| Check | Final-source result |
| --- | --- |
| Focused CI ordering + publication/pagination + two-source identity + stored-card context | 4/4 passed |
| Complete PostgreSQL module, main order | 112 passed, zero failures/errors/skips |
| Complete PostgreSQL module, reverse order | 112 passed, zero failures/errors/skips |
| Whole affected handler/comparison-handler classes | 51 passed, zero failures/errors/skips |
| Tracked/untracked UTF-8 whitespace and git diff --check | 4 files, zero issues |

The new query-construction assertion checks the actual SQL contract rather than
relying on a repeated plan returning the desired order. Multi-page PostgreSQL
checks assert ordering, totals, no duplicates/omissions for the fixed fixture,
and one total-bearing empty row at offset 12 and for an empty filtered result.
Populated/absent facts and existing two-source/stored comparison fixtures exercise
the directly affected joins and context identities. No expected IDs were weakened
and no Python/JavaScript result sorting was added.

There were no execution failures or subsequent code corrections in this sequence.
An initial cheap 51-case handler check passed before the approved sequence; the
whole affected handler classes were repeated as the approved final check. No
unrelated Java, Telegram, baseline, full Website, image or security suite was rerun.

### Source identity, preservation and handoff

Evidence: `<local-evidence-root>/job-agent-ordering-fix/` contains `run_checks.py`,
`results.json` (exact commands/outcomes/durations), individual logs,
`frozen-source.json`, `post-execution-identity.json`, `task.patch` and
`final-handoff-receipt.json`. Before/after each command, all 601 frozen paths/bytes/
modes matched both the isolated execution tree and owner worktree. Tested tree:
`c199e91574e98d7f088ce1452104f15906d87e149de625ebaff78b328c92c38e`.
The final receipt records the code identity and the sole post-test checkpoint
append; no test result is claimed for a later code edit. All other files,
V1–V55, measurement evidence, frozen-v3 and owner documents are preserved.

Request an affected independent review of final ordering, alias qualification,
query-construction consistency, join cardinality and the reader-role regression
coverage. Work remains uncommitted on the same branch/PR for the agreed owner
commit/push workflow; no new PR or remote action is authorized by this handoff.
The reported GitHub failure remains historical evidence; a subsequent CI run must
confirm the correction. No claim that CI/Sonar is green is made here.

B remains open. Carry mandatory PR CI/Sonar, release artifact/image security,
N-05 non-blocking diagnostic nit, N-06 authorized production metadata review before
V55, real owner-labelled gold, R4, recall dispositions, BUG-001/003 observations,
checkpoint-C and digest activation/live acceptance forward unchanged. Digest stays
disabled. No production/AWS/provider/Ollama, collection, live Telegram, dependency
installation, deployment, Terraform, commit, push or PR creation occurred.

## PR #120 Sonar reliability correction — 2026-12-11

### Source, scope and issue disposition

Verified branch `codex/phase10-3-dictionary-matching`, clean starting tree and HEAD
`9e8d8cccf50416945658b1a37b2eb569c727ef17`. The owner supplied CI run 48845356715
and the nine reliability issue keys below: build/tests and Terraform passed;
Sonar's new_reliability_rating failed while its reported coverage was 85.2%.
Those are supplied prior-analysis observations, not results from this local fix.
No remote Sonar/CI rerun, suppression, exclusion or gate change was performed.

| Issue key / original source | Correction |
| --- | --- |
| AaJmXGs78tUiKWfrACYM — scanner:55, java:S8786 | Replace unanchored space/suffix replaceFirst with a literal suffix check and one backwards ASCII-space scan. Preserve Unicode simple case matching and final Java line-terminator handling. |
| AaJmXGs78tUiKWfrACYN — scanner:127, java:S8786 | Reuse that operation for operand-local strength suffixes, including wünschenswert; replacement still applies only at the original suffix boundary. |
| AaJmXGs78tUiKWfrACYO — scanner:163, java:S8786 | Shared simpleTerm condition: replace whole-string wildcard searches with literal German-compound checks, explicit space/digit scan and fixed terminal language-level checks. The existing bounded SIMPLE_TERM validation runs first. |
| AaJmXGs78tUiKWfrACYP — scanner:163, java:S8786 | Same original condition as ACYO; all three whole-string matches on that line are replaced, without guessing which issue column identifies which subexpression. |
| AaJmXGs78tUiKWfrACYQ — scanner:176, java:S8786 | Ambiguous short-alias context uses finite substring checks after a single line-terminator scan, retaining the old whole-string-dot semantics. |
| AaJmXGs48tUiKWfrACXz — lexicons:34, java:S8786 | Replace greedy nominal-heading expression with bounded literal-prefix checks and a single separator walk. The finite tasks/responsibilities prefix retains its original regex word boundary through lookingAt; no wildcard/repeated-start search remains. |
| AaJmXGs48tUiKWfrACX0 — lexicons:206, java:S8786 | Linear single-line year/jahre substring detection preserves the existing conservative full-quote unresolved-constraint fallback. |
| AaJmXGs48tUiKWfrACX1 — lexicons:209, java:S8786 | Same operation for version/latest/aktuelle fallback evidence. |
| AaJmXGt88tUiKWfrACY1 — SkillsDigestService:42, java:S2583 | Guard TransactionTemplate's nullable API result with requireNonNull, then branch once on the extracted preparation outcome. Remove the redundant null condition/ternary; retain parsing inside the transaction. |

### Behavior and transaction evidence

No production text is clipped. Existing input/quote/name/depth bounds remain
unchanged. Literal searches have a fixed number of fixed-size needles; heading
suffix tests are constant-size at each separator, so repeated-start regex searches
are avoided. No possessive/atomic/CANON_EQ workaround is added.

NFC normalization and original UTF-16 evidence remain unchanged. regionMatches
provides the suffix/heading literals' Unicode simple-case comparisons; the original
finite prefix regex preserves its word-boundary behavior. Tests cover Kelvin-K,
dotless-i, composed/decomposed umlauts, ASCII versus non-ASCII spaces, CRLF and
Java Unicode line terminators, accepted/rejected nominal heading tails, EN/DE
requirements, operand strength, short-alias context and unsupported simple terms.
Whole-string-dot replacements retain their original rejection of internal regex
line terminators. Existing AND/OR, negation, version/years/language, remap and
incomplete-state tests remain passing. No policy/version identifiers changed:
this is an equivalent algorithm correction, not new extraction or matching policy.

The digest callback is still `json.readTree(repository.next())` inside
TransactionTemplate.execute. Jackson returns a node or throws; JSON null/missing
nodes are not Java null. The outer nullable transaction API guard safely falls
through the existing RuntimeException-to-DEFERRED handling if violated. READY
continues preparation/commit before external SQS; non-READY returns its existing
outcome before obtaining a client. Real PostgreSQL transaction tests confirm:

- Java-null repository input and malformed JSON defer and roll back the synthetic
  preparation write; no SQS/client access occurs.
- JSON `null`, empty input and `{}` retain the existing empty-outcome/node behavior
  and committed preparation; this task does not add schema/status normalization.
- DISABLED/DEFERRED non-READY outcomes return unchanged without queue submission.
- READY, missing/lost acknowledgements, queue uncertainty and separate completion
  continue through the existing tests. No transport retry or delivery enablement.

The new adversarial checks exercise matching/nonmatching inputs up to the existing
100,000-character bound and use a generous 10-second runaway guard, not a
millisecond benchmark. They do **not** close the broader R4 performance gate.

### Execution history and final-edit coverage

Evidence directory: `<local-evidence-root>/job-agent-sonar-reliability/`.
The owner approved one focused offline command group; exact args/environment and
outcomes are in `run_checks.py`, `results.json`, `final-affected-results.json` and
`final-contracts-results.json`, with their complete logs retained.

1. Initial focused invocation: **85/85 passed**, 11 classes, zero failures/errors/
   skips. Includes the real SkillsDigestServiceIT transaction class (**7/7**) with
   mocked SQS and an explicit frozen-baseline measurement.
   Source tree: `9a41bcbf3f6abda518972482b977d6f2ccab4e8a011e7a3dd4b3dab0eefcb170`.
2. Final scope cleanup removed an unnecessary colon-tail refactor (the original
   unreported expression remains unchanged) and added a direct simple-term/short-
   alias regression. No failed test or annotation adjustment motivated this cleanup.
3. On final measured source, scanner/reliability/baseline-correction/measurement
   classes: **36/36 passed**. The baseline was explicitly repeated after the final
   measured-code change; the first generated result is retained privately as
   `baseline-round1.json`, not substituted for the final measurement.
4. Remaining affected pure matcher/validator/B/negation/dictionary/metrics classes:
   **43/43 passed**, on the same final source. No redundant database/digest rerun:
   SkillsDigestService, its repository, transaction configuration and IT source
   are byte-identical to their passing first run and do not use scanner/lexicon
   logic in these paths.

These are separately identified invocations, not one invented clean 86-case run.
No check failed or was blocked/skipped. No unrelated website/Telegram/full Java,
SQL migration suite or remote analysis was repeated. PostgreSQL/Ryuk are existing
local images with actual LocalImagesOnlyPullPolicy, Maven offline; no image or
package download, real SQS/provider/AWS request or model execution occurred.

Final measured input tree (602 files):
`2335c768236f0b0fc7d97ae9f281908f4063b5dd50ffb28fc3d505cf130ec79e`.
Code/build/test/config identity:
`aeb0c748574a68c5e41d920a893449e119817a673b43f16fbc8308c9380a9e5c`.
`final-tested-source.json` records bytes/modes; both owner and isolated copies
matched before/after runs. Generated evidence and this append are recorded as
post-execution additions in `final-handoff-receipt.json`; no later code edit is
claimed covered by an earlier result.

### Frozen baseline comparison and changed files

New retained measurement:
`docs/evidence/phase10-3/sonar-reliability-baseline.json`.
Reference `b01-b06-frozen-baseline.json`, the original corpus/annotations and all
historical measurements are unchanged. `baseline-comparison.json` records an exact
comparison: **all 32 fixture records identical**, both aggregate result objects
identical, zero execution errors. Only committedBase and sourceSha256 metadata
changed; measured source changes are exactly scanner and lexicons, and all final
recorded measured-source hashes match the final code.

| Measurement | Before | After |
| --- | --- | --- |
| Skill TP / FP / FN | 44 / 0 / 0 | 44 / 0 / 0 |
| Group TP / FP / FN | 34 / 0 / 0 | 34 / 0 / 0 |
| Constraint TP / FP / FN | 9 / 0 / 0 | 9 / 0 / 0 |
| Pipeline root outcomes | 31/31 | 31/31 |
| Annotated-input root outcomes | 31/31 | 31/31 |
| False / unsupported REQUIRED | 0 / 0 | 0 / 0 |
| False COVERED, both paths | 0 | 0 |

The new six-case reliability test class is separate from the frozen 32 fixtures.
This remains development-informed synthetic evidence, not independent gold or
real-world acceptance. No dictionary additions or expected-label tuning occurred.

Changed files: DictionaryRequirementScanner.java, RequirementLexicons.java,
SkillsDigestService.java, SkillsDigestServiceIT.java; new
`src/test/java/com/alexs/jobagent/evaluation/requirements/service/RequirementRegexReliabilityTest.java`;
the new measurement above; this existing checkpoint append. All other original
files, V1–V55, primary ingestion/evaluation identities, frozen-v3, ACLs and the
ordering correction are preserved. Final receipt includes exact changed paths,
source identities and preservation. `git diff --check` plus final-newline/trailing-
whitespace checks cover all seven changed/new UTF-8 files with zero issues.

### Affected review and remaining gates

Request independent affected review of the nine issue-key corrections, literal/
regex equivalence (Unicode, terminal boundaries and offsets), bounded algorithms,
digest transaction/null behavior and final measurement evidence. Do not reopen
unrelated maintainability findings or the whole A+B audit.

No local claim that Sonar cleared the issues: PR CI/Sonar must confirm them after
the agreed owner commit/push workflow on the same branch/PR. B remains open, as do
release artifact/image security, N-05/N-06, real owner-labelled gold, R4, recall
limits, BUG-001/003 observations, C and digest activation/live acceptance. Digest
stays disabled; no production, collection/history work, deployment, Terraform,
image publication, commit, push or PR creation occurred.
