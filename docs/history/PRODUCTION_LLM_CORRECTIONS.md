# Phase 10.3 | Consolidated production LLM corrections

> Historical record. Phase 10.3 — CLOSED. See the [production operator guide](../PRODUCTION_LLM_HANDOFF.md) for current behavior.

Status: uncommitted corrected backend and frontend for targeted independent
re-review. The reviewed 35 backend and 12 frontend files were verified and
preserved byte-for-byte before correction. Original source receipt and all
prior evidence remain under the previous handoff directory. Runtime activation
remains disabled; no provider inference, AWS operations or publication occurred.

## Disposition

| Finding | Implemented correction | Focused evidence |
|---|---|---|
| D1 | Require the trusted active OWNER account and its exact active Cognito identity, in addition to the existing DECIDE scope. Record the immutable actor account UUID with dictionary events. The existing account resolver already limits Cognito to OWNER; V61 now enforces the single-owner constraint explicitly even if DECIDE expands later. | A tester with an explicit unexpired DECIDE grant is denied with unchanged dictionary revision; owner accept/link/reject and exact replay succeed. |
| D2 | Immutable first activation UTC cutoff recorded by V61 on the first enabled transition. Original source intake timestamp, inclusive cutoff, Berlin seven-calendar-day expiry, newest source timestamp/ID/work-ID ordering. Earlier work and expired work are retained as terminal states. Disable/re-enable cannot reset the cutoff. | PostgreSQL exact cutoff, expiry and reactivation tests; real concurrent pre-activation intake transaction committing its capture after activation is ineligible. Attempt cap counts every reservation. |
| D3 | Recheck actual owner profile decisions and current source context at reservation. Any current NOT_INTERESTED in an authorized owner profile prevents shared provider spend; an INTERESTED vacancy remains eligible when baseline conditions hold, including a deterministic Skills blocker. Current candidate/policy screening and duplicate unchanged source evidence prevent paid work without deleting prior results. | SQL Interested + deterministic blocker, current NOT_INTERESTED, NOT_CANDIDATE and unchanged text gates; old calculation preserved, skipped items have no new attempts. |
| F1 | Restrict authority and alternative connectors to the actual term clause, bounded by sentence/list and independent conjunction delimiters. Require exactly one evidenced term in each OR branch. | Flat EN/DE positive independent groups and split/incomplete alternatives; structured capture regression. |
| F2 | Return stored evidence when only dictionary/inventory revision is stale. Resolve current suggestion status and revision live, hide stale assessment/target/floor and mark match PENDING_REFRESH. The UI reloads the same page after successful or definitive conflict responses. A verified 409 SKILLS_CONFLICT discards only the exact retained lease; ambiguous writes retain exact original bytes. | SQL consecutive decisions and cross-card live known/stale states; frontend sequential success, definitive conflict and lost response, plus exact replay tests. |
| F3 | Server-owned alias/technology version resolver, exact alias priority, bounded recognized suffix or compact C++ version, shared by live UI, Java and direct write guard. Source quotes and version/years constraints preserved. | Java 17, Spring Boot 3 and C++17 resolve; direct ACCEPT/LINK collisions denied while stale, meaningful larger digits remain unresolved. |
| F4 | Typed provider error envelopes distinguish proven rate-limit rejection, configuration failure and ambiguous failures. 429 with expected error envelope and no usage can be retried after one hour, at most three total attempts, and stops the current batch. Config failure blocks further admission until explicit `provider_resume_at` review; malformed or 5xx/529 and timeouts retain reservations. All attempts count toward the controlled three. | Unit HTTP 400/401/403/429/5xx/529, malformed body, timeout/transport failure; actual PG released 429 reservation, delayed bounded retry, configuration stop and uncertain claim reservation. |
| F5 | Store bounded group-index/reason diagnostics with validated groups. Codes cover quote, cue, name/kind, connector/split, group/doc bound and validator errors. No raw model output, exception messages or personal fields in diagnostics. | Partial retention, exact codes and 64-group bound tested. |
| F6 | Paid admission precedes stale comparison drain. Free fallback screening has a bounded initial window; existing maximum advisory duration, paid envelope and primary Skills/digest deadline separation remain. | Controlled clock/ordering with repeatedly stale comparisons verifies a paid attempt before comparison work. |
| F7 | One SQL effective work-state decision drives claim, backlog and reader state. Free fallback screening is paged, terminal stale/pre-cutoff/expired/duplicate/candidate work is retained; transient access, rejection reversal, competition and retry wait can recover until cutoff age. Claim loops beyond a skipped first page. No credential read when there is no eligible post-screening work or admission is blocked. | PostgreSQL cutoff/rejection/duplicate, actual role queue and newest reservation tests, frontend explicit states. Live backlog throughput on production data remains a release observation. |
| F8 | Separate high-tier safe reservation from usage-based estimated micro-USD settlement; 100k input tier boundary, rounded once after summing. The ledger label is estimated, not actual billing. | Unit 100,000/100,001 and fractional/cache bounds, PG settlement and reservation accounting. |
| F9 | PostgreSQL authoritative normalization using NFC and explicit Unicode root ICU collation; Java comparison reads canonical key and resolved ID from SQL, frontend validates normalized lowercase NFC. No deterministic dictionary normalization changes. | Real PostgreSQL 17.11 non-ASCII uppercase/composed/decomposed equivalence, alias collision guard. Actual RDS ICU/locale check remains pending. |
| F10 | Keep primary LinkedIn identity unchanged while structural supplementary capture affects future deterministic input as intended. No historical recapture. Evaluation scanner stop guard is distinct from active ScoringRequirements. | Java About You/C++14 fixture REQUIRED/BLOCKER at level zero; SQL historical deterministic calculation byte-equivalent before/after migration and source changes. |

