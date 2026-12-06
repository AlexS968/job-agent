# Cost-control corrections — uncommitted handoff

Worktree: `/private/tmp/job-agent-phase10-1a-account-foundation`.
Branch: `codex/automated-production-release`. No commit/push or production operations.
Unrelated Phase 10.1 closeout/runbook edits and existing __pycache__ are preserved.

## Result

- C1 implemented: tag all remote exact-key java-image.tar versions at completion,
  abandonment and approved restore, without downloading the tar. Paginated listing;
  unresolved releases retain untagged recovery archives. Tagging/read failure blocks
  terminal finalization safely. Existing lifecycle remains unchanged/asynchronous.
- C2 proposal only: protect deployed/previous/unresolved images and every image
  referenced by ACTIVE definitions, schedules or pending/running tasks; keep three
  additional newest unprotected release digests. Owner decision required; no ECR
  cleanup, deletion authority, lifecycle change or task-definition retirement.
  The protected set can grow: this is not an absolute repository or money cap.
- C3 implemented: routine plans reject changed/unknown ECS cpu/memory/ephemeral
  storage; Lambda memory/timeout/reserved concurrency/ephemeral storage; mapping
  batch size/scaling; schedule task count/retry/input. Existing schedule controls
  remain. Failure code: COST_CONFIGURATION_REVIEW_REQUIRED. Intentional changes
  require separate reviewed infrastructure work and subsequent baseline reconciliation,
  not a bypass flag. Existing pause/restore regressions pass.
- C4 implemented: persist a 1,200-second launch deadline, identity-check the recorded
  task, journal StopTask intent and bounded confirmation, then read Flyway privately.
  Unconfirmed stop remains unresolved; stopped migration cannot be replayed and
  processing is not automatically restored. A production-approved stop-migration
  workflow action handles the recorded release after original runner loss, including
  reconciliation of a lost RunTask response. A dead runner is not a watchdog.
- Emergency procedure and quota/notification checks added to the release guide.
  No notification delivery, applied quotas or live IAM enforcement is claimed verified.

## Focused checks

Real existing SDK environment:
`/private/tmp/job-agent-working-message-evidence/sdk-venv/bin/python`.
No SDK stubs, dependency installation, Docker, Maven, Terraform plan/apply or AWS calls.

Executed full release suite with Actions output enabled:

```sh
PYTHONDONTWRITEBYTECODE=1 GITHUB_OUTPUT=/private/tmp/job-agent-cost-control-test-output /private/tmp/job-agent-working-message-evidence/sdk-venv/bin/python -m unittest discover -s infra/release/tests
```

First run: 88 tests, one error in the pre-existing real-SDK lost-RunTask-response
fixture (missing persisted deadline). Updated that fixture with the deadline and full
cluster ARN; updated responses to include cluster identity. Removed an accidentally
imported test class that caused four duplicate tests to be discovered; this did not
remove coverage. Added further IAM/request/recovery cases.
Final full run: **89/89 PASS**. These include real botocore request-shape checks and
changing synthetic service state; no live AWS, IAM simulation or actual stop.

Affected repeat:

```sh
PYTHONDONTWRITEBYTECODE=1 GITHUB_OUTPUT=/private/tmp/job-agent-cost-control-test-output /private/tmp/job-agent-working-message-evidence/sdk-venv/bin/python -m unittest infra.release.tests.test_cost_controls infra.release.tests.test_controller
```

**38/38 PASS**. Both JSON-in-YAML workflows parsed. Python AST parsing, tracked and
new-file whitespace: PASS. No Terraform files changed; validate was not repeated.
Raw results: `/private/tmp/job-agent-release-cost-controls-evidence/`.
The patch helper initially rejected the worktree path; no file changed from that
attempt. The authorized edits were then applied through the local file executor.

## IAM finding and setup

Current official ECS SAR:
https://docs.aws.amazon.com/service-authorization/latest/reference/list_ecs.html

The reference lists numeric ecs:task-cpu and ecs:task-memory for BOTH
RegisterTaskDefinition and RunTask. They filter request sizing; they are not installed
by this task. Effective inherited sizing, omitted context and container overrides
have not been validated. They do not cap counts/duration/aggregate spend.

StopTask supports a task ARN and cluster/tag conditions, not family or startedBy.
Deploy's new grant is limited to this cluster's task ARN prefix and exact cluster ARN.
Release identity remains a controller check. Valid deploy credentials could stop
another task in the cluster; no stronger per-release IAM claim is made.

New private setup:
`/private/tmp/job-agent-release-automation-setup-cost-controls`

Review SHA-256:
`29ee99542c90755083fc137639f751b144f601622769989a938f522c6366b851`

Supersedes e9233a359dc91392b384718bb1343b6a742dc1601ce0d5dbfe61478f5a042053.
Changed setup payloads: deploy-policy.json and deploy-managed-2.json; review.json
changes accordingly. All 19 inventory entries/hash values verified locally. Semantic
comparison of both roles against the previous setup confirms the only added action
is deploy ecs:StopTask with the documented resource/condition; no removed statements
or other authority additions. Boundaries, trust, config and baseline artifacts unchanged.
Setup remains inactive. The hash seals setup files, not repository source; review the
bootstrap/controller changes as well. Render used existing local V47 evidence only.

## Next

Request narrow independent review of C1/C3/C4, regression tests and the regenerated
setup. Review C2 as an owner proposal, not as implemented cleanup. Do not reopen
Phase 10.1, B1–B3 or P1. Before activation retain mandatory CI and setup approval/
read-backs, record applied Fargate/Lambda quotas without raising them, and confirm
that a budget/anomaly notification actually reaches the owner. Notifications do not
stop consumption. No hard spending cap, continuous watchdog or live IAM validation.

## Narrow C4-1 correction

Base HEAD observed: `00de5bc`; existing C1–C4 changes remain uncommitted.
Changed only controller, its cost-control tests and matching guide/handoff text.
Blocking migration_stop intent is now created immediately before an actual StopTask
attempt. An already stopped/stopping task with no prior intent is observed, not
claimed as stopped by the controller. An already-exited exit code is reported and
normal deploy resume verifies the result. Non-zero/explicit external stops still
fail verification. Already-stopping timeout keeps the lock and returns
MIGRATION_STOP_UNCONFIRMED without a false migration_stop record. The deadline path
also verifies a natural exit normally. Attempted/uncertain StopTask remains blocked.

Full release suite with GITHUB_OUTPUT set: **99/99 PASS** on the first C4-1 run.
The real controller process paths include stop request → successful natural exit →
full deploy resume, and failed exit → refused resume; no new RunTask or StopTask.
Other tests cover already-stopping completion/timeout, deadline race, durable intent
before API call, external-stop rejection and attempted-stop blocking.

Residual: a task can exit between final DescribeTasks and StopTask. A StopTask attempt
is still journaled and remains operator-review-blocked even if the exit was natural.
Runner loss immediately after intent but before the call also remains ambiguous.
No live ECS/IAM behaviour or atomic check-and-stop guarantee is claimed.

Setup files remain byte-identical with hash
`29ee99542c90755083fc137639f751b144f601622769989a938f522c6366b851`;
no IAM or C2 ECR changes. No production calls, setup, activation, builds, migration,
apply, deletion, commit/push/PR. Request narrow re-review of C4-1 only.
