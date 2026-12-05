# Shared clarification reasons — Phase 10.1 checkpoint 2

Base: `e8b9a7a44e141a5d7c07eef289eda472447f6c33` (merged Back-navigation PR #103).
Branch: `codex/shared-clarification-reasons`. V45 is additive and unapplied by this
implementation task. No historical feedback or prepared request is rewritten.

## Shared persisted contract

`review_feedback.owner_reasons` and `telegram_decision_requests.reasons` are nullable
JSON arrays. NULL means legacy scalar semantics: `review_reason_set` reads a non-null
scalar as a singleton and an absent scalar as an empty set. New multi-reason saves
retain the first canonical element in the scalar field for old-client compatibility.
The array, not that scalar compatibility field, defines the complete saved payload.

Fixed NEED_MORE_INFO order:

1. WORK_COUNTRY_UNCONFIRMED
2. SALARY_UNKNOWN
3. REMOTE_POLICY_UNKNOWN
4. ROLE_DETAILS_UNKNOWN
5. OTHER

NEED_MORE_INFO requires a nonempty subset. INTERESTED remains no reason;
NOT_INTERESTED remains exactly one existing applicable reason. No new categories.
Pure database helpers and constraints enforce canonical, distinct, allowed arrays and
the scalar/set correspondence. The feedback constraint is NOT VALID to preserve any
pre-existing malformed legacy row without rewriting history; it enforces every new
INSERT/UPDATE. The existing scalar constraints remain in place.

HTTP accepts exactly the existing fields plus either `reason` or `reasons`, never
both. Duplicate IDs, invalid IDs/types, empty clarification sets and mixed forms return
400. Valid array input is canonicalized in the fixed order. The server returns both
the scalar compatibility representation and the complete canonical `reasons` array.

Examples (same review-v1 source context, profile and namespace rules):

```json
{"decision":"NEED_MORE_INFO","reasons":["WORK_COUNTRY_UNCONFIRMED","SALARY_UNKNOWN"]}
```

Legacy input `{"decision":"NEED_MORE_INFO","reason":"SALARY_UNKNOWN"}` remains
valid. A legacy retry against an already saved two-reason request conflicts, even
when its scalar equals the compatibility scalar. Same UUID and the same complete
canonical payload replay without a new row; a changed set/context/profile/decision
conflicts. The old scalar INSERT remains available; the set INSERT is derived from
it and retains the same context and INSERT-time DECIDE predicate. Legacy prepared
Telegram requests keep their original UUID/context and singleton meaning.

## Telegram and website

For clarification, reason buttons toggle draft selections with check marks. No
feedback is written by toggles. Empty selection has no Save action; forged Save is
invalid. Save seals the canonical set and request before a separate claim/write.
Cancel changes the draft state without feedback. Prepared reason sets become
immutable alongside the original complete request identity. Confirmation, current
cards, pending/recovery screens and My decisions display every selected reason.
Interested confirmation and the single Not a fit reason retain their old behavior.
Back/Next, counters, namespaces, review-v1 and delivery fencing are preserved.

Fixed copy: EN Save, DE Speichern, RU Сохранить; reason selection explains that one
or more clarification reasons must be selected before Save. The five existing
translated labels are unchanged. The renderer reserves footer space for all reasons;
optional source-detail text still obeys the existing card-size limit. This does not
change skill extraction or introduce the Phase 10.3 skills presentation work.

The English website uses a labelled fieldset/legend and nested checkbox labels,
explicit Save and draft Cancel. It retains the full frozen payload in existing
session storage before sending. Reload restores old scalar and new set requests;
retry sends the same retained UUID/payload. Cancel cannot discard an unconfirmed
prepared request; existing reconciliation/retirement remains explicit.

Current cards show complete sets, including Telegram-created decisions. A lazy
Decision history control uses the existing GET /vacancies route with
`history=decisions`, profile, vacancyId and optional before ID. It is an owner-scoped,
BROWSE-authorized keyset read (20 results plus a look-ahead). Cards and history share
feedback_owner_sql and owner_parameters: current rows match the resolved owner
namespace; context-less legacy rows are attributable only when the nonempty private
LEGACY_FEEDBACK_OWNER_SUB binding matches that owner. This rule also applies with
account foundation disabled. History does not read agent_accounts or need new grants.
More history is explicit; it does not load
full history into vacancy-list responses or create a new API Gateway route. No site
redesign, website language expansion or new infrastructure is included.

Example interaction: select Salary unknown + Remote policy unknown; toggles show
check marks and do not save. Save confirms both. Next/Back retains both and K does not
decrement twice. A revision appends a new row with a new UUID and its own complete set;
prior sets remain visible in history.

## Permissions and coordinated release

V45 grants only the two pure set-helper EXECUTEs to existing app/reader/writer roles,
reader SELECT(owner_reasons), and writer SELECT/INSERT(owner_reasons). Existing worker
entrypoints suffice and remain the only worker functions; no worker upgrade, account
bootstrap, secret operation or credential rotation is needed. Operator grant metadata
includes the additional column/helper rights. Applied V34–V44 are unchanged.

Deploy V45 before the matching page/feedback and Telegram worker archives in the
single coordinated release after review and successful CI. Do not deploy the new
array client against old schema/server. Preserve full pending payloads and feedback
history during forward recovery. No intermediate deployment is required. Checkpoint 3
working-message/Start and latency work remains separate.

## Verification status

Implementation is uncommitted. Focused offline and local database execution logs,
including failures/corrections, live outside Git under
`/private/tmp/job-agent-reasons-evidence/`. The resource-intensive PostgreSQL/Maven
sequence was approved and executed using existing local images. Python passed
`--pull=never`; Maven used offline mode and LocalImagesOnlyPullPolicy (confirmed in
its log). No image or dependency download was performed.

Final focused results:

- PostgreSQL main: 26/27 initially passed. The reader/writer fixture created roles
  after migration and omitted the new column/helper permissions. Two affected
  retries identified and corrected those fixture omissions; the final real SET ROLE
  reader/writer test passed. Production ACLs were not broadened to bypass the checks.
- PostgreSQL reordered run: all five shared-reason tests passed, including concurrent
  save. A subsequent strengthened constraint/failure-recovery test also passed;
  invalid arrays were tested with actual INSERTs, not only helper calls.
- Offline Maven: 92 Surefire tests and 21 BatchStartupIT tests passed, BUILD SUCCESS.
  JaCoCo warned that execution data for two classes did not match; this run therefore
  does not establish a fresh coverage percentage.
- Offline handler: 39 tests passed, plus the added history test passed after fixing
  its missing re import. Client presentation/session/browser checks: 53 passed.
  Telegram browsing: 19 passed; decision/copy tests: five passed.
- Operator checks: 21 passed plus the affected corrected grant-count assertion passed.
  These used an SDK stub and mocked clients because boto3 was unavailable; they are
  not validation against the real SDK. No dependencies were installed.

Earlier failures remain in the evidence directory: legacy UI expectations were
updated for explicit checkbox Save/Cancel; a missing boto3 import prevented the first
operator run; the new history test needed re; operator grant-count expectations
needed the new idempotent helper grants; database fixture ACL omissions needed the
matching post-migration-role permissions. Only affected checks were repeated.

Review B1 correction: the exact history statement is exposed as FEEDBACK_HISTORY_SQL
and used by both the handler and the new reader-role integration test. The affected
offline handler suite passed all 40 tests. The new PostgreSQL test passed under
job_agent_page_reader using the exact production statement; it covers current/other
owners, permitted/denied legacy attribution, full reason sets, scope/order and denied
account-table access. Execution used the local image with --pull=never and harness
cleanup. The final git diff --check passed.
Earlier history coverage was FakeDataApi only; those historical results remain above.
Real browser, remote CI and deployed cross-interface acceptance remain release checks.
No production/AWS/Telegram calls, backfill, image build/scan, Terraform, deployment or
Git publication is authorized or performed by this task.
