# Telegram browsing counters

Implementation base: `f6413ec582932fddd1db0c8bba50821acc8240c5`.
Branch: `codex/telegram-browsing-counters`. Uncommitted; not deployed.
The separate release-runbook edit and unrelated cache directories are preserved.

## Contract

Opening For review or Needs assessment captures the eligible IDs in descending
vacancy-ID order. V43 stores one active ID-only membership per account, its UUID,
profile/mode, original ordinals, total and cursor. Neither descriptions nor fact
payloads are copied. Membership insertion, navigation and the update receipt share
the existing atomic process transaction. Duplicate updates cannot recapture a list.

M is immutable for that snapshot. N is the original ordinal of the current member;
only explicit Next advances the cursor. New arrivals require a fresh Show. Missing
or newly ineligible members keep their positions but are skipped by Next, so 1 of
10 can be followed by 4 of 10. END has no invented N=M. An exhausted cursor does
not wrap. A previously skipped entry becoming eligible behind it requires reopening
a fresh list to view it again.

K is dynamic: captured members currently admitted to that list mode with no latest
saved decision for the profile/account namespace. All three decision types count.
Opening a card does not. Revisions and exact retry cannot decrement twice because
there is no decrement counter: K is derived from persisted feedback. Unavailable
or otherwise ineligible members contribute zero; revived eligible undecided members
can contribute again. At END, K can remain positive for earlier entries passed
without deciding. This does not imply there are more eligible entries ahead.

`telegram_selection` is the shared V42 admission relation for capture, exact-ID
checks and K/Next. Limited requests start from an exact ID or snapshot membership,
not the historical vacancy set. The query projects admission fields only, without
loading complete facts/descriptions. Existing indexed latest-feedback lookup is
retained. Counts are prepared from committed state visible to each SQL operation;
there is no claim of continuous real-time synchronization with other clients.

Details/Collapse retain the ID and context fencing. Saved confirmation remains
through expansion until Next, including a safe unavailable placeholder. A delayed
ordinary reply rechecks authorization, admission and source context. It never picks
a replacement ID or advances N. A proven-unsent retry can display the same member
again if it has become eligible and its context still matches. Uncertain delivery
is not blindly retried.

A missing or mismatched snapshot is not an exhausted list. Next/Refresh on an
ordinary pre-V43 card or a recovered decision from a replaced snapshot uses the
existing Menu state with a REOPEN_LIST notice, working For review / Needs assessment
buttons and no counters. Saved decisions and their exact request identities remain
intact. Historical My decisions navigation retains its independent contract.

Refresh of an ineligible current member in a valid snapshot uses UNAVAILABLE,
retaining the member, original cursor and membership; Next and Menu remain available.
It neither substitutes another card nor advances. END in ordinary browsing is
reserved for an existing matching snapshot with no eligible entries ahead.

Counter-origin feedback writes additionally enforce current source/list admission
inside the guarded INSERT statement. A latest saved decision is ignored only for
this admission check, permitting an explicit revision on the saved card; current
availability, role/geography and context checks remain required. Authorization is
still enforced at INSERT, and exact saved-request replay precedes new-write checks.
Historical My decisions keeps its independent existing revision contract.

Counters are reply metadata, outside review-v1 and its hash. Prepared display
metadata keeps the originating list UUID/mode. Recovery from a replaced list cannot
borrow the new list's counters; the old request and its exact retry remain intact.

## Lifecycle and permissions

A new Show replaces the active snapshot. Explicit profile selection and My decisions
close it. Menu/Help do not create or refresh membership. Implicit profile fallback
also closes a mismatched snapshot. Membership references navigation for cleanup;
its vacancy IDs deliberately do not cascade on physical vacancy deletion, which
must not reduce M. Account/navigation deletion cascades membership cleanup.

There is no new TTL, cap, cleanup scheduler, service, transport call or infrastructure.
Storage and K work scale with the active membership, O(M). Snapshot creation failure
rolls back completely, retaining the preceding snapshot. The 1000-member regression
checks that card/page response limits do not silently truncate membership.