## Effective contract and operational notes

`first_activated_at` is set once by the database when `enabled` first becomes
true. Capture may continue while disabled and in-flight intake begun before
the boundary is excluded regardless of commit or retry time. Eligible work
must be from intake on/after the cutoff and before the Berlin calendar date
intake + seven days. The three controlled attempts are therefore fresh work,
including any typed rejections or uncertain attempts. No manual reset on
re-enable. Work outcomes and budget rows are retained. The separate IAM D2
proposal and fingerprint have no change.

The queue is deliberately owner-only for this release. A manual NOT_INTERESTED
in any authorized owner profile suppresses a shared paid call even when the
other profile would otherwise qualify it; this is the conservative interpretation
of the approved no-spend rule. Reversing the manual decision can make pending
work eligible within its original seven-day window. Prior accepted evidence
remains readable through the authorized current-source contract, including
manual-rejected sources that still meet the other existing baseline restrictions.
Per-account dictionary extensions and multi-account spend policy remain a
future multi-account phase requirement.

`skill_llm_read` includes `comparisonStale:true` for revision-stale stored
comparison material, with live dictionary revision and alias/rejection state.
Stale numerical conclusions are suppressed, so consecutive decisions do not
need a weekday refresh. `PENDING_COMPARISON` remains appropriate where no
comparison exists or qualification validity has expired. Source identity,
profile access and assessment semantics are preserved. Version recognition is
narrow and alias-based; exact reviewed names with meaningful digits win first.

The reviewed Haiku tiers are $0.10/$0.50 input/output below or at 100k input
and $0.50/$2.50 above 100k, per million tokens. Reservation stays on the
higher tier with input envelope and maximum output. For exceptional cache usage,
settlement uses a conservative maximum 2x input rate for cache creation and
0.1x for cache reads. The Architect subsequently verified the official tariff and error contract;
the A1–A2 section records the corresponding narrow rejection correction. A 5xx/529, missing
error body, missing required usage or uncertain delivery cannot release a
reservation just because a status arrived. Configuration failure stops future
claims until authorized operator review sets `provider_resume_at` later than
the failed attempt; this does not replay the failed source or reset the validation
attempt count. An over-reservation estimate discrepancy stops further admission.

## Focused evidence

- Java offline `AdvisoryContractTest,AdvisoryRefreshServiceTest,AdvisoryPipelineIT,BrightDataLinkedInAdapterTest`: 24/24 PASS, one real isolated PostgreSQL 17.11; app-role use and concurrent cutoff/settlement demonstrated.
- SQL `AdvisorySqlTest`: 3/4 first PASS. Fourth failed during tester fixture setup because a required synthetic grant expiry was absent. Only the corrected D1/F2/F3/F9 test and added D3/F10 regression ran again, 2/2 PASS. Five distinct SQL tests pass. No earlier successful SQL repeated.
- Python handler, permissions and connected advisory fixture: 8/8 PASS.
- Frontend TypeScript PASS; comparison/recovery 101/101 PASS, including new consecutive decision/conflict/lost-response assertions. No browser process executed.
- Both repositories pass whitespace checks. Exact commands, actual exit codes, log hashes, final changed-source hashes and incremental patches accompany this handoff. No broad suite or external operation was run.

