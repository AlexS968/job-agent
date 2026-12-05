# Corrected intake and Telegram vacancy selection

Local implementation base: `d9d46d539a56a844c977b807b4b44ea6b1af51b4`.
Branch: `codex/telegram-vacancy-selection`. Uncommitted; not deployed.
The pre-existing release-runbook edit and unrelated cache directories are preserved.
No production state is inferred from this implementation or its synthetic tests.

## New arrivals only

V42 creates an initially empty singleton `telegram_intake_boundary`. Neither the
migration nor application startup activates it. With no boundary, both corrected
Telegram lists are empty and Himalayas evaluation/candidate assessment is deferred.

Activation records the database statement timestamp and the maximum existing
vacancy ID, once. A vacancy qualifies only when its ID exceeds that high-water ID
and the earliest `source_items.created_at` across all its source links is after
the boundary. This means first persisted observation by this system, not the
publisher's date or the latest fetch time. Source INSERT defaults now use statement
time rather than transaction-start time; existing timestamps are not rewritten.

The high-water ID excludes every existing vacancy even if its observations are
refreshed. Keeping all source links and their original creation times prevents a
later source revision from resetting first observation. Publication/update dates
can be much older than intake and do not establish eligibility. Normal source
identity deduplication remains unchanged.

The activation function serializes concurrent activation and locks vacancy inserts
while recording the high-water ID. Repeating activation returns the original row.
Runtime roles cannot activate, modify, delete or truncate the boundary. The trusted
migration/database operator remains an administrative trust boundary.

Once activated, final evaluation skips historical vacancies. Himalayas candidate
assessment also skips historical/unactivated records, including intake replays.
The generic legacy candidate sweep does not duplicate the source-specific Himalayas
policy. No historical reassessment or facts backfill is performed by this task.
Existing intake persistence may still observe an updated source under its original
vacancy identity; that does not admit it to the new lists.

## D1 — Owner-approved historical-data policy

After corrected-intake activation, pre-boundary vacancies from all
sources remain stored as historical data but are no longer reevaluated
or reassessed. Following source or profile changes, their existing
evaluations may become stale and cease contributing to current website
shortlists, reports and digests; historical profile comparisons are
not refreshed.

## Evaluation and source semantics

New Himalayas records use `rules-himalayas-facts-v1`,
`country-himalayas-facts-v1` and `himalayas-java-backend-v1`.
Other sources retain their existing policy versions. Historical receipt identities
and exact-card policy resolution retain the old versions.

Evaluation consumes the reviewed extractor's country restrictions, remote evidence,
contract and salary fields from the exact stored raw observation. Its narrow
`extractEvaluationFacts` path does not depend on the optional display cache fitting
64,000 bytes. The default extractor output, skill collection and card body are
unchanged. No network or model extraction is involved.

Explicit global remote evidence without conflicting restrictions, or an explicit
allowance for the profile's country, establishes source geographic compatibility.
An office address alone does not. Global wording plus a nonempty restriction list
is conflicting evidence. Missing/malformed/unknown country labels remain unresolved.
Country labels recognize ISO codes and canonical English names, plus DE/AT labels;
the SQL alias catalog is captured from the implementation JDK. New profile targets
outside the existing DE/AT contract require separately scoped support.

`CONFIRMED` under the new country policy means source geographic compatibility,
not the person's legal authorization. `INCOMPATIBLE` records an explicit restriction;
`UNKNOWN` records unresolved evidence. No private criteria are changed.

The Himalayas candidate correction recognizes German Entwickler/Entwicklerin titles
without modifying the legacy candidate policy. Existing role exclusions still win.
Annual/monthly/hourly salary bases stay separate; no FX conversion or speculative
annualization occurs. A non-comparable salary is not described as an absent salary.
Soft salary preferences remain soft. Known remote country-compatible work can be
SUITABLE; accepted roles with unresolved conditions can remain NEEDS_REVIEW.

## Admission and navigation

| Condition, in precedence order | For review | Needs assessment |
| --- | --- | --- |
| Historical, expired, explicitly unavailable, latest namespace/profile NOT_INTERESTED | No | No |
| Current EXCLUDED, current NOT_CANDIDATE, incompatible source restriction | No | No |
| Current SUITABLE/NEEDS_REVIEW, PREFERRED/RESERVE, compatible country evidence | Yes | No |
| Missing/stale evaluation, uncertain role, unresolved geography, without rejection above | No | Yes |

Explicit provider `dead_page`/`PROVIDER_UNAVAILABLE` excludes a posting. A missing
provider result or a failed read is not proof of unavailability. The existing
`application_availability` boolean is not reinterpreted as a verified closure.
Himalayas expiry uses its established numeric source field; zero remains unknown.

