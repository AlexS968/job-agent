# Automatic Skills exclusion — contract and implementation handoff

Date: 2026-12-13. Phase: 10.3, owner-scoped offline correction.
Base: verified `origin/main` `680d7b28884f63de64371c7bb0f48f21acb5a666` (PR #123).
Branch: `codex/skills-vacancy-exclusion`.
Worktree: `/Users/alex/.codex/worktrees/skills-vacancy-exclusion/job-agent`.
Status: backend ready for review, uncommitted. Integration browser verification remains a separate condition of the coordinated release. Frontend is paused by owner decision. Architect X1 disposition, independent re-review and release remain separate.
The Architect approved contract v0.1 with the clarifications incorporated below.

## Shared HTTP contract

`GET /vacancies` adds `skills=NORMAL|EXCLUDED`; omission means `NORMAL`.
This selector is independent of evaluation `status=EXCLUDED`, cohort and owner
feedback. Existing source/status/cohort/date/availability/geography/arrangement/
reviewed/owner-decision filters and authorization continue to apply. The excluded
view is the Skills-excluded subset of that same base selection, not an admission
bypass. An empty excluded list is valid before activation.

Sorting is unchanged: the existing omitted-sort default remains `NEWEST`;
`DEFAULT`, `SKILL_MATCH`, `NEWEST` and `OLDEST` retain their existing ranking,
chronological and fallback behavior. Skills selection runs before every sort.

The response preserves existing fields and adds:

```json
{
  "skills": "NORMAL",
  "skillsCounts": {"normal": 1, "excluded": 1},
  "total": 1,
  "offset": 0,
  "nextOffset": null,
  "items": []
}
```

This is a field-shape example, not a complete response or an example page's actual
items. `total` counts the selected list. Both `skillsCounts` counts use the same
other filters, before Skills selection and pagination. Thus
`normal + excluded` is the authorized base count. Empty/out-of-range pages retain
counts. Items, totals, both counts, exclusion and comparison use one PostgreSQL
statement snapshot, including an authorization check for an empty base selection.
The earlier account preflight remains a guard, not the snapshot's authority.

Existing page bounds remain: `limit=1..20`, `offset=0..1000`, and the serialized
response byte limit. `nextOffset` advances by cards actually returned, including
byte-limited pages. Existing terminal 413 and page-limit behavior is retained.
Reset offset when selection/profile/filters change. No browsing request fetches
an entire inventory or triggers collection, scoring or activation.

Each item adds `skillsExclusion`; `comparison` is preserved:

```json
{
  "excluded": true,
  "state": "CURRENT",
  "reason": "MANDATORY_BLOCKER",
  "blockerCount": 1,
  "calculationId": "123",
  "formulaVersion": "v2.0",
  "sourceId": 88001,
  "sourceRevision": "current-content-digest"
}
```

`calculationId` is a decimal string. Calculation/formula metadata is null without
a qualifying current calculation. Source metadata may be null before activation
or without current source evidence. `blockerCount` counts mandatory groups, not
individual alternatives.

| State | Reason | Meaning | excluded |
| --- | --- | --- | --- |
| INACTIVE | NOT_ACTIVATED | No activated v2 Skills account in the authorized namespace. Legacy comparison behavior is retained. | false |
| NO_EVIDENCE | NO_EVIDENCE | No captured requirements for the current source. Missing current-source vacancies are not admitted to list/exact lookup. | false |
| UNAVAILABLE | REQUIREMENTS_UNAVAILABLE | Requirements capture is not READY. | false |
| PENDING | CALCULATION_REQUIRED | Current READY requirements have no v2 calculation for this namespace/profile. | false |
| STALE | STALE_EVIDENCE | Source context or dependency/validity checks no longer match; historical calculations cannot authorize exclusion. | false |
| CURRENT | NO_MANDATORY_BLOCKER | Fresh v2 calculation has no REQUIRED group with eligibility BLOCKER. | false |
| CURRENT | MANDATORY_BLOCKER | Fresh v2 calculation proves at least one REQUIRED-group BLOCKER. | true |

Precedence is activation, current evidence/capture status, then qualifying
calculation. A prior v2 calculation with no qualifying current replacement yields
STALE; no previous calculation yields PENDING. SQL/read failures are errors, never
successful empty lists or a fallback to an unfiltered population. Reads re-evaluate
visibility; they do not persist a rejection or delete a vacancy. UNKNOWN, SEVERE,
MINOR and missing preferred skills alone do not exclude. Existing alternative,
floor, formula and qualification semantics are unchanged (RQ-7, AD-1–4 in
[the approved specification](SKILL_MATCH_SPEC.md)).

## Details and retained cards

Direct authenticated `GET /vacancies?vacancyId=...` remains an exact lookup across
list membership, with its existing full-observation validation and access rules.
It reports the card's current `skillsExclusion`. Direct lookup counts describe
that exact lookup's base, not an unrelated previously opened list.

For the exclusion reason's evidence, pass the card's calculation identity:

```text
GET /vacancies?view=skills&action=card&profile=alex-de&vacancyId=88001&sourceId=88001&expectedCalculationId=123
```

The exact vacancy lookup also accepts `expectedCalculationId`. Details returns
`expectedCalculationId`, `skillsExclusion`, and `reasonContext`:

- `UNCHANGED`: the expected calculation is still CURRENT and its identity matches.
- `UPDATED`: the expected calculation no longer supports this view. The returned
  state and any current evidence describe the current calculation, not the old
  reason. The current identity is in `skillsExclusion.calculationId`; the existing
  comparison `identity` identifies its evidence.

If the supplied source ID changed, return `state=CONTEXT_CHANGED`, UPDATED, the
expected identity and current exclusion state, without substituting evidence.
Refetch the current card/source before requesting more details. Existing bounded
card-details offset/limit behavior remains available. Pass the original expected
identity on subsequent details pages so an intervening change is explicit. Without
an expected identity the API makes no assertion that the result matches a prior
card. Historical calculations remain stored; this endpoint does not expose an old
calculation as current evidence.

Telegram uses the same SQL decision and adds `SKILLS_EXCLUDED` / “Excluded by
Skills”, with localized labels and current comparison evidence. Normal and Needs
assessment selection, counters, forward/back navigation, action admission and
stored-card claim paths recheck exclusion. A changed stored card can become
UNAVAILABLE rather than leaking through its previous list snapshot. Back skips
currently Skills-excluded members; other existing unavailable-card behavior is
preserved. Owner decisions, prepared request identity and history are retained.

Snapshot IDs and ordinal membership stay stored. Display totals/positions omit
members no longer in the selected Skills partition; visited-member tracking uses
the stored ordinal, not the compressed display position. An excluded snapshot
also loses members whose exclusion is invalidated. Reopening a list captures its
current membership, including vacancies that have returned; existing snapshots
do not acquire IDs they never captured. Telegram Details compares with the latest
successfully delivered card for the same account/profile/vacancy, labels changed
calculation context and exposes the current calculation identity.

## Implementation and permissions

V59 adds one private STABLE set-based `skills_vacancy_exclusions` decision, a scalar delegate for retained-card reads, and reuses the
existing authenticated `skills_read` entry point. The page uses internal
`browse_access`/`exclusions` dispatches within its selection statement; these are
not additional browser routes. No new namespace-accepting runtime entry point is
granted. Private helpers/delegates deny PUBLIC and all application runtime roles;
V59 rejects inherited runtime execution and runtime ownership. The existing eight
Telegram runtime entry points are unchanged. Preparation requires schema 59 and
the expanded exact execution boundary.

V59 preserves the existing Telegram selection as an owner-only delegate so every
prior independent admission rule remains in force. Batch `skills_match_population`
keeps its original V58 SQL and admission predicates, with bound positional arguments
and explicit return-type coercion in a custom-plan execution wrapper. This avoids
a generic full-population plan for a single-card membership query. No Skills
exclusion predicate is added: previously excluded vacancies remain eligible for
batch recalculation. Upgrade tests compare both directions of the population row
set, and the original parameter-replacement counts are guarded. Web authorization
and the base-set exclusion decision are computed once rather than per card; cohort
filtering precedes expensive card/source projection. No Java scoring, database history, activation state,
provider enrollment, browser HTML/CSS/JavaScript or dependency manifest is changed.

## Full inventory export — separate acceptance item

The current bounded assessment-only export is frontend-owned; its 32-row evidence and explicit cap failure are separate from future arbitrary-size traversal. No Frequency work is included here. The existing inventory API cannot guarantee an entire-inventory export beyond its
`offset<=1000` bound. Detecting that limit only prevents false success; it does not
satisfy complete export. No export traversal extension is implemented here.

Smallest proposed additive extension: inventory-only `cursor`/`nextCursor`
continuation, using the existing alphabetical `(lower(name) COLLATE "C", name,
skillId)` order and 20-row/byte bounds. Bind continuation to the authenticated
account, scope, dictionary and inventory revision; an intervening change must
explicitly invalidate/restart the export. Frontend follows continuation until
confirmed completion and never labels a capped/truncated/failed traversal as
complete. Export must preserve the selected scope and existing assessment and
frequency/completeness metadata. Approval of this extension and its exact wire
shape is still required before implementation. This proposal is separate from the
approved vacancy selector contract.

## Review clarifications

X2 availability coupling is accepted for this increment: the Skills SQL functions,
account authorization, requirements and calculation dependencies are in the main
list/count read path. Failure of that path fails the affected read, including a
read that would otherwise return no Skills exclusions. The API does not silently
use an unfiltered population or manufacture a successful empty page. The existing
bounded recovery/error presentation remains responsible for availability notices.

X4 every expected source-definition replacement checks an explicit occurrence
count (including the seven process and three screen action-enumeration sites).
Each of the three expected constraint names must exist and its rewritten token
must occur exactly once. Missing, changed or duplicated predecessor anchors fail
loudly; negative migration fixtures exercise those failures. The helper is private
to the migration session and removed after use. This is not a permissive best-effort
migration.

R1 supersedes the earlier X7 admission extension. The original INNER source
JOIN and supported-source predicate are restored. A vacancy without a matching
current source is absent from both list partitions, their totals/skillsCounts and
authorized exact vacancy lookup. No historical source is substituted. The separate
Skills Details guard remains: an old supplied source ID returns CONTEXT_CHANGED,
UPDATED and no old evidence, even when the current source is NULL.

X5 the unused secondary comparison attachment function/SQL were removed after
confirming there was no production caller. The single-statement projection is the
only vacancy read path. The full response byte bound, selected-page offset handling
and explicit terminal 413 path remain tested, including large non-ASCII Details.

X6 accepted follow-up: align ranking freshness with the stricter exclusion/Details
freshness contract. The existing ranking helper uses `skills_match_fresh` without
all requirement-context and valid-since checks used by visibility. An invalidated
vacancy may therefore reappear with a retained ranking position even though its
visible state is stale/pending. That position is not current exclusion evidence.
This patch preserves sorting defaults/fallback and does not change ranking formulas.
See the corresponding accepted follow-up in [BUGS.md](BUGS.md).

## Final targeted review correction — R1 / R2

R1 restores original current-source admission and updates only its regression.
R2 is accepted/deferred, not fixed; see [BUGS.md](BUGS.md). No R2 code or additional
R2 test was added. The backend remains uncommitted and ready for review; integration
browser verification is a separate release condition. Frontend stays paused and
was not contacted for this correction.

Targeted result: **2/2 PostgreSQL checks passed**, exit 0. The source-admission
case includes both missing-source variants and all four supported sorts, verifies
both partitions/cohorts/counts/exact lookup, and checks the retained Details source
guard. `git diff --check` passed, exit 0.

The receipt records the new source hashes and only the two targeted PostgreSQL
checks plus patch consistency. Earlier benchmarks/full focused checks below are
**historical evidence for the pre-R1 source identity**, not a rerun of this version.
Their timing/plan artifact bytes are preserved unchanged. No benchmark or full
suite was repeated for R1.

## Historical focused verification and X1 report

Backend is ready for independent review. **Integration browser verification remains
an independent condition of the coordinated release. Frontend is paused by owner
decision; backend handoff does not wait for it.** Neither the entire feature nor
the common release is declared complete.

| Check | Result | Exact local evidence |
| --- | --- | --- |
| PostgreSQL behavior, upgrade, negative guards, NULL source and selected old regressions | 21/21, exit 0, 75.198 seconds | `/private/tmp/job-agent-skills-x-review-sql.log` |
| Python handler/permissions/configuration and Telegram, including byte bounds | 101/101, exit 0, 0.145 seconds | `/private/tmp/job-agent-skills-x8-python-final.log` |
| Effective ACL and prior-schema upgrade regressions | 2/2, exit 0 | `/private/tmp/job-agent-skills-x8-check-1.log` |
| Actual pre-V59 renderer from base 680d7b2 against six V59 screens, EN/DE/RU | 18/18 render checks, exit 0 | Compressed evidence below; baseline renderer SHA in receipt |
| Normal CI discovery | 302 discovered, including all 21 exclusion PostgreSQL tests; zero loader errors | Receipt; discovery only, not a 302-test execution |
| X1 actual SQL | 7 queries × (first + 20 warm), 147 plans, exit 0 | Compressed evidence and timings below |
| Patch whitespace | `git diff --check`, exit 0 | Final worktree check |

Executed commands (the preinstalled test Python is
`/private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python`):

```sh
JOB_AGENT_TEST_NO_PULL=1 /private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python -B -m unittest infra.page.test_skills_exclusion_sql -q
PYTHONPATH=infra/telegram /private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python -B -m unittest infra.page.test_skills_exclusion_handler infra.page.test_handler infra.page.test_comparison_handler infra.page.test_skills_permissions infra.page.test_feedback_configuration infra.telegram.test_browsing infra.telegram.test_comparisons infra.telegram.test_decisions -q
JOB_AGENT_TEST_NO_PULL=1 /private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python -B -m unittest infra.page.test_sql_integration.SqlIntegrationTest.test_skills_execution_boundaries_fresh_and_parent_grants infra.page.test_sql_integration.SqlIntegrationTest.test_skills_execution_boundaries_upgrade_and_fail_closed -q
JOB_AGENT_TEST_NO_PULL=1 /private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python -B infra/page/tests/skills_exclusion_legacy_renderer.py --legacy-renderer /private/tmp/job-agent-skills-legacy-renderer.py --evidence /private/tmp/job-agent-skills-x3-legacy
/private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python -B infra/page/tests/skills_exclusion_benchmark.py --evidence /private/tmp/job-agent-skills-x1-final-v2 --warm-samples 20 --statement-timeout-ms 20000
```

The legacy source was exported read-only with
`git show 680d7b28884f63de64371c7bb0f48f21acb5a666:infra/telegram/telegram_browsing.py`.
The ordinary CI command is
`python3 -m unittest discover -s infra/page -p 'test_*.py' -v`; loader-only enumeration
confirmed the new suite is discovered. Full CI, Java/Maven, application builds,
container/dependency scans, AWS, production permissions and production/browser
acceptance were not run for this backend patch.

Behavioral coverage includes mandatory C++ zero, preferred C++ zero, satisfied
Java OR C++, UNKNOWN/SEVERE/MINOR, inactive accounts, current/stale/expired/missing/
failed evidence, reappearance, all sorts/counts/pagination/empty pages, account and
profile isolation, revoked grants, actual reader grants, preserved decisions,
old Telegram snapshots, changed Details identity and unfiltered recalculation.
Persisted calculation fixtures do not claim Java extraction/scoring execution.

### X1 fixture and sampling

One isolated `postgres:17.11-alpine` container, `--pull=never`; PostgreSQL 17.11,
aarch64 Linux-musl, shared_buffers 128MB, work_mem 4MB, JIT on, local arm64 macOS.
There are 13,200 vacancies/sources: 1,200 CURRENT and 12,000 HISTORICAL; 9,901 DE
calculations (6,601 fresh, 3,300 dependency-stale), 3,959 synthetic saved decisions,
one activated Skills namespace with DE/AT grants, and a 1,200-member snapshot.
Sources: 9,239 LinkedIn, 1,322 Himalayas, 2,639 Greenhouse. Archive is classified
through retained first-source timestamps, exercising the expensive cohort path.
Current data has a mixture of fresh BLOCKER, fresh MET, stale and pending results.
All identities, text and decisions are synthetic. This is a stress fixture, not a
claim about actual production inventory or its distribution.

Each query uses a fresh backend for its first sample, followed by 20 repetitions
in that same backend. Seed/ANALYZE may already warm shared buffers; there is no OS
or shared-buffer flush and no production cold-start claim. p95 uses nearest rank
on the 20 warm samples. Every sample retains `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`.
Web queries run as the actual reader role. Private Telegram helpers are measured
as the migration owner without granting their execution to runtime roles.

Times below are **SQL Planning + Execution**, seconds. The final column is
configured budget minus the worst first/warm SQL sample, followed by the budget:
web Lambda 30s from Terraform; Telegram RDS read timeout 8s from worker source.

| Actual query | First | Warm p95 | Warm max | SQL-only remaining / budget |
| --- | ---: | ---: | ---: | ---: |
| web-current-normal | 1.711 | 1.676 | 1.679 | 28.289 / 30 |
| web-current-excluded | 1.644 | 1.685 | 1.701 | 28.299 / 30 |
| web-archive-normal | 12.633 | 13.334 | 13.374 | 16.626 / 30 |
| web-current-skill-match | 3.082 | 3.175 | 3.202 | 26.798 / 30 |
| telegram-selection | 0.420 | 0.431 | 0.436 | 7.564 / 8 |
| telegram-snapshot-selection | 0.526 | 0.524 | 0.525 | 7.474 / 8 |
| telegram-counters | 0.461 | 0.450 | 0.451 | 7.539 / 8 |

The 12,000-row archive remains the slowest case: 13.374s observed SQL maximum,
leaving 16.626s of the repository-configured 30s web timeout. This excludes
Data API/transport, authorization preflight, serialization, Lambda init and Aurora
resume. Telegram helper timings do not measure the whole process/claim/delivery
operation. Local SQL timings are not production Lambda/Data API timings or a
production timeout guarantee. **X1 is measured and reported for Architect decision;
it is not independently declared gate-passed.** O3/R4 and actual release acceptance
remain separate.

Measured optimization: Current/Newest first execution moved from 6.801s in the
original probe to 1.702s; expensive selection/count work fell from about 4.71s to
1.65s in intermediate plans. Diagnosis isolated single-card population membership
at 188.844ms (card summary 324.872ms). The retained-SQL custom-plan wrapper removes
that repeated archive scan. The default sorting and admission predicates do not
change. The original 8s diagnostic archive probe timed out (benchmark exit 1);
an intermediate repeated attempt was intentionally interrupted after two completed
cases (exit 130) when the remaining per-card cost was identified. Those attempts
are not counted as final successful sampling. SQL quoting and explicit varchar/text
return-coercion failures were corrected before the final 21-case pass; no failed
attempt is reported as a pass.

### Durable review artifacts and source identity

- [Timings and fixture metadata](evidence/skills-exclusion-review/timings.json).
- [All 147 final plans, exact SQL and legacy-renderer screens](evidence/skills-exclusion-review/plans-and-legacy.json.gz).
- [Commands, exits, CI discovery, source hashes and artifact hashes](evidence/skills-exclusion-review/receipt.json).

The receipt covers all changed backend code, including new files, against base
680d7b2 and records the final documentation/artifact hashes. Backend source identity:
`cdcbd1ba85e566db03b0d965929a3933a3f3f461ee8ee216787f37402c342207`.
The hash guard before/after the ACL/legacy sequence verified the same 14-file code
manifest. R1 subsequently changed source admission and its focused regression. The receipt
distinguishes that correction from these earlier measurements; they were not rerun. Temporary full logs
remain useful locally; the compressed plans/receipt are retained with the patch.
Desktop attachment of the Git-created worktree was attempted but rejected by the
attachment API; the isolated Git worktree itself exists. This task did not switch
the first implementer's working directory/branch.

## Compatible rollout and recovery — instructions only

One coordinated release; V59 precedes the new page/worker consumers from that
release. There is no separate renderer-first deployment from the same commit.

1. Review the uncommitted patch and coordinated frontend selector. Reserve V59;
   resolve concurrent migration numbering before publication. Keep browser ownership
   with the frontend implementer.
2. Apply V59 through the reviewed migration path and verify schema 59 and effective
   execution grants. Filtering becomes effective for already activated Telegram
   accounts here; the migration does not activate anyone. Old-renderer tolerance
   evidence must be retained for this transition. The old renderer ignores the new
   selector action; its discoverable label is supplied by the new worker.
3. Release the new page/worker consumers in the coordinated release, then complete
   the frontend selector acceptance against the exact supported response. A schema/
   read/projection mismatch is an error. Existing browsers that omit `skills` receive
   NORMAL once the new page consumer is live; their default sort is unchanged. The
   intermediate old page is not evidence that website exclusion is already live.
4. Perform separately authorized release/owner acceptance for activation-off and
   activated accounts, both partitions, stale-to-visible transition, Details identity,
   missing-current-source exclusion from list/counts/exact lookup and Telegram old snapshots. Bounded assessment export and future
   arbitrary-size traversal have separate acceptance evidence; the latter API is not
   part of this backend patch.

No cloud operations were executed here. Future builds/pushes/plans/applies and cost
bounds still require the phase's Architect-approved release plan.

Recovery: a failed migration rolls back transactionally; inspect its history before
retrying. After successful V59, retain history and use a reviewed forward recovery
migration if withdrawal is required. The owner-only Telegram predecessor is retained.
Old renderer tolerance permits a temporary old worker during the coordinated rollout;
it does not provide the new selector label. Prefer the coordinated consumer version
and a forward fix. Reverting the page consumer withdraws website exclusion and must
withdraw its selector too; do not call that accepted operation. Do not delete cards/
decisions or clear account activation as a rollback shortcut. If restoring the old
population implementation, restore its preserved SQL-language definition through the
reviewed migration rather than adding an exclusion predicate or changing data.


## C++ / initial-screening correction addendum — local, uncommitted

The [minimal correction handoff](SKILLS_CPP_TARGETING_FIX.md) specifies V60 and
private extraction `skill-requirements-v2.2`. The HTTP selector/response shape and
sorting defaults are unchanged. CURRENT/HISTORICAL website browsing now admits
only rows whose current-source/current-policy initial decision is distinct from
NOT_CANDIDATE, before both Skills partitions, counts and pagination. REVIEW and
missing/old-policy screening are retained. The source-specific policy matches
Telegram. Authorized exact recovery and DECISIONS history keep existing access;
they do not turn an initially rejected vacancy into a normal recommendation.
V60 marks older extraction results non-current; only a newly declared v2.2 snapshot
with current dependencies can establish Skills exclusion. No production release
or owner acceptance is claimed by this addendum. Prior benchmark and browser
receipts remain bound to their original source identities, not this patch.