The existing four browsing runtime EXECUTEs remain sufficient. New helpers and the
membership table revoke PUBLIC and inherited app/reader/writer/worker privileges.
No runtime direct table access or additional helper execution is granted. All
SECURITY DEFINER functions use qualified objects and pg_catalog,pg_temp search_path.

V42 selection and its boundary, approved D1 historical-data policy, namespaces,
feedback history, existing keyboard, source facts and evaluation/ranking are not
changed. Seven Java migration-count assertions become 43. The renderer adds the
approved EN/DE/RU N/M and K labels, unavailable/END explanations and Help text;
normal-card actions and existing message/response limits remain unchanged.

## Minimal release and recovery

Use the existing coordinated combined release process to apply the prerequisite
migrations, including V43, and update the worker's renderer archive. Do not assume
corrected intake is already active in production. Read the boundary through the
existing protected operator access:

```sql
SELECT started_at, vacancy_ceiling FROM public.telegram_intake_boundary;
```

If no boundary exists, activate corrected intake during that combined release,
after the coordinated code rollout, and read it back:

```sql
SELECT * FROM public.telegram_start_corrected_intake();
SELECT started_at, vacancy_ceiling FROM public.telegram_intake_boundary;
```

Repeating `telegram_start_corrected_intake()` preserves the existing boundary.
Never reset or move it, delete it, or insert the row manually. Local fixtures are
not production activation evidence. No historical backfill, reevaluation,
credentials, permissions provisioning, linking or new resources are required.
Old screens without a snapshot need a fresh Show for counters; historical/pre-V43
pending requests can recover without counters.

If rollout fails, retain migrations, snapshots, requests and feedback, keep transport
disabled while correcting the release, and retain the existing browser path. Do not
reset the intake boundary or erase decision history to recover counter state.

## Focused evidence — 2026-12-05

Logs and synthetic rendered examples are outside Git at
`/private/tmp/job-agent-counters-evidence/`. All tests use synthetic data only.

- Offline Python: browsing 17, decisions 4, worker 17 passed. Browsing was repeated
  after adding real-fixture/max-bigint counter headers and after saved-placeholder
  copy; all repeats passed. No ERROR card was accepted to meet the size bounds.
- `postgres-main-1.log`: 21 tests, 20 passed / one new fixture assertion failed.
  The fixture tried PROFILE_AT directly from Menu instead of opening Profiles.
- `postgres-affected-2.log`: only that test repeated after fixing the fixture; passed.
- `postgres-reordered-3.log`: five tests passed in the agreed repeated order,
  including committed Show/Next and save races, reliable cleanup and 1000 IDs.
- `postgres-selection-4.log`: V42 admission matrix passed after projecting only
  admission fields in the shared helper; no selection/evaluation policy changed.
- Earlier rich-page check retained 20 cards at 62,120 serialized bytes and 18
  real-fixture EN/DE/RU renderer cases. Offline real-fixture rendering additionally
  tests counter headers using maximum bigint values within 3500 UTF-16 units.

Final remaining run results are recorded below before handoff. No cloud/production
operation, release-image build, scan, deployment, Git commit, push or PR is authorized
or claimed here. The pre-existing release-runbook edit is outside this increment.

- `maven-5.log`: 93 Surefire tests and 21 BatchStartupIT tests passed, BUILD SUCCESS.
  The log confirms the configured LocalImagesOnlyPullPolicy. JaCoCo warns that
  execution data for CandidateInput and AssessmentOutcome does not match; no fresh
  comprehensive coverage metric is claimed, and no unrelated coverage rerun was made.
- `postgres-unsent-retry-6.log`: only membership/changed-entry testing repeated after
  same-ID proven-unsent revalidation; passed, including the 1000-member case.
- Final offline browsing repeat: 17 passed, including the selected-list label and
  saved confirmation on the unavailable screen. `git diff --check` passed.

Executed resource-intensive commands, in order (all from the stated worktree):

