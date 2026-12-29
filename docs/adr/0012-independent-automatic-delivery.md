# ADR 0012 — Independent automatic production delivery

Status: accepted by owner, 2026-12-18. B1, S0, automatic F1 and frontend recovery
verified on 2026-12-19. B2 shipped in [PR #144](https://github.com/AlexS968/job-agent/pull/144).

## Decision

D1: a green protected-main PR merge authorizes an ordinary release. D2: new AWS
authority, new infrastructure resource types and deletion remain exceptional.
Three permanent release roles serve backend prepare, backend deploy and frontend
deploy. Frontend builds and browser checks run without AWS credentials and publish
immutable assets plus one compare-and-swap pointer. Backend owns the real-handler
synthetic API, saved Terraform plan, migration declarations, lock and recovery.
Frontend owns the browser journey. B2 reads the exact source-revision marker from
the stable published HTML and checks out that revision from the frontend repository;
missing or mismatched identity fails compatibility. Backend locks before reading frontend identity;
frontend switches before reading backend lock and journal. Both verify the exact
pair; a detected overlap aborts or restores the previous pointer conditionally.

No distributed transaction is introduced. Brief exposure of an unverified pair
and remote static unavailability are accepted limitations. A lost frontend runner
is recovered through its original same-run context or emergency version restore.
Unknown migration/apply outcomes stay locked. A safe Lambda-only failure can
restore the previous artifacts with a guarded saved rollback plan. An irreversible
migration requires a snapshot. Deletion of retained snapshots remains D2.

The legacy embedded site and manual candidate signing/admission/control plane are
retired, with source retained in Git history. The staged B1/F1/B2 transition is
recorded in [the release runbook](../FRONTEND_DELIVERY.md).
