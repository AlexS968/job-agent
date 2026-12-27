# Independent frontend delivery: publication and local rehearsal

The owner site runs at [jobs.alexsablin.dev](https://jobs.alexsablin.dev).
The [custom HTTPS migration](CUSTOM_DOMAIN.md) shipped in
[PR #151](https://github.com/AlexS968/job-agent/pull/151).
[PR #153](https://github.com/AlexS968/job-agent/pull/153) verified the
frontend and backend pair in the [production release](https://github.com/AlexS968/job-agent/actions/runs/52156388168).

## Current operating contract (December 19, 2026)

D1/D2 is installed. B1 `b202bb0ac6676d4ed1a638b2e239f78fcf8a47ef` ([production run 50531483436](https://github.com/AlexS968/job-agent/actions/runs/50531483436))
replaced embedded serving with remote React and adopted the existing reader policy.
S0 final cleanup removed obsolete frontend roles, flags, signing credentials and
admission controls, removed the production reviewer and preserved protected main,
required CI/Sonar, main-only environments and disabled administrator bypass. F1
`170707663355df674cc3234fde9d6e39f62e6956` ([run 50543193696](https://github.com/AlexS968/job-agent-frontend/actions/runs/50543193696)) automatically published version
`d658af88ae966cb513c891dacab15df2f00d056052bd5b5b4d2a60a0d01c3721`. The B2 preflight verified the backend journal, all five deployed
Lambda hashes and revision IDs, final private bucket policy, public frontend
asset hashes and API boundary, and absence of an active release.

### Normal delivery

A green PR merged into protected `main` authorizes an ordinary release. Backend
`ci.yml` and `production-release.yml` verify CI identity, plan, artifacts and
compatibility against the current frontend. The backend controller acquires
`release/active.json` before reading the pointer, validates a saved Terraform
plan, pauses affected processing, applies declared migrations and the plan,
verifies the live database and site, restores processing, records `release/last.json`
and releases its lock. An obsolete revision or documentation-only change does
not require a runtime deployment. The existing operational switch is
`RELEASE_AUTOMATION_ENABLED`.

The frontend repository has one CI/CD workflow. The protected main job verifies
Sonar, downloads the exact same-run artifact, checks the current backend revision
and performs one conditional pointer update. Browser jobs have no production
credentials. Backend writes its lock before reading the pointer; frontend writes
its pointer before reading the lock and backend journal. An overlap is resolved
by stopping before backend mutation or conditionally restoring the previous
frontend pointer. No frontend lock exists. A runner death can temporarily leave
an unverified pair visible. Manual frontend recovery uses the immutable version
workflow with a fresh current backend compatibility check. Rerun failed deploy jobs in their original workflow run if a pointer write remains
uncertain. Outputs bind the exact producing attempt and original context. If a
backend change or pointer conflict made the context stale and readback proves no
unresolved pointer mutation, re-run **all jobs** for the same current main SHA.
The new attempt creates fresh immutable artifact names, repeats compatibility and
freezes current backend and pointer identity. The freeze waits up to 30 minutes
for a backend lock, within its 40-minute job and 60-minute credentials.

The page Lambda serves remote React only, including exact versioned JS/CSS and
same-origin API. Storage failure produces an explicit static 503. Old embedded
UI is retained in Git history. The static reader's existing managed IAM policy
and final S0 bucket guardrail stay in Terraform. B2 removes the completed import
block and its one-time authority exceptions; a new import is rejected by the
ordinary saved-plan guard. Production configuration remains at
`frontend_bucket_policy_stage=final`.

### Normal release and emergency frontend recovery

1. Push a branch, create a PR and merge after required checks pass. Both
   repositories then deliver automatically from protected main. Routine publication
   requires no subsequent approval, signing, admission or dispatch. The existing
   automation flags remain enabled. New authority still requires D2 review.
2. F1 frontend publish and the one-time recovery are verified. B2's source change
   makes the backend connected checks read the stable live pointer and HTML,
   require the single published frontend source-revision marker, check out that
   exact revision from the frontend repository and verify main ancestry. The
   frontend-owned browser journey runs without credentials or network access
   against the backend-owned synthetic API. The production preparation pointer
   must equal the observed pointer. A missing marker, missing journey, ref mismatch
   or incompatible contract stops the backend release. No latest-main substitution.
3. For explicit emergency frontend restoration, verify the desired previously
   published immutable version and its asset hashes, the deployed healthy backend
   identity and the absence of an active release. Dispatch the existing frontend
   `ci.yml` workflow on main with `restore_version` equal to the full version.
   It downloads the retained immutable objects, performs the current connected
   compatibility check, then changes the pointer conditionally. Verify its terminal
   result, exact live version and assets, unchanged backend and absence of a lock.
   If the write outcome is uncertain, read back the pointer and original workflow
   context before rerunning anything. Never modify the pointer manually or rebuild
   a historical version merely to restore it.

The approved restore-and-return rehearsal passed on December 19. Run
[50545364613](https://github.com/AlexS968/job-agent-frontend/actions/runs/50545364613) restored `6625b133a51bdfdac86d1cefad7affe199887a9bef4182643f537e953fd5e0f4`; run
[50545934350](https://github.com/AlexS968/job-agent-frontend/actions/runs/50545934350) returned to `d658af88ae966cb513c891dacab15df2f00d056052bd5b5b4d2a60a0d01c3721`. Both ran freeze, connected
recheck and deploy successfully. Three asset hashes, public version/CSP/cache,
configuration and anonymous API denial passed after each transition; the backend
journal ETag, revision and all five Lambda packages stayed unchanged. No build,
backend release, IAM change or manual approval was required. The pre-F1 restored
version has no frontend source-revision marker. It remains a valid emergency
frontend recovery target; B2 connected backend release cannot establish its exact
journey and fails closed until a marked immutable version is restored.

D2 requires explicit owner authorization for new AWS authority, resource types
or deletion. Source-level authority checks reject determinable exceptional
changes before merge; the saved plan applies the provider-level guard. A new
migration needs an exact file hash and `compatible` or `irreversible` declaration
in `infra/release/migrations.json`. An irreversible migration requires an Aurora
snapshot before execution and disables automatic rollback. The controller stops
when two release snapshots are retained; removing a snapshot is a separate
owner-authorized deletion. Do not retry unknown migration/apply outcomes or delete
a stale lock. Use the existing protected emergency controller actions and journal
readback. A verified Lambda-only smoke failure can restore exact previous packages
through a new guarded saved plan and verify the original processing state. A
non-Lambda release or unknown result stays locked for investigation. Read-only
page/database smoke checks have three bounded attempts. A runner can resume the
original committed CI release and verify/finalize again when no rollback apply
has started; a recorded rollback apply must be reconciled or completed through
`restore-request`. The rollback plan is validated and persisted while processing
is still restored, before a new pause. A restore after a verified compatible
migration conditionally records the verified Flyway and additive ACL baseline in
`last.json`, retaining the prior runtime revision and package identities.

For a confirmed applied Java or infrastructure release whose smoke remains bad,
the owner may dispatch the existing Production release workflow from main with
`action=accept-failed-request`, the original failed release SHA and original
successful main CI run. Use this only after read-only inspection establishes
`smoke_failed`, `apply:done`, no rollback apply intent and the owned lock. The
protected deployment job verifies the original saved-plan binding, actual state
and refreshed provider values, live code hashes, restored operational state,
Flyway and complete ACL. It conditionally records the actual installed revision
with `recovery_required=true`, checkpoints `failed_installed` and releases only
its own lock. It emits no successful deployment marker. Frontend publication
fails closed while that flag is present. The owner then publishes a reviewed
forward-fix PR with a runtime change; its successful verification clears the flag.
The failed release cannot be retried as a successful no-op. Unknown or partially
applied mutations cannot use this action. If any verification fails or the write
outcome is uncertain, reread the existing journal and `last.json`; retain the
owned lock until its outcome is established. Never edit the journal manually.
This exceptional recovery was explicitly authorized by the owner for B1; it
adds no AWS authority or workflow. A subsequent Lambda-only forward fix can fail
and roll back to that same marked baseline. After confirmed rollback, verified
previous package hashes, exactly restored processing, database invariants and
unchanged frontend context and baseline, an observed health-smoke failure records
a failed rollback outcome and conditionally releases the original lock. The old
`recovery_required=true` baseline remains intact, the run stays red and no success
marker is published. Another backend forward fix can proceed. Integrity or
authorization failure, unconfirmed mutation or a healthy baseline with a failed
rollback smoke still requires locked recovery.

A page-enabled Terraform plan requires the actual existing private frontend
release bucket as `frontend_release_bucket`. Supply it in the owner's private
Terraform inputs before any local D2 plan/apply; an empty or missing value fails
validation. Controller-owned releases already provide it.

### Verification and limitations

B1, S0, automatic F1 and live frontend recovery are verified. B2 passed targeted
independent review and the consolidated offline checks (315 tests, Terraform
format/init/validate, workflow syntax and D2 scope). Terraform validate required
one local retry for the known sandbox provider IPC failure. The automatic backend
deployment remains pending publication and green CI. The owner accepted A3 and
A10 on the combined hosted negative, required-gate, pre-merge source-authority
and saved-plan rejection evidence. Dedicated hosted negative PRs for these two
criteria were not executed; their literal end-to-end checks are not claimed as PASS.
The connected browser covers owner read boundary, vacancies (normal and excluded),
Skills inventory, protected write/retry, exact decision and Skills correction
replay, Source Report, Market Analysis and session lifecycle. It uses real handlers
and synthetic provider fixtures; live Cognito login and PostgreSQL are outside
that browser probe. Mandatory normal CI SQL tests remain in place. The CD pointer
and backend journal provide the exact pair binding. Immutable assets remain
retained; storage failure is explicit and no embedded fallback is deployed.

B2 also prevents terminal journal retries from creating a new release lock and
rejects empty HTML, JS or CSS objects before adding immutable cache headers. For
any release outcome with uncertain apply or migration, use the existing journal
reconciliation procedure above; never delete a lock to force progress.

Final B2 acceptance requires an ordinary main merge to deploy automatically,
then readback of runtime revision and package hashes, successful database and
site smoke, the unchanged frontend pointer and assets, restored processing,
successful deployment marker, completed journal, absent lock, no recovery flag,
and no unexpected plan or authority changes. The implementation and local checks
cannot establish these production results before merge.

## Historical record

The material below is retained as dated evidence of the preceding delivery system.
Use the current operating contract above and the linked runbook for the replacement.

## Scope and status

Frontend base: 80d6dbfc30c69a1d35a662abe1396e15a2fa3b37.
Backend base: 83306863aba9a7cc5f7b12fcc4e0ca2ed7960e10.
Branches: codex/frontend-artifact-delivery and codex/frontend-delivery.
All changes are uncommitted. Existing worktrees and unrelated edits are preserved.

Implemented: frontend main candidate publication; backend bounded ZIP/provenance
validation, read-only discovery normalizer/poll core, durable conditional journal,
backend-owned production admission, approval identity/context fences, immutable
staging, conditional pointer switch, HTTP static reader and conditional rollback.
The local object store uses SQLite solely to emulate conditional objects; it is
not a new application database/service. A prepared S3 adapter is not live-tested.

Not installed: scheduled GitHub/AWS transports, protected environment jobs, IAM,
S3 static serving in the current API handler, embedded-mode control or receipt
publication by the backend release controller. These are explicit bootstrap gates,
not functionality claimed by the local rehearsal. No production workflow is enabled.
Do not treat this increment as a production-ready deployment system.

## Candidate and trust contract

The frontend publishes candidate.json/candidate.sha256 plus four exact dist files.
Backend intake checks the GitHub ZIP digest and independent metadata digest,
source/run/attempt, numeric repository and configured workflow identity, successful
Frontend CI job and Sonar check, file hashes/sizes, archive paths/types/duplicates,
8 MB ZIP / 16 MB expanded limits and a one-JS/one-CSS HTML/manifest contract.
Poll scans at most 20 runs/20 artifacts and downloads at most one archive per call.
No candidate JavaScript runs in privileged preparation.

`production-policy.json` is backend-owned and has an EMPTY exact-pair allowlist.
A frontend stage label cannot admit a candidate. Production also requires connected
API compatibility evidence bound to that candidate and deployed backend identity.
Local-static evidence is explicitly rejected in production. Policy/environment
identities are fenced; rehearsal preparation cannot be promoted in production.
The compatibility callback is a trusted integration boundary, not a frontend field.

## Preparation, approval and recovery

Candidate identity is SHA-256(frontend revision + ':' + bundle digest), independent
of a rediscovered archive's run attempt. The journal stores previous attempts.
Repeated polls return the existing record without a new approval announcement.
Failed/cancelled preparation requires explicit retry; retry creates a new attempt,
new compatibility receipt and approval identity. Poll never retries it implicitly.
An orchestration runner lost between durable preparation and creating its approval
job must use that explicit retry path, not edit/delete journal objects.

Preparation snapshots the backend receipt and current pointer with their ETags.
A changed backend or site invalidates approval; explicit re-preparation must check
compatibility again. The same source SHA with a changed receipt/ETag also fences.
Under the shared backend production lock, promotion rechecks context, records
switch intent, conditionally changes the pointer, verifies served hashes, and
records completion before releasing its own lock. A confirmed pre-switch
rejection can release that lock. An unresolved write keeps the lock and the
available journal evidence. A subsequent call can reacquire the same owner
without writing another lock object.

Rollback uses a separate approval bound to the candidate, current pointer and
ETag, backend receipt and ETag, and the previous pointer. A verified switch or a
failed-verification switch can be restored. A switch with a lost response is
eligible only when the live pointer matches the intended version and hashes and
the original lock is still held. The rollback reuses that lock for an incomplete
promotion. It records `rolling_back` with the approved context, target and owner
before writing the pointer. See the [A1–A4 local verification](#a1a4-recovery-local-verification)
for recovery steps and evidence.

## Serving contract

The page Lambda defaults to the embedded baseline in its own ZIP. The release
packager and the Terraform archive precondition both check the complete asset
set against `embedded-release.json` and validate its API contract identifier.
Both paths check the SHA format of `sourceRevision`. It is a maintainer-recorded
source reference, not a Git provenance check against that revision's tree.
The release ZIP and Terraform archive include the manifest, static reader and
complete embedded assets.

Remote mode serves the selected HTML at `/` and only the exact requested
version at `/app.js?v=<version>` and `/style.css?v=<version>`. HTML uses no-store.
Versioned assets use immutable cache headers. Existing same-origin routes, CSP,
MIME and nosniff apply. Unversioned scripts and styles, `/browser-session.js`,
`/read-recovery.js` and `/?asset=brand-icon` always come from the embedded
package. They stay available to pre-cutover tabs during an S3 failure. Failed
remote HTML reads return 503. Missing versioned assets return 404. After
explicit embedded recovery an already open remote tab may need to reload `/`.
See [the A7 cutover and recovery handoff](#a7-first-cutover-and-embedded-recovery).

## Backend dependency receipt

After backend deployment, restoration and live verification, the backend release
controller can publish `release/frontend/backend.json` before releasing the
shared lock. The hook runs only when the trusted release configuration contains
the boolean `publish_frontend_backend_receipt: true`. The current production
configuration and permission setup are unchanged. Any future activation requires
owner approval and a check of the backend release role's exact-key IAM access.

The controller derives `revision` from the approved deployment manifest whose
artifacts passed release verification. It sets `apiContract` to the backend-owned
identifier `job-agent-page-api-v1`. Change that identifier when the page API
contract changes. The `verification` field identifies the private journal key
and verification record, with its SHA-256 digest. The verification record binds
the revision, CI run, approved manifest and successful verification/restoration.
A GitHub deployment marker is best-effort reporting and is not the receipt source.

### A5 publication recovery

1. Under the shared lock, finalization records the exact intended receipt,
   verification evidence and prior ETag in the journal. It creates the receipt
   conditionally if absent and uses If-Match for an existing receipt.
2. Completion requires an exact byte-for-byte readback with an ETag. If the
   request fails or the result is unreadable, the release stays in `verified`
   with its shared lock. Frontend preparation may read the old receipt during
   this interval, but the backend lock blocks frontend promotion.
3. Inspect the same release and resume the existing protected deploy action
   using its original revision, CI run, manifest hash and plan hash. The existing
   verified path rechecks live restoration and policy evidence. If the receipt
   already matches the recorded intent, finalization records the observed ETag
   and finishes without writing again. If the old ETag still matches, the
   controller retries only the conditional receipt write. A different receipt
   or ETag stops recovery for review. Keep the lock and existing configuration
   while resolving missing permissions or readback issues.
4. After readback is durable, finalization checkpoints completion and calls
   `finish()`. The new receipt invalidates older frontend preparations and
   approvals through the existing context fence. Re-prepare to check compatibility
   with the new backend and obtain fresh approval.

Local verification on branch `codex/frontend-delivery-backend-receipt`, base
`8758ce14e32a9282307348042306c0af8ba20fe5`, passed 148 release-controller tests
and 53 frontend-delivery tests. Both commands exited 0. Synthetic controller and
shared-store checks cover ordering, no receipt after failed live or policy
verification, a lost response before and after the write, refusal to overwrite
an unexpected receipt, and rejection of a frontend approval prepared against
the prior backend. Logs, command receipts, hashes and diff are in
`/private/tmp/frontend-backend-receipt-a5/`. A6–A9 remain separate.


## AWS and GitHub hookup for separate approval

`infra/release/frontend_delivery/aws-permissions.json` is a review-only permission matrix,
not an installed policy. Bind its ${BUCKET} to the existing private release bucket.
Keep SSE-S3 encryption and current region/account. No bucket creation, broad IAM,
PassRole, database, Telegram or collection permissions are required.

- Static reader: GetObject only for the pointer and immutable version prefix.
- Preparation: GetObject for backend/pointer/candidates/versions and the exact
  shared lock key `release/active.json`. PutObject for candidate journals and
  immutable versions. The lock is read-only for preparation.
- Promotion/rollback: GetObject for the same evidence and shared release lock;
  PutObject only for pointer, candidate journals and release/active.json;
  DeleteObject only for release/active.json. No immutable-version deletion.
- Verified backend receipt publisher: GetObject/PutObject only for backend.json.

Object creation uses If-None-Match:*. Mutable writes use If-Match. Lock deletion is
conditional. Review bucket-policy enforcement, installed SDK support and actual
role memberships before installation; local tests do not establish IAM behavior.
See [S3 conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)
and [enforcement](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html).

Use a frontend-repository read-only Actions/contents credential if the intended
backend Actions identity cannot download sibling artifacts. Do not assume its
GITHUB_TOKEN has that access. Configure a disabled-by-default scheduled workflow,
with discovery/preparation separate from a protected production approval job; bind
approval to backend controller SHA, candidate, context and action. The historical
dedicated frontend queue is superseded by the shared job-agent-production
queue and the durable S3 release lock.
Verify actual production required-reviewer protection before enabling it.
See [cross-run/repository downloads](https://github.com/actions/download-artifact).

One bootstrap release/permission amendment requires separate owner approval.
Ordinary subsequent UI releases stage files and switch the pointer; no Java build,
image push, migration or backend rebuild. Costs are Actions, artifact retention and
private S3 storage/reads. No new always-on resources; actual costs are unmeasured.

## Focused verification and remaining gates

Commands/results and source manifests: /private/tmp/job-agent-independent-delivery/.
The local rehearsal uses the REAL emitted frontend bundle and actual validation,
poll, journal, reader and switch/rollback code, with synthetic GitHub/deployment
metadata and localhost HTTP. It proves no live API compatibility, S3/IAM behavior,
GitHub approval enforcement, browser UI parity or production deployment.

Before activation: affected independent review; remote CI/Sonar; real sibling access;
backend-owned compatibility admission process; connected API checks; bounded live
identity read approval; scheduled/protected workflow wiring; IAM/SDK verification;
real-handler embedded fallback and unchanged-switch/rollback recovery; reviewed
bootstrap plan; explicit production approval. The foundation must never be promoted.

## Executed local evidence (2026-12-14)

Evidence root: `/private/tmp/job-agent-independent-delivery/`.

- `npm ci --ignore-scripts --offline`: PASS; no dependency downloads.
- `npm run typecheck`: PASS.
- `npm test`: imported 110/110 and foundation 16/16 PASS, no skips.
- `npm run build` and `npm run check:artifact`: PASS; one JS + one CSS.
- `npm run publish:candidate`: PASS with explicitly SYNTHETIC run 424242/1
  and frontend source identity 80d6dbfc30c69a1d35a662abe1396e15a2fa3b37.
- Initial backend unit run: 15/15 PASS; initial localhost rehearsal PASS.
- Namespace-correction backend run after moving the package under release tooling:
  `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest infra.release.frontend_delivery.tests.test_delivery -v`:
  16/16 PASS, including unchanged runtime-artifact classification.
- Namespace-correction rehearsal:
  `PYTHONDONTWRITEBYTECODE=1 python3 -m infra.release.frontend_delivery.rehearsal --candidate-directory /Users/alex/.codex/worktrees/frontend-artifact-delivery/job-agent-frontend/.frontend-candidate --output /private/tmp/job-agent-independent-delivery/rehearsal-2`:
  PASS; seven steps, including duplicate poll suppression, stop before approval,
  wrong-approval rejection, exact served hashes after test approval, retained old
  assets, and separately approved rollback to the exact previous site.
- Candidate ID: f4c5e57c91a90a28004c3cb2391346c0d09f9db2fed647738a30286791acaf4c.
- AWS calls / production changes: zero. No test/build failures occurred.
- The duplicate-ZIP negative test intentionally emits Python's duplicate-entry
  warning; rejection is asserted. It is not a skipped/failed check.

The first successful run is preserved in results.json. The namespace correction
moved tooling from infra/frontend_delivery to infra/release/frontend_delivery so
it does not trigger a Java/runtime rebuild through the existing classifier.
The classifier itself is unchanged. Only affected backend tests/rehearsal were
repeated, recorded in affected-results.json. Frontend executable hashes were
unchanged, so its successful evidence is reused; subsequent edits are documentation.
Final-source/preservation/whitespace receipts and exact diffs accompany the logs.

The rehearsal uses a real built frontend candidate and actual delivery/reader code,
with synthetic GitHub and deployed-backend evidence. It does NOT prove real API
compatibility, S3/SDK/IAM behavior, protected GitHub approval or installed scheduling.
Request affected review of publication, validation, journal/context/approval fences
and local serving/rollback. Production hookup and activation remain separately gated.

### Final admission-fenced source

A final contract check extended production environment/policy admission to recovery
and rollback as well as promotion. Added a regression proving that production cannot
reconcile or restore a rehearsal state. Only affected backend checks were repeated:
17/17 PASS in backend-tests-fenced.log; the seven-step localhost cycle PASS in
rehearsal-fenced.log and rehearsal-3/result.json. No failures or skips.
Source receipts: fenced-tested-source.json and final-receipt.json. Previous results
and namespace-correction runs remain preserved separately. Frontend executable
sources remain identical to their successful 110+16/typecheck/build/publish run.
No code changed after this final affected run; only evidence documentation changed.

## B1/B2 affected-review correction — 2026-12-14

Scope: review-only permission matrix, this handoff and focused permission checks.
No runtime code, frontend, controller, schedule, trust policy or AWS role was changed.
The following policies are fragments for later reviewed installation, not installed
permissions. Existing P1–P3 and A1–A9 remain open as recorded below.

### B1 — Scoped listing and fail-closed missing-object handling

Each identity policy now allows s3:ListBucket on the BUCKET ARN (not an object ARN),
conditioned by StringLike on the actual s3:prefix request context:

| Role | Permitted requested prefixes/keys |
| --- | --- |
| static_reader | release/frontend/pointer.json; release/frontend/versions/* |
| preparation | backend.json and pointer.json under release/frontend/; release/frontend/candidates/*; release/frontend/versions/*; release/active.json |
| promotion | The same read prefixes as preparation |
| backend_receipt_publisher | release/frontend/backend.json only |

Concrete ListObjectsV2 requests use Prefix equal to the full required key, e.g.
reader Prefix=release/frontend/versions/<version>/app.js; preparation
Prefix=release/frontend/candidates/<candidate>.json; both preparation and promotion
may request Prefix=release/active.json. Use MaxKeys=1 for the diagnostic, never unscoped listing.
The policy limits requested prefixes, not returned exact-key equality: results may
include longer names sharing an exact-key prefix; any future existence probe must
compare the returned Key exactly. It must not infer exact-key presence from KeyCount.

CRITICAL LIMIT: current S3Store.get calls GetObject(Bucket, Key); it does NOT make a
ListObjectsV2 request or supply s3:prefix. The local policy truth table therefore
rejects a ListBucket check with absent prefix context. We do NOT assert that this
scoped permission makes a missing GetObject return 404 on S3. No StringLikeIfExists,
empty-prefix wildcard or unscoped ListBucket is added to manufacture that claim.
AWS documents that missing GET status depends on effective ListBucket permission;
its scoped-condition evaluation for this GET path must be established on AWS.
[GetObject permissions](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html)

Existing S3Store.get is unchanged: only explicit NoSuchKey/404 is absence.
AccessDenied/403 and all other failures propagate. The local error-double regression
proves only this client branch; it is not SDK or live S3 permission validation.
If missing GET remains 403, use the owner-approved N2 create-first plan below for
writable new objects; do not treat 403 as absence or broaden listing. Activation
stays BLOCKED until that runtime path is implemented and verified. Read-only static
reads continue to fail closed; this plan grants no new writes to the reader.

#### Exact AWS hookup test — NOT EXECUTED

After separate permission/setup approval, use a reviewed isolated bootstrap fixture
with the SAME key layout and rendered policies, actual installed role sessions,
endpoint/bucket policies and boundaries. It must contain no personal/production data.
Run the absent-object tests ONLY as dedicated frontend static_reader, preparation
and promotion role sessions. Record their exact session/role identities and verify
that no other identity, session, bucket/access-point or other applicable grant
supplies broader ListBucket permission. Retain the effective-policy evidence and
negative unscoped/out-of-prefix listing results. If a separate ListBucket grant
exists, the session is not an eligible test subject until its isolation is resolved.
NEVER use the existing backend release role for this proof: its broader permissions
could produce a false 404 success. The backend receipt publisher's permissions are
reviewed separately; its session is not missing-object evidence for frontend roles.

For each dedicated frontend role, select one existing allowed key and one absent
allowed key of each needed family. Reader tests pointer.json and
versions/<fixture-id>/app.js; preparation adds backend.json and
candidates/<fixture-id>.json; promotion adds release/active.json. The preparation
and promotion sessions also cover backend.json reads. Test missing exact singleton
keys only in the isolated fixture; NEVER delete a live pointer/lock/receipt.

Run the following requests for each existing/missing pair under its actual role
session, using the same installed SDK/configuration as delivery:

```python
client.get_object(Bucket=bucket, Key=key)  # EXACT current runtime request; no Prefix
client.list_objects_v2(Bucket=bucket, Prefix=key, MaxKeys=1)
```

Assertions: existing GET=200 with expected bytes/ETag; absent GET=404 NoSuchKey;
scoped listing=200 and exact Key absent/present as seeded. Unscoped ListObjectsV2
and Prefix=release/private/ must be AccessDenied under these isolated roles.
Then temporarily attach an isolated-fixture explicit GetObject Deny for an existing
allowed key and verify GetObject returns AccessDenied and S3Store.get raises; it
must never return (None,None). Restore the fixture policy through the approved path.
Record role ARN, exact key/prefix, HTTP status, safe error category and request ID;
never credentials or object body. A 404 is valid evidence only from the isolated
frontend sessions above. If an absent GET returns 403, the original GET-first path
has NOT passed; select and verify N2 below. Successful scoped listing alone does
not pass that path. No automatic policy widening or 403-to-absence mapping.

### B2 — AWS-enforced immutable versions and pointer authority

The JSON remains a matrix of four identity policies and now includes a separate
bucket_guardrails RESOURCE-policy fragment. Merge that fragment with the existing
bucket policy; never replace its unrelated safeguards. Substitute BUCKET,
PREPARATION_ROLE_ARN and PROMOTION_ROLE_ARN only from approved identities.
Neither delivery role receives PutBucketPolicy, IAM mutation or bypass authority.

- Preparation's version PutObject Allow requires literal s3:if-none-match="*".
- Bucket Deny blocks missing/wrong If-None-Match and version writes by principals
  other than the preparation ROLE ARN, even with another broad identity Allow.
- Bucket Deny also blocks DeleteObject/DeleteObjectVersion for version keys so a
  delete/recreate API sequence cannot bypass immutability.
- Pointer writes are denied to every principal except the promotion ROLE ARN.
- Promotion's pointer Allow requires nonempty, non-wildcard s3:if-match. Bucket
  Deny blocks absent/empty/wildcard If-Match, including an extra identity Allow.
- Pointer deletion is denied. These denies touch only pointer.json and versions/*;
  candidate journals, backend receipt and shared-lock permissions are preserved.

IAM enforces required headers/principal; S3 enforces the actual create/CAS
precondition: If-None-Match:* on an existing key and stale If-Match must fail (412,
or the documented concurrent-operation conflict), not replace the bytes. A valid
header alone is not proof of matching state. No multipart/copy exemptions are granted;
this bounded uploader uses single PutObject. No object-lock/WORM, lifecycle or
administrator-proof retention claim is made. Inspect existing lifecycle settings
before activation. Bootstrap must establish the approved initial pointer before
these regular-operation guardrails are enforced; regular promotion has no pointer
create-only exception. First-cutover/embedded recovery remains A7, not resolved here.
[Conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html)
[Policy enforcement](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html)

"After approval" depends on installing A6: only the protected production approval
job may assume promotion. IAM cannot inspect a GitHub Approve event itself. These
fragments restrict writes to that role, but do not claim installed trust/reviewer
protection. Without A6, production remains disabled.

The local tests model only the listed condition operators/statement precedence.
They show explicit Deny defeats a broader Allow, normal unconditioned writes fail,
correct conditional requests are allowed by the matrix, and out-of-scope listing
is not allowed. They are NOT an AWS IAM simulator or live effective-policy proof.

Before activation, test actual fixture roles against rendered identity + bucket
policies: unconditioned version PUT=403; first create-only PUT=200; second PUT of
DIFFERENT bytes with If-None-Match:*=412/conflict and original bytes unchanged;
version PUT by promotion/reader/receipt roles=403; DeleteObject/DeleteObjectVersion
on a version=403. Pointer PUT by preparation=403 even with matching ETag; promotion
PUT with no condition or If-None-Match only or If-Match:*=403; stale ETag=412/conflict;
current ETag=200; reread exact bytes/ETag. Verify no tested role can modify the guardrail
policy or assume another role. Use the isolated fixture only, NOT production keys.

### Retained independent review — verbatim owner-provided disposition

The following are NOT fixed by B1/B2 and are NOT owner-accepted deferrals.
P1–P3 are non-blocking for this local increment; A1–A9 block production hookup.
In addition, rehash/recheck prepared version files immediately before switching
remains a required activation-stage correction. No earlier stage hash verification
is being presented as that pre-switch recheck.

```text
4. NON-BLOCKING NOW (fix before production hookup)

P1 LOW: rehearsal policy is not bound to the store.
- Location: core.py:131-133.
- Trigger: Delivery(S3Store, {"environment": "rehearsal"}) admits everything on the real bucket.
- Fix: S3Store, or the future production entry point, requires policy environment == "production". The rehearsal entry point requires LocalStore.

P2 LOW: frontend lock records are indistinguishable from backend locks.
- Location: store.py:23-25.
- Trigger: a stuck frontend owner looks like an unknown backend revision. Backend releases stop with UNRESOLVED_PRIOR_RELEASE and no pointer to the frontend journal.
- Fix: write {"release": owner, "kind": "frontend", "candidate": id}. The backend reads only "release", so this is compatible.

P3 INFO: real-format assumptions are untested.
- validate_archive assumes the real upload-artifact@v4 ZIP has exactly 6 file entries and no directory entries, and that the REST "digest" field equals the downloaded bytes.
- Missing fields raise KeyError rather than a DeliveryError category. It fails closed, but loses the constant category.

5. MUST COMPLETE BEFORE PRODUCTION HOOKUP / ACTIVATION

A1–A4 below are the original review findings. The implementation and local
evidence for their correction are recorded in the A1–A4 recovery section at the
end of this document. Production activation remains a separate decision.

A1 Failed verification leaves an unverified version live with no way back.
- Location: core.py:199-201, 229-231.
- After the pointer switch, verify() failure leaves phase "switched" with the lock held.
- reconcile only re-verifies, and rollback_request requires phase "complete". The bad version stays served and the shared lock also blocks backend releases.
- Needed: an approved "restore from switched/switching" action that is CAS-bound to promoted_pointer_tag and runs under the same owner.

A2 Rollback has no intent record and no recovery.
- Location: core.py:244-255.
- No "rolling_back" phase, target or owner is journaled before the pointer write.
- After an uncertain write or a verify failure: state stays "complete", the pointer is no longer the candidate, the approval recomputes differently and reconcile refuses. This is a dead end with the lock held.
- Needed: journal intent before the write, plus a reconcile-rollback path.

A3 Lock leaks when a step fails before any switch.
- Location: store.py:23-25; core.py:188-196.
- acquire is create-only, so it is not idempotent for its own owner: a lost acquire response, or a CAS conflict on the "switching" journal write (for example a concurrent explicit retry), leaves the lock held while the journal says "prepared".
- Re-promotion then fails and reconcile refuses.
- Needed:
  - same-owner idempotent acquire, as the backend's is;
  - release on a definite pre-switch failure;
  - an unchanged-switch recovery path (already listed in the handoff).

A4 S3Store does not separate a definite rejection from an unknown outcome.
- Location: store.py:85-92.
- S3Store.put/delete do not distinguish 412/409 (definitely not written) from transport errors (unknown). A1–A3 recovery cannot classify outcomes without this.

A5 The backend.json publication hook is implemented and locally verified.
- Its default is disabled. Production activation and effective permissions remain pending.
- See the [backend dependency receipt and recovery](#backend-dependency-receipt).

A6 Approval and trust wiring is implemented for local review. See
[the A6 handoff](#a6-approval-and-trust-handoff) for activation gates.

A7 Local implementation exercises embedded recovery in the actual page
package. [The A7 handoff](#a7-first-cutover-and-embedded-recovery) records the
uninstalled bootstrap and live verification gates.

A8 Real-world rehearsal.
- Rehearse with a real GitHub artifact ZIP and digest, real cross-repository read access, the Sonar check name, a production verify against the real handler's CSP, and failure-path rehearsals of A1–A3.

A9 Connected API compatibility.
- Provide the connected API compatibility producer (a trusted callback) and the owner process for production_pairs.
```

### B1/B2 local result and handoff

Executed only:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest infra.release.frontend_delivery.tests.test_permissions -v
git diff --check
```

Result: 10/10 PASS, 0 failures/errors/skips; no downloads, SDK installation,
AWS calls, schedule changes or deployments. Static matrix checks include both
conditional-write positive cases and explicit-Deny negative cases with an extra
broad Allow. The legacy unconditional-write case is accepted without the guardrail
and rejected with it, so the regression detects the original permission gap.
AccessDenied/403 propagation is tested with a transport error double, not a real SDK.
Tracked/untracked whitespace and preservation receipts accompany the exact task diff.

Evidence: /private/tmp/job-agent-frontend-delivery-b1-b2/permissions-tests.log,
before-source.json, correction.diff and receipt.json. All existing delivery/runtime
files are byte-identical to their pre-task snapshot. Earlier lifecycle/rehearsal
results are reused for unchanged code, not presented as newly executed checks.
No broad suite/build/HTTP rehearsal was repeated for this policy-only correction.

B1 remains subject to the exact scoped-missing-GET AWS activation gate above.
B2 is locally checked policy enforcement intent, not installed/effective AWS proof.
Request narrow re-review of B1/B2 matrix, conditions and retained activation gates.

## B1/B2 re-review disposition and AWS test-plan addendum — N1/N2

Owner disposition: B1/B2 re-review READY. This documentation clarification requires
no further review. The earlier narrow re-review request is fulfilled. This does
not authorize AWS installation, scheduling, deployment or activation; P1–P3 and
A1–A9 remain recorded and open for their stated production gates.

### N1 — Isolated frontend-role evidence

The AWS missing-object test above now requires only dedicated frontend reader,
preparation and promotion sessions, with evidence that they have no independent
ListBucket grant beyond the proposed scoped policy. Verify all applicable policy
paths, not just the new fragment. The existing backend release role MUST NOT be
used: its permissions could mask the defect. Record isolation alongside each
missing-object response; a 404 from an ineligible session proves nothing here.

### N2 — Create-first when missing reads are access-denied

This is the approved implementation/test plan for the AWS hookup stage, NOT a
runtime change in this documentation task:

1. If scoped missing-object GET returns 403, preserve that as AccessDenied. For
   operations authorized to create a new object, attempt the conditional creation
   directly with If-None-Match:*. The right to attempt creation comes from the
   operation/role, not an inference that the 403 meant the object was absent.
2. If conditional creation succeeds, read the object back and validate its exact
   bytes/hash and required identity before treating staging/preparation as confirmed.
3. If creation returns 412 PreconditionFailed, do not overwrite or invent a new
   request. Read the already existing object and validate its content/identity;
   follow the existing journal/CAS semantics for mutable state.
4. For immutable version files, REMOVE the preliminary GET altogether: create-only
   PUT first, then verify the stored contents, including the 412-existing-object
   path. Both a new object and an identical existing object must verify; different
   contents or a failed verification must stop preparation.
5. A subsequent GET 403 remains an error. A failed/missing read-back does not confirm
   content. Classify 409 and uncertain transport outcomes under A4 and reconcile
   before any retry; this addendum does not introduce blind retries.

Do not expand ListBucket. Do not map any 403 to absence. This plan applies only to
writable new-object operations: it grants no PutObject to the reader, no authority
to create/replace the active pointer, and no new bootstrap exception. Pointer
updates still require promotion authority and exact If-Match, as B2 specifies.

Add AWS fixture cases: create-first on an absent allowed version key; the same
create on an identical existing key returning 412 followed by successful content
verification; 412 with different stored contents rejected; read-back 403 rejected;
ordinary overwrite still denied by policy. Record that no preliminary version GET
occurs. Use the same dedicated role sessions and policy-isolation evidence as N1.
Keep A1–A4 recovery, A5 backend receipt, A6 controller/action/approval binding,
A7–A9 and pre-switch prepared-file rehashing as separate activation prerequisites.

Only this handoff changed. No runtime/policy changes, tests/builds, AWS operations,
schedule changes or deployment were performed for N1/N2. Documentation consistency
and tracked/untracked preservation/whitespace checks are recorded in
/private/tmp/job-agent-frontend-delivery-n1-n2/receipt.json and correction.diff.

## Real GitHub frontend artifact intake — 2026-12-14

### Scope/source

Backend base/main: c961586ae12629543ed5809ea28aef9457428f6a (merged PR #126).
Branch: codex/frontend-delivery-github-intake.
Worktree: /Users/alex/.codex/worktrees/frontend-delivery-github-intake/job-agent.
Frontend source: b0b319fcb63c8db5d2da36a87ad686a82d25bb1d.
Existing worktrees were preserved. No frontend or delivery-runtime policy was changed.

Added github_intake.py: fixed-repository GET-only GitHub CLI transport with request
IDs/SHA pins, 30-second per-request timeout, bounded metadata collections (100,
reject incomplete responses), a 2 MB metadata limit and existing 8 MB archive limit.
The workflow identity is backend-pinned to ID 453649146 and .github/workflows/ci.yml.
There are no write-method, schedule, AWS, production-approval or S3-switch operations.
The CLI exercises discovery/dedup only in explicit local SQLite stores; it does
not call promote or rollback. Existing archive validator/discovery core is unchanged.

### Verified real evidence

- Repository: AlexS968/job-agent-frontend, numeric ID 1496282955.
- Workflow ID 453649146, path .github/workflows/ci.yml, active.
- Run 49338455274, attempt 1, push/main, completed/success, exact b0b319f... SHA.
- Frontend CI job: same run/attempt/SHA, completed/success.
- Latest SonarCloud Code Analysis: same SHA, sonarqubecloud app, completed/success.
- Artifact ID 16781393810, exact run/attempt-bound name, same repository lineage,
  unexpired, size 70472 bytes.
- REST digest and ORIGINAL downloaded ZIP SHA-256 both:
  ee98c947722c0c6d7ebbada37db4a0ea17e88d383da5701bead1951a0dc1e26c.
- A preliminary original download and the download through the new transport are
  byte-identical. Neither was repacked; no bytes from extraction were rezipped.
- Six regular file entries, no directory entries:

```text
candidate.json (1039 bytes)
candidate.sha256 (65 bytes)
dist/.vite/manifest.json (185 bytes)
dist/assets/index-DxEaeYWx.js (220277 bytes)
dist/assets/index-zPYi-qyc.css (871 bytes)
dist/index.html (474 bytes)
```

The existing validator accepted the original ZIP and all file/provenance/hash
checks. Real layout matches its six-entry assumption; NO validator change was
necessary. This resolves only P3's layout/digest assumption for this one real
artifact, not its general malformed-input error-category observation or all future
upload-artifact formats. Candidate ID:
66dbc4ed0c7039bd2ee46182bb933f488532bf27552f58f596a26bccf0c601a4.

Actual core poll/journal exercised twice using the verified metadata/original ZIP:
first local preparation=true; repeated preparation=false. These local preparation
identities are NOT real GitHub approval requests. The SAME Foundation ZIP was
rejected through the backend production admission with PRODUCTION_PAIR_NOT_APPROVED.
production-policy.json remains unchanged with an empty production_pairs list.
No runtime write, switch, real owner decision or production request was performed.

### Executed checks and history

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest infra.release.frontend_delivery.tests.test_github_intake infra.release.frontend_delivery.tests.test_delivery infra.release.frontend_delivery.tests.test_permissions -v
```

Final result: 41/41 PASS (14 new intake + 17 lifecycle + 10 policy checks), no skips.
The first attempt aborted at import because the newly added newline-injection test
fixture contained an incorrectly escaped newline. Corrected that fixture only;
preserved tests-1.log, and ran the final source successfully in tests-2.log.
The successful real-network intake used the same unchanged transport source.
Static whitespace/preservation/source receipts accompany the exact task diff.
No Maven/Docker/Node/build/broad suite was run or required for this Python tooling.

The generic GitHub connector read metadata but cannot return binary archives; its
direct-artifact URL was also unsupported. Original ZIP download therefore used
existing local gh authentication, not a substitute repacked payload. A sandbox-only
gh auth status reported invalid access before network escalation; authenticated
GETs outside that network restriction succeeded, so no reauthentication was needed.

### Repeat without mutations

Requirements: existing GitHub CLI with authenticated frontend Actions read access,
Python standard library, checkout of this backend branch, and a NEW output path.
Do not put a token on the command line or in Git. The artifact expires; an expired
or changed artifact fails closed and must not be silently replaced with a newer run.
No package installation or AWS credential is needed.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m infra.release.frontend_delivery.github_intake \
  --run-id 49338455274 \
  --artifact-id 16781393810 \
  --revision b0b319fcb63c8db5d2da36a87ad686a82d25bb1d \
  --archive-sha256 ee98c947722c0c6d7ebbada37db4a0ea17e88d383da5701bead1951a0dc1e26c \
  --output /private/tmp/job-agent-frontend-intake-repeat
```

The command retains original.zip, metadata.json, receipt.json and local-only journal
files. It refuses to overwrite an existing output directory. Failed attempts retain
a failure marker; an explicit retry uses another output directory.

### Access actually checked / workflow gap

Successful metadata and original-ZIP reads used the owner's existing LOCAL gh
credential context, confirmed login AlexS968. The transport issued GET requests only.
This proves that context can read this artifact; it does NOT prove that its token
has no write capabilities or that another token/identity has access. No credential
was installed, rotated, exported to files/logs or added to GitHub secrets.

Before future workflow hookup, repeat this pinned intake using the intended backend
Actions identity and frontend-repository-limited read-only credential (Actions read,
Checks read, and only needed repository metadata/contents access). Verify the actual
installation/token permissions and cross-repository artifact download, workflow/job
identity and latest Sonar evidence. Do not assume the backend GITHUB_TOKEN inherits
the owner's local access. Use that identity without a local gh user credential and
without granting write/admin permissions. No such workflow-context proof is claimed.

Live API compatibility, production approval, schedule/trust wiring, AWS/S3 rights,
N1/N2 AWS tests, backend receipt hookup, pre-switch hash revalidation and the other
retained P/A activation gates remain unchanged. Foundation is not production-ready.

Evidence: /private/tmp/job-agent-frontend-github-intake/live-1/receipt.json,
metadata.json, original.zip, tests-1.log, tests-2.log, correction.diff and
final-receipt.json. Archive binaries/temporary signed download URLs are not in Git.
Request affected review of the GET transport, evidence pinning and this intake result.


## A1–A4 recovery local verification

Branch `codex/frontend-delivery-recovery` starts at main `b34ad73` (PR #127).

- After verification fails following a switch, request a separate rollback
  approval with `rollback_request(candidate_id)`. Pass that approval to
  `rollback(candidate_id, approval, verify)`. The source version, hashes and
  ETag must match and the backend receipt must still match. The verification
  callback must confirm the restored site before the journal records `restored`
  and releases the rollback owner's shared lock.
- After an interrupted rollback, call `reconcile_rollback(candidate_id, verify)`.
  If the pointer matches the persisted target, verify and finalize without
  another pointer write. If it still matches the approved pre-rollback snapshot
  including ETag, resume with the original conditional write. Any other pointer
  is stale and requires operator review. If the intent write never persisted,
  the original rollback request can be submitted after checking journal and
  pointer. A `restored` record with a lost unlock response can finish cleanup.
- For an interrupted promotion, `reconcile(candidate_id, verify)` reads journal
  and pointer before deciding whether to verify an observed switch or continue
  the original conditional switch. A confirmed rejected switch records
  `switch_rejected` and releases only its own lock. A rejected intent write does
  not release a lock already associated with a persisted intent. Unrecognized
  state keeps the lock for review.
- Conditional 409/412 responses without an SDK retry are confirmed rejection.
  Transport failures, retry history on a failed response, and missing write
  receipts are unknown. Unknown outcomes require readback. Local SQLite gives
  deterministic ETags and persistence. The S3 adapter tests use response doubles.

Local check:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s infra/release/frontend_delivery/tests -t . -v
```

All 53 cases passed with exit 0. Lifecycle tests validate a synthetic candidate ZIP
and verify served HTML, JS and CSS against their hashes. They cover confirmed
pre-switch failure, failed live verification followed by approved restoration,
interruption before and after the restore write, matching version with a changed
ETag, stale rollback after a newer promotion, and unlock after restoration.
Commands, log, exit code, source hashes and diff are in
`/private/tmp/frontend-recovery-a1-a4/`.

A5–A9 remain the next stage. This evidence uses local synthetic storage and
transport. Live AWS, IAM, protected approval, scheduling and production delivery
are outside this verification.


## A6 approval and trust handoff

Phase 10.3, branch `codex/frontend-delivery-approval-trust`, main baseline
`08a8de7e86acd6bc7a22203ac65ba6a993144a43` (PR #129).

`.github/workflows/frontend-delivery.yml` defines a scheduled discovery job.
`FRONTEND_PREPARATION_ENABLED` and `FRONTEND_MUTATION_ENABLED` must each be the
string `true` for their jobs to run. With unset flags both jobs skip, even when
GitHub generates a scheduled event. The checked-in admission policy has an
empty pair list, and the trusted production compatibility callback fails closed
until A9 supplies connected evidence. The two flags do not replace these fences.

The scheduled job uses the PR #127 snapshot and original ZIP transport. It
lists up to 20 successful runs and 20 artifacts per run and downloads at most
one archive. The selected candidate must pass the full pinned snapshot checks.
The journal emits the prepared promotion approval once. Polling, staging and
waiting for approval take place outside the shared release lock. For a failed
or cancelled preparation, or a prepared operation whose handoff was lost, set a
one-attempt `FRONTEND_EXPLICIT_RETRY` object for the scheduled preparation job.
Its fields are `candidate`, `attempt`, `run_id`, `artifact_id`, `revision` and
`archive_sha256`. The latter four pin the original GitHub artifact; the first
two pin the existing journal attempt to replace. After the new attempt exists,
the same request produces no new approval. Clear the variable after processing.
Switching, switched, complete and rolling-back operations follow durable
recovery instead of preparation retry.

Review the operation summary before the protected job. It has the exact action,
full controller SHA, candidate, archive digest, journal attempt, approval digest
and restoration target when applicable. The digest also binds policy,
compatibility evidence, backend receipt and ETag, and site pointer and ETag.
Both jobs check out the workflow SHA, and execution revalidates the operation
rather than trusting a summary or runner input. A preparation from an older
controller can recover under its original pinned execution or be explicitly
reprepared if it has no mutation intent. Legacy approvals need a new preparation
and are rejected for production mutation on this path.

For rollback, an authorized read-only operator on the exact trusted main
checkout can use `python3 -m infra.release.frontend_delivery.workflow_entry
describe-rollback --candidate <64-hex-id>` to obtain the operation JSON. Use
credentials permitted to read only the required journal, pointer and backend
receipt and supply the private release bucket configuration. Submit that exact
JSON as the manual workflow input. The read-only summary job uses no OIDC role.
The protected job checks the supplied approval against current state before
taking the mutation lock. For an interrupted protected job, rerun with the
original workflow SHA and operation. The original intent and lock owner remain
authoritative; A1–A4 conditional writes and readback decide completion. The
historical dedicated `job-agent-frontend-mutation` queue is superseded.
All protected mutations use `job-agent-production` and the durable S3
lock at `release/active.json`. The protected job acquires it during mutation or
checks the existing owner during recovery. Post-switch checking uses bounded HTTPS reads from the configured
backend-owned site origin, with no redirects, and compares version headers and
asset hashes. A7/A8 still need to demonstrate this with the deployed reader.

### Planned trust and live checks

`oidc-trust.json` is a review-only IAM template. No workflow installs it.
Use the preparation permissions and promotion permissions in
`aws-permissions.json` with distinct role ARNs. Preparation may get
`release/active.json` and use that exact string as a scoped ListBucket prefix
when retrying `switch_rejected` or `restored`. It cannot create, replace or
delete the lock. Set up a limited frontend
artifact-read credential separately for the preparation job only. Privileged
jobs run checkout-pinned backend code and treat archives and operation JSON as
data. They neither check out frontend source nor execute archived scripts.

- GitHub job filters require the backend repository name and numeric ID, exact
  workflow ref, ref `refs/heads/main`, and the appropriate event. The Python
  entry point also checks that HEAD matches both the workflow and event SHA.
- AWS trust uses exact audience `sts.amazonaws.com` and subject equality. The
  proposed repository subject template includes numeric repository ID,
  context, ref, workflow ref and event. Preparation trusts only the main ref
  context and schedule event. Mutation trusts only the `production` context,
  the same main ref/workflow and schedule or manual dispatch. The explicit ref
  remains required for mutation because environment context alone does not pin
  the branch.
- Before activation, capture actual OIDC claim/subject shapes for both jobs with
  credentials kept out of logs. Verify role denial from the wrong repository,
  ref, workflow, event and environment. Verify actual scoped permissions
  independently, including isolation from existing backend role grants.
  The subject customization is repository-wide. Review its impact on every
  other OIDC consumer and coordinate their trust migration before installation.
- In GitHub verify that `production` requires one owner reviewer, allows
  self-review, admits only the protected main branch, and prevents administrators
  from bypassing the protection rules. Review who can edit workflow files,
  branch rules, environment settings, variables and role configuration. Verify
  with native GitHub evidence that a protected job cannot acquire write
  credentials before approval and that reruns preserve the operation identity.
  Local assertions cover definitions, not their installation or live enforcement.

### Local evidence and release boundary

Focused offline unittest discovery passed 62 frontend-delivery and 148 backend
release tests (both exit 0). The first frontend pass found an assertion bug in
the new role split test: the existing IAM Resource may be a string or a list.
The corrected test handles both, and retains the original failed log.
Commands, raw logs, exit codes, exact source hashes and patch are retained in
`/private/tmp/frontend-delivery-a6/`. These cases exercise a new approval,
deduplication and explicit retry, eligibility and A9 denial, exact promotion
and rollback, mismatch rejection, A5 invalidation and original-intent recovery.

Ready for one independent review. There were zero Docker builds, image pushes,
Terraform plans/applies or controlled AWS runs. Production flags, credentials,
OIDC subject/IAM installation and A5 receipt activation need a distinct bootstrap
decision. A7 owns first cutover and embedded fallback. A9 owns connected
compatibility and admission. Run the A8 live rehearsal after A9.


## A7 first cutover and embedded recovery

Phase 10.3, `codex/frontend-delivery-first-cutover`, base main
`5b6053d93baf5df7195154d64b0c0c87ffbae2f9` (PR #130). This increment keeps the
current page Lambda and API Gateway origin. The production mode workflow is
disabled unless `FRONTEND_MODE_CONTROL_ENABLED` is explicitly set to `true`.
The admission list is empty, and remote mode planning and execution require
A9's trusted connected-API evidence producer.

### Bootstrap and first cutover order

1. Deploy the reviewed A7 page ZIP in embedded mode as part of a separately
   approved bootstrap. Record the deployed page Lambda code hash and the ZIP's
   embedded manifest. Confirm that all embedded routes at the current origin
   work and that authenticated API reads still work.
2. With the mode still embedded, validate the original frontend ZIP and
   provenance, establish an owner-approved backend/frontend pair and trusted
   connected-API evidence, and stage the immutable three-file remote layout.
   The bootstrap actor establishes the **initial** `release/frontend/pointer.json`
   for that approved staged version with create-only semantics under the
   shared release lock. Read back the pointer, ETag and staged content hashes.
   This one-time creation must precede enforcement of the regular conditional
   pointer guardrails. If a pointer already exists, stop to check ownership and
   state. Ordinary A1–A6 promotion remains If-Match and retains its lock and
   journal. No runtime or workflow principal gets an unconditional initializer.
3. At the exact trusted controller checkout, an approved read-only operator
   can generate an operation with `python3 -m infra.release.frontend_delivery.mode_control
   plan --mode remote`. Under A9 this checks the approved pair, connected
   callback, exact receipt and pointer ETags, UTF-8 bytes and SHA-256 hashes
   of all three staged files. Submit the emitted `operation` JSON and `approval`
   SHA-256 as exact inputs to the manual protected `production` job. The summary
   describes the operation before approval. Its recovery target records
   **embedded mode in the currently deployed package**, with that package hash.
4. The protected job checks controller SHA, exact Lambda configuration revision,
   package hash and operation digest. With the shared S3 release lock held,
   it rechecks the remote evidence before the conditional configuration update.
   The operation selects remote serving without rewriting the pointer. The
   Lambda readback must confirm status, mode, operation receipt and the same
   code hash. Verify the served site at the origin during the separately
   approved live rehearsal before enabling independent releases.

### Emergency recovery and returning to remote

Generate and approve a fresh `plan --mode embedded` for the currently deployed
page package. This path calls only Lambda GetFunctionConfiguration and
UpdateFunctionConfiguration. It takes no dependency on the bucket, pointer,
A5 receipt or shared S3 lock. Only the serving-mode environment keys are changed.
The configuration update uses Lambda `RevisionId` to reject a stale plan and
readback confirms the same `CodeSha256`. Compare the expected package hash
before approving. The mode flags are not public API inputs. AWS documents the
[conditional API](https://docs.aws.amazon.com/lambda/latest/api/API_UpdateFunctionConfiguration.html).

The explicit mode update advances the Lambda configuration revision even when
selecting the already active mode, so an older pending remote approval cannot
override it. A switch request with a lost response uses its stable operation
digest stored in the Lambda environment to confirm completion. Unknown remote
updates retain their shared lock. After the bucket is reachable, rerun the
original protected operation to verify readback or reject its stale configuration
revision and clean up its own lock. Inspect a still-pending or failed Lambda
update before any further mutation. Do not remove a lock merely because embedded
recovery worked. Return to remote only with a newly validated plan and protected
approval for the exact current package and remote pair.

Ordinary API deployments preserve the three serving-control environment keys
through targeted Terraform ignore rules. They still replace the embedded site
with the bundle in the newly deployed ZIP. Existing handler resources and
authorization stay at the same origin. A7 adds no automatic fallback.

### Required bootstrap review

- Install scoped GetObject permission for the actual **page** Lambda execution
  role on the existing pointer and approved immutable version prefix in the
  existing private release bucket. Use the existing static-reader policy design.
  Keep the feedback, session and authorizer roles out of this permission change.
  Check missing-object and AccessDenied behavior with isolated credentials.
- Configure a separate mode role for the exact page function's
  GetFunctionConfiguration and UpdateFunctionConfiguration actions. For remote
  mode it also needs the exact read keys for pointer, backend receipt and
  version assets, and the shared lock get, create-only put and conditional
  delete. The emergency embedded path requires no S3 calls. Effective AWS IAM
  cannot be assumed to restrict UpdateFunctionConfiguration to individual
  environment keys. Bind this role to the reviewed workflow and protected job,
  and verify it has no code-update authority.
- Extend the proposed A6 OIDC subject/trust configuration for this exact
  backend workflow, numeric repository 1414298987, `refs/heads/main`,
  `workflow_dispatch` and the `production` context, with audience
  `sts.amazonaws.com`. This is a new exact workflow subject, not a wildcard on
  the A6 role. Confirm actual claim shapes and installed role restrictions.
  Verify main-only deployment, one required owner reviewer, self-review allowed,
  administrator bypass disabled, and role denial before approval. Reserve
  startup configuration and bootstrap pointer writes for their approved paths.

### Local evidence

The actual release ZIP was built in temporary storage and its extracted page
handler exercised against isolated local object storage and Lambda/S3 doubles.
Tests verify all embedded HTML references, legacy paths and the icon. Remote
checks cover HTML, exact JS/CSS version, asset hashes, CSP, MIME, nosniff and
cache policy. They inject S3 denial, missing and malformed pointers, stale
approval/configuration and unknown versions. With S3 denied, the same handler
and deployed code hash recover through embedded mode, including a real handler
API/auth probe using synthetic authorizer and Data API responses. The tests then
simulate a later API ZIP, a fresh backend receipt and an explicitly validated
return to remote. Local approval and intent fixtures cover a failed first
switch, lost response and repeated completion without another update.

Focused commands, logs, exit codes, hashes and diff are in
`/private/tmp/frontend-delivery-a7/`: 68 frontend-delivery, 148 backend release and
54 handler/session checks passed. Terraform format check passed. Docker builds,
image pushes, Terraform plans/applies and controlled AWS runs were zero.
This test evidence covers the package and local control paths. It does not
establish live AWS, GitHub protection or origin behavior. A5 activation and
bootstrap permissions remain separate, A9 supplies live compatibility, and
A8 runs after A9. One affected independent review remains due.


### A7 follow-up before PR — F3–F5

A confirmed newly created remote lock can be removed by its acquire ETag if
the initial Lambda configuration read fails before any configuration update.
An existing self-owned lock, or one found after an uncertain acquisition
response, may belong to a prior attempt. A failed configuration read in that
case preserves the lock for readback-based recovery. The existing conditional
Lambda update and lost-update-response recovery remain in use.

The earlier separate embedded and remote queues are superseded.
The description job validates mode and digest. The protected job checks
that mode again before AWS access and shares `job-agent-production`
with backend apply and frontend mutation. Cancellation in progress is disabled.

The Terraform archive has an asset precondition for the same manifest contract
as the release ZIP. A local `terraform console` probe evaluated that exact
expression with the current assets and with a changed `app.js` whose manifest
was left unchanged. It returned true and false respectively. The probe did not
exercise the archive provider. Terraform plans or applies were outside this
check.

### Remaining activation dependencies

- **F1 — emergency mode versus A6 publication.** Specify how the protected A6
  executor observes and fences the serving mode across the entire publication
  operation, and how emergency embedded recovery advances that fence without
  S3. Test both a new publication in embedded mode and a pause after A6's
  preflight followed by emergency mode change before its next mutation.
  Neither may incorrectly finalize a hidden frontend as live. Define the
  safe recovery result for any already persisted intent or pointer write.
  A site check alone is not the closing criterion.
- **F2 — serving mode versus backend Terraform apply.** Agree a shared
  execution boundary or fence for the actual backend apply interval and mode
  updates, with an explicit outage recovery path. Test refusal of a stale plan
  before apply and a mode request interleaved after the final check while apply
  is in progress. Acceptance requires a consistent package and serving mode
  in both cases, with no silent overwrite or false success.
- **F6 — bootstrap.** Decide whether staged versioned JS/CSS may be publicly
  retrievable before promotion. Verify actual powers of the Lambda mode role
  and confirm the protected trigger and approval controls. F1, F2 and F6
  remain activation blockers. Production flags remain disabled.


## A9 connected API compatibility and pair admission

### What the probe measures

The probe serves the exact candidate ZIP through normalized HTML, JS and CSS
using Git objects at the deployed backend revision for the page and session
handlers. It captures the dense Skills inventory fixture and v2 write
fixture from that revision's executable `test_skills_handler.py` tests.
The adapter supplies one synthetic item and substitutes deterministic display
identity and the actual request ID. The provider data shapes, inventory
metadata and request/receipt fields come from the backend tests. The signed
report includes Git-object hashes of both fixture tests and both handlers.

A loopback browser exercises anonymous read and missing-CSRF denial, the
normal and excluded Vacancies partitions, Skills inventory consumption and
protected Skills v2 write/retry. Browser checks record `pass`, `fail` or
`not_run` individually. The runner also records whether the browser process
completed successfully, verifies the fixture response shape, and corroborates
that the real handler used both partitions, read inventory, and accepted two
identical write requests with one synthetic provider write. A failed report
with per-check diagnostics may be retained, but is ineligible for signing.
The probe does not exercise PostgreSQL grants, SQL response generation, database
idempotency, Cognito or live API Gateway routing. F2 still requires the real
frontend consumer and a separately agreed browser scenario.

### Evidence and admission

The `isolated-linux` mode requires a clean pinned backend checkout, the
backend-main workflow identity and only a loopback interface. The browser
uses a disposable profile without an AWS, GitHub or OIDC credential, access to
the signing key, or a release storage client. Its sandbox stays enabled.
`local-synthetic` mode has a distinct signed schema value and is always
rejected by the production verifier. There is no workstation browser
acceptance route.

At bootstrap, configure the exact backend-owned
`.github/workflows/frontend-compatibility.yml` workflow on
`refs/heads/main`, with the `workflow_dispatch` event. Pin its numeric workflow
ID through `FRONTEND_COMPATIBILITY_WORKFLOW_ID`. Each execution uses an
independently reviewed exact controller SHA. The isolated job receives that
pin through `FRONTEND_COMPATIBILITY_PROBE_SHA` and checks it against its
checkout and GitHub workflow and run context. The protected signer has a
separate reviewed JSON list in `FRONTEND_COMPATIBILITY_SIGNING_PROBE_SHAS`.
Its `--probe-sha` argument must be in that list. The signer verifies the
actual SHA through authenticated GitHub provenance.

Freeze candidate bytes using the trusted bounded GitHub intake. Freeze the
A5 deployment inputs with the dedicated read-only role and the
`seal_compatibility freeze --output <external-directory>` command. It reads
the exact current receipt and its referenced completed backend journal,
validates the verification record, hashes the complete journal canonically
and rereads the receipt with the same ETag. It writes one reduced
`deployment.json` containing the receipt and ETag, completion status,
verification record and complete-journal digest. The full journal stays in
the trusted acquisition and signer roles. Pass the file and the independently
emitted freeze SHA-256 through the trusted job handoff. Keep the candidate
and browser out of both inputs. Use only a disposable filesystem and keep
frozen artifacts outside the Git checkout.

The `Run isolated connected probe` job runs `probe --archive ... --run ...
--deployment ... --deployment-sha256 ... --chrome ... --report ...` using
Python module `infra.release.frontend_delivery.probe`. The probe compares the
reduced file to the trusted handoff digest and validates its receipt and
verification bindings. The report binds the controller SHA,
workflow ID and ref, run ID and attempt, execution mode, browser version,
creation time, individual check outcomes and source fixture hashes. The pair
binds candidate ID, archive and served hashes, and the backend revision,
receipt digest and ETag, and completed journal digest.

After a successful isolated job, a separate trusted
`Publish connected probe report` job uploads an archive containing only
`report.json`, with artifact name `connected-probe-<run-id>-<attempt>`.
That job emits exactly one pipeline-generated log marker in the following
format. Its values come from the upload action and GitHub context:

```text
JOB_AGENT_COMPATIBILITY_ARTIFACT {"artifact_id":123,"digest":"sha256:<hex>","run_id":456,"attempt":2}
```

The publication job may handle the report as bounded data. It must not
execute or relay candidate-controlled content into its logs. Pin the
upload action and the orchestration in the reviewed workflow. The separate
signing process uses `seal_compatibility sign --probe-sha ... --run-id ... --attempt ...
--artifact-id ... --private-key ... --output ...` under an Actions-read role
and a deployment-input read role. It independently verifies the pinned
workflow, successful originating run, isolated probe and publication jobs, attempt-specific
job log, exact artifact digest and report lineage. It rereads A5 data from
backend storage and checks source fixture hashes against the Git objects.
It signs the report plus authenticated publication job and artifact identity.
This path accepts no operator-supplied report or hash for signing. The
workflow and roles are contracts for bootstrap and remain uninstalled here.

Give the distinct publisher create-only access to
`release/frontend/compatibility/<trusted-probe-and-pair-sha256>.json`, with no
delete or overwrite. The signer prints the relative key, which includes the controller SHA, workflow ID
and signer key fingerprint in its index. Configure the
trusted Ed25519 public key as base64 of the raw 32 bytes via
`FRONTEND_COMPATIBILITY_PUBLIC_KEY`. Freeze, signing and publication permissions
do not include pointer, lock, versions, backend receipt or candidate journal
writes. The browser does not assume any of these roles.

The owner reviews the candidate run, ZIP digest, backend deployment receipt,
probe report and precise intended pair. In backend main add one
`production_pairs` entry with `candidate`, `backend`, `archive_sha256` and
the exact reviewed `probe_sha`. Use a unique entry for each candidate and
backend revision. A6 and A7 resolve their receipt lookup from this entry.
The workflow, current key fingerprint, exact pair and admitted SHA identify
the one receipt slot. A candidate or receipt cannot choose another slot.
Adding a pair with SHA Y leaves the receipt for an existing pair at SHA X
verifiable. Removing a pair or replacing its SHA withdraws its eligibility.
Adding or removing any entry changes the existing full policy hash. Prepared
approvals on the prior hash cannot execute and need explicit re-preparation
and approval. Pending mutation intents with a changed policy require the
protected recovery review described below. A policy-only change follows
`NO_RUNTIME_CHANGES` against an otherwise current backend baseline and does
not republish the A5 receipt.

The checked-in allowlist remains empty. A6 binds the complete signed evidence
into approval and rechecks it under the release lock. A7 uses the same verifier
at planning, read-only preflight and protected apply. The embedded path remains
independent of these permissions.

### Interrupted promotion and activation gates

Before the first pointer write, a conditional journal update marks permission
to issue that write. Only a confirmed missing, invalid or changed proof can
cause pre-claim `switch_rejected`. A timeout, denied storage read or other
infrastructure failure leaves the switching journal and owned lock for retry.
The rejection and pointer-write claim arbitrate on the same journal ETag. A
lost rejection response requires journal readback before lock release.

Each production promotion records the shared lock's exact acquisition object
with a random acquisition ID and its ETag. A reused owner identifier under a
replacement lock cannot continue or release an earlier promotion. Recovery
checks the original approval, policy, backend receipt and ETag, pointer context
and continuous lock ownership. A crash immediately after the write-claim CAS
can retry with the exact still-trusted original evidence. If that evidence is
missing, invalid or changed, a claimed write stays pending and issues no PUT.
A lost pointer-write response that already committed may be confirmed by
readback of the exact approved target under the same acquisition and current
approval. Confirmation verifies the site and pointer before releasing the
lock. It does not issue another pointer PUT. Legacy production claims without
continuous acquisition evidence require protected review.

For an unavailable receipt with the original trust intact, the protected
recovery operator validates the original signed envelope against the exact
approval and reacquires the evidence from the trusted source. Restore the
identical immutable receipt only if absent, then resume the original approved
operation with the same controller, journal and acquisition. Never overwrite
a different receipt. Key rotation alone does not grant permission to reuse an
old approval with newly signed evidence. Removing the admitted probe or
revoking its key must not be reversed merely to recover a release.

If continuity or trust cannot be established, leave the original lock and
journal in place. The owner must use a separately approved protected recovery
operation. Quiesce relevant mutation jobs and establish that no writer can
still issue an old pointer request. Read the candidate journal, current A5
receipt, pointer and lock with their ETags. If the approved target is live,
verify it and choose an approved restoration or recovery under the current
trust policy. If the original pointer is conclusively unchanged and the
lock acquisition is verified, an approved maintenance operation can record
a terminal rejection by matching the observed journal ETag and delete only
the matching lock acquisition by ETag. Preserve the journal and lock if the
outcome remains uncertain, and do not replay a rejected request. This manual
recovery is a separate protected procedure. The mutator exposes no generic
override or unlock.

F1, F2 and F6 from A7 remain activation blockers. A5 publication, effective
AWS and GitHub permissions, attestation workflow installation and egress
isolation, real frontend acceptance and live origin and recovery rehearsal
remain bootstrap or A8 work. No production flags are enabled.

### A9 local verification status

The frontend-delivery suite passed 78 tests, including acceptance of a signed
synthetic receipt by A6 and A7. The browser case was run separately. The
affected page, session and Skills handler suite passed 75 tests. A direct
synthetic HTTP diagnostic against the probe bridge confirmed authorization,
both Vacancies partitions, inventory, CSRF denial and a replay after the
synthetic provider's first write response was lost.

The exact-ZIP browser acceptance remains open. On the first attempt the local
Chrome launch under Rosetta failed before the consumer scenario, and Chrome's
updater made a telemetry POST. The ARM64 retry used a host policy to block
external connections and the updater. Chrome's renderer sandbox then failed
to initialize under that host policy. Neither run produced a passing browser
receipt. Run the exact connected and mismatch cases on an approved isolated
Linux runner before marking A9 browser acceptance complete.

The patch, executed commands, exit codes, logs and source hashes are in
`/private/tmp/frontend-delivery-a9/`.


### A9 follow-up verification

The F1, F3, F4 and F5 follow-up uses focused local tests and mocks the GitHub
and deployment-storage read boundaries. It does not claim that a real
workflow or production IAM has been verified. No workstation Chrome run was
attempted in the follow-up. Commands, logs and source hashes are in
`/private/tmp/frontend-delivery-a9-followup/`. Original A9 evidence is
preserved separately.


### A9 follow-up 2 verification and bootstrap

N1–N4 are covered by focused local cases. Intake mocks also reject wrong
workflow path and ID, wrong controller SHA, failed workflow or job, wrong
artifact name or lineage, timestamp ordering, and ambiguous log markers.
The policy-only A5 regression remains in the focused set.

N5 requires live GitHub checks for the exact publication log line and its
timestamp prefix, attempt-specific job and log identity after a rerun, and
the artifact API digest, archive bytes and download transport behavior.
N6 is a bootstrap trust-configuration decision. Specify who owns and reviews
the signer SHA list, workflow ID and public-key configuration, which
protected identity can change them, and the approval and revocation path.
No live GitHub, IAM, browser or production outcome is inferred from mock
tests. A9 F2 and A7 F1, F2 and F6 remain separate.

Follow-up 2 diff, logs, commands and exact hashes are in
`/private/tmp/frontend-delivery-a9-followup2/`. Earlier receipts and logs are
preserved in their own evidence directories.

## Coordinated React cutover proposal — 2026-12-16

This section supersedes earlier bootstrap instructions for the first React release.
No production action is authorized by this document. Keep the embedded package,
the existing origin, cookies, CSRF, API paths and legacy JS/CSS. No dictionary
lineage release (B1), application rebuild, Java image, database or API change.

### Read-only findings and stop conditions

* Owner-reported frontend main `4d081c09af07d145e8c3e1a852a71036b772f228`,
  CI 49822663115 successful, Sonar Quality Gate passed with security,
  reliability and maintainability A. No live checks were repeated here.
  The earlier rejected artifact 16998036792 is retired. Never reuse it.
  The new ZIP still needs original-byte verification, provenance, applicable
  acceptance and signed A9 admission. The historical 49/49 run is not
  an attestation for the new archive. Keep production_pairs empty.

* Backend main dbeee47e7ca0d13724c55c132c6943fd27683a95 includes deployed
  6c89251038cbd31297f3228f1a64d8b5b419ea11. No page, Terraform or src delta
  between them. The last deployment, approved manifest (CI 49508786615),
  completed journal, ACL result and both active Lambda package hashes matched
  the bootstrap observation. Embedded, no release lock, empty frontend prefix,
  no A5 operation, publication flag off. Do not rerun an old deploy.
* The protected production environment requires one owner reviewer,
  allows self-review, admits main only and disables administrator bypass.
  The same person can dispatch and approve an incorrect operation. There is
  no independent human veto. Review exact action, hashes, role, current state
  and recovery target before each approval. Retain separate roles, scoped
  trust and default-off flags. Earlier inspection found default repository
  OIDC subjects and no FRONTEND_* variables. No settings were changed here.
* Identity-policy simulation denied page GetObject and release deploy PutObject
  on the sampled frontend keys. No dedicated frontend roles identified.
  Simulation does not test bucket policy, session boundaries or actual OIDC.
  Perform the isolated N1/N2 AWS tests above. A 403 always fails closed.
  Use exact-prefix listing for optional keys and conditional creation with
  byte readback for immutable objects.

### Execution order for separate owner approval

1. Review this backend PR, including the privileged workflows. Merge through
   the owner workflow only. Record main SHA P. Confirm the release result
   NO_RUNTIME_CHANGES. Verify that main and the deployed revision still have
   identical page and session code. Resolve the frontend gate before AWS work.
   Recheck GitHub Sonar, Frontend CI jobs, repository/workflow IDs, artifact
   lineage, expiry, original ZIP and all file digests with github_intake.
   Supply the verified run_id, artifact_id, revision and archive_sha256 as
   JSON pins. Do not select an archive by name alone.

2. Quiesce release writers, verify no pending approvals or live lock, preserve
   the existing trust and bucket policies, configuration ETag and embedded
   package identity. Render aws-permissions.json for the actual bucket/account.
   Install only after a reviewed policy diff. Give static_reader to the page
   execution role alone. Attach backend_receipt_publisher to backend deploy.
   Set publish_frontend_backend_receipt=true in the private release configuration
   by If-Match, preserving all other settings. No existing plan may survive
   this change. Future deploys bind the page RevisionId, mode and package
   before planning and recheck before pause and apply. A changed identity
   requires new preparation. All mutation jobs queue behind job-agent-production
   without cancellation. If blocked by a pending backend release, reject an
   unstarted approval, reconcile its journal, or wait for the actual apply to
   finish. Never cancel an active apply to force a switch. Verify that no
   orphaned mutation remains before emergency recovery.
3. Before changing the repository-wide OIDC template, add the exact new
   backend_prepare/backend_deploy subjects to the current backend trust, keeping
   previous subjects for rollback only during migration. Inventory every other
   OIDC consumer. Verify audience, actual encoded subjects, main ref, workflow,
   numeric repository, event and environment. After testing remove old subjects.
   Stop on mismatch. The subject_template in oidc-trust.json affects the whole
   repository. Grant only the named roles, no wildcard fallback.
   Configure RELEASE_BUCKET, FRONTEND_SITE_ORIGIN (HTTPS origin only),
   FRONTEND_ARTIFACT_READ_TOKEN (frontend Actions, Checks and Contents read),
   FRONTEND_COMPATIBILITY_WORKFLOW_ID (numeric ID of frontend-compatibility.yml),
   FRONTEND_COMPATIBILITY_PROBE_SHA=P, FRONTEND_COMPATIBILITY_SIGNING_PROBE_SHAS
   (JSON list containing P) and FRONTEND_COMPATIBILITY_PUBLIC_KEY (base64 raw
   Ed25519 public key). The owner controls the reviewed list, variables and
   protected production secret FRONTEND_SIGNING_KEY (PEM). Rotate or revoke
   by disabling mutations and removing the affected pair before changing trust.
   Hold new controller revisions for separate review.

   | FRONTEND_*_ROLE_ARN | IAM matrix | OIDC trust |
   |---|---|---|
   | INITIALIZE | initialize | bootstrap |
   | COMPATIBILITY_READ | compatibility_read | compatibility_read |
   | SIGN | sign | bootstrap |
   | POINTER | pointer | bootstrap |
   | MODE_PREFLIGHT | mode_preflight | mode_preflight |
   | MODE | mode | mode |
   | PREPARE | preparation | preparation |
   | MUTATION | promotion | mutation |

   The three bootstrap jobs share the protected workflow subject. Enable
   their roles only for the corresponding operation, retiring initializer
   and pointer authority permanently after use. Limit GetFunctionConfiguration
   to the specified functions. It can expose environment values. Do not log
   responses. UpdateFunctionConfiguration cannot be restricted to individual
   variables by IAM. Verify denial of code updates, unrelated functions,
   unauthorized branch/event, and unapproved invocation. Verify effective
   permissions with isolated roles and the real resource policy before proceeding.
4. Enable FRONTEND_BOOTSTRAP_ENABLED only for protected manual operations.
   Dispatch frontend-bootstrap.yml on main with operation initialize and
   pins `{"revision":"6c89251038cbd31297f3228f1a64d8b5b419ea11"}`.
   Inspect inputs before approval. The operation reads the live package hashes,
   last.json, manifest and completed journal under the shared lock. It appends
   only the verification intent and completion by journal ETag, preserves the
   original journal digest and keeps phase complete. backend.json is create-only.
   Confirm its ETag against the done operation, frozen deployment and released
   lock. For an interrupted intent inspect the exact owner and object versions
   first. Only the same reviewed run can resume unchanged initialization.
   Never fabricate a receipt, replace a different receipt or erase an unknown lock.
5. Enable FRONTEND_COMPATIBILITY_ENABLED. Dispatch frontend-compatibility.yml
   at P with the eligible candidate pins. Freeze uses read-only GitHub and A5
   inputs. The browser job has no AWS role, signing key or persisted checkout
   token. Linux unshare creates a separate network namespace with only loopback,
   then drops privileges before starting the probe with a clean environment.
   Verify runner support, native Chrome sandbox, main SHA, job boundaries,
   artifact digest and exact single marker in the publication job log.
   Any skipped or failed probe blocks signing. The real React journey selects
   Skills list, edits one synthetic assessment, selects zero, loses the first
   response and replays the original request. PostgreSQL, live Cognito and
   real writes are outside this probe.
6. Only after the successful run has completed dispatch frontend-bootstrap.yml
   operation sign, pins `{"probe_sha":"P","run_id":R,"attempt":T,"artifact_id":A,"archive_sha256":"H"}`.
   Substitute actual values. R/T/A identify the backend probe run, attempt and
   connected-probe report artifact. H is the frontend ZIP digest. The signer
   independently checks GitHub lineage, deployment, journal and public key
   before create-only publication. Inspect the emitted exact pair. Verify
   attempt-specific logs and artifact identity on any explicit rerun.
   Disable bootstrap and probe flags. Add that single reviewed record to
   production-policy.json in the admission PR. A second PR is necessary because
   the probe SHA is the merged controller identity. Confirm no runtime changes.
7. With the page still embedded, temporarily enable the protected pointer job
   **before** installing the steady-state bucket guardrails. Restrict initial
   create authority to that job. Verify the approved pair again at the new
   main SHA, dispatch operation pointer with the original eligible candidate
   pins and review before approval. It rechecks A5 and the signature, creates
   three immutable objects and the initial pointer under the release lock,
   then rereads all bytes and pointer ETag. An existing pointer permits only the
   protected rerun procedure below. Never overwrite or blindly unlock.
   Remove bootstrap privileges, disable the flag, install
   steady-state bucket_guardrails and verify unauthorized writes fail.
   Verify versioned JS/CSS return 404 in embedded mode. In remote mode the
   handler serves known version paths independent of the pointer, so A6
   stages only under candidates/assets/ (not readable by the page).
   Only approved promotion can create versions/ objects. Check a private
   staged version is unreadable from the public origin before approval.
8. Set FRONTEND_MODE_CONTROL_ENABLED only after all preceding evidence passes.
   At the reviewed clean main SHA with trusted read-only planning credentials,
   run `python3 -m infra.release.frontend_delivery.mode_control plan --mode remote`.
   Send operation JSON and approval digest unchanged to frontend-serving-mode.yml.
   Review the exact before revision, package, mode, evidence and recovery target.
   Approve once. Check same-origin root CSP, no-store, exact X-Frontend-Version
   and JS/CSS hashes. Check anonymous access denial, login, refresh, logout,
   all four hashes, Back/Forward, direct links, reports and retained-write
   compatibility with owner supervision. Do not replay owner data for testing.
   Check focus, accessibility, real clipboard/download and spreadsheet handling.
   On failure stop and request protected embedded recovery immediately.
9. Replan with `--mode embedded` at the current revision, approve, verify
   embedded root, browser-session, read-recovery, JS, CSS, icon and API access
   even with remote storage unavailable. This action needs no S3 calls.
   Separately replan remote, revalidate all evidence, approve and verify again.
   A changed page revision invalidates pending publication. A switched but
   unverified pointer remains journaled and locked. Reconcile under protected
   review against the original pointer and lock ETags before returning remote.
   Do not mark a hidden promotion complete. Keep embedded available.
10. Keep discovery and mutation disabled. Manual recovery is a protected
    workflow_dispatch operation and needs separate authorization to enable
    the relevant flag. Leave FRONTEND_PREPARATION_ENABLED off even when
    allowing a manual rollback. Leave FRONTEND_EXPLICIT_RETRY empty.
    Costs are existing Actions jobs, small S3 reads/writes/storage, Lambda and
    logs. No new service, image build, migration or Terraform apply is planned.
    IAM and configuration installation require separate approval.

### Review evidence and limits

Focused local evidence is in /private/tmp/frontend-cutover/review/. It includes
synthetic journal recovery, exact ETag checks, immutable staging, corruption
and stale-mode rejection, shared queue controls, saved-plan rejection, signed
first pointer, active rediscovery, CSP and existing controller regressions.
The original intake failure and the intermediate failed duplicate-suppression
test run are retained. The corrected suppression is confined to discovery.
Live role assumption, signed hosted execution, AWS changes, real-origin checks
and the recovery rehearsal remain unexecuted. No production pair is admitted.

### Final corrections F1–F4 — manual emergency runbook

1. Reject pending approvals that have not started. The shared
   `job-agent-production` queue also covers manual mode changes.
2. Wait for any active Terraform apply to finish. Never cancel it.
   Confirm no competing writer can still execute.
3. Plan `--mode embedded` at the trusted checkout. Dispatch and approve
   that exact protected mode operation. Confirm the page package, explicit
   embedded setting, configuration revision, mode receipt and legacy site.
   This mode switch remains independent of S3.

**Unresolved publication.** When S3 is accessible, keep embedded serving.
Use `python3 -m infra.release.frontend_delivery.workflow_entry describe-rollback
--candidate <candidate-id>` with trusted read access. Review the exact JSON,
then dispatch the rollback operation through frontend-delivery.yml and
approve it. Only a proven switched candidate with the original acquisition
and previous pointer qualifies. The approval binds the new serving identity
and retained lock, original operation, backend and pointer ETags. The
executor restores by If-Match, checks the previous stored assets and pointer
and records restored before conditional unlock. Embedded recovery does not
probe a hidden version at the public origin. Remote verification remains
mandatory for remote rollback and promotion. For an interrupted rollback
rerun the exact original approved operation. Do not replan over an uncertain
write. A changed context, evidence or lock requires separate investigation.
Replan any future return to remote with current approved evidence.

**First pointer.** Re-run only the original protected pointer job with the
same workflow run ID, checkout and pins after reviewing its retained lock.
A create-only bootstrap/<owner>.json record binds the unique acquisition,
lock ETag, serving identity, archive, policy, A5 receipt ETag, signed journal
and intended pointer. If the pointer exists, recovery never acquires a lock
or writes a pointer or asset. It checks the original intent, current signed
pair, complete journal, stored hashes, pointer and ETag before releasing
that acquisition. Missing or replaced ownership fails closed. Keep the
fixed deployment pin only for A5 initialization. First-pointer admission
uses the authoritative current deployment and exact signed pair.

**Private staging.** Preparation can create candidates/assets/* only with
If-None-Match: *. Explicit role and bucket denies prevent broader journal
permissions from granting replacement, including overlapping JSON keys.
Journal creation uses the same create condition. Updates use an observed
ETag. No flag, policy, pair or live approval was installed in this pass.
Local evidence is under /private/tmp/frontend-cutover-f1-f4/.

## Versioned browser favicon and rollback order

Deploy the four-file-capable Page reader and compatibility probe first. Verify
the active legacy frontend before publishing a frontend with the optional
fourth file. Both inventories require index.html, app.js and style.css. Only
the new inventory includes favicon.svg, bound to the same immutable version
and pointer hashes. A four-file root must declare exactly one versioned icon.
`GET /?asset=favicon&v=VERSION` reads only that immutable version, including
retained releases. Supply exactly one `asset=favicon` and one `v` in either
order, with 64 lowercase hexadecimal digits and no extra parameters. Unknown
asset selectors and malformed favicon requests return 404. The exact legacy
query `/?asset=brand-icon` still navigates to the application HTML. It does
not serve an image. Ordinary root navigation without an asset selector stays
unchanged.

The icon is a passive SVG with its own restrictive response CSP. The file
`infra/page/contract/fixtures/favicon.svg` is a test-only compatibility snapshot.
Update it only from the frontend build when coordinating changes to the
supported SVG subset. BrandIcon remains the sole production source. The application CSP and public route inventory are unchanged.

If a backend rollback would restore a three-file-only reader, first restore a
known three-file frontend through the normal frontend restore workflow. Verify
the pointer, public hashes, connected compatibility and both origins before
rolling back the reader. Keep four-file publication paused until a compatible
reader is deployed again. Never delete retained versions or edit the pointer
manually. A missing declared icon is a failed release, not a legacy fallback.
