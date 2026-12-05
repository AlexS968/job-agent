# Telegram Back navigation — Phase 10.1 checkpoint 1

Implementation base: `8ac78e0a18f8c5e83d19b59028ac8b02064c55c3`.
Branch: `codex/telegram-back-navigation`. V44 is additive and is not deployed by
this task. Multiple clarification reasons, working-message/Start changes and latency
investigation remain separate checkpoints. Source facts and selection policies are
unchanged.

## Confirmed visits and navigation

V44 adds one `visited` boolean to each existing ID-only snapshot member. It defaults
to false, including for pre-upgrade snapshots: neither cursor position nor old receipts
are treated as proof of a visit. Only a successful `telegram_browse_complete` for a
CARD marks the exact receipt snapshot/member visited, after fingerprint, claim,
generation and confirmed message checks. Preparing/claiming a screen, ambiguous or
failed delivery, receipt replay and obsolete completion cannot create visit history.
A newly confirmed Details/Collapse display can establish a visit to an existing member.

Back selects the nearest earlier confirmed visited position of the active snapshot.
It does not wrap, write feedback or change snapshot membership/order. Original N/M
positions remain intact. K keeps the V43 meaning: currently eligible snapshot members
without a latest saved decision in the selected profile/account namespace. Navigation
alone does not change it; current eligibility and feedback changes still can.

A previously visited NOT_INTERESTED member can be reopened through Back. This is a
narrow exception to the saved-decision exclusion, not to country, evaluation,
expiry/availability or access checks. The same visited-member exception applies to Next and its button visibility, so
forward traversal after Back does not skip an already visited rejected card. It
does not admit unvisited rejected members or change fresh Show selection. A fresh list still omits NOT_INTERESTED.
Historical My decisions/revision remains independent of snapshot admission.

Every callback and claim rechecks current actor/profile authorization. Back obtains
fresh source/context for the same captured vacancy. Details/Collapse retain that
vacancy and reject stale context. Feedback writes retain review-v1, immutable prepared
requests, exact retry, namespaces and INSERT-time DECIDE checks.

## Unavailable entries and boundaries

If a visited member is no longer eligible, Back shows UNAVAILABLE with no card body.
The original ordinal/member remains. For a physically deleted vacancy, navigation
keeps the existing vacancy FK valid by leaving its nullable vacancy_id/context empty;
the captured member and cursor still identify the unavailable slot. No fake hash,
stale description or copied vacancy is stored. If the member becomes eligible again,
a claim can rebuild that same card with its current context; it never substitutes
another member.

Next retains all source/evaluation/access checks and skips ineligible members;
visited NOT_INTERESTED members are the same narrow exception used by Back. Hide unavailable directions at list
boundaries. A previously offered Next can still reach genuine END if remaining
members become ineligible before the click; Back from END can return to the last
confirmed visited position. Missing/replaced snapshots retain REOPEN_LIST with working
For review / Needs assessment navigation and no borrowed counters. A recovered decision
never receives another snapshot's visit history.

## Keyboard and fixed labels

```text
[Open posting]
[Details / Collapse]
[Interested]       [Not a fit]
[Clarify]
[← Back]           [Next →]
[Menu]
```

Back/Next share one row; absent directions are omitted, not replaced with dummy
callbacks. Existing decision/detail/posting/menu translations remain. Back labels:
EN `← Back`, DE `← Zurück`, RU `← Назад`; existing Next labels remain `Next →`,
`Weiter →`, `Далее →`. UNAVAILABLE exposes available directions and Menu without
posting/decision actions or stale content.

Example with two captured members: confirm 1/2, save NOT_INTERESTED (K becomes 1),
Next to 2/2 (Back only), Back to 1/2 with its saved decision (Next only, K still 1).
If 1/2 expires before Back, show unavailable 1/2 without content; Next can return to
2/2. If a third captured position was never confirmed, Back does not invent its visit.

## Permissions, release and recovery

The existing eight worker entrypoints suffice; no worker upgrade or credential change
is needed. New private helpers have PUBLIC/app/page-reader/feedback-writer/worker
EXECUTE revoked. Snapshot table permissions remain private. Seven Java migration-count
assertions advance from 43 to 44. Applied migrations are not edited.