## N1 narrow correction after targeted re-review

The reviewer closed D1–D3/F1–F10 and identified one residual D3 issue: a
DUPLICATE recapture hid prior paid evidence. V61 now resolves the current
source's effective extraction once for reads, protected writes and free Java
comparison refresh. A same-vacancy identical capture reuses the newest earlier
READY/PARTIAL extraction (finished_at, then work ID), while a current own
READY/PARTIAL extraction has priority. The current source remains the authorized
context; the extraction ID belongs to the validated prior document. Comparison
freshness now includes current source ID, revision and title, suppressing stale
match conclusions until recomputed. DUPLICATE without reusable evidence remains
explicit and empty. No paid attempt, budget, deterministic Skills v2, ranking,
exclusion or frontend behavior was changed.

Focused N1 verification: complete AdvisorySqlTest 7/7 PASS and real PostgreSQL
AdvisoryPipelineIT 1/1 PASS under the runtime roles. The initial SQL 5/7 result
was caused by two synthetic fixtures failing to restore the normal invalidated
evaluation-input projection; the corrected complete class passed. Actual
recapture and subsequent decisions/replay/free refresh preserve the full attempt
and budget snapshots and provider send count. The finalized V61 digest is
`dabe660c9b0c401e4c8327f72482eaa42e2384286ab1f7373578cf84b632555f`.
Previously reviewed evidence is preserved; broad verification remains pending.

## A1–A2 Anthropic rejection handling

The Architect verified the official Anthropic [error contract](https://platform.claude.com/docs/en/api/errors), [rate-limit headers](https://platform.claude.com/docs/en/api/rate-limits) and [billing guidance](https://support.claude.com/en/articles/8977456-how-do-i-pay-for-my-claude-api-usage). Existing reviewed Haiku 5.5 pricing and reservation bounds remain unchanged.

HTTP 402 pauses paid admission through CONFIGURATION_FAILED. Only a strictly parsed billing_error envelope with a message and no usage can settle to zero; invalid or ambiguous 402 retains the full reservation. A confirmed 429 rate_limit_error with details.error_code=enforced_spend_limit_reached also pauses admission and schedules no retry. If usage is present, the reservation is retained. Operator review must set provider_resume_at later than the failed attempt before new paid admission. Failed work and attempt history are retained; recovery does not reset attempt ceilings.

Ordinary confirmed 429 releases its non-billable reservation. An explicit x-should-retry=false terminates the work as PROVIDER_REJECTED without scheduling a retry. Otherwise valid retry-after delta seconds or HTTP dates are carried to PostgreSQL, where the stored timestamp is at least the provider deadline. Missing or malformed values use the existing one-hour delayed fallback; multiple values use the latest applicable bound. Delays beyond seven days, including numeric overflow, terminate the work without retry rather than shortening the provider deadline. Existing per-work three-attempt maximum, controlled validation ceiling, batch stop and seven-calendar-day eligibility cutoff remain in force. Ambiguous responses, timeout, malformed errors, HTTP 5xx and 529 retain reservations.

V61 already grants the required retry_after column access and provides both admission fences; no migration or permission change is required. No frontend or live operations are included. Accepted broad evidence remains preserved. The focused offline Maven command `./mvnw -o -B -Dtest=AdvisoryGatewayTest,AdvisoryContractTest,AdvisoryRefreshServiceTest,AdvisoryPipelineIT test` exited 0 with 14/14 tests, including the actual application role on PostgreSQL 17.11. The tests verify release and retention of both budget reservations, provider-directed scheduling, manual recovery, retry veto, three-attempt bounds and unchanged accounting for existing response failures.

## Next gate

The owner accepted the independent D1–D3/F1–F10/N1 review and broad offline verification. A1–A2 have focused verification on the final backend bytes; the broad evidence remains applicable to the unchanged components. Keep backend-first delivery, hosted connected Chromium, CI/Sonar/security scan, reviewed exact IAM reconciliation, production locale and separately owner-approved live validation as pending gates. Verify real current sources, complete browser lifecycle, correct costs and observed throughput before accepting production activation. No commit/push/PR by the implementer.