```sh
docker image inspect postgres:17.11-alpine testcontainers/ryuk:0.14.0 softwaremill/elasticmq-native:1.7.1 --format '{{.RepoTags}} {{.Id}}'
PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest discover -s infra/page -p test_sql_integration.py -k test_telegram_counters_ -k test_telegram_selection_ -k test_telegram_c1_ -k test_telegram_c2_ -k test_himalayas_facts_
PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_decisions_retry_and_isolation
PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c2_exact_retry_and_uncertain_delivery infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c2_concurrent_save infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_concurrent_show_next_and_save infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_decisions_retry_and_isolation infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_membership_and_changes
PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_selection_matrix_and_geography
TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 ./mvnw -o -B '-Dtest=SyntheticIngestionIT,LeverIngestionIT,OutboxMigrationIT,OutboxIT,GreenhouseIngestionIT,RuleEvaluationIT,HimalayasIntakeIT#newIntakeEvaluationAndTelegramSelectionPreserveHistoricalBoundary' -Dit.test=BatchStartupIT verify
PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_membership_and_changes
git diff --check
```

Executed offline Python commands (browsing repeats described above):

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s infra/telegram -p test_browsing.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s infra/telegram -p test_decisions.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s infra/telegram -p test_worker.py
```

The additional no-index whitespace check for new files found one whitespace-only
line in V43. It was cleaned and the check repeated; no functional test rerun was
needed for that whitespace-only correction.

## Counters review corrections — B1/B2 only

B1 corrects release instructions: production activation is not assumed. During the
combined release, use telegram_start_corrected_intake() if no boundary exists and
read it back; repeats preserve it. Never reset/move/delete or manually insert it.
B2 distinguishes absent snapshots from exhaustion, and keeps Refresh on an
ineligible member at its captured position with usable Next/Menu actions.
No performance optimization, coverage rerun, evaluation or counter redesign is
included. The O(M) scaling and earlier JaCoCo warning above remain non-blocking
observations, not newly verified performance/coverage claims.

Follow-up evidence is under
`/private/tmp/job-agent-counters-evidence/review-b1-b2/`:

- Offline browsing 18, decisions 4, worker 17 passed.
- `postgres-main.log`: six tests ran. The three existing compatibility/auth/retry
  tests passed; the three new tests had five failing subcases. Fixtures incorrectly
  expected boolean `true` instead of psql `t`, and an input URL edit did not create
  a stale review-v1 context. The fixture now creates a new normalized revision and
  matching current evaluation, without weakening constraints or context validation.
- `postgres-affected.log`: only the three corrected new tests repeated; passed.
- `postgres-reordered.log`: the same three passed in reverse order, with rollback
  isolation. Recovery covers both Cancel and save before Next, exact replay and a
  working fresh Show; legacy navigation exercises both list buttons. Refresh proves
  unchanged UUID/cursor/membership, explicit Next to a later member and genuine END.
- Each PostgreSQL command used the existing local image with harness --pull=never
  and container cleanup. No image inventory or downloads were repeated.
- `git diff --check` and new-file whitespace checks passed. The separate release
  runbook edit remained unchanged. Maven, broad suites, cloud operations, deployment,
  builds/scans, commit and push were not run in this follow-up.

Exact PostgreSQL commands:

```sh
PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_recovery_replaced_snapshot_requires_reopen infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_legacy_card_requires_reopen infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_refresh_ineligible_retains_cursor infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_decisions_retry_and_isolation infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c2_exact_retry_and_uncertain_delivery infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_c2_decide_authorization_and_context
PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_recovery_replaced_snapshot_requires_reopen infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_legacy_card_requires_reopen infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_refresh_ineligible_retains_cursor
PYTHONDONTWRITEBYTECODE=1 JOB_AGENT_TEST_NO_PULL=1 python3 -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_refresh_ineligible_retains_cursor infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_legacy_card_requires_reopen infra.page.test_sql_integration.SqlIntegrationTest.test_telegram_counters_recovery_replaced_snapshot_requires_reopen
git diff --check
```