Show, Next and delayed browsing claims use the same classification. List mode is
persisted in existing navigation state. Ordering remains descending vacancy ID with
the existing keyset and ceiling. Membership is live, not frozen; no counts or
ranking changes are implemented.

Details/Collapse fetch the exact card and retain context fencing. Saved results
remain on that card, including Details, until explicit Next. Next clears only the
navigation recovery pointer, not the saved request or feedback. Start does not
resurrect an already dismissed saved-result banner or write feedback.

My decisions, exact lookup and revision bypass ordinary list admission, including
for historical records. Pending decision recovery remains independent of admission.
review-v1 serialization, namespaces, guarded DECIDE writes, exact retry and delivery
fencing remain intact. Website SQL recognizes the new Himalayas policy for new
records so its review-v1 context matches Telegram; historical policy resolution and
website/report membership rules are not changed.

## Separately authorized coordinated release

Apply V42 before deploying code that reads its helpers. Deploy corrected evaluation
and Telegram archives together, retaining existing flags, secrets and accounts.
Do not run historical backfill, repair or reassessment as part of this release.

After the coordinated rollout, execute this single mutation through the existing
verified migrator/operator access against `job_agent`:

```sql
SELECT * FROM public.telegram_start_corrected_intake();
```

This is the exact action that establishes the boundary. It takes no invented date
or owner-supplied high-water ID. A retry returns the saved boundary. A narrow
read-back is `SELECT started_at, vacancy_ceiling FROM public.telegram_intake_boundary`.
Existing vacancies remain available in history, not in either new browsing list.
New-arrival acceptance must use actual subsequent intake, not repaired old rows.
If rollout is interrupted, preserve the migration, boundary, identities and feedback;
leave transport disabled while resolving the release. Never move/reset the boundary
or broaden the lists to recover historical rows.

## Focused evidence and execution history — 2026-12-05

Logs and synthetic menu/list previews are saved outside Git at
`/private/tmp/job-agent-selection-evidence/`. All Docker images were already local;
Python passed `--pull=never`; Maven was offline and its logs confirm the actual
`LocalImagesOnlyPullPolicy`. Containers use the existing cleanup harness.

- Python browsing: initially 15 passed / 1 new-test error (wrong renderer method
  name); corrected affected test. Final 16 passed, including all three menu locales.
  Worker 17, decisions 4, page handler 38 passed. Later copy-only browsing repeats
  also passed; no other successful Python suite was repeated.
- `postgres-main-1.log`: 18 tests; 15 passed, 3 fixture failures (duplicate input,
  missing FK cleanup, and a formerly absent evaluation ID in exact lookup).
- `postgres-affected-2.log`: only those 3 tests repeated; passed. Website/Telegram
  context equality and guarded website save remain covered. Rich page: 62,120
  serialized bytes; 18 real-fixture renderer cases passed.
- `postgres-reordered-3.log`: 5 tests in agreed reordered sequence; passed.
- `maven-4.log`: 132 tests; 131 passed / 1 error in an outdated Austria/Germany-only
  expectation. It now asserts exclusion and INCOMPATIBLE, not a missing review row.
  Failsafe had not run because Surefire failed.
- `postgres-selection-5.log` and `postgres-selection-reordered-6.log`: 3 affected
  tests in both orders after INCOMPATIBLE/expiry-zero corrections; passed.
- `postgres-country-aliases-7.log`: affected geography matrix repeated after ISO
  alias support, including explicit US-only and unknown-label cases; passed.
- `maven-affected-8.log`: HimalayasIntakeIT 25 + HimalayasEvaluationPolicyTest 4
  passed; remaining BatchStartupIT 21 passed; BUILD SUCCESS. Successful unrelated
  Java classes from the first run were not repeated.
- `postgres-navigation-9.log` and `postgres-navigation-reordered-11.log`: final 4
  affected tests in both orders passed, including confirmation through Details,
  explicit Next, no obsolete recovery banner, unavailable versus missing provider
  results, old context hashes, historical revision, and exact retry.
- `maven-intake-boundary-10.log`: only 2 affected intake tests passed after historical
  candidate-assessment protection.
- `maven-historical-receipts-12.log`: only the full intake/evaluation/Telegram test
  repeated after historical receipt-version preservation; passed. It proves old
  refresh/update/replay exclusion, new postings with old publisher dates, both
  profiles, policy/source/fingerprint identity and persisted boundary replay.
- `git diff --check`: passed.

No CI result is claimed for this uncommitted increment. No production query/write,
collection, backfill, deployment, release-image build, scan, Terraform operation,
Telegram call, Git commit, push or PR was performed.
