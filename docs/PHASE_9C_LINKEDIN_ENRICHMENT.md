# Phase 9C: bounded LinkedIn posting enrichment

Shared-release preparation, 2026-11-30: the inspected base is merged main
`5319dfb77bd3fc7b69a04e73fc2538460d28032d` (PR #83). Historical implementation/check
snapshots below are not deployment acceptance. The [master plan](../MASTER_PLAN.md)
and [Step 6 stored-evidence/shared-release procedure](PHASE_6A_PAGE.md#phase-9c-step-6-stored-evidence-repair-and-shared-release)
govern the current release. Historical vacancies consume no Bright Data allowance:
no automatic historical enrollment, acquisition or Gmail repair. A provider request
for an older vacancy needs a specific owner request and confirmed allowance. No
provider/account call, production inventory/repair, AWS mutation or paid request is
authorized by this documentation.

## Superseding owner budget decision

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
7. One separately approved controlled cloud acquisition/session verifies counts, safe replay, immutable full/fallback provenance, current input identity, notifications/backlog visibility, country uncertainty and preserved feedback/history. Reconcile actual provider accounting afterward. Async retrieval may need another explicitly approved invocation; do not quietly add one. Require stopped tasks and return to idle. Historical backfill remains separately selected/budgeted/approved and is not enabled here.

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
