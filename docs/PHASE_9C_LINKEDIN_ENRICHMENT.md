# Phase 9C: bounded LinkedIn posting enrichment

## Acceptance reconciliation — 2026-12-09

The fixed session acceptance chain is complete: sign-in, reload preserving the
absolute deadline, logout/Unauthorized, re-login and owner-operated real refresh
(HTTP 200, ACTIVE, unchanged deadline). No physical two-hour wait or new MFA test
is claimed. The one-fresh-posting provider acquisition, persistence, current-input
checks and attributable one-credit settlement remain the existing cloud evidence;
no account balance is asserted current merely from that dated checkpoint.

The V48 website/current/archive release completed through run `48283052944` and
was accepted by the owner. BUG-007 current authenticated browsing passed; its
historical 502 causation is not conclusively known. The owner completed the final
BUG-008 `/linkedin` check on 2026-12-09 and reported HTTP 200 with valid bounded
structure; its exact scope is recorded in [BUGS.md](BUGS.md). No independent physical-phone website
acceptance is claimed. Reuse existing reviews/local tests and production/owner
observations as distinct evidence; no new comprehensive review or suite ran here.

The [whole-phase reconciliation](PHASE_9A_SOURCE_COVERAGE.md#phase-9-closeout-reconciliation--2026-12-09)
establishes the previously missing 9A chain. Following independent narrow review
and the final owner route check, Phase 9 is closed within the owner's agreed scope.
This supersedes old pending-session/release/audit next-action wording below;
no comprehensive audit was repeated. BUG-001/003 remain next in Phase 10.2 before 10.3;
BUG-005/006, portfolio README and the custom domain move to between 10.4 and 10.5. Retain all spending
safeguards and D1: no historical acquisition, enrichment, backfill or reevaluation.

Historical transfer snapshot: [Project Handover Summary](PROJECT_HANDOVER.md), prepared 2026-12-01. It separates the completed release/session/accounting observations from known bugs and the pending comprehensive Phase 9 audit. Older pending/proposal paragraphs below are dated history, not the latest overall state.

Shared-release preparation, 2026-11-30: the inspected base is merged main
`5319dfb77bd3fc7b69a04e73fc2538460d28032d` (PR #83). Historical implementation/check
snapshots below are not deployment acceptance. The [master plan](../MASTER_PLAN.md)
and [Step 6 stored-evidence/shared-release procedure](PHASE_6A_PAGE.md#phase-9c-step-6-stored-evidence-repair-and-shared-release)
govern the current release. Historical vacancies consume no Bright Data allowance:
no automatic historical enrollment, acquisition or Gmail repair. A provider request
for an older vacancy needs a specific owner request and confirmed allowance. No
provider/account call, production inventory/repair, AWS mutation or paid request is
authorized by this documentation.

Historical enrichment merge evidence:

Status, 2026-11-29: **merged in [PR #78](https://github.com/AlexS968/job-agent/pull/78), commit `528a843`; independent local review and PR CI/Sonar passed; disabled by default and not deployed**. Sonar reports 87.2% new-code coverage, zero new security hotspots and one remaining new issue. Release dependency/image security checks, production migration/grants/checkpoint setup and cloud acceptance remain pending. Phase 9C is not complete. The [diagnosis](PHASE_9C_LINKEDIN_DIAGNOSIS.md) records the owner trial, not application acceptance. The [master plan](../MASTER_PLAN.md#bright-data-budget-decision--2026-11-28) governs this increment. No live provider/account API call, production backfill, AWS mutation or paid request is authorized here.

## Superseding owner budget decision

Owner clarification — 2026-11-29: historical repair and re-evaluation use stored evidence only, without Bright Data requests. Do not automatically enroll or bulk enrich old vacancies. Acquire an older vacancy only when the owner explicitly requests that specific vacancy, within the confirmed budget. General repair or release approval is insufficient; paid usage retains its separate approval requirement.

The owner replaced the initial 1,000-input proposal with a manually confirmed allocation from the account's 5,000 monthly free-record allowance, accounting for actual past/other account use. The approved local model uses **5 batches × 10 URLs, 48 HTTP calls, 150 seconds** as invocation ceilings, stopping earlier at any limit. There is no automatic paid overage. Unknown accounting, an expired checkpoint or detected unreconciled use pauses new submissions, preserves work and creates a durable owner notice. Ordinary weekday runs consume the confirmed allocation without a new owner confirmation each time.

The former one-POST/10-URL/12-HTTP/90-second ceiling and 1,000-input ceiling were local drafts, never production operating limits. Prior focused test results are retained below and **do not validate this revision**.

## Provider contract and accounting evidence

The existing async collector `gd_lpfll7v5hcqtkxl6l` receives canonical public LinkedIn job URLs only. A successful trigger returns a snapshot identity. Progress/download are separate reads; no client idempotency key was established. The adapter validates dataset/input/returned identity, not result order. [Async submission](https://docs.brightdata.com/api-reference/rest-api/scraper/asynchronous-requests), [progress](https://docs.brightdata.com/api-reference/scrapers/management-apis/monitor-progress), [download](https://docs.brightdata.com/api-reference/scrapers/delivery-apis/download-snapshot), [input CSV](https://docs.brightdata.com/api-reference/scrapers/management-apis/get-snapshot-input).

One authorized public-documentation pass on November 28 established:

- [Free-tier credits API](https://docs.brightdata.com/api-reference/account-management-api/Get_free_tier_credits): `GET /trials/free_tier` reports `is_enabled`, `included_credits`, `used_credits`, `left_credits`. Credit numbers are rounded; the response has no renewal timestamp. It requires `billing.read` (Admin/Finance), unavailable to ordinary Ops/User keys. No such privileged key is added to runtime.
- [Free-tier rules](https://docs.brightdata.com/general/account/billing-and-pricing/free-tier): the allowance is shared across products and renews on the first of the month. Exact reset time/timezone was not established. Funded accounts can continue into PAYG; unfunded accounts stop when free credits run out. An application counter is not an account spending control.
- [Cost export](https://docs.brightdata.com/api-reference/account-management-api/Export_cost_breakdown): `POST /costs/export/json` provides per-day USD by `web_apis`/`ws_api_snaps`; its end date is exclusive. It is billing evidence, not a raw-record or live-credit counter; asynchronous accounting can differ from request logs. No export is called by this implementation.
- [Snapshot metadata](https://docs.brightdata.com/api-reference/scrapers/management-apis/get-snapshots) includes `dataset_size`, a delivered-record count. It is not proof of billed credits or settlement. [Error documentation](https://docs.brightdata.com/products/scrapers/error-codes) says listed HTTP 4xx failures do not run a job and record errors are not charged. Local reservations still wait for a confirmed reconciliation rather than pretending to know final accounting.

The owner trial's exact post-trial usage remains unreconciled. No allowance is seeded automatically as 5,000 unused credits. No current-account response, key permission or billing result was tested here.

## Manual checkpoint and conservative reservations

V30 separates operational counters (unique IDs, input attempts, HTTP requests), physical returned rows/errors, and owner-confirmed provider accounting. A download receipt is stored once per snapshot, so GET replay does not multiply delivered-row counts. None of these local counters is labeled actual provider spend.

A checkpoint records a unique ID, confirmation time, explicit validity/renewal instants, included/used/remaining credits, a reserve for other account use, whether that use is reconciled, evidence source, optional settled batches and an optional separately approved paid allowance. It is immutable and replay-safe: the same ID/body is a no-op; changed contents under that ID are rejected. Older confirmations cannot rewind current accounting. Unknown fields, including accidentally pasted keys, are rejected without echoing input. Store the private handoff under ignored `private/`, not in Git.

New submissions may reserve only:

```text
max(0, provider-confirmed credits left - other-use reserve - 2 rounding credits - all unreconciled free reservations)
```

Each input reserves a potential record before POST under the same coordinator lock as the durable batch. The body requests at most one record per input. Failed, malformed, unavailable and ambiguous results do not automatically refund that reservation. A retry consumes another reservation. Acquired descriptions are not recollected. Completed snapshots retain reservations until the owner imports a fresh accounting checkpoint with matching, closed snapshot settlements. New accounting does not erase other outstanding reservations, including work crossing a month boundary. A discrepancy beyond reserved records/money is recorded and pauses new submissions for owner review.

Settlement requires the exact local batch and provider snapshot (or a closed no-job batch), reported total/paid records, actual paid micro-USD, and explicit `provider_final=true` / `accounting_final=true` confirmations. Local EXHAUSTED is not proof the provider job finished. Running, uncertain and already reconciled reservations cannot be silently released. Missing attribution must remain unresolved; global credit totals alone do not prove one snapshot's final charge. Later owner review can resolve a discrepancy with a new checkpoint; it cannot rewrite original evidence.

This avoids Admin/Finance credentials in the collector but has a clear limitation: **runtime cannot independently detect unreported external account use or accounting lag**. The owner must allocate a safe share, account for other use, and stop/update the checkpoint when it changes. Keep other account activity within that allocation; otherwise the application cannot guarantee a free-only result. Renewal is owner-confirmed with an explicitly conservative validity period; there is no automatic first-of-month refill based on a guessed timezone. Checkpoints last across ordinary runs (up to their reviewed expiry), not one run.

## Paid decision and durable owner notification

No paid allowance is installed by default. A separate approval must specify a unique ID, approval/expiry times, a record cap, monetary cap in micro-USD and a reviewed per-record price ceiling. It needs the additional `--confirm-paid-budget-reviewed` flag. The application reserves both records and worst-case money before submission; previous unpaid/unsettled monetary reservations consume a replacement approval's capacity too. Actual settlement replaces that reservation with the confirmed charge. Expired approval or exhausted money/record capacity stops new paid submissions. Confirming a free checkpoint or willingness to consider payment is not paid approval.

The monetary bound is an application reservation at an owner-reviewed price ceiling, **not a guaranteed provider invoice cap**. Unknown pricing, unreported account use or a provider discrepancy requires review. The account's payment/funding settings remain owner-managed and are never changed. This local implementation authorizes no real paid request.

`linkedin_enrichment_owner_notices` persists one open notice per unresolved reason: missing/expired checkpoint, unaccounted usage, accounting mismatch or exhaustion. Repeated runs do not create duplicate notices. A confirmed reconciled checkpoint resolves conditions that actually cleared; the same unresolved exhaustion notice survives an insufficient replacement checkpoint without acquiring a new identity. The protected vacancy page shows the reason and next action, provider-confirmed balance with its timestamp, local holds, waiting count and oldest pending observation. It does not claim this is a live balance or a delivered push notification. The same durable state can serve a future Telegram bot; no bot or retired email channel is introduced. An owner who does not open the page may not notice it.

Only new potentially billable submissions pause. Known snapshots can still be retrieved within read limits; Gmail, other sources, page access and both evaluation sweeps remain independent. A provider authentication/uncertain-submission halt remains a separate safety boundary.

## Invocation/time boundaries

| Boundary | Revised limit |
| --- | --- |
| Sequential batches per worker call | At most 5 total, including a resumed snapshot |
| New URLs | At most 50; each submission has at most 10 |
| All HTTP | At most 48 per invocation; at most 12,000 per UTC month independently of billing period |
| Total acquisition slice | At most 150 seconds, bounded by enclosing deadline |
| Individual HTTP / response | At most 8 seconds / 4,000,000 bytes |
| Per posting / snapshot | At most two collection attempts / 20 retrieval/reconciliation GETs |
| Polling/backoff | Ten seconds while running; one hour after retrieval failure/throttling |
| Returned data | At most 20 physical rows including duplicates per batch; full plain description ≤100,000 characters |

One active collection at a time makes uncertainty recoverable. A completed snapshot frees the slot for the next small batch in the same invocation; a pending snapshot or failure stops that loop. This removes the artificial ten-URL weekday cap, but **does not promise 50 acquisitions**: provider latency, budget or pending retrieval may lower throughput. Measure pending count/age after controlled acceptance before proposing another change. No extra schedule or recurring ECS invocation is added.

The existing weekday task calls enrichment once after Gmail (Gmail deadline minute 3), with outer deadline minute 5.5 and its own 150-second wall limit. The existing ten-minute source/outbox pipeline can finish around minute 15.5, leaving roughly 8.5 minutes for the DE/AT sweeps before minute 24. The 25-minute watchdog is unchanged. Coordinator leases are three minutes; all database mutations remain fenced. Database failure/interruption still stop the task; recoverable provider/budget outcomes do not suppress healthy sources.

## Description and historical assessment corrections

The adapter now prefers cleaned `job_description_formatted`; only when missing, invalid, oversized or empty after removing script/style/template content does it use usable `job_summary`. Both are plain text. `FORMATTED_DESCRIPTION` means provider-supplied description, not independently proven completeness; `SUMMARY_FALLBACK` explicitly identifies potentially incomplete evidence in the immutable source/evidence row and page details. No HTML is rendered/executed, no application URL is fetched, and availability false/dead_page never proves closure. Original alert time, acquisition, provider-reported relative/unverified posting dates and first storage remain distinct.

Source Report reads the assessment attached to each historical cohort observation. It prefers v3 for that exact source item. Legacy v2 positive/review evidence remains separately versioned because the v3 change affected placeholder negatives; legacy v2 NOT_CANDIDATE is **unknown under the changed policy**, never an unconditional negative fallback. Missing assessment is also unknown. The response includes version/decision observation aggregates and separate candidate-v3, compatible historical-v2, review, explicit current-policy non-candidate and unknown counts. Distinct vacancy categories are prioritized candidate → review → current-policy non-candidate → unknown per report scope; version observation totals can overlap and must not be summed as vacancies. Today's country shortlist still requires current fingerprints/profile/policy. No historical backfill or rewriting is performed.

Candidate-v3/rules-v3/SQS identity preserve historical evaluations/receipts. The next ordinary sweep fills current assessments; until then the page marks stale/missing current evidence honestly. V29 fingerprints are invalidated atomically with acquired content and refreshed through the established evaluation path. Original Gmail evidence and feedback stay intact; later teasers do not overwrite acquired descriptions. At the enrichment milestone country-v1 and LinkedIn feedback were unchanged.
Subsequent merged steps add source-scoped LinkedIn country policy and independent
owner decisions; their production rollout is not established here. An existing
stored-only rules sweep may assess available evidence, but cannot recover absent
content or imply eligibility merely because enrichment exists. See Step 6 before
claiming a repaired shortlist or a complete Phase 9C.

## Private operator handoff

Modes, on the reviewed new image and existing app-role task definition:

```text
--mode=linkedin-enrichment-status
--mode=linkedin-enrichment-budget --confirm-budget-reviewed
--mode=linkedin-enrichment-budget --confirm-budget-reviewed --confirm-paid-budget-reviewed
--mode=linkedin-enrichment-once
--mode=linkedin-enrichment-reconcile --batch-id=<local-batch-uuid> --snapshot-id=<reviewed-provider-snapshot-id>
--mode=linkedin-enrichment-resume-reviewed --confirm-account-reviewed
```

Budget import reads only `JOBAGENT_BRIGHTDATA_BUDGET_JSON` from a private process/container environment. It performs DB-only state changes, never provider calls. No key, profile or mail is included. Financial metadata must not be printed or committed; the command logs only the checkpoint UUID. Prepare a private reviewed ECS override/environment file under ignored `private/` with restrictive local permissions, using existing network/task settings and the Terraform output ARN, not guessed revisions. Do not alter the scheduled task command or persist this JSON in Terraform. Running a mode is a separately approved external action, not authorized by these examples.

Synthetic free-checkpoint shape (replace every value privately with verified metadata, never reuse this example as account evidence):

```json
{
  "id": "00000000-0000-0000-0000-000000000001",
  "confirmed_at": "2026-11-28T11:00:00Z",
  "valid_until": "2026-11-30T00:00:00Z",
  "renewal_at": "2026-12-01T00:00:00Z",
  "included_credits": 5000, "used_credits": 7, "left_credits": 4993,
  "other_reserved": 100, "other_use_reconciled": true,
  "evidence_source": "CONTROL_PANEL", "settlements": []
}
```

Use `ACCOUNT_API_EXPORT` only for an owner-authorized actual accounting read; the application makes none. `settlements` contains at most 200 objects with `batch_id`, nullable `snapshot_id`, `records`, `paid_records`, `paid_micro_usd`, `provider_final:true`, `accounting_final:true`. An optional `paid_approval` contains `id`, `approved_at`, `valid_until`, `record_limit`, `money_limit_micro_usd`, `price_ceiling_micro_usd`; it is absent for free-only use. Approval expiry cannot exceed checkpoint validity. The old `monthly-limit` property is no longer a budget control.

Status shows separate operational and snapshot row counters plus budget/notice state, not actual billing inferred from input count. For an uncertain POST, keep the received snapshot association from safe logs or use a separately approved provider dashboard/list check for that exact dataset/time window. Reconciliation validates dataset and the exact immutable input set by two bounded GETs. Without a provable snapshot identity, remain halted; no blind POST, counter reset or guessed attachment. A configuration-gate resume cannot release uncertainty or install a paid allowance.

## Migration, permissions, release and recovery — proposal only

Historical V30-only sequence below. The current shared release targets **V30–V33**
and sessions; use [Step 6](PHASE_6A_PAGE.md#phase-9c-step-6-stored-evidence-repair-and-shared-release)
for the full order, counts, bounded reassessment command/launcher, remaining gaps
and rollback. Do not execute the
historical acquisition step as a stored-only repair or assume that a prior count of
30 is the latest schema. New-posting provider acceptance is separately authorized.

V30 is present in the merged code; production application is not established by this preparation. It includes checkpoints, approvals, reservations, notices, physical-row counters and a migrator-owned security-barrier aggregate status view. V1–V29 are not rewritten. If any non-disposable environment already applied an earlier V30 draft, stop and use a reviewed additive successor rather than Flyway repair/checksum rewriting. No production migration/backfill occurred here.

Reader additions are column-only: existing acquired metadata/excerpt columns plus `description_source`, and `SELECT(status)` on `linkedin_enrichment_owner_status`. The view intentionally exposes only safe aggregates/notice/checkpoint metadata under its verified migrator owner; it grants no underlying budget-table access. No raw payload, mail, private profile, secret or writer permission is added. The upgrade preflight verifies view ownership, rejects unexpected/writable grants and can complete an interrupted approved subset. Fresh-reader setup includes it. Do not repeat reader bootstrap/rotate its secret.

Release dependencies/counts for owner review:

1. Original-chat review, approved focused checks, required PR CI/Sonar and phase security gate. Previous successful tests do not verify this revision.
2. One immutable application image build/push and exact-digest security scan. Existing image findings require review; no clean-image claim is made here.
3. If required to carry V30, update/register only the migrator task definition with the reviewed image, then run migrations once. Verify all 30 migrations and app-role immutability/grants. Keep the source DB/history/state.
4. Apply/probe the narrowly revised reader projection under the existing role before new page code:

   ```sh
   python3 infra/page/upgrade_reader.py --enrichment
   ```

5. One fresh reviewed final Terraform runtime/page rollout: reviewed digest, existing secret ARN/API-key field only in batch execution permissions, explicit enrollment boundary/review date, no Admin/Finance key, no schedule/other-source/email changes. Until a checkpoint exists, even an enabled worker only queues/notifies; it cannot submit.
6. **Additional explicit setup action:** one bounded DB-only app-task invocation imports the owner-confirmed checkpoint via the budget mode. This is new necessary state initialization, not an extra recurring job or a per-weekday requirement. It incurs one task start and possibly an Aurora wake; it can be followed by the separately approved controlled acquisition. Alternatively use a separately reviewed DB-only execution path; none is executed here. A paid approval requires its own explicit bounded decision and is not supplied in this package.
7. One separately approved controlled cloud acquisition/session verifies counts, safe replay, immutable full/fallback provenance, current input identity, notifications/backlog visibility, country uncertainty and preserved feedback/history. Reconcile actual provider accounting afterward. Async retrieval may need another explicitly approved invocation; do not quietly add one. Require stopped tasks and return to idle. Historical repair uses stored evidence only; acquisition for an older vacancy requires a specific owner request and is not enabled by this release approval.

Incremental cost is not a measured bill: 0–150 added seconds per weekday (up to 57.5 minutes across 23 weekdays), existing task starts reused, plus the explicit one-off checkpoint execution, Aurora activity, retained evidence, logs/traffic and secret access. Use [Phase 0](../PHASE_0.md) assumptions for estimates. Free allowance/paid caps do not guarantee a zero or exact bill; no provider/account funding changes are made.

Rollback disables acquisition and restores the prior runtime/page package while preserving V30, holds, notices, acquired evidence and old evaluations. Do not drop state, reset counters or silently refund uncertain work. Expiry/budget stop does not cancel an already running provider job or undo potential charges. Known-snapshot retrieval remains bounded; unresolved holds survive expiry/month changes. The old app/page may not understand new sources or v3 state, so prefer a compatible forward correction. Preserve all Gmail completion and retired-email behavior.

## Prior-draft verification — historical, not the revised model

Prepared synthetic HTTP and PostgreSQL regressions for canonical submission, reordered/partial/duplicate/malformed records, secret-safe failures, exact-input reconciliation, reservations, leases, restart, acquired-content replay, atomic rollback and country uncertainty; page tests cover the narrow projection and grants. **One owner-approved focused Maven run exited 1 at testCompile (Maven duration 2.550 seconds). Production compilation passed; three ambiguous JUnit Boolean/BooleanSupplier overloads prevented every selected test from starting. The test-only correction explicitly uses Boolean.TRUE.equals; it is not rerun or verified. Zero unit/integration tests executed. No Python/Node suite, Terraform command, image build/scan, provider request or AWS call has run for this implementation.** Any further focused run requires separate owner approval. Apart from that failed compilation attempt, Python syntax inspection (six files), local documentation target checks (26 links) and `git diff --check` are the implementation checks recorded so far; update this record with actual results, not expectations.

Focused verification follow-up: the separately approved rerun compiled and ran 26 unit tests (0 failures/errors/skips) and 67 integration tests (10 failures, 1 error, 0 skips), exiting 1 in 18.118 seconds. RuleEvaluationIT (21), LinkedInIntakeIT (23) and SqsEvaluationIT (10) all passed. LinkedInEnrichmentIT ran 13 cases; its controlled application clock preceded PostgreSQL's DEFAULT now() readiness timestamp, so fixture work was not due. Fixture readiness is now explicitly aligned with that controlled clock for newly created synthetic work. Production behavior is unchanged. That failed run did not verify the corrected fixture or affected acquisition paths; the separate successful rerun below supplies their local evidence.

The owner then approved exactly `./mvnw -B -Dit.test=LinkedInEnrichmentIT test-compile failsafe:integration-test failsafe:verify`. It exited 0 in 6.531 seconds: all 13 integration tests passed, with 0 failures/errors/skips. Combined with the unchanged successful classes from the prior focused run, local Java evidence is 26 unit + 67 integration tests passed across the approved runs, not a successful full-suite run. The initial compile failure and subsequent failed integration attempt remain recorded above. No further suites were run. Python/page behavioral tests, Node checks, Terraform formatting/isolated validation, full PR CI/Sonar, exact release-image security review and AWS/provider acceptance are pending. No provider/API calls, AWS execution, historical backfill, commit or publication occurred.

### Review revision before focused execution — historical

Mixed-version Source Report, full-description precedence/provenance, manual accounting/paid approval, owner notices and multi-batch bounds were changed after the successful Java runs above. New Java, Python/PostgreSQL and Node regressions are prepared but not run. HCL formatting/isolated validation and relevant infrastructure checks are also pending approval. No broad suite is proposed before review.

### Runtime-role permission follow-up — 2026-11-29, not yet executed

Bounded planning review identified two SELECT FOR UPDATE queries against immutable checkpoint/approval tables. Production callers already hold the coordinator row lock in the same transaction, so those redundant evidence locks were removed without adding UPDATE privileges. A new isolated regression exercises free and paid confirmation/reservation/settlement under SET LOCAL ROLE job_agent_app with the actual V30 grant block, and checks that checkpoint/approval UPDATE remains denied. This was a static finding, not a previously reproduced failure. The new regression and current-revision focused checks still require approval/execution; no release or Phase 9C completion is claimed.

### Current-revision focused attempt — 2026-11-29

The owner-approved Java command passed: 24 unit and 21 PostgreSQL integration tests, 0 failures/errors/skips, Maven exit 0 in 13.601 seconds. This includes the runtime-role free/paid confirmation/reservation/settlement regression using V30 grants. The approved Python page/grant run then executed 57 tests in 6.143 seconds, exit 1 (1 failure, 1 error, no reported skips). Isolated SQL regressions passed. Two unit fixtures required correction: the empty response now includes enrichment metadata, and the mocked reader probe must authenticate as the reader rather than always returning migrator. Both test-only corrections are prepared but not rerun. The sequence stopped; approved Node, infrastructure-contract, formatting and isolated Terraform commands were not started. They remain pending, not passed. No Java rerun is needed for these Python fixture-only changes.

The separately approved two-case Python rerun passed (2 tests, 0 failures/errors/skips, 0.009 seconds). Together with unchanged successful cases from the initial run, all 57 selected Python tests now have successful results across the approved runs. The approved Node presentation run passed 5 tests (0 failures/skips, 148.884 ms). The scoped Terraform fmt check then exited 3, identifying sqs.tf as requiring formatting. Execution stopped before infrastructure tests or isolated init/validate; no automatic formatting or repeated check was run.

### Final focused local results — 2026-11-29

- Java: 24 unit + 21 integration tests passed, 0 failures/errors/skips; Maven exit 0, 13.601 seconds. Includes the normal free/paid budget path under job_agent_app with immutable evidence grants.
- Python/page/grants: 57 selected tests now have successful results across the approved initial run and the two-case rerun (2/2 passed in 0.009 seconds). The initial 1 failure/1 error and test-only corrections above remain part of the record; the full Python command was not repeated.
- Node presentation: 5/5 passed, 0 failures/skips, 148.884 ms.
- Infrastructure contracts: 8/8 passed, 0 failures/errors/skips, 0.005 seconds.
- Initial scoped Terraform fmt check exited 3 for sqs.tf. An explicitly approved formatter changed only HCL layout; the approved scoped recheck exited 0. Backend-disabled, readonly-lockfile init and validate both exited 0 in a private temporary copy containing current formatted HCL/assets, no backend/tfvars or remote state.
- git diff --check passed. No broad suite, image build/scan, authorized provider/account API call, AWS operation or production refresh ran. Current checks establish local synthetic behavior only; actual account billing, API acceptance, image security and AWS/owner acceptance remain unverified.

Only execution-record/status documentation changed after these successful checks. The resulting uncommitted diff still requires the original planning chat's independent review. Phase 9C remains open; country-v1/LinkedIn feedback remain mandatory next work before Telegram.

### PR #78 local Sonar correction — 2026-11-29

Published analysis at 4d43ffa reported reliability C and 75.71% new-code coverage. The local correction replaces recursive application-host regex matching with an iterative ASCII validator, expresses nullable transactional reservations as Optional (preserving no-work/no-budget stops), and makes the listed maintainability corrections without changing coverage settings. New synthetic cases cover malformed/final accounting, config/credential boundaries, long/unsafe URLs, provider errors and recovery. One approved clean focused Maven run passed 34 unit + 26 PostgreSQL integration tests, 0 failures/errors/skips, in 13.935 seconds. Fresh JaCoCo full-source-file line/branch combined coverage: BudgetService 93.37%, Config 100%, Adapter 83.67%, EnrichmentService including its nested budget 82.68% (85.55% across these four files). These local full-file metrics are not Sonar PR new-code coverage. The updated remote Quality Gate requires publication/CI analysis and remains unverified. Python/Node/Terraform and broad suites were not repeated because those files/boundaries did not change. No release, cloud or Phase 9C completion is claimed.

Step 5 session work is separately prepared in the
[protected page guide](PHASE_6A_PAGE.md#phase-9c-step-5-bounded-browser-sessions)
and [ADR 0011](adr/0011-bounded-browser-sessions.md). It belongs to the same reviewed
Phase 9C release; it does not authorize provider acquisition, data repair or another
application image. Focused local session, dependency and Terraform checks passed as
recorded in the guide; independent review, CI and cloud acceptance remain pending.

Step 6's stored reassessment uses only the existing DE/AT private JSON configuration
and EvaluationService. The dedicated task has no provider/mail credentials and no
enrollment/acquisition path. It is part of the shared final rollout, not a new
recurring service. Focused Java/PostgreSQL, offline operator/IAM and isolated
Terraform checks passed as recorded in Step 6. Independent review, required CI and
all account-backed acceptance remain pending; this operation has no historical
Bright Data acquisition path.


### Shared release image security correction — 2026-11-30

**Local correction verified; owner residual-risk decision and cloud release remain
pending.** One replacement `linux/amd64` build and one Docker Scout 1.28.0 scan
completed on 2026-11-30. Neither image was published or deployed by this task.
Scanner exit 0 means report generation, not security acceptance.

| Artifact | Initial release | Corrected local release |
| --- | --- | --- |
| Source | `387ed82`, unchanged archive | `387ed82` plus this Dockerfile correction |
| Local tag | `job-agent:phase9c-387ed82` | `job-agent:phase9c-387ed82-security` |
| Config/image ID | `sha256:b8e97ee002b825db6f8ad6812f9a7f4aa24c96e3394f33bbacf6aa1acb844c85` | `sha256:31fc61d7190224ce6a5de7bf5834b61ed7db1f83ced010118139be021721fc04` |
| Indexed packages | 299 | 299 |
| Critical / High / Medium / Low entries | 0 / 0 / 54 / 8 | 0 / 0 / 29 / 8 |
| Scanner-fixable / no-fix entries | 25 / 37 | 0 / 37 |

These are local image identities, not verified ECR manifest digests. Comparison
by CVE and source-package identity found exactly 25 removed entries and no new
entries. Future advisory data can change this result.

The targeted upgrade lists now include `libgssapi-krb5-2`, `libk5crypto3`,
`libkrb5-3`, `libkrb5support0` and `libexpat1` in both stages. Build logs confirm
both stages installed all four krb5 binaries at `1.19.2-2ubuntu0.12` and
`libexpat1` at `2.4.7-1ubuntu0.10`. An offline inspection of the exact corrected
runtime independently confirmed those versions. This removes the 17 fixable
krb5 entries and 8 fixable expat entries; it does not clear the two remaining
expat advisories. Applying the correction in the builder protects build-time
tools too; the final runtime is the scanned release artifact. Pinned base
digests are unchanged. Runtime UID/GID is `10001`, Java reports Temurin
`21.0.13+9`, and both the JAR and RDS CA bundle are readable by that user.
The inspection started Java only, not the application or any database operation.

#### Residual applicability and required decision

All 37 residual entries remain visible and unsuppressed. The following groups
account for every residual CVE in the retained SARIF. Conditions come from that
saved advisory evidence; no additional vendor lookup was performed. Source
inspection found no direct application invocation of these OS tools or explicit
SQLite/GnuTLS/native-loading integration. The Java launcher `ldd` output lists
libjli, pthread, dl and libc, but this is not a complete inventory of libraries
loaded later by the JVM. Absence of an identified route is not proof of absence.

| Source package / residual CVEs | Applicability evidence and remaining limit |
| --- | --- |
| shadow: CVE-2024-56433, CVE-2023-29383 | UID/subuid network-account collision and local `chfn` field manipulation require local account/tool access. `newuidmap` was not found on PATH; `chfn` is present. No application account-management path found; tool permissions were not exhaustively audited. |
| gnupg2: CVE-2026-105712 | `gpgtar` is present; crafted archive extraction into a directory with a pre-existing symlink can overwrite files. No application gpgtar extraction path found. |
| systemd: CVE-2026-40228, CVE-2026-121876 | Advisories concern journald terminal forwarding and boot-time GPT auto-mounting. `systemd-journald` was not found on PATH; container entrypoint is Java, not systemd. This does not establish package-file absence. |
| gcc-12: CVE-2022-27943, CVE-2026-95619 | Demangler stack exhaustion and C++ aligned-allocation overflow. `nm` was not found on PATH; installed native C++ library reachability remains unresolved. |
| ncurses: CVE-2023-50495 | Terminal-entry parsing crash; no application terminal-database processing path identified. Native/tool reachability not exhaustively excluded. |
| pcre2: CVE-2022-41409 | Advisory names `pcre2test` negative-input overflow; that tool was not found on PATH. Java regex usage does not establish native PCRE2 exposure. |
| libzstd: CVE-2022-4899 | Advisory names CLI empty-argument overflow; `zstd` was not found on PATH. Shared-library reachability remains unverified. |
| dash: CVE-2026-102473, CVE-2026-102474 | Shell pattern recursion and Unicode printf/echo overflow require attacker-controlled shell input. Runtime entrypoint is Java and no application shell invocation was found; shell remains in the image. |
| cyrus-sasl2: CVE-2026-107161 | Crafted DIGEST-MD5 challenge quoting can overflow a heap buffer. No application SASL path identified; presence/use of the affected plugin is not established by this inspection. |
| openssl: CVE-2026-107493 | Requires an existing stack passed to `PEM_X509_INFO_read_bio_ex` and continued use after failed reading. Java-launcher dependencies do not show OpenSSL; later native/provider use remains unverified. |
| sqlite3: CVE-2026-119371, CVE-2026-119372, CVE-2026-119373, CVE-2026-119375, CVE-2026-119376, CVE-2026-119378, CVE-2026-119379, CVE-2026-119586 | Crafted SQL/databases/WAL/changesets or CLI `.recover` can crash, disclose memory or execute commands. Application uses PostgreSQL, no SQLite integration found, and `sqlite3` was not found on PATH. Installed library exposure through other tools remains unverified. |
| expat: CVE-2026-137992, CVE-2025-66382 | XML denial-of-service advisories remain after the targeted upgrade. Expat is installed; no explicit native parser integration found. Saved description for CVE-2026-137992 is incomplete, so its detailed applicability remains unresolved. |
| tar: CVE-2026-18477, CVE-2026-18508 | `tar` is present. Vulnerabilities require specific restore/extraction workflows, attacker-controlled directories or archives. No application tar invocation found. Build-time extraction is a separate trust boundary, not cleared by the runtime scan. |
| perl: CVE-2026-48959, CVE-2026-48962, CVE-2026-7017, CVE-2026-9538 | `perl` is present, but imports of IO::Uncompress::Unzip, IO::Compress, File::GlobMapper, HTTP::Tiny and Archive::Tar failed under the runtime user. These advisories name those modules; no affected module path was demonstrated in this artifact. |
| gnutls28: CVE-2026-67693, CVE-2026-88647, CVE-2026-88648, CVE-2026-95184, CVE-2026-95209, CVE-2026-95210 | Saved advisories describe certificate-validation conditions and supplier threat-model disputes; CVE-2026-95209 explicitly says the candidate was withdrawn as not a security issue. Retain all scanner entries. Potential native-tool TLS use and vendor applicability still require review; severity alone does not resolve it. |
| wget: CVE-2021-31879 | `wget` is present; credentials may cross origins on redirects. No application wget invocation found. Use by an operator or later tooling is not cleared. |

**Owner decision required:** review these residuals and unresolved native/tool
routes before authorizing publication/phase closure; request further vendor or
artifact investigation where needed. No temporary or permanent waiver is implied,
and this record does not recommend deployment before that decision. Do not rerun
a successful build/scan without a concrete new risk and separate approval.

Original evidence remains under `/private/tmp/job-agent-9c-release-387ed82/`.
Replacement evidence is retained separately:
`/private/tmp/job-agent-9c-security-build.log`,
`/private/tmp/job-agent-9c-security-build-metadata.json`,
`/private/tmp/job-agent-9c-security-scout.log`,
`/private/tmp/job-agent-9c-security-scout.sarif.json` and
`/private/tmp/job-agent-9c-security-runtime-inspection.log`.
Ubuntu fix references: [krb5](https://ubuntu.com/security/CVE-2026-107364) and
[expat](https://ubuntu.com/security/CVE-2026-115506).

No standalone Maven/test suite, Python/Node/Terraform checks, dependency reinstall,
AWS call, image publication or deployment was performed for this Dockerfile-only
correction. The existing Docker build packaged Java with tests skipped. Required
PR CI and subsequent exact published-artifact/account acceptance remain separate.
Phase 9C is not closed.

### Owner acceptance of residual release-image risk — 2026-11-30

The owner explicitly accepted the residual risk temporarily for the reviewed Phase 9C image `sha256:31fc61d7190224ce6a5de7bf5834b61ed7db1f83ced010118139be021721fc04`: 29 MEDIUM and 8 LOW Docker Scout entries, with zero CRITICAL/HIGH entries and no scanner-provided fixes at the recorded scan. Applicability limitations remain documented; no entry is suppressed or declared universally inapplicable. This local image ID must be mapped to the exact published ECR manifest digest during release; it is not itself a registry digest.

Reassessment is due at the end of Phase 10. Review the then-current code, dependencies and exact release image; fix applicable findings for which remediation is available, and obtain an explicit owner decision for any remaining no-fix/non-applicable findings. This acceptance does not waive required CI/security checks, accept new findings automatically or extend to a changed artifact without review. The owner decision permits continuing the agreed Phase 9C release preparation/publication sequence; migrations, grants, Terraform application and production runs retain their separately reviewed execution approvals. No publication or deployment is established by this decision.

### Phase 9C cloud release checkpoint — 2026-11-30

The reviewed image was published as ECR manifest digest `sha256:1c1a06ca1a32a7dff2a06be34eb2c45c2d6140eb95e67e4eadc5f5a8b657f925`, matching corrected local config ID `sha256:31fc61d7190224ce6a5de7bf5834b61ed7db1f83ced010118139be021721fc04`. ECR completed with four libssh entries for two distinct CVEs; installed `0.9.6-2ubuntu0.22.04.8` is the Ubuntu fixed version for [CVE-2026-59846](https://ubuntu.com/security/CVE-2026-59846) and [CVE-2026-59848](https://ubuntu.com/security/CVE-2026-59848). These discrepancies remain documented. The separately accepted Scout residuals retain the Phase 10 review deadline.

One migration ECS task stopped with exit 0, applied V30–V33 and validated all 33 migrations. Four missing narrow existing-role upgrades passed; existing input grants were reused. The subsequent final Terraform apply partially completed but stopped at Cognito: `FeatureUnavailableInTierException`, because refresh-token rotation is unavailable in the deployed LITE tier. No tier upgrade or blind apply retry occurred. Runtime revisions/schedule targets and the restricted manual task/session table were registered; cookie-context feedback Lambda updated. Read-only inspection confirmed all seven private routes still require the existing JWT authorizer. Cookie rollout is incomplete and feedback writes currently fail closed until the matching boundary is restored. No reassessment, provider acquisition or authenticated acceptance occurred. The existing weekday time/enabled state and disabled old Gmail schedule are preserved.

Recovery requires a reviewed Lite-compatible rotation configuration, unchanged two-hour server-side session safeguards and a fresh plan from the partial state. Do not reuse the previous saved final plan, rebuild/push the unchanged image, repeat migrations/grants or reopen bearer access as a cookie-session bypass. Private complete checkpoint and evidence: `/private/tmp/job-agent-9c-release-387ed82/RELEASE_CHECKPOINT.md`. Phase 9C remains open.


### Phase 9C session rollout recovery — 2026-11-30

PR #86 retained Cognito Lite with rotation disabled; its first recovery apply reached AWS but failed on the provider's null-versus-zero grace-period result. [PR #87](https://github.com/AlexS968/job-agent/pull/87), merged into main `1091a611c7ab8d96c2efcad01719d284cdd60b35`, explicitly sets zero. PR-head [CI run 46520908865](https://github.com/AlexS968/job-agent/actions/runs/46520908865) passed. This update records a completed deployment, not authenticated owner acceptance.

A fresh recovery plan from current state applied successfully: **14 added, 9 changed, 0 destroyed**. The previously published image and verified session ZIP were reused; no migration, grant, image publication, tier upgrade or acquisition was repeated. AWS route inspection confirms all seven private read/write routes use the cookie REQUEST authorizer. Anonymous HTTP checks denied all seven private routes; the page and exact source-matching browser-session asset returned 200, and anonymous `/session` returned `ENDED`. AWS omitted the authorizer TTL field in its read response; the configuration specifies zero, but independent live cache behavior has not been established.

Two diagnostic-script failures remain recorded: a missing optional AWS response field stopped the first before HTTP requests; an incorrect local asset path stopped the next after seven successful denial checks. Only the remaining asset/session checks were repeated successfully. Production reassessment, authenticated login/refresh/decision saving/logout and owner acceptance remain pending. Phase 9C remains open; current write functionality must be confirmed after sign-in. Evidence: `/private/tmp/job-agent-9c-release-387ed82/recovery-plan-2.json`, `recovery-apply-2.log`, `recovery-routes-2.json`, `recovery-authorizers-2.json`, `recovery-http-2.json`.


### Owner browser observation and deferred usability requirements — 2026-12-01

The owner confirmed that selecting All current observations displays stored vacancies and that a Needs clarification / salary unknown decision remains visible after saving. This is owner-observed persistence evidence, not an independent database comparison or full authentication acceptance. Current assessments and bounded production reassessment remain separate work; Phase 9C stays open.

The owner requested that the website open on all supported observations by default and offer clear bounded pagination. Record these together with the unreadable filter layout and verbose/duplicated card text for Phase 10.2, immediately after Telegram. Current code already fetches 20 rows per request using offset/limit and More; redesign its navigation rather than fetching all results at once. The authoritative default/filter/pagination requirements are in MASTER_PLAN.md, Owner page-usability decisions — 2026-12-01. No source code or deployment changed for this record.


### Completed stored-only production reassessment — 2026-12-01

The owner explicitly authorized reassessment of stored vacancies for Germany and Austria. After an expired AWS login stopped the first attempt before launch intent/task creation, the owner renewed the login. The reviewed restricted launcher then ran one ECS task per profile sequentially, with limit 500, application deadline 300 seconds and private resumable progress. Both tasks reached STOPPED with exit 0 and matching validated summaries: **317 examined, 317 current evaluations created, 0 already current, cursor 1067, moreAvailable false** for each profile. The 317 rows comprise 316 supported-source vacancies (194 LinkedIn, 98 Himalayas, 24 Solarisbank) and one synthetic record. No additional chunk was needed. No Gmail, Bright Data, historical enrichment, image publication, migration or grant operation ran. Owner feedback was not changed by this operation.

A subsequent reader-role aggregate query matched the current profile/criteria, source observation, input fingerprint and policy identities. Results for unexpired supported observations: 213 role candidates/unclear roles for each profile; Germany shortlist **29** (27 LinkedIn, 2 Solarisbank); Austria shortlist **2** (both LinkedIn). Current evaluations cover all 317 rows per profile. Three Himalayas observations are expired at verification time and remain stored outside the current browse set. These are rule/evidence results, not proof of personal work authorization or verified current availability of every posting. Historical evaluations are retained. The owner should reload the page to observe the new assessments; authenticated post-reassessment rendering has not been independently observed.

Evidence: private `reassessment/de.json`, `reassessment/at.json`, `reassessment-confirmed-summary.json`, `reassessment-de.log` (expired-login attempt), `reassessment-de-2.log`, `reassessment-at.log`, and `reassessment-results-counts.json` under `/private/tmp/job-agent-9c-release-387ed82`. The tasks are confirmed stopped; Aurora return to zero ACU was not checked in this operation. This completes the stored-reassessment item; do not repeat it solely because other acceptance items remain. Phase 9C remains open for its existing provider/session acceptance items, without adding scope.


### Single-new-posting Bright Data acceptance — 2026-12-01

The owner confirmed 5,000/5,000 free credits and zero usage, then saved the provider key in AWS Secrets Manager through the owner-operated hidden-input tool. The initial local AWS CLI stdin JSON failure and its offline SDK correction remain recorded privately. The key was not printed, committed or written as plaintext to a local file. Existing published image/session ZIP and schema/grants were reused. A reviewed fresh Terraform plan connected the one named secret to the batch execution role and registered a new existing pipeline revision; apply succeeded (1 added, 3 changed, 1 old revision destroyed). Schedule time/enabled state were unchanged. Current applied private overrides are `enrichment-trial-overrides.tfvars.json`; do not inadvertently use the earlier enrichment-disabled overrides for a future plan without reviewing that change.

The DB-only budget import succeeded: owner-confirmed 5,000 included/left, zero used, 4,997 reserved outside this acceptance plus the existing two-credit safety buffer, leaving capacity for exactly one input, with no paid approval. Validity/next manual review were conservatively capped at 2026-12-01T19:22:01Z; this is not an asserted provider renewal/reset time. The manual fresh-email intake persisted 7 new vacancies but exited 1 with `review_required=1` due to unsupported links in the message. Recognized cards remained durable; no replay/replacement intake was attempted.

During operator preparation/approval delays, the unchanged weekday 19:00 Europe/Berlin schedule ran with the reviewed configuration and one-record budget. It performed the provider acquisition; no additional manual enrichment task was launched. Task `764d835b9824465b8dc351d57dcfaf89` reached STOPPED, exit 0. Its summary reports 5 HTTP requests, 1 submitted input, 1 acquired result, 0 unavailable, 0 failures, COMPLETE. Database checks confirm exactly one input, one APPLIED batch and one returned record with zero record errors; the sole reservation is 1 free record, 0 paid records/0 paid micro-USD, still HELD pending actual accounting confirmation. This is not a live provider billing reading or a confirmed remaining balance of 4,999.

Selected new vacancy: LinkedIn job 4494520788, internal vacancy 1090, Senior Software Engineer, advertised employer Ladders, alert dated 2026-12-01. The provider-supplied formatted plain description is saved in full (1,903 characters, matching untruncated excerpt). Location is United States. It contains a stated annual USD 210,000–300,000 range; this is source content, not a normalized salary assessment. Relative wording `1 day ago` and the provider-derived timestamp remain RELATIVE_DERIVED rather than a verified publication instant. Availability remains UNVERIFIED. The source changed to linkedin-posting-content-v1 with retained provenance.

DE and AT evaluations both match the acquired source and current input fingerprint under rules-linkedin-location-v1 / country-linkedin-v1. Both are NEEDS_REVIEW, role UNMATCHED and country UNKNOWN: the text does not establish Java relevance or work from DE/AT. The current evaluator still reports SALARY_UNKNOWN despite the salary in the acquired text. This is an extraction/presentation limitation, not missing stored content; do not claim correct salary extraction, verified publication/availability or recommendation suitability. No evaluator/renderer change was silently added to this acceptance scope.

The protected page budget notice BUDGET_EXHAUSTED refers to the allocated one-record trial, not exhaustion of the account's 5,000-credit allowance. Ten fresh work items remain pending; new submissions stay blocked by the exhausted allocation and later its explicit expiry. Do not lift the cap or release the hold based on delivered-row counts alone. Owner dashboard/accounting confirmation and attributable settlement remain pending, as do authenticated post-acquisition card observation and the existing session acceptance items. Phase 9C remains open; acquisition/persistence/current-evaluation integration has real one-posting evidence. No historical vacancy was enrolled or acquired.

Private evidence under `/private/tmp/job-agent-9c-release-387ed82`: enrichment-trial-plan.json, enrichment-trial-apply.log, acceptance-budget.json/logs, acceptance-intake.json/logs (preserved nonzero exit), acceptance-new-work.json, acceptance-acquired-description.json, acceptance-scheduled-enrichment-events.json, acceptance-scheduled-task-status.json, acceptance-result-verification.json. Read diagnostics also retained these limitations: first queue read hit Aurora DatabaseResumingException and affected read was repeated; direct app-secret Data API read failed InvalidSecretException (password-only secret), so narrow SELECT-only verification used the existing migrator secret without changing any grant. No additional build, scan or broad suite was run.


### Confirmed one-record accounting settlement — 2026-12-01

The owner reported 4,999 free credits remaining after the one-record trial, confirming a one-credit reduction from the previously confirmed 5,000. The normal DB-only checkpoint import settled the exact completed batch/snapshot as 1 total record, 0 paid records and 0 paid micro-USD. The task reached STOPPED, exit 0 with its unique checkpoint summary. A separately reauthorized reader-role SELECT confirmed exactly two values: provider-confirmed remaining 4,999; temporarily reserved records 0. No balance was zeroed, no credit refunded or provider request issued by settlement or verification. The interrupted earlier status-read request is not claimed as executed; the two-number verification is the retained successful evidence.

The conservative remaining-allocation setting is unchanged: 4,997 credits reserved outside the trial plus the two-credit safety buffer leaves no authorization for additional submissions. This is a closed one-record trial, not account exhaustion or approval of ongoing acquisition. Actual provider usage, durable content persistence, current DE/AT evaluation identity and local accounting settlement now have evidence for this single posting. Remaining authentication/display limitations and the salary-extraction limitation retain their recorded scope; Phase 9C is not declared closed. Evidence: private `enrichment-trial-settlement.json`, `acceptance-settle-budget.json`, `acceptance-settle-budget-operator.log`, `acceptance-settle-budget-task.log`, `acceptance-settled-two-counts.json` under `/private/tmp/job-agent-9c-release-387ed82`.


### Owner closeout scope, bug register and working allocation — 2026-12-01

The owner explicitly moved the salary-extraction defect, page/default/pagination defects and unsupported LinkedIn alert links to Phase 10.2 as bugs. The shared register is docs/BUGS.md (BUG-001..BUG-006). It also records historical archive/default visibility, verified automatic monthly renewal of the provider's 5,000-credit allowance and delivered exhaustion warnings. Current manual accounting and page-only notices do not satisfy the automatic-renewal/push requirements. No archive or reviewed-state mutation was performed; opening alone still does not create an owner decision. Historical acquisition remains prohibited.

The owner requested ordinary new-posting operation against the verified remaining free allowance. One DB-only working-checkpoint task stopped exit 0. Reader verification confirmed provider-confirmed left 4,999, outside allocation 0, held records 0 and no open BUDGET_EXHAUSTED notice. With the existing two-credit safety margin, 4,997 new inputs are currently reservable. There is no paid approval. This manual working checkpoint expires 2026-12-30T23:59:00Z, a conservative manual-review cutoff preceding the next month, not an asserted provider-reset timestamp. Since 2026-12-01 enrollment and the existing weekday schedule are unchanged. Existing old vacancies are not enrolled; fresh pending work can proceed at subsequent scheduled runs. Do not claim automatic monthly renewal or exact exhaustion at 5,000; BUG-005 covers these gaps.

A live in-app browser check observed successful hosted sign-in, reload retaining login and the same absolute deadline, explicit logout followed by /session ENDED and private /vacancies Unauthorized, then successful hosted re-login with a new session deadline. No token, cookie, CSRF value or private owner identity was exported. New MFA was not independently exercised (hosted SSO was reused). Reload is not proof of an OAuth refresh: a live forced refresh remains pending; existing synthetic/real-DynamoDB local refresh and deadline checks are retained without repeating them or claiming a two-hour physical wait.

The requested independent Claude Code audit is not executed: no claude executable was found on the active PATH or the common local install locations. A read-only audit prompt is prepared privately; the owner's IDE/terminal setup is being clarified. Phase 9C remains in closeout pending the final live refresh check and requested independent audit. These are the fixed closeout items; do not silently add functionality or run broad suites/scans/builds. Evidence: acceptance-working-budget.json/logs, working-budget-verified.json, session-ui-closeout-observation.json and claude-code-audit-prompt.txt under the retained private release directory.


### Final live session-refresh check — passed, 2026-12-01

The owner executed the reviewed same-origin GET /session, POST /auth/refresh and GET /session sequence in Chrome. The supplied console screenshot reports **refreshHTTP 200, session ACTIVE, expiryUnchanged true**. This verifies a real server-side refresh while preserving the original absolute session deadline; it supersedes the earlier pending-live-refresh status. No cookie, CSRF token, OAuth token or owner identity was exported. No vacancy/provider request, paid action or production configuration change was made by this check. A physical two-hour wait was not performed; existing automated expiry-enforcement checks remain the evidence for that boundary.

Together with the prior live reload, logout/Unauthorized and re-login observations, the fixed session-closeout checks are now complete. Their success does not resolve the repeated authenticated /vacancies HTTP 502 failures visible in the preceding screenshot; those are registered as BUG-007 with unknown cause and explicit audit triage, not silently described as fixed or preaccepted for a later phase.

No new source implementation is added to this closeout. Next follow the owner's agreed transition: Project Handover Summary, role/workflow and instruction-file alignment, then Claude's independent comprehensive audit of **Phase 9A/9B/9C**, consolidated finding decisions, scoped fixes/re-review if needed and official whole-Phase-9 closure before Telegram. Phase 9 is not declared closed by this session result. Evidence: owner screenshots at 19:58:01 (list 502) and 19:59:53 (refresh result), plus the private session-ui-closeout-observation.json in the retained release directory. No audit or new test suite was executed in this update.
