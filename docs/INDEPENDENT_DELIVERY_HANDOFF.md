# Independent delivery review handoff

## December 18, 2026 — replacement

A5 receipts, A9 signatures and the admission registry are superseded in the B1/F1
replacement. Their deployed objects are historical until S0 cleanup is authorized
and B1 succeeds. Follow [the current runbook](FRONTEND_DELIVERY.md), not the legacy
operation commands below. S0's first stage is installed; B1 and F1 are pending
review, final checks and owner publication.

## Historical record

The material below is retained as dated evidence of the preceding delivery system.
Use the current operating contract above and the linked runbook for the replacement.

The December 16 cutover remains the production baseline. This branch proposes
release controls and does not establish a new live release.

## Admission and frontend release

Use the existing private release bucket. Render the checked-in
`aws-permissions.json` and `oidc-trust.json` templates for the production account
and review the exact diffs. The admission role has its own protected main-only
workflow. Only this role receives registry and immutable operation record write
access. Add the exact registry read to preparation, promotion and mode roles.
Keep the page serving role outside the registry. Confirm effective denial for
other release roles before migration. Keep automated preparation disabled.

Migrate the existing Git pair through a freshly planned and protected
`frontend-admission.yml` operation. Set `ADMISSION_SERVED_HASHES` in the trusted
read-only planning process from the verified pointer. Run
`python3 -m infra.release.frontend_delivery.admission_registry plan --action migrate --pair '<exact JSON>'`
and dispatch the returned operation and digest unchanged. The planner and job
read the completed A5 journal and authenticate the signed A9 receipt against the
exact pair and asset hashes. Confirm the migrated pair, original pointer and
empty shared lock. After the new controller is published, restore-embedded
remains independent of the registry. Fresh remote plans require the registry
and its reader permissions. Keep the migration window short. If the Git pair is
stale, plan `initialize` with a fresh schema-4 signed pair matching the current
A5. The permanent initialization marker, registry and immutable operation
records have scoped deletion and write denies. If the initialization marker
exists but the registry write did not complete, rerun the original
`frontend-admission.yml` workflow run with its original operation and approval.
Obtain the protected owner approval again. The rerun checks the original
intent and lock acquisition before completing the write. Never recover by
deleting these records or manually clearing the lock.
At 128 identities, fail closed. Capacity and audited pruning remain deferred.
Retain revocation history when designing pruning. The standalone intake
rehearsal assumes an empty Git seed and remains a separate maintenance item.

For an ordinary frontend release, freeze and verify the exact frontend ZIP,
run the existing connected verification against deployed A5, and sign using a
protected operation. Use the same admission planner with `--action admit`.
Revoke with `--action revoke` against the exact entry. Revocation is durable
and does not delete assets or silently move the current pointer. A separate
protected rollback can return to an admitted target. Keep current and intended
rollback targets admitted against the deployed API throughout the release.

After R1, compatibility, IAM and workflow gates are accepted, enable manual
preparation while scheduled discovery stays disabled. Dispatch
`frontend-delivery.yml` with exact run, artifact, revision and archive SHA-256
in `pins`. Confirm the protected promotion. For an explicit retry of a
restored candidate, supply the existing candidate ID and consumed attempt
alongside its original pins. Verify A → B → A → B with fresh approvals and the
same immutable assets. GitHub retains the original frontend candidate ZIP
for 30 days. Pinned preparation and re-promotion that need that ZIP must take
place while it is available. If it has expired, stop and obtain a newly
verified eligible candidate. Rollback to already-published immutable assets
uses the stored bytes and still requires the applicable approval.
Use `describe-rollback` for a fresh rollback request.
Review old deployment policy and registry policy separately when rolling back
the release controller. Keep frontend mutation disabled during that change so
reverting controller code cannot reinstate a revoked Git pair.

## Backend compatibility and trust