Deploy V44 and the matching worker renderer together in the final coordinated release,
with the other approved checkpoints after review/CI. No intermediate deployment is
required. Preserve identities, feedback, requests, snapshots and delivery fencing;
recover forward through the existing reopen-list/Start flow. Do not infer past visits,
run historical backfill, rotate credentials or add cleanup/session TTLs.

## Focused verification and execution history

See the task handoff for exact executed commands and counts. Private reproducible
logs and the correction history are retained under
`/private/tmp/job-agent-back-evidence/`. All PostgreSQL fixtures roll back, or use the
existing committed concurrency fixture's registered cleanup. The concurrency case
uses two sessions gated by a held account row lock for competing Back callbacks.
No production/AWS/Telegram calls, image builds/scans, deployment or Git publication
are part of this checkpoint. The separate release-runbook edit is preserved.


### Executed checks — 2026-12-05

- Offline browsing: 19 passed; decision renderer: 4 passed.
- Local image inventory succeeded for postgres:17.11-alpine, Ryuk 0.14.0 and
  ElasticMQ 1.7.1. No image was pulled/built.
- postgres-main-1.log: 24 tests executed; seven failure reports across five tests.
  Failures exposed the new UNAVAILABLE/null-context shape, a removed-vacancy fixture
  dependency, JSON-null assertion and three missing FROM clauses in updated tests.
  Other cases, including held-lock concurrency, passed.
- postgres-affected-2.log: five affected tests; four passed, one removed-vacancy
  subcase exposed the existing navigation FK. Kept the FK and used the captured
  member/cursor for unavailable deleted entries instead of assigning a dangling ID.
- postgres-unavailable-3.log: the affected unavailable test passed, including deleted,
  expired and excluded entries, authorization, reopen and genuine-END/Back recovery.
- postgres-reordered-4.log: all five cases passed in the agreed order: held-lock
  concurrent navigation, runtime ACL/context, delivery/legacy snapshot, unavailable
  recovery, then saved-decision/boundary behavior. This reused the corrected migration
  in a fresh isolated database and demonstrated cleanup/order independence.
- maven-5.log: Maven offline BUILD SUCCESS; six affected Surefire IT classes: 92
  passed; BatchStartupIT through Failsafe: 21 passed. Actual Testcontainers output
  confirmed LocalImagesOnlyPullPolicy. Python harness used --pull=never.
- git diff --check passed. The separate release runbook's SHA-256 matched the
  pre-task snapshot.

The initial failures and every affected rerun are retained; the original whole
PostgreSQL selection was not needlessly repeated after corrections. There was no
full Maven suite, remote CI, scan, image build or production acceptance. Existing
JaCoCo class-data mismatch warnings for CandidateInput and AssessmentOutcome remain;
this focused run is not evidence of fresh complete-project coverage. No live Telegram
layout/delivery acceptance is claimed. Those checks belong to the coordinated release.


### B1 review correction — forward traversal after Back

Next lookup and button visibility now request admission with the decision filter
ignored, then explicitly retain NOT_INTERESTED only for confirmed visited members.
All other eligibility predicates still come from telegram_selection; K still uses
its unchanged normal decision-aware query. Show captures the same original selection.
No membership, ordinal, decision or authorization contract changes.

Focused evidence in /private/tmp/job-agent-back-evidence/B1/: offline renderer 19 + 4
passed; PostgreSQL Back cases plus existing gated navigation race: 7 passed; the two
new forward-traversal/unvisited-rejection cases repeated in reverse order: 2 passed.
The new cases cover two rejected cards, two rejected cards followed by an open third,
Details/Collapse on returned cards, and an unvisited rejected member with/without an
eligible later member. All fixtures retain rollback/registered cleanup, no-pull is
enforced. No failures occurred in this follow-up. Earlier failures and reruns above
remain historical evidence. Maven was not repeated for this SQL-only correction;
migration count and Java sources did not change. git diff --check and the preserved
release-runbook hash check passed. No production or Git publication occurred.
