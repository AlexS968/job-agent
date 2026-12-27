# Automated production release — implementation and activation handoff

## PR #153 release record — 2026-12-27

**Production deployment — SUCCESSFUL** · [Final run](https://github.com/AlexS968/job-agent/actions/runs/52156388168)
· GitHub deployment 8886665534

| Artifact | Verified identity |
| --- | --- |
| Revision | `cd68863679a0aa4a314a5cfa892093e9e751a78e` |
| Image digest | `sha256:913fe9c08a3985f4450a2d953aa19fa62d5a05bbfc6b0d64f83c3d9c2b6fd87f` |
| ECS batch | Revision 36, enabled weekdays at 19:00 Europe/Berlin |

The [first run](https://github.com/AlexS968/job-agent/actions/runs/52137061555)
completed Terraform apply and stopped before the controller recorded completion.
The original exception remains unidentified. The recovery check isolated
six ECS representation differences. Live readback verified nine task definitions,
four supporting updates and one unchanged queue policy against the approved plan.
An incident-specific helper repeated the checks and conditionally recorded
the completed operation against the original journal ETag.

The final run resumed the original release without a second apply. It verified
compatibility, updated the baseline, registered the deployment and released
the lock. The journal reached `complete`. The recovery helper was local to
this incident. Continue to follow the normal recovery controls below.

## December 18, 2026 — replacement release controls

D1 makes a green main PR merge the ordinary release authorization. D2 retains
separate owner approval for authority expansion, new resource types and resource
deletion. [Current release runbook](FRONTEND_DELIVERY.md) describes the B1/F1/B2
transition, preserved backend lock, migration and saved-plan recovery, automatic
Lambda-only rollback and final S0 cleanup. The detailed preceding activation
instructions below are historical. The current backend environment reviewer is
retained only through verified B1; no further ordinary release requires one.

## Historical record

The material below is retained as dated evidence of the preceding delivery system.
Use the current operating contract above and the linked runbook for the replacement.

Status: implemented locally, **not activated or live-validated**. One PR and one
independent review are intended. This does not reopen Phase 10.1 acceptance.

## Source and preserved work

Implementation branch: `codex/automated-production-release`, based on committed
`1271b9cad8428dcd1c7e5fabcc4fa0a83de55e23`. During implementation GitHub main was
`9f529cc75d275e53da435efdb2a42294fe2103f3`; both trees were
`19b35c11f8bb63ce5aaaa7e648893b0433f206ce`. Local main/origin-main were still
6dd010c. No fetch/pull was used; the implementation branch is based on the verified
identical source tree, not the stale local main. Owner-controlled main alignment
and publication remain separate. Existing MASTER_PLAN, handover, closeout, Start
recovery and release-runbook edits, and pre-existing __pycache__, are preserved.

## Operator experience

A successful **push CI on main** triggers preparation when repository variable
RELEASE_AUTOMATION_ENABLED is explicitly `true`; missing/false keeps it dormant.
CI remains required: Build and test, Terraform validate and Sonar Quality Gate.
No test suite or bootstrap-image permission check was removed. The existing
bootstrap test image is a CI test dependency, never a production publication.

Preparation publishes only required immutable application artifacts, hydrates
unchanged artifacts from the private deployed manifest, saves one Terraform plan,
and publishes a sanitized Actions summary. Production runtime remains untouched.
The protected production job displays the exact revision/plan hash. Its single
approval binds revision, manifest hash and saved-plan hash. Sensitive values and
raw plan/state are never Actions artifacts or streamed logs.

After approval: freshness/identity checks, necessary pause/drain, pending migration,
explicit additive grants from existing protected contracts, exact saved-plan apply,
artifact verification, restoration and bounded read-back. The final summary reports
performed/skipped components and whether owner-visible acceptance is still needed.
No source collection, Telegram sends, bootstrap/linking, webhook registration or
manual vulnerability scan is part of delivery.

`resolve.py` executes from trusted workflow code before candidate checkout/OIDC.
It accepts only a successful main push CI from repository ID 1414298987 and verifies
that the exact SHA is in main history. Public artifact identity includes SHA and CI
run. New action references are pinned to resolved commit SHAs.

## Component and artifact contract

- Main Java/resources, Maven/Docker inputs and certificates require one CI-built
  linux/amd64 image. ECR publication verifies the exact image ID/config digest and
  migration bytes inside its JAR. Existing immutable tags cannot be overwritten.
- Website/feedback share one ZIP. Session uses the existing Linux packager.
- Worker-only changes build worker; shared Telegram changes build worker+ingress.
- Terraform changes reuse unchanged artifacts. Unknown runtime paths conservatively
  include all components. Renames/deletions include both source and destination.
- Documentation/tests alone perform no production plan, publication or deployment.
- Lambda-only releases retain the deployed image digest and do not replace unrelated
  ECS task definitions. The existing session packaging validation remains in CI;
  its checked artifact is used when the session actually changes.

The initial/last successful deployed SHA drives classification, not the previous
commit. An inactive GitHub deployment can still supply its recorded success.
Private S3 last.json remains authoritative at preparation/deployment. An obsolete
queued candidate cannot overwrite a newer successful deployment.

Terraform `release_archive_paths` supplies checked ZIPs at the existing native
filenames, preventing filename-only churn and rebuilds during plan/apply.
Worker-before-ingress/mapping dependencies remain committed. Original mapping state
and ingress reserved concurrency are explicit inputs, including Disabled/zero or
other nondefault configurations. Temporary direct API pauses are restored explicitly
because a plan prepared before pausing may contain no restoration action.

## Plan, migration and permissions boundaries

The current Terraform uses AWS/archive providers, not schema-dependent providers.
It is planned before migration; no post-approval replanning is hidden. Computed
revision ARNs resolve inside the approved plan. Serial/lineage, approval-bound operational snapshot/private-input/plan-JSON hashes,
configuration hash and artifact checks are repeated before mutation.

The controller supports existing task definitions, Lambda code/configuration,
mapping, schedules and the existing scheduler/DLQ reference policies. Destructive
changes beyond task-definition replacement, new resource classes or other IAM
changes stop preparation with an explicit authority-review requirement. It is not
a general infrastructure provisioning framework.

Java/migration changes conservatively pause affected configured schedules and drain
the project cluster; disabled schedules remain disabled. Worker/ingress/migration
changes pause Telegram and use existing 60/15-second invocation bounds. Other
Lambda changes do not pause Telegram. No queue purge or new application TTL exists.

Migration registration changes only the image of the existing migration definition.
RunTask uses a release-specific client token/startedBy marker. Recovery searches
both running and stopped migration tasks; it does not blindly issue RunTask again.
Flyway validates migration history in the image run. The controller checks scripts,
success and final image digest/exit before dependent actions.

`acl.py` reuses current reader/writer/worker contracts. Only explicitly missing,
manifested column/function grants are issued, with individual journal intents.
It never rotates secrets, creates accounts/roles or grants PUBLIC/table-wide rights.
Worker EXECUTE signatures, absence of direct access and the exact boundary are checked.
Changed grant contracts appear in the approval summary. Policy updates are limited
to the existing two scheduler task references and equivalent DLQ policy; changed
policy templates require authority review before preparation can succeed.

## Durable failure/recovery

GitHub concurrency uses one production group, cancel-in-progress=false and queue=max.
This prevents cancellation of active mutations; it does **not** promise commit-order
FIFO. A conditional S3 active.json plus ETag-fenced journal serializes recovery and
fails closed on an unresolved prior release. There is no lock TTL.

The journal records release identity, operation intent, actual external identifier
and confirmed outcome. It is not an exactly-once execution guarantee.

- Push uncertainty: inspect the same immutable tag and image config digest.
- Registration uncertainty: compare bounded candidate definitions with the saved
  exact image-only request; ambiguity stops.
- Migration uncertainty: inspect the same matching task, including stopped tasks.
- Apply uncertainty: compare known approved-plan values against actual Terraform
  state. Fully matching completion may be adopted; partial/unknown state is not
  permission to repeat apply.
- A stale pre-mutation plan can be explicitly renewed by workflow_dispatch action
  `renew`; the old evidence is retained and a NEW protected approval is required.
- An explicitly rejected prepared release can be abandoned before production
  mutations by action `abandon`. Unresolved/production-mutating operations cannot
  be discarded this way.

Use workflow_dispatch with the original revision and original CI run ID. Private
artifacts allow recovery after public CI artifacts expire. A partial apply requiring
correction needs an independently reviewed corrective plan/authorization using the
recorded release evidence and existing runbook; the controller deliberately cannot
invent a replacement plan or roll back schema. After a denied or cancelled approval,
resume/renew/abandon that prepared release before another can proceed.

Failure summaries report the pending stage, actual readable concurrency/mapping
state or UNKNOWN, and the requirement to inspect the private journal. Paused states
are never silently called restored. Logs remain private. Any automatic restoration
occurs only after compatible deployment is verified. Rare external ambiguity is
not converted into success.

## Exact one-time setup prepared for review (superseded by blocker corrections below)

No authority, GitHub protection, lifecycle or application state was changed in this
implementation task. Bounded reads found:

- Account 212857059160/us-east-1; no GitHub OIDC provider and no prepare/deploy roles.
- No GitHub environments; Actions enabled, allowed_actions=all, SHA pinning not
  globally required. Repository uses immutable OIDC subject prefix
  `repo:AlexS968@61356947/job-agent@1414298987`.
- Existing private bucket: AES256 encryption, all public-access blocks, versioning.
- Existing state bucket: AES256 encryption and versioning.

The render command uses existing local identifiers and verified V47 evidence; it
prints only a review hash and writes private files outside Git:

```bash
PYTHONDONTWRITEBYTECODE=1 \
/private/tmp/job-agent-working-message-evidence/sdk-venv/bin/python \
  -m infra.release.bootstrap render \
  --evidence /private/tmp/job-agent-v47-release-1271b9c \
  --state /private/tmp/job-agent-v47-release-1271b9c/state-after-apply.private.json \
  --identifiers "$HOME/JobAgent-private/telegram-connection-identifiers.json" \
  --output /private/tmp/job-agent-release-automation-setup
```

Review directory contains two trust policies, complete permission documents and
size-bounded managed-policy parts, production-environment request, prefix lifecycle
rule, baseline archives/manifest and private configuration. review.json seals every
file. Native SDK/CLI login is reused; no long-lived AWS key is introduced.

Trust is exact audience sts.amazonaws.com plus the verified immutable subject:
prepare uses :ref:refs/heads/main; deploy uses :environment:production. The owner is
the sole required reviewer, self-review is permitted, admin bypass disabled and
only main is eligible. Environment protection is configured before role creation.
Existing mismatched authority/configuration stops setup instead of being overwritten.

Prepare can publish to the existing ECR and read metadata/backend state, but cannot
write state, call migrator Data API, pause or deploy. Neither role can alter its own
roles, OIDC provider or release managed policies. Config/baseline reads are private;
prepare cannot rewrite configuration.json or last.json. Deploy can update the last
successful manifest after verification. Backend writes are scoped to its exact
state key/lock; no new backend is introduced.

Deploy has service-scoped existing-resource updates, exact ECS/scheduler PassRole,
and inline-policy updates only for the two scheduler roles. Those policy-update
permissions remain privileged. The corrected setup additionally installs immutable-to-
release-role permissions boundaries on both Scheduler roles; controller template
validation is not the security boundary. GetSecretValue is limited to the
migrator ARN because Data API authorization requires it; the code never directly
retrieves that value. No bot-token/SSM read or write permission is granted.

Resource-unscoped Allow actions are individually justified:
- ecr:GetAuthorizationToken: ECR authentication has no repository resource scope.
- ecs:DescribeTaskDefinition: the current service reference provides no resource
  scope; requests are bounded to the project definitions.
- ecs:DeregisterTaskDefinition: the current service reference provides no resource
  scope. Terraform replacements require this WRITE action; it can deregister a
  definition outside the project if the protected deploy role is compromised. This
  unavoidable capability is an explicit bootstrap-review item, not hidden by a
  nonfunctional family-ARN restriction. RegisterTaskDefinition, RunTask and PassRole
  ARE scoped to existing families/roles.
- ecs:ListTaskDefinitions: bounded family lookup; this list action lacks resource scope.
- ec2:DescribeVpcs, DescribeSubnets, DescribeSecurityGroups, DescribeRouteTables,
  DescribeInternetGateways and DescribeAvailabilityZones: provider metadata reads
  without resource-level support; no EC2 mutation permissions.
- logs:DescribeLogGroups: provider group lookup without resource-level scope.
- cognito-idp:DescribeUserPoolDomain: domain lookup without resource-level scope.
RDS Describe and tag reads are scoped to existing cluster/instance/subnet ARNs.
No Allow action wildcard is used; broad iam:* appears only in explicit self-authority Deny.

After independent review and ONE owner authorization of the exact setup hash:

```bash
PYTHONDONTWRITEBYTECODE=1 \
/private/tmp/job-agent-working-message-evidence/sdk-venv/bin/python \
  -m infra.release.bootstrap apply \
  --directory /private/tmp/job-agent-release-automation-setup \
  --approval-hash THE_REVIEWED_SHA256
```

This owner-operated setup creates/configures the OIDC provider, two roles and their
bounded managed policies, production protection/main rule, private release seed and
one release-only lifecycle rule. Existing bucket lifecycle rules are preserved.
Repository role/bucket/baseline variables are set; RELEASE_AUTOMATION_ENABLED remains
false. A local private setup journal records each write; idempotent reruns inspect
and compare existing objects. A mismatch needs review, not automatic broadening.

The owner then explicitly activates the reviewed workflow:

```bash
gh variable set RELEASE_AUTOMATION_ENABLED --repo AlexS968/job-agent --body true
```

This is configuration activation, not an instruction to manufacture a deployment.
The first suitable real main release validates the full path with one approval.
Confirm the manifest, same CI artifacts, performed/skipped stages, task exit/Flyway
when needed, actual Lambda hashes, restored operational states and private evidence.
Use user acceptance only when behaviour changes. Do not send Telegram messages or
collect vacancies merely to test automation.

## Retention and costs

Raw completed logs/plans/input snapshots are tagged for 30-day current-object
expiration. Every exact-key version is tagged; noncurrent versions are eligible
after one day, avoiding an extra 30-day version-retention period after a delete
marker. Native S3 lifecycle runs asynchronously: this is an expiration policy,
not a promise of physical erasure at an exact 30-day instant. Unresolved records remain untagged and retained. Current and
last-known-good ZIPs remain available; an older superseded artifact is tagged only
when no longer one of those two. Compact manifests/journals remain small and durable.
No retention rule is applied to CVs or other existing private documents. Existing
tagged ECR history is unchanged; the controller does not delete release images.

Ordinary delivery: 0–1 application image builds/pushes, one build per changed ZIP,
0–1 migration task, one saved plan and one apply. Java image changes still register
up to nine shared-image task revisions, plus the explicit migration definition if
needed; they do not launch nine tasks. No always-on service, capacity increase or
manual scan cycle is added. Costs are bounded Actions/artifact, S3/ECR storage/API,
and only necessary Fargate/Aurora usage; no zero-cost claim is made.

## Verification boundaries

Tests use the existing real Python 3.12/boto3 1.43.123/botocore 1.43.127 environment.
SDK Stubber tests validate real request models with synthetic responses; controller
flow tests mock Terraform/AWS and do not establish live deployment success.
No dependency installation, Docker/PostgreSQL/Maven suite, production setup, cloud
build/push, migration, apply or Telegram call ran during implementation.

See the uncommitted handoff/evidence for exact commands, initial failures/corrections
and final counts. Policies are rendered/offline-tested, not provisioned or proven
against live IAM. Existing CI and independent review remain required before setup.

Official syntax/permission references checked on 2026-12-06:
- https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
- https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments
- https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws
- https://docs.aws.amazon.com/service-authorization/latest/reference/list_rds.html
- https://docs.aws.amazon.com/service-authorization/latest/reference/list_ecs.html
- https://docs.aws.amazon.com/service-authorization/latest/reference/list_cognito-idp.html

### Initial implementation checks — 2026-12-06 (historical)

- 32 focused release tests passed (core identity/component contracts, real SDK
  request-model Stubber checks, workflow/IAM contracts and synthetic full-controller
  prepare/deploy/recovery flows).
- Existing isolated Telegram archive/import test passed: 1 test.
- Both workflows parsed with the installed Ruby YAML parser. An initial unquoted
  pip-command colon caused a parse failure; block-scalar syntax corrected it.
- terraform fmt -check passed for four affected Terraform files.
- Terraform validate passed with the existing Terraform 1.17.1, AWS 6.71.0 and archive
  2.8.1 binaries: zero errors/warnings. Initial restricted execution could not start
  the provider plugins; the standard authorized technical-access repeat passed.
  No init, download, backend operation or provider installation was performed.
- Policy-size inspection caught an oversized inline deploy document before setup;
  bounded managed-policy parts now satisfy AWS per-document/attachment limits.
- Tracked and new-file whitespace checks passed. No application suite was rerun.

Evidence and the scoped uncommitted patch are in
`/private/tmp/job-agent-release-automation-evidence/`. The private setup review is in
`/private/tmp/job-agent-release-automation-setup/`; that original setup is now
superseded by the B1–B3 setup below and must not be activated. These are prepared artifacts, not evidence that setup or
production automation has executed.


## B1–B3 corrections — authoritative recovery and activation contract

This section supersedes the earlier recovery/setup instructions where they differ.
No production setup, restore or release was executed for these corrections.

### B1: paused-state reconciliation

The original operational snapshot remains immutable. On pre-apply resume the
controller accepts only the recorded original values or the exact pause values
whose intent belongs to this release. Schedule creation/modification timestamps are
not configuration. Timing, target, network, DLQ, mapping settings, timeouts and
unrelated concurrency values still cause a drift stop. Returning processing to the
original live state is not authorization to migrate against it: every continuation
re-observes, re-establishes, verifies and drains its required pauses before migration
or a first apply. A completed pause journal entry never substitutes for live reads.

### B2: operation semantics and approved restoration

- Plan generation is read-only and may be regenerated after runner loss, before
  approval. Its resulting hash is always newly bound to a protected approval.
- Pause/restore writes reconcile desired state on every attempt, including a lost
  write response or lost completion checkpoint. They are idempotent desired-state
  writes; apply, task launch and image publication are not treated that way.
- `abandon` permits preparation-only journals, including a plan intent. An uncertain
  publish first requires its original Actions runner to be completed, then an exact
  immutable-tag/config-digest read. An unavailable outcome retains journal and lock;
  a definitive absent or confirmed published artifact is recorded, never deleted.
- Explicit dispatch action `restore-request` prepares only the recorded approval
  identity. Its `restore` action runs exclusively inside the production environment
  job, after approval of the release/manifest/plan identity. It preserves the journal
  and releases the active lock only after confirmed restoration.
- Restore is allowed before apply starts. A failed apply is restorable only after
  a recorded nonzero process exit, unchanged full Terraform state and equal live
  provider refresh snapshots taken before/after the attempt. State equality alone
  is insufficient. Diagnostic refresh-only plans are never applied and are not
  replacement deployment plans. Timeout/runner loss does not prove a nonzero exit.
- A partial/unknown apply is not retried. Any already performed migration must
  additionally have a verified outcome and a reviewed, exact script-hash declaration
  in `infra/release/restore-compatibility.json`. No declaration is implicit: it is
  absent by default, so unreviewed migration compatibility prevents restoration.
  This declares compatibility with the prior code, not permission to undo schema.
- No-change failure may be explicitly restored and closed; deployment then needs a
  separately prepared/approved release. `renew` remains limited to pre-mutation
  preparation; it does not erase failed apply or migration evidence.

To request restoration after reviewing the recorded evidence (not run during local
implementation):

```bash
gh workflow run production-release.yml --repo AlexS968/job-agent --ref main \
  -f action=restore-request -f revision=RECORDED_FULL_SHA -f ci_run=ORIGINAL_CI_RUN_ID
```

The prepare role cannot perform the restore writes. Production approval is required.
A restored/abandoned release retains its journal and artifacts; no S3 hand editing
is part of recovery. The lock remains held for unresolved publication, migration,
partial apply or restoration.

For partial apply, keep the pause and retrieve the original private approval,
inputs, plan, logs and before/current state into an isolated copy of the exact
release tree. With separate owner authorization, prepare a corrective plan against
that actual state using the same reviewed configuration/artifacts and inputs:

```bash
terraform -chdir=infra/terraform plan -input=false \
  -var-file=/absolute/private-release/inputs.json \
  -out=/absolute/private-release/corrective.tfplan
terraform -chdir=infra/terraform show -json /absolute/private-release/corrective.tfplan
```

Keep raw output private. Independently review that concrete plan, migration/code
compatibility and restoration order, then obtain approval to apply that corrective
plan once. Do not send it to the original deployment job or overwrite its saved
plan. Once the original approved final state is actually reached, resume the
original release: its read-only reconciliation can adopt completion, verify live
artifacts and restore. If the original target is unsafe/unreachable (including a
failed migration requiring different code), the correction must include an explicit
reviewed forward-recovery implementation/procedure before any unlock or restore;
the current controller intentionally has no force-unlock or schema-rollback switch.

Verified deployment is recorded before GitHub reporting and retention finalization.
Blocking durability/retention/finalization failures afterward are reported as
`DEPLOYED_FINALIZATION_PENDING`, not a failed runtime deployment. GitHub marker
failures are non-blocking under the authoritative P1 rules below. Resume finalization without pausing, applying or migrating again.
The prior baseline is durably captured before updating last.json. Lost deployment
marker creation is reconciled by revision/manifest; absent markers may be recreated
(reporting metadata only). Status reporting may repeat. Final lock deletion uses
IfMatch; loss after deletion is safe to reconcile from the terminal journal.

### B3: enforceable Scheduler maximums

Owner setup installs one permissions boundary on each existing Scheduler role.
The boundary preserves only that role's current RunTask family (any revision), exact
cluster, ECS PassRole identities/service, and existing batch DLQ SendMessage scope.
An explicit NotAction deny also prevents arbitrary universal Scheduler API targets
such as IAM policy writes or AssumeRole. Even an editable inline Administrator-style
allow cannot grant those actions. The release roles are explicitly denied boundary
removal/replacement and Scheduler trust/role deletion. Boundary policy ARNs are
inside their existing explicit IAM self-authority deny; no policy-version editing
or boundary-management Allow is granted. Existing unrelated boundaries are rejected,
not replaced. Terraform inputs retain the owner-installed boundary ARNs, preventing
normal release plans from stripping them.

These are static policy contracts, not live IAM simulation or a proof of all AWS
resource-policy interactions. Activation must verify both installed boundaries and
their default policy versions, existing Scheduler trust, target roles, permitted
RunTask/PassRole/DLQ operations, and denial of the reported universal IAM target.
Do not run an escalation attempt on production as an automatic release test.

### Explicit trust and capability limits

- Reviewed merged main controls privileged release code. Checkout, CI identity and
  OIDC/environment restrictions do not sandbox malicious code deliberately merged
  into main. Main review/branch controls and the owner's production approval remain
  trust prerequisites.
- Migrator Data API access permits SQL as the migrator, not only the controller's
  current query allowlist. GetSecretValue permission is restricted to that secret;
  code does not directly retrieve it, but IAM authority still exists.
- ECS registration, migration RunTask and approved PassRole allow commands under
  those roles. Scoping families/roles does not make container commands unprivileged.
  Resource-unscoped DeregisterTaskDefinition remains the recorded limitation.
- Both release roles can write/delete the active lock and release-run journals;
  ETag/IfMatch guards accidental contention, not a malicious authorized writer.
  Prepare cannot write configuration.json/last.json; deploy can write last/previous
  and the exact Terraform state. Versioned S3 evidence is recoverable history, not
  a tamper-proof ledger. Administrative bucket/IAM writers remain trusted.

### Current workflow validation and setup identity

CI acceptance is pinned to workflow ID `381323526` and path
`.github/workflows/ci.yml`, as well as repository, push/main, revision and all three
mandatory successful job results. A different workflow with identical job names
is rejected before OIDC.

Both workflow files use JSON syntax, a YAML 1.2 subset, to permit actual parsing
with Python's standard JSON parser in every test environment; no Ruby/macOS path
or new parser dependency remains. Local contract tests check production approval
routing, restore action routing, concurrency and pinned actions. Current official
GitHub documentation confirms `queue: max` with `cancel-in-progress: false`; it
allows up to 100 pending runs and does not promise source-commit FIFO ordering.
No actionlint executable was available; these checks are not a GitHub-hosted
workflow run or complete expression/service validation.

References checked 2026-12-06:
- https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
- https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_boundaries.html

New private setup directory:
`/private/tmp/job-agent-release-automation-setup-b1-b3`

Complete review hash:
`e9233a359dc91392b384718bb1343b6a742dc1601ce0d5dbfe61478f5a042053`

The old setup hash
`92bf5df94a9374e59d73bd04581307189d0bd3ebedd8d072bd3e711758f8e748`
is superseded and MUST NOT be used for activation.

Changed policy files compared with that previous setup:
- prepare-policy.json and prepare-managed-1.json;
- deploy-policy.json and deploy-managed-1.json;
- new batch_scheduler-boundary.json and gmail_scheduler-boundary.json.

configuration.json also changed to retain the two boundary ARNs in Terraform
inputs. review.json seals the complete new file set. Other policy parts, trusts,
baseline artifacts and production-environment protection are unchanged.

Before activation: finish the narrow P1 final check below; resolved B1–B3 remain
unchanged. Retain the reviewed setup and require
mandatory CI of the published implementation; owner approval of this exact setup
hash; owner-operated setup; read-back of actual IAM/OIDC/environment/S3 protections
and boundary retention in a saved plan; explicit enablement only afterward. These
activation checks have NOT run. Remaining optional performance/coverage observations
are deferred; no general audit, optimization or synthetic production release was
performed. The partial-apply/different-code case deliberately requires a separately
reviewed corrective procedure, never automatic rollback or manual journal edits.

### Correction verification record

54 focused release/controller/IAM/workflow tests passed with Python 3.12.16, boto3
1.43.123 and botocore 1.43.127. Real-SDK request contracts use botocore Stubber;
changing-state controller tests are synthetic. Six affected Terraform files passed
fmt checking. Local validate with pinned existing providers returned zero errors and
warnings after the standard technical-access repeat for provider process startup.
No init/download/backend operation ran. Tracked and new-file whitespace checks passed.
Failure/correction history, exact commands and focused patch:
`/private/tmp/job-agent-release-blocker-evidence/HANDOFF.md`. Only local checks and
read-only official documentation/GitHub workflow metadata were used; no live IAM
validation, activation, synthetic production release or production mutation occurred.


## Finalization P1 — authoritative correction (2026-12-06)

GitHub deployment markers are optional reporting metadata, not deployment proof.
Only after artifact/production verification and operational restoration succeed,
and the durable deployed baseline has been saved, finalization attempts the marker.

The journal records up to three attempt cycles across resumes. Each cycle reconciles
an existing marker by the exact revision and manifest before creating one; it does
not select among ambiguous duplicate matches. API requests retain their existing
30-second timeout, with a one-second delay between retryable cycles. Creation and
success-status reporting distinguish confirmed, uncertain and permanently rejected
outcomes. Rate limits and transient/transport failures are not fabricated successes.
An earlier uncertain creation remains uncertain even if a later lookup is rejected.
A confirmed ID is durably saved before status reporting; status rejection does not
turn a known created marker into an unknown ID.

After bounded attempts or a permanent rejection, an unconfirmed marker/status is
persisted, emits a constant visible Actions warning, and appears in the final
summary. It does not prevent completion or lock release. No unknown outcome is
reported as a created marker. A resumed terminal marker attempt is not restarted.
A marker creation followed by runner loss is reconciled, preserving duplicate-marker
handling. Production migrations, apply and pause are never repeated by resumed
finalization.

The non-blocking exception handling encloses GitHub reporting calls only. Baseline
writes, journal checkpoints, artifact/production verification, private evidence,
previous-baseline persistence, retention and conditional lock finalization remain
blocking. No marker success can substitute for those checks. Production-approved
job names now show deploy versus restore alongside full revision and plan hash.

### Preserved setup and remaining activation prerequisites

No rendered setup file or policy changed for P1. The setup directory remains
`/private/tmp/job-agent-release-automation-setup-b1-b3`, with complete review hash
`e9233a359dc91392b384718bb1343b6a742dc1601ce0d5dbfe61478f5a042053`.
Every rendered file and review hash was checked locally; setup was not rerun.

Remaining prerequisites: narrow final check of P1 only, mandatory CI for the
published revision, owner approval of that unchanged setup hash, owner-operated
setup and read-back of actual protections, followed by explicit activation. No
hosted workflow, live IAM validation or production release was run for this change.

Migration/restore limitation: compatibility declarations must remain disabled/absent
until the migration-restore observation is corrected. Restore currently relies on
the cached migration_verified flag and chooses before/after invariants using
acl_verified; migration may change privileges before ACL verification completes.
Before first enabling compatibility declarations, reconcile actual Flyway and
post-migration ACL/invariant state against the approved compatibility contract and
verify the restored-code requirements explicitly. The existing synthetic declared-
compatibility test does not establish that production safety. This correction is
deferred from P1; no declarations were added or enabled.

### P1 focused verification and history

63 focused release tests passed using the existing real Python/SDK environment
(Python 3.12.16, boto3 1.43.123, botocore 1.43.127). New regressions cover permanent
GitHub rejection, transient exhaustion, uncertain-create reconciliation, rejected
status with a confirmed ID, resumed finalization without production replay, actual
verification failure, and blocking journal/retention/lock failures. Services and
Terraform remain synthetic; SDK Stubber checks are not live SDK service validation.

The first 60-test run passed. A subsequent package-qualified focused invocation
found an existing loose test-helper import; it was changed to a package-qualified
import. The final 63-test run passed. Workflow JSON parsing, approval-name/routing
contracts and tracked/untracked whitespace checks passed. No Terraform validation,
application suites, build, scan or external operation was repeated for P1.

Focused diff, exact command/results and execution history:
`/private/tmp/job-agent-release-finalization-p1/HANDOFF.md`.

## Cost-control corrections — activation prerequisite

These controls reduce financial exposure; they are **not a hard spending cap**.
No production operation or resource deletion was performed to implement them.
The earlier setup hash is superseded by the newly rendered cost-control setup;
use the exact inventory/hash in the correction handoff, not an earlier setup.

### C1 — application image tar retention

A deploy runner does not hydrate `java-image.tar`. Terminal completion now tags
all existing exact-key S3 object versions remotely, without downloading the tar.
Abandon and approved restore do the same before releasing the lock; ordinary
failure/unresolved releases do not tag the tar. Version listing is paginated;
lookup/tagging failure remains blocking and resumable. The existing tagged release
lifecycle expires current versions after 30 days and noncurrent versions after
one day. Expiration is asynchronous, not guaranteed physical deletion at that time.
No lifecycle rule on unrelated documents is changed.

### C2 — ECR retention proposal, awaiting owner decision

**Proposal only. No deletion, lifecycle-policy change or cleanup implementation.**
For `release-<sha>` image digests, protect the union of:
- current deployed and previous deployed digests;
- every unresolved release's image digest;
- every image referenced by an ACTIVE task definition, any schedule target or
  a still-running/pending task (including tasks on an INACTIVE definition).

In addition, retain the three newest unprotected release-image digests; propose
removal of older unprotected release images only after a fresh reference scan and
an owner-reviewed deletion list. Stop on unresolved references or inspection errors.
Do not delete a digest carrying unrelated tags, or assume a missing journal means
an image is unreferenced. Never implement this through a simple ECR count lifecycle
rule: that rule cannot inspect these external references.

The bound is **three unprotected images plus the protected set**, not an absolute
repository-size bound. ACTIVE task definitions can protect many historical images;
therefore this proposal may reclaim little until the owner separately agrees how
to retire unused definitions. No definition retirement is authorized here. The owner
must accept this limitation or choose a separate retirement policy before C2 is
implemented. No ECR delete authority was added to the release roles.

### C3 — capacity, count and invocation controls

Routine `plan_scope` rejects changed or unknown protected attributes with
`COST_CONFIGURATION_REVIEW_REQUIRED`:
- ECS task cpu, memory and ephemeral storage;
- Lambda memory, timeout, reserved concurrency and ephemeral storage;
- event-source mapping batch size and scaling/maximum-concurrency block;
- schedule task count, retry policy and target input.

Existing expression/timezone/state/window guards remain in force. Computed target
ARN revision changes alone are allowed. The controller's temporary pauses and exact
restoration remain separate desired-state operations and do not weaken the plan
checks. An intentional sizing/frequency change needs a separate reviewed infrastructure
change with explicit before/after values and cost assumptions, applied through an
owner-authorized procedure; then reconcile the verified configuration/baseline and
prepare a fresh ordinary release. There is no bypass flag for the routine guard.
The guard is code enforcement, not an IAM or invoice cap.

### C4 — migration deadline and recorded-task stop

A release persists a 1,200-second deadline before its one migration launch. Resume
uses that deadline rather than extending it. At expiry the controller verifies cluster ARN, exact recorded task ARN and
task-definition ARN, `job-agent-p5a-migrate` family and release `startedBy`. Only if
the task is still running and is not already stopping does it record stop intent
immediately before calling StopTask for that task. It waits at most 30 two-second polls for STOPPED and records confirmation
or an unresolved outcome. After confirmed stop it reads Flyway version, script,
checksum and success history into private evidence. It does not infer rollback,
mark migration success, replay migration or restore processing. An unresolved stop
keeps the release lock and is reported as `MIGRATION_STOP_UNCONFIRMED`.

If the original runner dies, dispatch the recorded revision/CI run with
`stop-migration-request`. The prepare job requests the recorded approval; the
production job shows action `stop-migration` and requires owner approval. It validates
release binding and observes the recorded task (including a lost RunTask response)
without launching one. It can reassert the idempotent stop after verifying the same
running task. Afterwards a reviewed schema/code recovery is required; ordinary resume
rejects `MIGRATION_STOP_REQUIRES_OPERATOR_REVIEW`.

Only deploy receives `ecs:StopTask`, on
`arn:aws:ecs:us-east-1:212857059160:task/job-agent-p5a-batch/*`, with an exact
`ecs:cluster` ARN condition. Prepare receives none. AWS supports task-resource and
cluster/tag conditions for StopTask, but no StopTask condition for task-definition
family, startedBy or a future dynamically launched task ARN. Thus valid deploy
credentials could stop another task in that cluster; release-specific identity is a
controller check, not an IAM boundary. No task tagging or other new authority is added.

**A runner-side deadline is not an independent watchdog or a spending cap.** A dead
runner cannot issue StopTask. The owner must use the protected recorded-task stop or
the manual emergency procedure below. Cancelling Actions does not stop AWS work.

### ECS CPU/memory IAM finding (report only)

The current [AWS ECS Service Authorization Reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_ecs.html)
lists numeric `ecs:task-cpu` and `ecs:task-memory` condition keys for both
RegisterTaskDefinition and RunTask. Their documented values are request CPU units
(1,024 = one vCPU) and memory in MiB. They can support request-sizing IAM conditions,
including task-level RunTask sizing requests; this correction does not install them.

Do not assume these keys cap aggregate concurrent tasks, duration, request count,
container-level overrides, or effective inherited sizing when overrides are omitted.
Those context/evaluation details have not been tested live. A future IAM sizing policy
must account for omitted values and existing definitions and be separately reviewed.
The SAR supports no StopTask startedBy/family condition. Reference inspected during
this correction; no live IAM simulation or enforcement is claimed.

### Manual emergency cost response (owner credentials)

Use the recorded account/region and existing resource identifiers. These are owner
emergency actions, not automatically authorized production operations. In particular,
stopping the database interrupts both interfaces and scheduled processing.

1. Prevent new releases: set `RELEASE_AUTOMATION_ENABLED=false`, disable the Production
   release workflow, reject pending production approvals, then cancel remaining jobs.
2. Revoke release access: remove both OIDC role trust relationships **and revoke already
   issued role sessions**, using [AWS's session-revocation procedure](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_revoke-sessions.html). Trust removal alone
   does not invalidate existing credentials; preserve the reviewed configuration so it
   can later be restored deliberately.
3. Stop workloads separately: disable both schedules; list and stop affected running
   tasks in `job-agent-p5a-batch`; disable the Telegram event-source mapping and set
   reserved concurrency to zero on affected Lambda functions. If Aurora is the cost
   source, stop the stoppable database cluster using owner access. A stopped RDS/Aurora
   cluster can restart automatically after its supported stop period, and storage costs
   continue; verify service behaviour rather than treating stop as permanent removal.
4. Verify actual stopped/disabled states and Flyway history before restoring anything.
   Inspect partial schema/application deployment; do not reset the boundary, retry a
   migration blindly or erase journal evidence.

Cancelling a runner or revoking credentials does **not** stop running AWS work.
Setting Lambda concurrency to zero prevents new invocations but does not kill an
already-running invocation. For a single hung migration, first use the journal's task
and definition: `aws ecs describe-tasks --profile job-agent --region us-east-1
--cluster job-agent-p5a-batch --tasks <recorded-task-arn>`. Verify task identity against
the release, then `aws ecs stop-task` with that exact cluster/task and an emergency
reason. Confirm STOPPED and read Flyway; never substitute a task guessed from a name.

### Owner checks before activation

- Read applied Fargate On-Demand vCPU and Lambda concurrency quotas without raising
  them. Record the actual values and shared workload exposure. Quotas are ceilings,
  not dollar budgets; existing concurrency/sizing settings still matter.
- Confirm an existing AWS Budget or anomaly notification reaches the owner. Merely
  finding configuration is not proof of delivery. Notifications may lag usage and do
  not stop consumption; no hard invoice limit is claimed.
- Review the new setup hash and exact StopTask grant; complete the existing boundary,
  OIDC/environment/S3/workflow read-backs before enabling automation.
- Decide C2 retention separately before any ECR cleanup implementation.

### C4-1 — observe natural exit without inventing a stop

If no prior `migration_stop` intent exists and the task is already STOPPED, the
stop request records a non-blocking `migration_stop_observation` of `already_exited`
with its reported container exit code (or null if unavailable). It does not claim
StopTask was called, mark migration success or restore processing. If the task is
already stopping, bounded polling follows the same observation path once STOPPED.
If it does not stop within that wait, `MIGRATION_STOP_UNCONFIRMED` retains the lock
without inventing a blocking stop intent; an approved retry may observe it again.

The owner may resume the same release through normal verification of exit code,
image digest and Flyway history. Non-zero exit, an explicit external-stop code,
wrong digest or incomplete history still fails; no task is relaunched. The deadline
path performs the same distinction when a task exits just before the fresh stop read.
Only normal deploy verification may subsequently restore processing.

Once an actual StopTask attempt has an intent, including a lost response, the
existing operator-review block stays. A residual race remains: the task may exit
after the final DescribeTasks but before StopTask. The API was then attempted and
its intent is deliberately retained; the controller does not infer that it caused
the exit. Runner loss between durable intent and the API call is also ambiguous and
remains conservative. This does not provide an atomic check-and-stop or exactly-once
external operation. No IAM/setup change is needed for C4-1.


### OCI image identity and publication-only recovery

CI Docker image IDs can identify an OCI index/manifest (containerd store) or an
image config (classic store). `published_image` verifies the exact immutable tag's
registry manifest bytes and SHA256, then resolves exactly one Linux/amd64 image
when the tag points to an OCI index or Docker manifest list. Unknown/unknown
attestation descriptors are not runtime images. Missing or ambiguous platforms,
missing child manifests, digest mismatch and genuine ID conflict fail closed.
No attestation descriptor is treated as the application image.

The returned deployment digest is the Linux/amd64 image-manifest digest, so ECS
RunTask/task imageDigest verification uses the same identity. The registry/index
digest, config digest and original CI image ID remain in the publication journal
result. Ordinary single-image manifests remain supported. An already published
matching tag is reused without Docker load, build, tag or push.

The first release exposed the previously unhandled OCI-index case:
`161fd33aa13951340a52b98f3059237ef2c11e59`, original successful main CI run
`48128705600`, failed release workflow run `48131493701`. Read-only evidence showed
only `publish:intent` in phase `preparing`; no pause, migration or apply operation.
The candidate ID equals the registry index digest; this was a false conflict.

The original workflow resumes by checking out its original candidate/controller.
It cannot load a later fix automatically. The committed owner-operated command
`python -m infra.release.recover_publication` is therefore a narrow bridge:

1. Merge/review this correction and require successful main CI for that exact
   controller commit. Update the local checkout to that commit, with clean
   `infra/release` files. Obtain owner authorization for the exact recovery command
   before any production journal write. No activation or recovery is performed by
   merely preparing or reviewing this patch.
2. Use existing protected operator credentials and GH_TOKEN. Supply the original
   `--revision` / `--ci-run`, plus the reviewed `--controller-revision` and its
   `--controller-ci-run`. The command validates both exact-main CI identities,
   local committed recovery code and original-to-controller ancestry before AWS.
3. The command accepts only the existing owned lock, phase `preparing` and the sole
   `publish` operation. The original publishing runner must be completed. It binds
   the stored candidate to its revision/CI, reads and verifies the existing ECR
   graph and conditionally records `publish:done` using the journal ETag. It records
   recovery-controller and candidate hashes. Missing/changed evidence stops it.
4. It does not publish, delete a tag, release the lock, prepare a plan, pause,
   migrate or deploy. A lost checkpoint response is reconciled from the persisted
   result; it is not blindly rewritten.
5. After successful publication reconciliation, resume **prepare for the original
   release and original CI run** through workflow_dispatch. Its unchanged
   operation() path reuses the recorded platform digest, and its normal artifact,
   migration-intent, saved-plan and production-approval checks still apply.

A newer automatic release can stop at UNRESOLVED_PRIOR_RELEASE while this original
release owns the lock. Do not retry publication, delete the immutable tag or
hand-edit the lock/journal to get past it. Resolve the original release first.
The recovery tool uses existing S3/ECR/GitHub reads and one conditional journal
update; it adds no IAM permissions or setup-file changes. No schema change,
application-image rebuild or image push is needed for publication reconciliation.
Mandatory CI on the fix may still build candidate artifacts under normal rules.
Live execution of this new recovery command remains separately unverified until
owner-authorized use; synthetic tests do not establish live IAM or ECS behaviour.


#### Recovery command environment and checkout guard (B1)

Run from the reviewed committed repository root in the existing Python 3.12 SDK
environment. Set `RECOVERY_CONTROLLER_CI_RUN` to the verified successful main CI run
for the checked-out recovery-controller commit. Obtain owner approval for the
fully resolved command before running it: it conditionally updates the production
release journal. The following template retains the original application/CI and
loads the existing release bucket from the repository variable, without printing
the bucket or token. It is not an instruction to run recovery during review.

```sh
: "${RECOVERY_CONTROLLER_CI_RUN:?Set the verified successful main CI run for this controller commit}"
PYTHONDONTWRITEBYTECODE=1 AWS_PROFILE=job-agent \
RELEASE_BUCKET="$(gh variable get RELEASE_BUCKET --repo AlexS968/job-agent)" \
GH_TOKEN="$(gh auth token)" \
python3 -m infra.release.recover_publication \
  --revision 161fd33aa13951340a52b98f3059237ef2c11e59 \
  --ci-run 48128705600 \
  --controller-revision "$(git rev-parse HEAD)" \
  --controller-ci-run "$RECOVERY_CONTROLLER_CI_RUN"
```

The clean-checkout guard also tolerates already existing **untracked** `.pyc`
files directly inside `infra/release/**/__pycache__/`. It still rejects modified
tracked files (including tracked bytecode), untracked Python source inside or
outside cache directories, bytecode outside cache directories and other untracked
files. No root ignore rule or release-component classification is changed.

Before authorizing execution, confirm the recorded publishing runner's actual
`head_sha` equals the original release revision. A workflow_run trigger need not
use its candidate as the workflow head in general. A mismatch remains a safe stop
at PUBLICATION_RUNNER_OUTCOME_UNRESOLVED; do not bypass the identity check.


### Cross-platform provider lock and first-release completion

The original application's first resumed prepare (workflow run 48145512684) passed
publication reconciliation, then failed at Terraform plan. Backend initialization
and signed provider downloads succeeded, but readonly init could not record Linux
package content checksums. The following plan rejected both cached providers.
The prior CI init omitted `-lockfile=readonly`, so it could repair its temporary
checkout and validate even though the committed lock was not sufficient for the
production runner. This did not establish production plan readiness.

Maintain the committed lock for both `linux_amd64` (Actions) and `darwin_arm64`
(owner workstation), generated with `terraform providers lock` against the origin
registry. Keep selected provider versions and existing signed checksums. Do not
upgrade providers, remove checksum verification, enable
TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE or make production init writable.
CI now initializes without a backend using `-lockfile=readonly`, validates the
installed providers and checks that the committed lock is unchanged. This catches
the actual production dependency-installation failure before release preparation.

Manual lock maintenance, in an isolated source copy without AWS credentials:

```sh
terraform -chdir=infra/terraform providers lock \
  -platform=linux_amd64 -platform=darwin_arm64
terraform -chdir=infra/terraform init \
  -backend=false -input=false -lockfile=readonly
terraform -chdir=infra/terraform validate
```

The first command downloads the pinned provider packages/checksums; obtain the
owner's scoped approval for those downloads and checks. Review and commit the
lock changes. CI's Ubuntu run is the actual Linux readonly-init/validation gate;
a successful Mac-only check does not itself prove Linux execution.

#### Finish automation before further product work

Owner disposition: pause further Phase 10.2 increments until the automated
pipeline completes this real website release and owner acceptance is recorded.
This correction adds no application feature, service, IAM permission or migration.
It does not authorize deployment or silently close the first-release validation.

The existing release 161fd33 has publish:done and plan:intent, with no operational
pause, migration or apply. Its workflow always checks out that old commit, so
merging a corrected lock cannot repair a repeat of that old checkout. Use the
existing supported pre-production abandon path, rather than introducing another
journal repair command or bypassing verification:

1. Review/merge the lock + CI correction and obtain green main CI. Do not repeat
   an old failing prepare or hand-edit state. A newer prepare can safely stop at
   UNRESOLVED_PRIOR_RELEASE while the old lock is held.
2. Before any mutation, read the old journal and require preparing phase with only
   publish/plan operations; publication must remain done and no production step may
   have started. Obtain owner approval for the exact old-release abandon and
   subsequent new-release prepare sequence.
3. Dispatch the existing abandon action for the original revision/CI. It skips the
   old OCI check because publish is already done, marks preparation abandoned,
   retains evidence/image and conditionally releases its own lock. It does not
   roll back a schema or alter processing. Read back the terminal journal/lock.
4. After the old abandon and lock release have been read back, open the failed
   **automatic Production release run** for the new reviewed main revision and
   select **Re-run failed jobs**. Verify that its event is `workflow_run` and its
   candidate revision/CI are the intended ones. This preserves the automatic
   event, so both CI artifact download steps run before controller preparation.
   **Do not use workflow_dispatch prepare for a revision without stored candidate
   and session artifacts.** Manual dispatch skips downloads; it is a resume path
   for an already stored release, not initial preparation of an artifact-less
   revision. Otherwise the controller can acquire a lock and create a preparing
   journal before failing CI_ARTIFACT_UNAVAILABLE_FOR_RECOVERY.

   If the required CI artifacts have expired (retention is seven days), rerun CI
   for that exact revision first. After successful CI, use its automatic Production
   release run with the refreshed artifacts; do not dispatch prepare without them.
   Normal preparation classifies against last.json, uses only CI-bound artifacts
   and produces the saved plan and production approval. The per-revision artifact
   contract may require a new CI image and one new immutable publication; do not
   promise reuse of the old revision's image or delete it to avoid that cost.
5. Review the actual plan, then obtain the owner's normal production approval for
   one coordinated migration/apply and verification. Record the first real
   pipeline result and website acceptance separately.

Expected remaining cloud execution after review: one terminal pre-production
abandon, one new prepare, at most one required image publication, one migration
task if V48 remains pending, one reviewed saved-plan apply and bounded verification.
No additional manual deployment or synthetic release, always-on service or scan
cycle is proposed. Builds/publication, Fargate, Aurora and storage retain their
ordinary usage costs; the failed attempts already incurred preparation usage.
If another concrete authority or compatibility failure appears, stop at its
recorded stage and address it; do not replay uncertain mutations or claim success.

After successful deployment and owner acceptance, remind the owner to upgrade the
local GitHub CLI. That workstation maintenance is not a release prerequisite.

#### Terraform refresh read-permissions correction (2026-12-08)

Automatic preparation of `d72bc336dc0b2cb10914d12af5bcc98dfb2800b6`
(run `48163145241`, attempt 2) passed readonly provider initialization but failed
Terraform refresh on six missing read permissions. Its journal has `publish:done`
and `plan:intent`; no operational pause, migration or apply has started. The old
`161fd33` preparation was abandoned and its lock release read back before this run.

`terraform_refresh_reads()` adds exactly these actions to both release roles,
using existing managed resource ARNs from reviewed Terraform state:

| Action | Resource scope |
| --- | --- |
| `rds:DescribeOrderableDBInstanceOptions` | `*` (no resource-level support) |
| `logs:DescribeResourcePolicies` | `*` (no resource-level support) |
| `ec2:DescribeVpcAttribute` | Exact existing VPC ARN |
| `rds:DescribeDBClusterParameterGroups` | Exact existing cluster parameter-group ARN |
| `dynamodb:DescribeContinuousBackups` | Exact existing session-table ARN |
| `events:DescribeRule` | Exact existing task-failure rule ARN |

Every new statement requires `aws:RequestedRegion=us-east-1`. The two wildcard
reads expose regional metadata, not secret values or database contents. There
are no new write actions, PassRole targets, trust changes or boundary changes.
Deploy needs the same reads for Terraform refresh during apply and recovery.

AWS authorization references (checked 2026-12-08):
- [RDS](https://docs.aws.amazon.com/service-authorization/latest/reference/list_rds.html)
- [EC2](https://docs.aws.amazon.com/service-authorization/latest/reference/list_ec2.html)
- [DynamoDB](https://docs.aws.amazon.com/service-authorization/latest/reference/list_dynamodb.html)
- [EventBridge](https://docs.aws.amazon.com/service-authorization/latest/reference/list_eventbridge.html)
- [CloudWatch Logs](https://docs.aws.amazon.com/service-authorization/latest/reference/list_logs.html)

For this installed setup, prepare a separate hash-bound additive policy using the
same helper and the retained state. After independent review and explicit owner
approval, an owner session may install that exact policy as inline policy
`job-agent-release-terraform-refresh-read` on `job-agent-release-prepare` and
`job-agent-release-deploy`, then read both policies back. Refuse an existing policy
of that name with different content. This is two narrowly scoped IAM writes; the
release roles cannot grant themselves these permissions. Do not rerun full
bootstrap: it also installs configuration and baseline objects unrelated to this
correction. Keep the original setup seal as historical evidence and seal this
additive correction separately. Future bootstrap renders include the same reads.

After IAM read-back, resume the *same* recorded `d72bc33` release with CI
`48160541069`. Its candidate/session artifacts are already stored, so manual
`workflow_dispatch` action `prepare` is now the supported resume route. Confirm
`publish:done` and only `plan:intent` before dispatch. The existing publication is
reused, a fresh saved plan is prepared, and production approval is still required.
Do not abandon the release, republish its image or waive plan checks to recover.
No automatic retry, migration or deployment is authorized by this document.

The first failed refresh establishes these six gaps only. Further provider reads
may fail after them; IAM sufficiency is not claimed before the real plan succeeds.
Local policy-contract tests do not prove live IAM evaluation.

#### Consolidated G1-G11 IAM amendment (2026-12-08; pending installation)

Preparation `48174283051` resumed stored release `d72bc33` after the six-read
policy was installed. Refresh then reported G1-G4. The targeted independent audit
identified G5-G11 from provider/controller source, including reads used after
pause/migration. This amendment covers the consolidated findings; it does not
establish full live IAM sufficiency.

`terraform_release_read_amendment()` supplies G1-G10 to both release roles. The
following resources are derived from reviewed managed Terraform state, with
`aws:RequestedRegion=us-east-1` on every statement:

| Gaps | Actions | Resource scope |
| --- | --- | --- |
| G1/G6 | `rds:DescribeDBClusterParameters`, `rds:ListTagsForResource` | Exact cluster parameter-group ARN |
| G2 | `ec2:DescribeSecurityGroupRules` | `*`; AWS has no resource-level scope for this action |
| G3/G5/G10 | `lambda:ListVersionsByFunction`, `lambda:GetFunctionCodeSigningConfig`, `lambda:ListTags` | Exact five existing function ARNs |
| G4/G8 | `events:ListTagsForResource`, `events:ListTargetsByRule` | Exact existing task-failure rule ARN |
| G7 | `rds:DescribeGlobalClusters` | `arn:aws:rds::212857059160:global-cluster:*` (global ARN has no region segment) |
| G9 | `lambda:ListTags` | Exact existing event-source-mapping ARN |
| G11 (deploy only) | `ecs:ListTasks` | `*`, with `ArnEquals ecs:cluster` equal to the existing batch cluster ARN |

G11 fixes an ineffective resource match: the old task/cluster-ARN statement does
not authorize ListTasks. The new statement is deploy-only, region- and
cluster-conditioned. It enables draining and migration reconciliation, not task
launches. AWS documents this ListTasks pattern in its
[ECS identity-policy examples](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/security_iam_id-based-policy-examples.html).
Lambda function/code-signing/tag scopes are documented in the
[Lambda authorization reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_lambda.html).
Other resource scopes use the RDS/EC2/EventBridge references linked above.

G10 matters even without an AccessDenied: GetFunction can omit tags when ListTags
is absent, producing misleading Terraform tag differences. Before production
approval, inspect the private saved plan at attribute level for **every** resource:
`tags` and `tags_all` must be known and unchanged (including nested tag fields),
and only expected resource changes may remain. Unknown or changed tags require
review; do not approve based only on the address/action summary. Do not grant
`lambda:TagResource` or `lambda:UntagResource` as a workaround. There is no evidence
supporting additional KMS permissions.

Install this as a separately sealed, owner-approved additive inline policy named
`job-agent-release-terraform-audited-read` on each release role, using its own
prepare/deploy document (deploy also has G11). Preserve the earlier
`job-agent-release-terraform-refresh-read` policy. Pre-read both new policy names;
refuse a different existing value, reconcile an equal value without rewriting,
record intent/outcome and read back. No trust, boundary or non-read permission is
added. Two IAM writes are proposed; none is authorized by this text.

Do not rerun full bootstrap: it rejects release roles with inline policies, and
its newly generated managed documents differ from the installed original
setup. A future full setup change must explicitly reconcile both additive
policies and the managed-policy baseline; do not delete inline policies just to
bypass that guard. Original setup/amendment seals remain historical evidence.

After owner-authorized installation/read-back, resume the same stored `d72bc33`
release and original CI `48160541069`, checking the owned lock and preparing /
publish:done / plan:intent state first. No image rebuild/republish or abandonment
is required. Plan review and production approval remain separate. Stop and report
any further denied action or unexpected plan; do not broaden permissions
speculatively. Provider framework/waiters and live policy evaluation remain
partly unverified, as recorded by the audit.

#### Private S3 refresh correction (2026-12-09; not installed)

G1-G11 were installed with matching read-back. Preparation `48178071410` then
completed Terraform plan but failed `INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED`:
refresh treated the existing private bucket as deleted, so the plan proposed a
new bucket and replacement of its related configuration resources. Do not approve
that plan, widen plan_scope, re-import or modify Terraform state to bypass it.
Owner-session HeadBucket returned HTTP 200; the bucket also serves release evidence.
The journal is now preparing with **publish:done and plan:done**, not plan:intent.
No runtime pause, migration or apply occurred.

The retained v6.71.0 provider sources identify an error-handling mechanism:
`internal/service/s3/bucket.go:findBucket` only explicitly classifies 404 /
NoSuchBucket errors, but returns EmptyResultError when output is nil, without
propagating another SDK error. `internal/tfresource/not_found_error.go` makes that
empty-result error match NotFound. Bucket Read then removes the resource from
refreshed state. This source-confirmed mechanism explains how a denied read can
appear as deletion. The exact HTTP response of the failed Actions request was
not recorded and must not be invented.

The prepare-role IAM simulation denies HeadBucket's required `s3:ListBucket`
without `s3:prefix` context; installed listing grants require `release/*` or
backend prefixes. It also denies seven configuration reads used by the same
provider resource. `terraform_bucket_refresh_reads()` supplies exactly these
eight missing actions to both release roles on **the one existing private bucket
ARN**, derived from reviewed managed state:

- `s3:ListBucket`
- `s3:GetBucketCORS`
- `s3:GetBucketWebsite`
- `s3:GetAccelerateConfiguration`
- `s3:GetBucketRequestPayment`
- `s3:GetBucketLogging`
- `s3:GetReplicationConfiguration`
- `s3:GetBucketObjectLockConfiguration`

All new statements require `aws:RequestedRegion=us-east-1`. The complete bucket
Read matrix also needs GetBucketPolicy, GetBucketAcl, GetBucketVersioning,
GetLifecycleConfiguration, GetEncryptionConfiguration, GetBucketLocation and
GetBucketTagging, already present in both roles. Existing separate bucket
configuration resources retain their existing read contracts.

**Owner decision required:** AWS HeadBucket and object-key listings use the same
`s3:ListBucket` IAM action. The proposed grant intentionally permits listing key
names outside `release/*` in this one private bucket. Do not describe it as
HeadBucket-only. No reliable API-specific separation is established here; do not
claim untested prefix/Null/max-keys conditions achieve one. The grant does NOT add
object-content reads, object-version listing, writes, bucket creation/deletion or
access to another bucket. Existing release-prefix object permissions are unchanged.
Key names themselves may reveal private metadata; this is a real authority
expansion requiring explicit approval.

References, read 2026-12-09:
- [HeadBucket API and required ListBucket permission](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadBucket.html)
- [S3 API-to-IAM mapping](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-with-s3-policy-actions.html)
- [S3 authorization reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_s3.html)
- [Pinned S3 implementation](https://github.com/hashicorp/terraform-provider-aws/blob/v6.71.0/internal/service/s3/bucket.go)
- [Pinned empty-result classification](https://github.com/hashicorp/terraform-provider-aws/blob/v6.71.0/internal/tfresource/not_found_error.go)

Use a new separately sealed additive inline policy
`job-agent-release-s3-refresh-read` on both roles, after independent review and
owner approval of the listing scope. Preserve both earlier inline amendments.
Check total inline bytes, pre-read both new policy names, reject differing
content, record each write intent/outcome and read back. Do not rerun full setup.
No additional Get/Put/DeleteObject, tag-write, KMS or storage-write permission is
part of this correction. No installed policy has been changed by preparing it.

Before one authorized resume, re-read owned lock and the exact preparing /
publish:done / plan:done state, with no production operations. Plan is a repeatable
read operation; regenerate it and hash-bind a new approval after scope review.
Do not require the obsolete plan:intent state or republish the image. Never apply
the rejected plan. Inspect the new actual plan at attribute level: existing S3
resources retained, no storage replacement, no unintended tag/authority/capacity/
schedule changes, and only the expected release changes. SDK/IAM simulation and
static source analysis do not replace a successful real role-specific refresh.

#### Owner storage condition for S3 key-name listing — 2026-12-09

The owner explicitly accepted the sealed S3 refresh amendment
`7e567c2b7ccf62de282ba45bcaa6447177e28b873be0becff8bd598d86677452`,
including `s3:ListBucket` and listing all key names in the one private bucket.
The owner reported reviewing `release/` (46 service-data files) and
`temporary/phase7b/` (one file); this inventory was not independently re-listed.

Condition: no resumes, personal documents or person-named files may be stored in
this bucket. If the intended contents change, review this grant again before
storing those files. This is an operational storage rule, not an implemented
automatic content-classification control. The authorization adds no file-content
read or storage-write permission.

The owner separately authorized installation/read-back on both release roles and
continuation of recorded release `d72bc33` to a new saved plan, without deployment.
Record execution outcomes separately; this decision alone does not establish a
successful installation, plan or production release.

#### First real automated release completed and accepted — 2026-12-09

[Production release run 48283052944](https://github.com/AlexS968/job-agent/actions/runs/48283052944)
completed successfully for application revision
`d72bc336dc0b2cb10914d12af5bcc98dfb2800b6`. Exact approved plan SHA-256:
`725a0112bdeff6e8aca71d1ed89897f65a729daeb7d968014cca18e6bf2674dd`.
The existing published image was reused; no additional build or image publication
was performed for this final resume.

- V48 was verified by the release controller. Recorded migrator `:31` was
  independently read back STOPPED / exit 0 with the expected image digest.
  Migration and ACL verification are true in the completed journal; separate
  grant operations: zero. Verification did not repeat Flyway SQL.
- The exact saved-plan apply completed with exit 0: nine task-definition
  registrations/replacements, two page/feedback Lambda updates and related
  scheduler/policy references. Nine definitions do not mean nine task launches.
- All seven private S3 resources were no-op in the approved plan. The rejected
  bucket-recreation plan was never applied. No new permanent resource was added.
- Post-release reads confirmed all five Lambda functions Active/Successful with
  manifest-matching code hashes, ingress unreserved and mapping Enabled with its
  original settings. Batch is ENABLED, Gmail DISABLED; schedule expressions,
  timezones and windows are unchanged.
- Journal phase is complete, last.json records the deployed revision, the active
  release lock is absent and the GitHub deployment marker/status are confirmed.

The owner accepted and closed this website release after the functional browser
checklist. This does not close all of Phase 10.2 or the remaining Phase 9 evidence
items. The submitted phone screenshot showed the Telegram chat; a separate
physical-phone website layout check was not independently evidenced and is not
reported as passed here.

Owner follow-ups: open outbound vacancy/application links in a new tab and add
the existing Telegram avatar to the website header with a suitable later UI
change, without a separate avatar-only release. Defer secure Telegram-to-website
sign-in handoff to the end of the entire agreed project backlog, after all already
planned phases, not immediately after Phase 10.5. No authentication change is
implemented or authorized by this record.

This source publication records already installed/read-back S3 permissions and
release evidence. Changes are limited to infra/release bootstrap/tests and this
runbook. With the verified deployed d72bc33 baseline, component classification
returns no runtime changes: CI still runs, but production preparation should report
NO_RUNTIME_CHANGES and skip deployment. No repeat migration or apply is intended.