The candidate gate checks exact page and session ZIPs and live React asset
hashes. It freezes pointer identity using trusted release reads.
Changed packages use the current CI ZIPs. Unchanged packages use the exact
immutable release objects from the completed deployment. An unchanged page ZIP
can be reconstructed from its Git object if and only if its bytes match the
recorded deployment digest. A different or unavailable reconstruction falls
back to the exact private object. The trusted fetch
step obtains a short role session restricted to those two exact keys at most,
uses only in-process credentials and writes only the verified package bytes.
The browser step uses a separate PID and loopback network namespace with a
clean environment. Private release packages never enter GitHub artifacts. It passes
a small report to the controller in the same workflow. The production workflow
does not upload packages from private S3. Preparation and apply validate the
report again against the actual manifest ZIP hashes and current pointer ETag.
Keep the controller setting `require_frontend_compatibility` and workflow
variable `RELEASE_REACT_COMPATIBILITY_ENABLED` off until the hosted gate has
passed and its permissions and fail-closed paths are independently reviewed.
Verify the new read role and existing prepare/deploy access. An unavailable
immutable package or a digest mismatch blocks the release. A historical CI
artifact can expire without blocking access to an unchanged package.

New production-eligible A9 reports and the prospective runner add Source Report,
Market Analysis and embedded static assets to the original four groups. The
first migrated pair retains its pre-existing signed report. Fresh admission
requires the extended schema. The browser scenarios also exercise decision and
override replay, refresh/expiry/logout, obsolete CSRF rejection and authenticated
embedded reads and writes. Run these on the isolated Linux runner before enabling
the gate. The offline checks do not substitute for hosted browser execution.

Preserve existing HTTP fields, status semantics, required types, accepted nulls
and enums, CSRF rules and retained request bytes. Add fields as optional and
ensure supported clients tolerate them. Expand a breaking change through
parallel contracts, retain older tabs and rollback consumers, then contract
only after access and retained-write evidence allows retirement. OpenAPI
and client generation are separate.

A real compatible backend release must leave the frontend pointer unchanged
and publish A5 after verification and restoration. Its new receipt invalidates
the prior deployed pair. Immediately run and sign fresh A9 against the exact new
A5 for the live candidate and any intended rollback target, then obtain fresh
admissions before further frontend mutation or remote recovery. Embedded
remains available in the interval. Never use prospective evidence as deployed
A9 or bypass A5.

Use the protected `verify-deploy-oidc` action on the actual backend production
workflow. It assumes the actual deploy role and performs bounded read checks.
Verify the replacement dispatch subject while retaining transitional trust.
A real workflow-run deployment still supplies evidence for the automatic
trigger and runtime writes. Keep the original trust document until those
checks pass. No dummy Terraform apply is needed. A live backend-only
demonstration requires a genuine compatible runtime change and its own
reviewed plan.

## Interrupted recovery

After an approved switch to embedded, run
`python3 -m infra.release.frontend_delivery.workflow_entry describe-embedded-recovery --candidate <id>`.
Dispatch the returned operation through `frontend-delivery.yml` and approve it
against the original intent, current embedded mode and exact lock acquisition.
A confirmed original pre-write pointer can be rejected. After a pointer write
claim, rejection additionally needs a durable pre-send stop marker and terminal
status for its exact writer run and attempt. An unchanged pointer alone cannot
establish an unknown write outcome. Keep the lock in that case. If the same
embedded package receives a new Lambda revision, request a fresh recovery
approval under the original acquisition and retain earlier plans. An interrupted remote
rollback can complete against its original target. Check the original
lock ETag and terminal journal before another writer starts. Resume a lost
response from the protected request and original journal. Keep any foreign or
unresolved acquisition for review. Never manually clear it.

## Release boundaries

The live install, migration, hosted probe, signing, role validation, rollout,
owner UI acceptance and release walkthroughs remain separate approval gates.
Keep embedded, existing backend access and current remote serving. No new
services or database migrations are planned. Use one real reviewed backend
release if needed. Avoid Docker builds and image pushes when no Java component
changes. Actual Actions duration and AWS usage should be measured against the
agreed 60 minutes and USD 1 targets before activation.
