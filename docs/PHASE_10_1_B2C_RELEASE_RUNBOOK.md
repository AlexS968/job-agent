# Phase 10.1-B2c coordinated release and acceptance runbook

**Current authority:** the V44–V46 coordinated-rollout clarification at the end controls
the next checkpoint release. The V41–V43 section and its execution checkpoints remain
the record of that completed backend release. The combined
C1/C2 section below records the previous release and supersedes the original
B2c preparation/activation instructions for release
`7df8331c402ee5866dc6766696627642726df0aa`. The older sections remain dated
historical evidence, not instructions to repeat setup, bootstrap or linking.

## Historical B2c preparation — superseded for the combined C release

Historical status: preparation only. No production migration, role/secret provisioning, Terraform operation, bot call or activation was performed by B2c-3. Phase 9 remains open. B2c-1/2 code checkpoints do not authorize a connection-only pilot. Use placeholders from independently reviewed private deployment evidence, never actual credentials or Telegram user IDs in this repository.

## Historical 1. Freeze and verify the release target

1. Select the reviewed Git revision and record its full commit, immutable container image digest and CI/security evidence. Build/push the release image only with separate authorization. Confirm the image contains all pending migrations through V37 and the reviewed B2b runtime. A local image ID is not a published registry digest.
2. Verify the intended AWS account, `us-east-1`, exact Aurora cluster ARN/database `job_agent`, migrator/admin credential ARNs, existing HTTP API/stage, Terraform state and current deployment flags. Read the production Flyway history and compare it with the release revision before mutation. Stop on any mismatch. Review the current owner account, browser grants and feedback continuity; do not rebuild or overwrite them.
3. Confirm the owner-created `@JobAgtBot` through an independent human source. The token and numeric bot ID are not supplied to this development task. Never paste the token, webhook secret, admission IDs, confirmation code or worker password into argv, logs, chat, plan output or repository files.

## Historical 2. Prepare database, identity and protected configuration

4. Perform one separately approved coordinated image release and apply pending migrations through V37 with the established migrator path. Confirm Flyway success and existing browser/owner access. Apply no historical migration again.
5. Verify the owner bootstrap/account grants and exact namespace through the established protected tools. Prepare the dedicated `job_agent_telegram_worker` role and `job-agent-p10-telegram-worker` credential using `prepare`, or explicit `recover` only after inspecting a safe partial state. The tool refuses inherited PUBLIC access, extra effective rights, unexpected role attributes/memberships, uncertain secret state and pending deletion. It restores only reviewed grants and changes the password only while the secret is confirmed absent. If the secret exists after an uncertain creation result, supply its exact ARN for `verify`; do not rotate or overwrite it automatically. Record the role/secret ARN for Terraform without recording the secret value.
6. Through the protected B2c-2 tool, create the fixed SSM Standard SecureString token and webhook secret without overwrite. Verify `getMe` shows `is_bot=true`, the independently verified canonical numeric bot ID and username `JobAgtBot`. Pin that numeric ID in private reviewed configuration. An existing mismatched value stops; rotation/deletion needs a separate owner decision.
7. Independently obtain and verify intended numeric owner/tester user IDs. Create or explicitly update the nonempty admission list **before sending any link**, and run read-only admission verification. Include active connected users even with expired grants and still-valid expected pending users. Missing IDs fail; extra IDs are a warning for manual review. Ingress may retain its previous list for up to 60 seconds. Admission is deny-only; PostgreSQL remains the authority for access and revocation. The independent confirmation code proves possession of a claimed user identity.

## Historical 3. Review infrastructure and activate transport

8. With separate authorization, run provider initialization/validation and a fresh Terraform plan against the reviewed account/state. Both flags default `false`. The proposed single coordinated apply sets `enable_telegram_resources=true` and `enable_telegram_transport=true` only after the prerequisites above. Review the bot ID and dedicated worker secret ARN; ensure no secret values appear in state, plan or outputs. Confirm archive contents, exact IAM scopes, FIFO source/DLQ parameters, disabled-to-enabled mapping transition, route/invoke permission, log retention and three alarms. The existing API stage must change only by the conditional Telegram route throttle: default website rate 2/burst 10 stays intact; Telegram route rate 2/burst 5. A saved plan becomes stale if state/configuration changes. No apply is authorized by this document or development task. If evidence requires two applies, obtain a revised owner decision before executing either.
9. After a separately approved apply, verify the prospective webhook URL, exact API ID and active route. Run protected probes before registration: wrong secret returns 403; stored secret with a valid unsupported event returns an empty 200 and creates no queued command. Probes verify endpoint authentication, not Telegram's stored webhook secret or end-to-end delivery.
10. Register the webhook last through the protected tool with `allowed_updates=["message"]`, `max_connections=2`, `drop_pending_updates=false` and the stored secret. Read back URL, update types and connection count. **Matching `getWebhookInfo` after both uncertain `setWebhook` attempts does not prove that the secret was registered**: Telegram does not return it. If needed, repeat identical registration through the protected tool. Do not mark activation accepted until an actual Telegram update passes ingress and produces the expected result.

## Historical 4. Controlled acceptance observations

Record exact UTC timestamps, request/update identities only in protected evidence, observed outcomes and the final published image/plan identity. Do not copy secret-bearing payloads into reports.

| Check | Expected observation and failure handling |
| --- | --- |
| Owner link | Admission configured first; link capture only from the expected private user/chat, independent confirmation succeeds, then `/status` reports active. A link alone grants no access. |
| Temporary tester | Separate account/namespace, current grants and profile isolation. Expiry or revocation removes authorization without changing owner browser access or historical feedback. |
| Duplicate update | One committed receipt/capture and no repeated code or ordinary reply. Investigate receipt state before any manual retry. |
| Lost or uncertain code | Never resend blindly. Cancel the link and issue a new one; a confirmed receipt cannot reveal the code. |
| Cold Aurora resume | Measure actual elapsed time and SQS receive count against the 30-second deferral and `maxReceiveCount=6`. These are unmeasured now; repeated cold resumes may reach the DLQ. |
| DLQ/redrive | Inspect retained receipt and immutable message date before redrive. FIFO enqueue time resets on movement, but database deduplication and age limits remain. Redrive cannot recover a lost code. |
| No code within two minutes | Inspect constant diagnostics, queue/receipt/link state and delivery uncertainty. If code delivery is lost or uncertain, cancel and reissue; do not rotate or replay the code. |
| Alarms | Inspect three console-only alarms during acceptance and daily during beta: DLQ visible, source age and API-stage 5xx. API 5xx includes website routes; source age and Lambda Errors do not cover every handled worker failure. No SNS notification exists. |

The B2b ingress and worker must be observed with a real incoming update before claiming activation. Record provider responses and exact failure points privately without raw bodies, headers, IDs, secrets, tokens or codes in public artifacts. Test account use and Telegram messages require their own owner-controlled acceptance authorization.

## Historical 5. Stop, recover and retain evidence

First call `deleteWebhook(drop_pending_updates=false)` through the protected tool to stop new delivery. Queued work may continue. Durable shutdown requires a fresh reviewed Terraform plan/apply setting `enable_telegram_transport=false`: this removes the route/invoke permission and disables the mapping while retaining queues, logs, alarms, parameters, identities, feedback and receipts. Emergency manual mapping disable creates drift; reconcile it before a later apply. `enable_telegram_resources=false` destroys infrastructure and retained queue/log data and is **not** routine shutdown.

Keep the browser path available during recovery. Investigate DLQ and receipt state without replaying code-bearing messages. Receipt rows currently have indefinite retention; erasure/cleanup remains a future reviewed policy, not a B2c task. Do not claim a fixed Aurora or Telegram spending cap from throttles or alarms. These are console-only signals and best-effort rate limits. Historical unresolved bugs and Phase 9 closure remain separate decisions.

## Historical owner connection by Start (V38) — 2026-12-03

> Dated checkpoint, not current instructions. Its uncommitted/unreviewed labels
> describe that historical moment. V38 is part of the merged release base and was
> reported applied. Existing owner connection is reused, not repeated.

- Owner decision: replace manual out-of-band code transfer with the personal link plus Telegram Start. The previous `protect_content` code message could not be copied, and the abandoned CAPTURED link was cancelled (state CANCELLED).
- Change: `V38__telegram_owner_start_connect.sql` (uncommitted when recorded; base `1bd842f`). For `OWNER_CONNECT` links only, `telegram_process_update` captures and confirms in the same transaction; any failure raises and rolls both back. The reply is the existing `STATUS_ACTIVE` / `STATUS_GRANTS_EXPIRED` copy. `TESTER_CONNECT` keeps the code flow. The receipt shape constraint and `telegram_claim_reply` were extended accordingly. No Lambda, Terraform or V34-V37 change.
- Trust tradeoff: the one-time, 15-minute operator-issued link plus the exact expected Telegram user, private chat and pinned bot replaces the separate code. The link alone no longer suffices for any other Telegram user, but whoever controls the owner's Telegram account and sees the link can complete the connection without a second channel.
- Deployment: image `212857059160.dkr.ecr.us-east-1.amazonaws.com/job-agent-p5a@sha256:31aca37790af5107e934341810f50e43dd9b683c19b10fbfc901d9ec54448aba` (tag `owner-start-v38-1bd842f`), used only by migration task definition `job-agent-p5a-migrate:22`; one task ran with exit 0 and Flyway shows V38 success=true. Revision 22 differs from 21 only by image. The running service and Lambdas stay on the earlier accepted image. This new image was NOT scanned and is outside the 2026-12-03 artifact-specific risk acceptance.
- Verification: local Postgres 17.11, V1-V38 applied; wrong user silent, replay/reuse safe, tester code flow unchanged (manual script, no automated regression test added). Production: owner Telegram identity ACTIVE, new link CONFIRMED, Start reply receipt SENT. The owner later reported (not independently verified) that `/status` returned the connected/active reply and that website login and the vacancy list work.
- Limits: no push/PR; V38 not yet committed or reviewed; grant-expired and suspended-account branches were not exercised; the owner link-issue script (`link_owner_start.py`) lives only in the temporary release directory.

## AUTHORITATIVE — combined C1/C2 release, 2026-12-04

This section controls the next release and overrides conflicting historical text
above (through-V37 migration, message-only webhook, initial provisioning, owner
code transfer and linking). The owner reports integration review **READY TO PREPARE
RELEASE**. This task performs documentation/preparation only; it does not rerun an
audit, tests, build, scan, cloud operation or deployment.

Release source: `7df8331c402ee5866dc6766696627642726df0aa`.
The artifact includes V39 (browsing) and V40 (decisions). V34–V38 were already
reported applied; verify actual current Flyway history before any migration.
Never repair history, edit an applied migration or rerun bootstrap/linking.
The existing worker role/secret, SSM values, identities and admission are reused.

The checklist below consolidates the merged C1/C2 acceptance/forward-recovery
contracts and this owner brief. The full separate integration-review report was
not present in the inspected repository; no additional review findings are invented.

### Authorization blocks, counts and policy

| Block | Proposed operations | Boundary |
| --- | --- | --- |
| A | Required exact-revision CI read-back; one linux/amd64 image build; V39/V40 JAR-content verification; one immutable ECR push and digest verification | No migration or infrastructure change |
| B | Read-only target/Flyway/backend/PITR prerequisites; one image-only migration task-definition registration; one migrator task; Flyway read-back; worker upgrade then verify | EXECUTE grants only; no role/password/secret/bootstrap/linking recreation |
| C-plan | Locked-provider init/validate and one fresh saved plan against the existing backend | Review actual changes before approving apply |
| C-apply/configure | One apply of that exact saved plan; protected probe, register/read-back, configure-commands | Requires approval after the actual plan is reviewed |
| D | Owner-operated real acceptance and BotFather avatar installation | No token/code/ID transfer to an agent |

Totals: **1 release-image build, 1 ECR push, 1 migration task execution, 1 fresh
Terraform plan, 1 apply**. There is one manual migration-definition registration;
Terraform may also register image replacements of existing ECS families, including
the migrator. Registration alone never authorizes or launches a task. Exact
Terraform replacement/update counts are known only after the saved plan. There
are **0 new standing resources, 0 snapshots, 0 routine scans, 0 remediation cycles**
in this proposal. Init/validate and read-only monitoring are not additional plans.
A failed/partial operation stops its block; do not rebuild, repush, replan or reapply
blindly. No individual command needs a new business approval inside an approved block.

Friday release follows the recorded Monday maintenance policy; the next window is
2026-12-07 (Europe/Berlin). No routine new Scout scan or dependency/base-image fix
cycle is added. Existing mandatory CI gates remain required. Prior artifact-specific
acceptance (including the old 38 MEDIUM/9 LOW report) **does not accept this new image**.
The new artifact is explicitly unscanned by this release proposal; publishing it
under the maintenance policy is part of block A approval, not inheritance of old
findings or an assertion of no vulnerabilities. The existing Dockerfile may resolve
new package versions during its ordinary build; do not edit it or rebuild to chase
routine findings. Stop outside the maintenance window only for concrete new evidence
of a serious applicable threat, not finding counts alone.

No new paid service, snapshot, provider or tool installation is proposed. A uses
normal build-network traffic (pinned base-image registry, configured Ubuntu APT and
Maven repositories), GitHub CI metadata and existing ECR authentication/upload.
B uses STS, one existing S3 state object, RDS metadata/Data API, ECS and worker-secret
metadata through existing tools. Data API may wake Aurora; one short Fargate task
and existing storage/API usage incur normal activity-dependent costs. C uses the
existing backend/provider APIs and protected Telegram/endpoint calls only after
approval. Do not output credentials, full task definitions, Lambda environments,
private user IDs, token-bearing URLs, raw provider bodies or full plans.

### Common execution context — prepare after block A approval

Commands below are intended for one Bash session (`set -euo pipefail`, no tracing).
All generated evidence is private and outside Git. Existing private files are read
only; never overwrite them. An existing C-release directory means resume from its
checkpoint, not repeat the initialization/build/launch commands.

```bash
set -euo pipefail
set +x
umask 077
export REV=7df8331c402ee5866dc6766696627642726df0aa
export RELEASE=/private/tmp/job-agent-c1c2-release-7df8331
export OLD=/private/tmp/job-agent-b2-release.8GGjzA
export SOURCE="$RELEASE/source"
export PY=/Users/alex/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3.12
export SDK=/private/tmp/job-agent-9c-session-deps-2
export TAG="release-c1c2-$REV"
export REGISTRY=212857059160.dkr.ecr.us-east-1.amazonaws.com
export REPOSITORY="$REGISTRY/job-agent-p5a"
export LOCAL_IMAGE="job-agent:$TAG"
export AWS_PROFILE=job-agent AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1
export AWS_PAGER="" AWS_DEFAULT_OUTPUT=json AWS_CLI_AUTO_PROMPT=off
test ! -e "$RELEASE"
mkdir -m 700 "$RELEASE"
mkdir "$SOURCE"
git -C /private/tmp/job-agent-phase10-1a-account-foundation archive "$REV" | tar -xf - -C "$SOURCE"
export PYTHONPATH="$SDK:$SOURCE/infra/page:$SOURCE/infra/telegram"
CONTEXT_EXPORTS=$("$PY" - <<'PY'
import json,shlex
from pathlib import Path
d=json.loads((Path.home()/'JobAgent-private/telegram-connection-identifiers.json').read_text())
assert d['aws_account']=='212857059160' and d['aws_region']=='us-east-1'
assert d['aws_profile']=='job-agent' and d['database']=='job_agent' and d['bot_username']=='JobAgtBot'
m={'CLUSTER':d['cluster_arn'],'MIGRATOR':d['migrator_secret_arn'],
 'TELEGRAM_EXPECTED_ACCOUNT_ID':d['aws_account'],'TELEGRAM_CLUSTER_ARN':d['cluster_arn'],
 'TELEGRAM_ADMIN_SECRET_ARN':d['admin_secret_arn'],'TELEGRAM_MIGRATOR_SECRET_ARN':d['migrator_secret_arn'],
 'TELEGRAM_WORKER_SECRET_ARN':d['worker_secret_arn'],'TELEGRAM_BOT_ID':str(d['bot_id']),
 'PAGE_EXPECTED_ACCOUNT_ID':d['aws_account'],'PAGE_CLUSTER_ARN':d['cluster_arn'],
 'PAGE_MIGRATOR_SECRET_ARN':d['migrator_secret_arn'],'TELEGRAM_API_ID':d['api_id'],
 'TELEGRAM_WEBHOOK_URL':d['api_endpoint'].rstrip('/')+'/telegram/webhook'}
assert m['CLUSTER']=='arn:aws:rds:us-east-1:212857059160:cluster:job-agent-p5a-db'
for k in ('MIGRATOR','TELEGRAM_ADMIN_SECRET_ARN','TELEGRAM_WORKER_SECRET_ARN'):
 assert m[k].startswith('arn:aws:secretsmanager:us-east-1:212857059160:secret:')
for k,v in m.items(): print('export '+k+'='+shlex.quote(str(v)))
PY
)
eval "$CONTEXT_EXPORTS"
unset CONTEXT_EXPORTS
```

This never exports owner sub/Telegram user ID or any secret value. If stored endpoint,
bot/worker identity, backend metadata or a required artifact is missing/ambiguous,
stop with that specific gap. Do not ask the owner to rediscover known identifiers.

### A — CI, one image and immutable publication

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = 212857059160
gh api "repos/AlexS968/job-agent/actions/workflows/ci.yml/runs?head_sha=$REV&event=push&per_page=100" > "$RELEASE/ci-runs.json"
RUN_ID=$("$PY" - <<'PY'
import json,os
from pathlib import Path
runs=[x for x in json.loads((Path(os.environ['RELEASE'])/'ci-runs.json').read_text())['workflow_runs'] if x['head_sha']==os.environ['REV']]
assert runs, 'Exact-revision CI evidence unavailable'
r=max(runs,key=lambda x:x['id'])
assert r['status']=='completed' and r['conclusion']=='success', 'Latest exact-revision CI is not successful'
print(r['id'])
PY
)
gh api "repos/AlexS968/job-agent/actions/runs/$RUN_ID/jobs?per_page=100" > "$RELEASE/ci-jobs.json"
"$PY" - <<'PY'
import json,os
from pathlib import Path
d=json.loads((Path(os.environ['RELEASE'])/'ci-jobs.json').read_text())
assert d['total_count']==len(d['jobs']), 'Incomplete CI job evidence'
jobs={j['name']:j for j in d['jobs']}
for name in ('Build and test','Terraform validate','Sonar Quality Gate'):
 assert name in jobs and jobs[name]['status']=='completed' and jobs[name]['conclusion']=='success', name+' unavailable/failed'
PY
aws ecr describe-repositories --repository-names job-agent-p5a --query 'repositories[0].{mutability:imageTagMutability,exclusions:imageTagMutabilityExclusionFilters}' > "$RELEASE/ecr-policy.json"
aws ecr batch-get-image --repository-name job-agent-p5a --image-ids "imageTag=$TAG" --query '{images:images[].imageId,failures:failures[].failureCode}' > "$RELEASE/ecr-tag-before.json"
docker image ls --quiet --filter "reference=$LOCAL_IMAGE" > "$RELEASE/local-tag-before.txt"
"$PY" - <<'PY'
import json,os
from pathlib import Path
p=Path(os.environ['RELEASE']); policy=json.loads((p/'ecr-policy.json').read_text()); tag=json.loads((p/'ecr-tag-before.json').read_text())
assert policy['mutability']=='IMMUTABLE' and not policy.get('exclusions'), 'ECR immutable boundary differs'
assert tag['images']==[] and tag['failures']==['ImageNotFound'], 'Release tag is not confirmed absent'
assert not (p/'local-tag-before.txt').read_text().strip(), 'Local release tag already exists; preserve/resume it'
PY
docker buildx build --platform linux/amd64 --file "$SOURCE/Dockerfile" --tag "$LOCAL_IMAGE" --load "$SOURCE" > "$RELEASE/build.log" 2>&1
docker image inspect --format '{{.Id}}' "$LOCAL_IMAGE" > "$RELEASE/image-id.txt"
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$LOCAL_IMAGE")" = linux/amd64
docker image inspect --format '{{.Size}}' "$LOCAL_IMAGE" > "$RELEASE/image-size-bytes.txt"
CID=$(docker create "$LOCAL_IMAGE")
trap 'docker rm "$CID" >/dev/null 2>&1 || true' EXIT
docker cp "$CID:/opt/job-agent/app.jar" "$RELEASE/app.jar"
"$PY" - <<'PY'
import zipfile,hashlib,json,os
from pathlib import Path
p=Path(os.environ['RELEASE']); src=Path(os.environ['SOURCE']); result={}
with zipfile.ZipFile(p/'app.jar') as z:
 for version in (39,40):
  source=list((src/'src/main/resources/db/migration').glob(f'V{version}__*.sql'))
  assert len(source)==1
  name='BOOT-INF/classes/db/migration/'+source[0].name
  assert z.read(name)==source[0].read_bytes(), 'Migration content mismatch'
  result[source[0].name]=hashlib.sha256(z.read(name)).hexdigest()
(p/'migration-content.json').write_text(json.dumps(result,indent=2))
PY
docker rm "$CID" >/dev/null
trap - EXIT
test "$(docker image inspect --format '{{.Id}}' "$LOCAL_IMAGE")" = "$(cat "$RELEASE/image-id.txt")"
aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY" > "$RELEASE/ecr-login.log" 2>&1
docker tag "$LOCAL_IMAGE" "$REPOSITORY:$TAG"
date -u +%FT%TZ > "$RELEASE/push-started.txt"
docker push "$REPOSITORY:$TAG" > "$RELEASE/push.log" 2>&1
aws ecr batch-get-image --repository-name job-agent-p5a --image-ids "imageTag=$TAG" --query 'images[0].{id:imageId,manifest:imageManifest}' > "$RELEASE/published-image.json"
docker image inspect --format '{{json .RepoDigests}}' "$LOCAL_IMAGE" > "$RELEASE/repo-digests.json"
"$PY" - <<'PY'
import json,os,re
from pathlib import Path
p=Path(os.environ['RELEASE']); remote=json.loads((p/'published-image.json').read_text()); manifest=json.loads(remote['manifest'])
image=(p/'image-id.txt').read_text().strip(); digest=remote['id']['imageDigest']
assert manifest.get('config',{}).get('digest')==image, 'Published image config differs/unsupported manifest'
assert os.environ['REPOSITORY']+'@'+digest in json.loads((p/'repo-digests.json').read_text()), 'RepoDigest mismatch'
assert re.search(r'digest:\s*'+re.escape(digest), (p/'push.log').read_text()), 'Push digest unavailable/mismatched'
(p/'ecr-digest.txt').write_text(digest+'\n')
(p/'release-evidence.json').write_text(json.dumps({'revision':os.environ['REV'],'image_id':image,'registry_digest':digest,
 'build_count':1,'push_count':1,'scan_count':0,'scan_status':'not scanned under Friday/Monday owner policy; prior artifact acceptance not inherited'},indent=2))
PY
```

Stop on missing/pending/failed CI, access denial, account/tag/immutability mismatch,
failed build/content check or publication mismatch. Never install a scanner or start
remediation. If push is uncertain, first repeat only the ECR read-back and inspect
that same image/digest; do not rebuild, overwrite the tag or initiate a second push
without resolving whether publication already completed. Preserve image and logs.

### B — actual prerequisites, backup, one migrator, upgrade/verify

The existing Terraform configuration requests one-day backup retention and deletion
protection. This is not live proof. The first read-only commands below capture actual
Flyway state and PITR range **before any migration write**. The proposed readiness
gate is retention >=1 day, a valid restorable range and latest-restorable lag <=15
minutes after the Data API read has resumed Aurora. This is a conservative execution
stop threshold for this block, not a measured RPO or restore guarantee. If it fails,
stop and report the actual range/lag; do not create a paid snapshot, change retention,
force a restore or silently relax the threshold. No restore drill is included.

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = 212857059160
DIGEST=$(cat "$RELEASE/ecr-digest.txt")
export DIGEST
aws rds-data execute-statement --resource-arn "$CLUSTER" --secret-arn "$MIGRATOR" --database job_agent --sql "SELECT current_user,current_database(),version,success FROM public.flyway_schema_history WHERE version IS NOT NULL ORDER BY installed_rank" --query records > "$RELEASE/flyway-before.json"
aws rds describe-db-clusters --db-cluster-identifier "$CLUSTER" --query 'DBClusters[0].{arn:DBClusterArn,status:Status,http:HttpEndpointEnabled,retention:BackupRetentionPeriod,earliest:EarliestRestorableTime,latest:LatestRestorableTime}' > "$RELEASE/pitr-before.json"
"$PY" - <<'PY'
import json,os
from pathlib import Path
from datetime import datetime,timezone
p=Path(os.environ['RELEASE']); rows=json.loads((p/'flyway-before.json').read_text()); b=json.loads((p/'pitr-before.json').read_text())
assert rows and all(r[0].get('stringValue')=='job_agent_migrator' and r[1].get('stringValue')=='job_agent' and r[3].get('booleanValue') is True for r in rows), 'Flyway/credential/database mismatch'
v={r[2]['stringValue'] for r in rows}
assert {'34','35','36','37','38'}<=v and not {'39','40'}&v and max(map(int,v))==38, 'Unexpected actual schema; resolve checkpoint before launch'
assert b['arn']==os.environ['CLUSTER'] and b['status']=='available' and b['http'] is True and b['retention']>=1, 'Backup/target prerequisite unavailable'
start=datetime.fromisoformat(b['earliest'].replace('Z','+00:00')); end=datetime.fromisoformat(b['latest'].replace('Z','+00:00'))
assert start<=end and 0<=(datetime.now(timezone.utc)-end).total_seconds()<=900, 'PITR coverage/lag requires explicit resolution'
PY
# Read the existing backend identity, not credentials, from the prior initialized deployment.
"$PY" - <<'PY'
import json,os,shlex
from pathlib import Path
p=Path(os.environ['RELEASE']); d=json.loads((Path(os.environ['OLD'])/'terraform/data/terraform.tfstate').read_text())['backend']
assert d['type']=='s3'
c=d['config']; allowed=('bucket','key','region','encrypt','use_lockfile','dynamodb_table','kms_key_id')
safe={k:c[k] for k in allowed if c.get(k) is not None}; safe['allowed_account_ids']=['212857059160']
(p/'backend.json').write_text(json.dumps(safe,indent=2))
(p/'state-location.env').write_text('export TF_BUCKET='+shlex.quote(c['bucket'])+'\nexport TF_KEY='+shlex.quote(c['key'])+'\n')
PY
source "$RELEASE/state-location.env"
aws s3api get-object --bucket "$TF_BUCKET" --key "$TF_KEY" "$RELEASE/state-before.json" --query '{VersionId:VersionId}' > "$RELEASE/state-object.json"
aws ecs describe-task-definition --task-definition job-agent-p5a-migrate --query taskDefinition > "$RELEASE/current-migration-source.json"
"$PY" - <<'PY'
import json,os
from pathlib import Path
p=Path(os.environ['RELEASE']); old=Path(os.environ['OLD']); live=json.loads((p/'current-migration-source.json').read_text()); prior=json.loads((old/'migration/source-task.json').read_text()); prior=prior.get('taskDefinition',prior)
fields=('family','taskRoleArn','executionRoleArn','networkMode','containerDefinitions','volumes','placementConstraints','requiresCompatibilities','cpu','memory','pidMode','ipcMode','proxyConfiguration','inferenceAccelerators','ephemeralStorage','runtimePlatform','enableFaultInjection')
def request(d):return {k:d[k] for k in fields if k in d}
def without_image(d):
 d=json.loads(json.dumps(request(d)))
 assert len(d['containerDefinitions'])==1 and d['containerDefinitions'][0]['name']=='job-agent'
 d['containerDefinitions'][0]['image']='IMAGE_ONLY'; return d
assert live['taskDefinitionArn'].startswith('arn:aws:ecs:us-east-1:212857059160:task-definition/job-agent-p5a-migrate:')
assert live['family']=='job-agent-p5a-migrate' and without_image(live)==without_image(prior), 'Current migration definition differs beyond image; do not guess'
d=request(live); d['containerDefinitions'][0]['image']=os.environ['REPOSITORY']+'@'+os.environ['DIGEST']
(p/'register-migration.json').write_text(json.dumps(d,indent=2))
state=json.loads((p/'state-before.json').read_text())['outputs']; oldnet=json.loads((old/'migration/network.json').read_text())
net={'awsvpcConfiguration':{'subnets':state['task_subnet_ids']['value'],'securityGroups':[state['task_security_group_id']['value']],'assignPublicIp':'ENABLED'}}
def canonical_network(value):
 c=value['awsvpcConfiguration']; return (sorted(c['subnets']),sorted(c['securityGroups']),c['assignPublicIp'])
assert canonical_network(net)==canonical_network(oldnet), 'Existing launch network differs; stop instead of changing it'
(p/'network.json').write_text(json.dumps(net))
(p/'ecs-cluster.txt').write_text(state['ecs_cluster_name']['value']+'\n')
PY
aws ecs register-task-definition --cli-input-json "file://$RELEASE/register-migration.json" --query taskDefinition.taskDefinitionArn --output text > "$RELEASE/migration-definition-arn.txt"
aws ecs describe-task-definition --task-definition "$(cat "$RELEASE/migration-definition-arn.txt")" --query taskDefinition > "$RELEASE/registered-migration.json"
"$PY" - <<'PY'
import json,os
from pathlib import Path
p=Path(os.environ['RELEASE']); requested=json.loads((p/'register-migration.json').read_text()); actual=json.loads((p/'registered-migration.json').read_text())
assert all(actual.get(k)==v for k,v in requested.items()), 'Registered definition differs'
PY
test ! -e "$RELEASE/migration-launch-intent.json"
printf '{"clientToken":"c1c2-%s-migrate","count":1}\n' "$REV" > "$RELEASE/migration-launch-intent.json"
aws ecs run-task --cluster "$(cat "$RELEASE/ecs-cluster.txt")" --task-definition "$(cat "$RELEASE/migration-definition-arn.txt")" --launch-type FARGATE --count 1 --client-token "c1c2-$REV-migrate" --started-by c1c2-7df8331-migrate --network-configuration "file://$RELEASE/network.json" --query '{failures:failures[].reason,tasks:tasks[].taskArn}' > "$RELEASE/migration-run.json"
"$PY" - <<'PY'
import json,os
from pathlib import Path
p=Path(os.environ['RELEASE']); d=json.loads((p/'migration-run.json').read_text())
assert not d['failures'] and len(d['tasks'])==1, 'Migration launch rejected/uncertain'
(p/'migration-task-arn.txt').write_text(d['tasks'][0]+'\n')
PY
while true; do
  aws ecs describe-tasks --cluster "$(cat "$RELEASE/ecs-cluster.txt")" --tasks "$(cat "$RELEASE/migration-task-arn.txt")" --query 'tasks[0].{task:taskArn,definition:taskDefinitionArn,status:lastStatus,containers:containers[].{name:name,image:image,digest:imageDigest,exit:exitCode},stopCode:stopCode}' > "$RELEASE/migration-status.json"
  jq -e '.task != null and .definition != null and (.status | type == "string")' "$RELEASE/migration-status.json" >/dev/null
  test "$(jq -r '.status' "$RELEASE/migration-status.json")" != STOPPED || break
  sleep 10
done
"$PY" - <<'PY'
import json,os
from pathlib import Path
p=Path(os.environ['RELEASE']); d=json.loads((p/'migration-status.json').read_text()); c=[x for x in d['containers'] if x['name']=='job-agent']
assert d['definition']==(p/'migration-definition-arn.txt').read_text().strip() and len(c)==1
assert c[0]['digest']==os.environ['DIGEST'] and c[0]['exit']==0, 'Migrator image/exit mismatch'
PY
aws rds-data execute-statement --resource-arn "$CLUSTER" --secret-arn "$MIGRATOR" --database job_agent --sql "SELECT version,success FROM public.flyway_schema_history WHERE version IN ('39','40') ORDER BY version::integer" --query records > "$RELEASE/flyway-after.json"
"$PY" - <<'PY'
import json,os
from pathlib import Path
rows=json.loads((Path(os.environ['RELEASE'])/'flyway-after.json').read_text())
assert [(r[0].get('stringValue'),r[1].get('booleanValue')) for r in rows]==[('39',True),('40',True)], 'V39/V40 not confirmed successful'
PY
"$PY" "$SOURCE/infra/page/prepare_telegram_worker.py" upgrade > "$RELEASE/worker-upgrade.log" 2>&1
"$PY" "$SOURCE/infra/page/prepare_telegram_worker.py" verify > "$RELEASE/worker-verify.log" 2>&1
```

No current migration revision number is assumed. The AWS-described latest active
family definition is compared to the previously verified definition, then cloned
with image as the sole substantive change. The existing launcher is not used
blindly: it takes its definition from Terraform output and requests stop on timeout;
this release instead pins the newly registered digest and monitors the same task.
On polling timeout/interruption continue describe-tasks for the recorded ARN. On an
uncertain launch, resolve the saved intent/client token/startedBy evidence first;
never create a new token/task. Partial Flyway success or nonzero exit stops B before
upgrade/runtime activation. Keep history and fix forward only through an agreed
correction; do not edit V39/V40, run Flyway repair or restore a snapshot automatically.

### C-plan — one fresh saved plan, existing backend and pinned providers

Reuse the prior private variable file, replacing only image_digest and retaining
all current flags/settings, including enable_account_foundation=false and both
Telegram flags=true. The actual plan is the final check against stale private
configuration or cloud drift; do not silently fix dates, defaults, schedules or
website flags. No new resource is expected. Existing ECS image replacements and
Telegram ingress/worker archive updates are expected. Source files come exclusively
from the release revision, not the documentation worktree or unrelated local edits.

The existing session ZIP has the same source hash as the saved deployed-state and
its tracked sources did not change between the prior release and this revision.
Recheck its hash against the freshly read state below, then reuse it. Do not install
Linux wheels or rebuild this unchanged Lambda package. If any expected artifact or
cached provider is missing/mismatched, stop; no install or dependency update is
implicitly authorized.

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = 212857059160
mkdir -m 700 "$RELEASE/tfdata"
export TF_DATA_DIR="$RELEASE/tfdata"
"$PY" - <<'PY'
import json,os,base64,hashlib,shutil
from pathlib import Path
p=Path(os.environ['RELEASE']); old=Path(os.environ['OLD']); src=Path(os.environ['SOURCE'])
d=json.loads((old/'terraform/release.tfvars.json').read_text()); identity=json.loads((Path.home()/'JobAgent-private/telegram-connection-identifiers.json').read_text())
connection=json.loads((old/'connection.auto.tfvars.json').read_text())
assert d['enable_account_foundation'] is False and d['enable_telegram_resources'] is True and d['enable_telegram_transport'] is True
assert str(connection['telegram_bot_id'])==str(identity['bot_id']) and connection['telegram_worker_secret_arn']==identity['worker_secret_arn']
d['image_digest']=(p/'ecr-digest.txt').read_text().strip()
assert str(d['telegram_bot_id'])==str(identity['bot_id']) and d['telegram_worker_secret_arn']==identity['worker_secret_arn']
(p/'release.tfvars.json').write_text(json.dumps(d,indent=2))
state=json.loads((p/'state-before.json').read_text()); resource=[x for x in state['resources'] if x['type']=='aws_lambda_function' and x['name']=='page_session']
assert len(resource)==1 and len(resource[0]['instances'])==1
package=Path('/private/tmp/job-agent-phase10-1a-account-foundation/infra/page/session/.session.zip')
assert base64.b64encode(hashlib.sha256(package.read_bytes()).digest()).decode()==resource[0]['instances'][0]['attributes']['source_code_hash'], 'Session ZIP differs from deployed-state evidence'
shutil.copyfile(package,src/'infra/page/session/.session.zip')
assert (old/'terraform/data/providers').is_dir(), 'Pinned local provider cache is unavailable'
PY
# Existing credential_session convention keeps CLI credentials in memory, never logs/files.
tf() {
  "$PY" - "$@" <<'PY'
import os,sys,subprocess
import prepare_reader
session=prepare_reader.credential_session(); c=session.get_credentials().get_frozen_credentials()
env=os.environ.copy(); env.update(AWS_ACCESS_KEY_ID=c.access_key,AWS_SECRET_ACCESS_KEY=c.secret_key,AWS_SESSION_TOKEN=c.token)
raise SystemExit(subprocess.run(['terraform',*sys.argv[1:]],env=env).returncode)
PY
}
tf -chdir="$SOURCE/infra/terraform" init -input=false -lockfile=readonly -backend-config="$RELEASE/backend.json" -plugin-dir="$OLD/terraform/data/providers" > "$RELEASE/terraform-init.log" 2>&1
tf -chdir="$SOURCE/infra/terraform" validate > "$RELEASE/terraform-validate.log" 2>&1
set +e
tf -chdir="$SOURCE/infra/terraform" plan -input=false -detailed-exitcode -var-file="$RELEASE/release.tfvars.json" -out="$RELEASE/c1c2.tfplan" > "$RELEASE/terraform-plan.log" 2>&1
PLAN_EXIT=$?
set -e
test "$PLAN_EXIT" -eq 2
tf -chdir="$SOURCE/infra/terraform" show -json "$RELEASE/c1c2.tfplan" > "$RELEASE/plan.json"
shasum -a 256 "$RELEASE/c1c2.tfplan" > "$RELEASE/plan.sha256"
"$PY" - <<'PY'
import json,os
from pathlib import Path
p=Path(os.environ['RELEASE']); d=json.loads((p/'plan.json').read_text()); assert not d.get('errored',False)
changes=[x for x in d.get('resource_changes',[]) if x.get('mode')=='managed' and x['change']['actions']!=['no-op']]
for x in changes:
 actions=x['change']['actions']
 if 'delete' in actions or 'create' in actions:
  assert x['type']=='aws_ecs_task_definition' and set(actions)=={'delete','create'}, 'Unexpected managed create/delete; stop for review'
summary=[{'address':x['address'],'actions':x['change']['actions']} for x in changes]
(p/'plan-summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
PY
```

**Stop here for actual saved-plan review and one apply approval.** Review the private
full plan without exporting its sensitive values. Confirm source/digest, expected ECS
families and Telegram archives, exact existing IAM boundary, no RDS/backup/SSM/secret,
queue/data destruction, website authentication/session/default-throttle changes,
account-foundation toggle, new standing resources or schedule/provider-budget changes.
Record actual replacement/update counts and the saved-plan SHA-256. If unrelated
Lambda ZIP metadata changes appear, verify their entries against release source and
existing package evidence before disposition; do not silently call them reviewed.
Missing/failed plan or a changed state/configuration stops the block. No second plan
or apply follows automatically. Do not reuse the previous B2 saved plan.

### C-apply/configure — only after saved-plan approval

Use the same session/context and the same recorded saved plan. A change to plan,
configuration or state means stop for a new explicit disposition, not automatic
replanning. No new build, migration, bootstrap or linking runs in this block.

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = 212857059160
shasum -a 256 -c "$RELEASE/plan.sha256"
tf -chdir="$SOURCE/infra/terraform" apply -input=false "$RELEASE/c1c2.tfplan" > "$RELEASE/terraform-apply.log" 2>&1
aws apigatewayv2 get-routes --api-id "$TELEGRAM_API_ID" --query "Items[?RouteKey=='POST /telegram/webhook'].{key:RouteKey,auth:AuthorizationType,target:Target}" > "$RELEASE/route-after.json"
aws lambda list-event-source-mappings --function-name job-agent-p5a-telegram-worker --query 'EventSourceMappings[].{uuid:UUID,state:State,arn:EventSourceArn}' > "$RELEASE/mapping-after.json"
"$PY" - <<'PY'
import json,os
from pathlib import Path
p=Path(os.environ['RELEASE']); r=json.loads((p/'route-after.json').read_text()); m=json.loads((p/'mapping-after.json').read_text())
assert len(r)==1 and r[0]['key']=='POST /telegram/webhook' and r[0]['auth']=='NONE', 'Webhook route differs'
assert len(m)==1 and m[0]['state']=='Enabled' and m[0]['arn'].startswith('arn:aws:sqs:us-east-1:212857059160:'), 'Queue mapping differs'
PY
"$PY" "$SOURCE/infra/telegram/telegram_operator.py" probe > "$RELEASE/probe.log" 2>&1
"$PY" "$SOURCE/infra/telegram/telegram_operator.py" register > "$RELEASE/webhook-register.log" 2>&1
"$PY" "$SOURCE/infra/telegram/telegram_operator.py" inspect > "$RELEASE/webhook-inspect.log" 2>&1
"$PY" "$SOURCE/infra/telegram/telegram_operator.py" configure-commands > "$RELEASE/commands.log" 2>&1
```

`register` uses allowed_updates=["message","callback_query"], max_connections=2,
drop_pending_updates=false and the existing protected secret; it reads back webhook
configuration. Only after that succeeds run configure-commands and its read-back.
The protected tool validates existing bot identity/getMe and loads the stored token;
there is **no manual token entry or replacement**. Do not print token-bearing request
URLs or secret contents. A failed probe stops before registration. A failed register
or command read-back stops acceptance; inspect current configuration instead of blind
retries. An uncertain apply is partial state: retain evidence, do not destroy/reapply.

**Authentication probes are not callback/decision acceptance.** Wrong-secret 403 and
valid-secret unsupported-event 200 prove only endpoint authentication behavior, with
no queued command. They do not prove Telegram's stored webhook secret (not returned
by getWebhookInfo), callback admission/acknowledgement, working buttons, an actual
feedback commit, website consistency or exactly-once delivery. Only real owner
interaction below can accept the release. Code/schema being merged is not deployment.

### D — owner acceptance and approved avatar

The owner uses the already linked private chat with JobAgtBot and the existing
protected website. No owner/tester creation, token transfer, bootstrap, new link or
confirmation-code round trip is part of this release. Private update/request IDs and
before/after results belong only in the private release directory. No cookie/token
export is requested.

| Acceptance item | Required observation; do not infer it from probes/CI |
| --- | --- |
| Existing connection and web path | /status retains connection status. An ACTIVE linked actor with a current BROWSE grant gets the menu from /start. Existing owner website sign-in/list and historical feedback remain usable. A pending/result menu does not write feedback. |
| Menu/profile/locale | Show vacancies, separate Search profile selector, Help/language and Open website work; EN/DE/RU preference survives navigation independently of DE/AT profile. Only granted profiles appear. |
| Compact/details | Original linked title, full-width posting and Details/Collapse; approved decision rows; safe non-ASCII text, honest unknown/source/date/salary evidence; no previews or protect_content restriction. Details stays on the same vacancy. |
| Browsing boundaries | Next is explicit, normal browsing excludes Not a fit, empty/end screens are bounded. Opening/expanding/advancing does not create feedback or mark reviewed. Live changes do not imply an exact frozen total. |
| Three saves and Cancel | Owner chooses appropriate real decisions on selected stored vacancies. Interested explicitly confirms reason=NULL; other decisions require valid fixed reasons. Cancel writes nothing. Save confirmation appears only after a real commit and does not auto-advance. |
| My decisions/revision | Three filters show latest per-profile decisions. Revision appends history. A saved card stays visible if it leaves its active filter, until explicit Next. The same owner/profile result is visible on the website. |
| Duplicate/repeated/stale actions | Repeated clicks/old-generation buttons cannot add feedback or cross accounts. Observe BUSY/STALE behavior and refresh/recovery without invented success; record unobserved timing branches rather than calling them passed. |
| Failed/unknown save or delivery | Exact request UUID/payload survives preparation; /start displays pending/result without auto-saving, and explicit Retry/Resume does not create a duplicate or blindly resend an uncertain reply. Do not inject a production failure or edit DB/receipts merely to manufacture this observation. If not naturally observed, local concurrency/failure tests remain evidence and this live branch stays explicitly unverified pending an agreed fault scenario. |
| Authorization/isolation | Use an existing separately authorized tester only if available; current BROWSE/DECIDE, expiry/revocation and namespace isolation must not alter owner history/reports. Do not create/relink/revoke an account just to complete this checklist without explicit authorization. Mark unavailable live branches as limits; retain passed PostgreSQL evidence. |
| Operational observation | Observe actual queue/worker/receipt behavior for the owner's bounded interactions, three console alarms and any naturally cold Aurora resume. No forced pause, automatic DLQ redrive, stress loop or new notification service is included. |
| Avatar | Owner opens the final 1024×1024 square asset below, uses BotFather /setuserpic for JobAgtBot, uploads it and checks Telegram's circular crop. Display name remains Job Agent AI. |

Owner-operated avatar source:

```bash
open "$SOURCE/docs/design/telegram-job-agent-ai-avatar.png"
```

The PNG/approved SVG/circular preview are already versioned in the release source;
no regeneration or alternative emblem is requested. Known limits after preparation:
actual Telegram layout/acknowledgement latency, website/Telegram live consistency,
unknown-delivery recovery and live tester branches cannot be claimed from local tests
alone. Record observed versus unobserved branches and obtain explicit owner acceptance
before declaring the combined C release accepted. Phase 9 closure is separate.

### Forward recovery — preserve identities, feedback and pending UUIDs

- Before each write block, read existing progress. A completed push, migration or
  apply is not repeated because a chat/session stopped. Inspect the same artifact,
  client token/task ARN, registry digest, saved plan/state and request identity.
- If A fails, retain the exact image/logs. Uncertain publication is resolved by
  read-back before any write. Do not overwrite an immutable release tag.
- If B fails, do not enable C1/C2 runtime before schema/grant verification. Preserve
  Flyway history, existing browser access, worker secret and owner bindings. No
  Flyway repair/down migration, secret rotation, recover mode or automatic snapshot
  restore is authorized. Snapshot/PITR restore is a separately reviewed destructive
  recovery choice which may lose later transactions, not the routine rollback.
- If C partially fails, preserve Terraform state and the saved plan. No destroy,
  blind apply or automatic second plan. Resolve the specific partial resource state
  forward while keeping the browser path and durable DB history.
- For operational containment, protected shutdown/deleteWebhook uses
  drop_pending_updates=false. This only stops new delivery; queued work can continue.
  Durable transport disable requires a separately approved fresh plan/apply setting
  enable_telegram_transport=false, retaining enable_telegram_resources=true.
  Emergency mapping disable is an explicit incident action and creates drift; it is
  not part of the one-apply release budget or implicitly authorized here.
- Preserve queues, receipts, pending decisions, request UUIDs, identities and feedback.
  Do not purge/redrive uncertain messages, replay old code-bearing updates, erase
  decisions or try to undo append-only feedback automatically. Ordinary recovery is
  /start followed by server-resolved exact-request Retry/Resume as appropriate.
- Forward recovery is bounded by the observed fault. If another image, migration,
  plan/apply, snapshot or permission change is needed, stop and agree that concrete
  changed operation rather than launching a new general audit.

### Preparation evidence and remaining prerequisites

Read-only local preparation verified the exact base and existing private identifier
schema, prior release variables, backend/provider-cache availability and the session
ZIP hash. No private identity or secret value was printed. Current live CI status,
account session, ECR tag availability, current migration revision, actual Flyway/PITR
coverage, actual backend state and saved-plan changes remain **unverified until their
approved blocks run**. Configured backup retention=1 day is not live verification.
The full separate integration review was not supplied locally; this checklist uses
the owner's READY disposition and the merged acceptance/recovery contracts without
commissioning another review. The only check for this documentation correction is
git diff --check; earlier successful suites are not repeated.

### Execution checkpoint — 2026-12-04, A blocked before CI

The owner approved A, B and C-plan together. The first execution stopped at
`aws sts get-caller-identity`: AWS CLI reported that the existing job-agent session
had expired and requires aws login. No CI query, image build/push, migration task,
worker grant/verify or Terraform operation ran. Only the private frozen source and
execution checkpoint were prepared. Counts are zero for every cloud mutation/build.
After human reauthentication resume at the account gate using the existing source
and checkpoint; do not rerun release-directory initialization or request a new
business approval. Private evidence is execution-history.json / execution-A.log in
the C1/C2 release directory. No secret value was read or printed.

### Execution checkpoint — 2026-12-04, A complete; B stopped at PITR gate

After owner reauthentication the existing source/checkpoint was reused, without
reinitialization. Mandatory Build and test, Terraform validate and Sonar Quality
Gate all succeeded for the exact release revision. One linux/amd64 build, matching
V39/V40 JAR-content verification and one immutable ECR push completed.

- Revision: 7df8331c402ee5866dc6766696627642726df0aa.
- Local image ID: sha256:759ddb8ca32c3267dfd5015dce06f800ed81b3d43cef330b16454bb8134fda3c.
- Verified ECR digest: sha256:6d92056902649703ca56ad16619c1928b96edfddfaa454f45b7809868245e7cd.
- Image size: 370409640 bytes. Build count 1; push count 1; routine scan count 0.
- New image was not scanned and does not inherit the previous artifact acceptance.

B's read-only Flyway gate confirmed successful V34–V38 and actual maximum version
38. Actual backup retention is one day; a valid PITR range is present. The latest
restorable timestamp was 2026-12-03T21:37:55.527000+00:00 (earliest:
2026-12-03T08:05:17.084000+00:00), failing the approved <=15-minute freshness gate.
This stale timestamp alone is not a claim that backup is broken or all existing
coverage is absent. Dependent writes stopped. No migration task-definition
registration, migration run, worker upgrade/verify or Terraform plan/apply ran.
No automatic snapshot, backup setting change or relaxed threshold was attempted.

The next proposed correction is a bounded read-only check for the PITR timestamp
advancing after the Data API access; retain the gate and existing publication.
If it does not advance, report the actual range before any different recovery or
backup action. Private execution-history.json / execution-summary.json retain all
attempts. Do not rerun CI/build/push or bootstrap/linking.

### Single PITR refresh and read-only diagnosis — 2026-12-04

One authorized refresh still returned LatestRestorableTime
2026-12-03T21:37:55.527000+00:00, retention one day, cluster available and
instance available/db.serverless, with no pending modification. The gate remains
failed; no repeated PITR polling or wait loop was run. One instance/event/capacity
read was used for diagnosis only. No matching pause/resume events were returned.

Capacity: last entirely zero minute 2026-12-04T18:00:00+00:00; first active
minute in the observed window 2026-12-04T18:01:00+00:00; latest
observed point 2026-12-04T18:05:00+00:00 at 2.0 ACU.

This establishes recent pause/resume behavior, not the cause of the stale PITR
metadata. AWS documents zero-capacity pause and Data API resume behavior, and
normally recent latest-restorable points for active clusters. The exact reason for
this unchanged timestamp remains unknown; old LatestRestorableTime alone does not
establish loss of existing backups. References:
https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html
https://docs.aws.amazon.com/us_en/AmazonRDS/latest/AuroraUserGuide/Aurora.Managing.Backups.html

B writes and C-plan remain stopped. No CI/build/push/scan, migration registration/run,
worker upgrade, snapshot, retention change, apply or Telegram operation was repeated.
The safe continuation is bounded investigation of the stale recovery metadata while
retaining the approved gate. A different owner-directed continuation would be an
explicit exception accepting the currently recorded restore point; if restoration
were later needed, changes after that point would not be covered by that PITR point.
No such exception or additional backup action was inferred or executed.
Private evidence: pitr-once.json, aurora-instance/events/capacity-once.json,
pitr-diagnosis-summary.json and the preserved execution-history.json.


### Final combined C1/C2 execution — 2026-12-04

The owner explicitly authorized the complete production block and removed the
PITR freshness gate, accepting the absence of a confirmed restore point after
2026-12-03 21:37:55 UTC. This supersedes the earlier blocked-state instructions
for this release; backup diagnosis stopped and no snapshot was created.

- Reused revision `7df8331c402ee5866dc6766696627642726df0aa` and published image
  `sha256:6d92056902649703ca56ad16619c1928b96edfddfaa454f45b7809868245e7cd`.
  CI, build, push, scan, test suites, bootstrap and linking were not repeated.
- Registered migration definition `job-agent-p5a-migrate:23`, changing only the
  image from the existing verified definition. Exactly one task used the agreed
  digest and exited 0; Flyway read-back confirmed successful V39 and V40.
- The protected worker tool returned `UPGRADED`, then `VERIFIED`, using the
  existing worker secret without credential rotation.
- Locked-provider init and validate succeeded. Two plan attempts failed before
  producing a saved plan: missing availability-zone input, then omitted effective
  feature flags in the old partial override file. Existing subnet zones and the
  complete effective inputs from the previously applied B2 plan were restored;
  the failure logs remain in private release evidence. No production settings
  were redesigned to satisfy validation.
- One successful saved plan was reviewed and applied once. The plan contained
  nine ECS task-definition replacements and seven in-place updates. Apply
  completed with nine added, six changed and nine destroyed: old ECS revisions
  were replaced; the dependent DLQ policy recomputed without an effective change.
  Telegram archives and the worker website URL were updated; dependent scheduler
  task ARNs advanced without changing schedules or IAM scope. Existing flags
  (including account foundation false), queues, website and throttle were retained.
- The initial protected probe returned a generic stop; one diagnostic repeat
  succeeded without configuration changes. The initial cause was not established.
  No registration occurred before the successful probe. Webhook registration and
  read-back then returned `VERIFIED` with `allowed_updates=["message","callback_query"]`,
  `max_connections=2`, `drop_pending_updates=false`; inspection showed configured
  true and zero pending updates. Command configuration/read-back returned
  `VERIFIED` for default, English, German and Russian.
- Execution/failure/correction history is preserved privately under
  `/private/tmp/job-agent-c1c2-release-7df8331/`. No secret values or private user
  identities are included in this repository record. No Git commit/push/PR ran.

Deployment/configuration checks are complete. Real menu, vacancy, callback,
decision, BUSY/STALE and uncertain-delivery acceptance remains owner-operated;
`/start` is the recovery entry point. The avatar will be installed separately.
Phase 9 remains open.


## AUTHORITATIVE — coordinated Card Facts / selection / counters release, 2026-12-05

This section supersedes earlier *next-release* instructions, including unconditional
worker upgrade, webhook registration and backup-freshness gates. Preserve all dated
execution/failure records above. This is preparation, not deployment authorization.
Phase 9 remains open.

### Verified source and preparation blockers

- Local branch/main/HEAD: `8ac78e0a18f8c5e83d19b59028ac8b02064c55c3`, merge PR #102.
  Merged files include V41 source facts, V42 corrected intake/selection and V43
  snapshots/counters. The separate pre-existing runbook edit and cache directories
  are preserved. No applied migration or runtime code was edited in preparation.
- Exact-revision CI: run `47530527875` was initially IN_PROGRESS. Final read-back
  confirmed Build and test, Terraform validate and Sonar Quality Gate all completed
  successfully. No workflow was rerun by this preparation.
  https://github.com/AlexS968/job-agent/actions/runs/47530527875
  Do not substitute successful PR-head checks for successful release-revision CI.
- Initial preparation stopped at expired AWS login; after owner reauthentication,
  the authorized read-only inventory completed on 2026-12-05. Account is exactly
  `212857059160`; Aurora `job-agent-p5a-db` / database `job_agent` is available on
  PostgreSQL 17.11. Data API authenticated as `job_agent_migrator`.
- Actual Flyway: V34–V40 all success=true, with **V41, V42, V43 pending**.
  source_item_facts, telegram_intake_boundary and telegram_browse_members are
  absent. No migration or activation ran during preparation.
- Actual migration source: `job-agent-p5a-migrate:24`, existing image
  `sha256:6d92056902649703ca56ad16619c1928b96edfddfaa454f45b7809868245e7cd`,
  X86_64/LINUX, Fargate awsvpc, CPU 1024 / memory 2048. Register the next revision
  from this verified source with **only image changed**; do not assume its number.
- Actual ECS cluster `job-agent-p5a-batch`: no tasks with desired status RUNNING
  were returned (this query also covers tasks not yet at lastStatus RUNNING).
- Actual schedules, group `default`:
  `job-agent-p5a-batch-tue-thu` ENABLED, `cron(0 19 ? * MON-FRI *)`,
  Europe/Berlin, target `job-agent-p5a-batch-pipeline:19`;
  `job-agent-p5a-gmail-hourly` DISABLED, `cron(0 18 * * ? *)`, target
  `job-agent-p5a-gmail-cutover:7`. Pause only the enabled batch schedule in A;
  leave Gmail disabled. The batch target's network matches the earlier verified
  migrator launch network: public IP ENABLED, sg-086c4136656afa83b,
  subnet-0f771e655608996f4 and subnet-0f4dfb4ab9550c241.
- Actual app, page-reader, feedback-writer, worker and migrator roles exist.
  Worker has effective EXECUTE on all eight required existing functions, each
  owned by job_agent_migrator, and zero direct public-table privileges. V41–V43
  add no worker interface: **no worker upgrade and no credential/secret operation**.
  V41 automatically adds page-reader column SELECT(source_item_id,facts) and
  projection EXECUTE plus app facts rights; V42 adds app boundary SELECT and
  telegram_new_arrival EXECUTE. No standalone GRANT is expected. Verify their
  effective rights after migration; only an actually missing listed grant may
  require the owning migrator's narrow additive correction within A.
- Preserved failure/correction history: the old temporary SDK lacked
  botocore.exceptions; native CLI initially reported expired login. After login,
  an initial task query used the wrong cluster name (ClusterNotFoundException),
  corrected from existing saved evidence; initial SELECTs reported
  DatabaseResumingException, followed by one successful combined catalog/Flyway
  SELECT. No installation, CI query/reexecution, production write or secret-value
  read occurred in this continuation. Native AWS CLI plus Python standard-library
  credential forwarding below avoids the incomplete temporary SDK entirely.
- Private evidence: `/private/tmp/job-agent-corrections-preparation/`, including
  inventory-summary.json, db-inventory.json, migration-source-private.json,
  schedules.json, recorded schedule requests, running-tasks-corrected.json and
  network.json. No token, password or private user ID appears in the public record.

### Fixed target and reusable commands

Commands below are proposed operations, not evidence that they ran. Run under a
private umask with shell tracing off. Never print complete task environments,
Terraform state/plan values, private identities or secret values.

```bash
set -euo pipefail
set +x
umask 077
export AWS_PROFILE=job-agent AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1
export AWS_PAGER='' AWS_CLI_AUTO_PROMPT=off
export REV=8ac78e0a18f8c5e83d19b59028ac8b02064c55c3
export WORK=/private/tmp/job-agent-phase10-1a-account-foundation
export RELEASE=/private/tmp/job-agent-corrections-release-8ac78e0
export SOURCE="$RELEASE/source"
export PREVIOUS=/private/tmp/job-agent-c1c2-release-7df8331
export OLD=/private/tmp/job-agent-b2-release.8GGjzA
export REGISTRY=212857059160.dkr.ecr.us-east-1.amazonaws.com
export REPOSITORY="$REGISTRY/job-agent-p5a"
export TAG="release-telegram-corrections-$REV"
export LOCAL_IMAGE="job-agent:$TAG"
export CLUSTER=arn:aws:rds:us-east-1:212857059160:cluster:job-agent-p5a-db
export MIGRATOR=arn:aws:secretsmanager:us-east-1:212857059160:secret:job-agent-p5a-migration-db-fZI86W
# Read-only; verifies the account before any Data API use.
test "$(aws sts get-caller-identity --query Account --output text)" = 212857059160
select_sql() {
  aws rds-data execute-statement --resource-arn "$CLUSTER" --secret-arn "$MIGRATOR" \
    --database job_agent --sql "$1" --query records
}
select_sql "SELECT version,success FROM public.flyway_schema_history WHERE version IS NOT NULL ORDER BY installed_rank"
aws ecs describe-task-definition --task-definition job-agent-p5a-migrate \
  --query 'taskDefinition.{arn:taskDefinitionArn,image:containerDefinitions[0].image}'
```

Use the captured current source :24, the verified ECS cluster/network and schedule
requests in the private preparation directory; compare actual launch/schedule state
when executing the writes and preserve execution progress. Never substitute :23. Reuse private identifiers
from `~/JobAgent-private/telegram-connection-identifiers.json`; never request token,
owner sub or Telegram ID again. No GetSecretValue is needed for this inventory.

### A — artifact, ingestion pause, pending migration, required ACLs, saved plan

**Schedule pause belongs in A before migrations.** V42 changes evaluation admission;
old Java must not process intake during schema/code transition, and corrected intake
must not run before activation. First publish the artifact with schedules unchanged.
Then record affected schedule states and complete update requests, disable only
currently enabled ingestion/evaluation launchers, and wait for already launched
RUNNING/PENDING tasks to finish. Disabling Scheduler does not stop dispatched tasks.
Do not start a second migrator or kill running ingestion blindly. Keep the pause
through B approval; report the paused names/states explicitly if A stops.

1. Reuse the already confirmed exact-revision CI evidence: successful Build and
   test, Terraform validate and Sonar Quality Gate. Do not repeat CI. Verify ECR IMMUTABLE with no tag
   exemption and absence of this release tag both locally and in ECR. Freeze tracked
   source with `git archive "$REV"`; never build from the dirty documentation tree.
2. One build and immutable push, using the existing Dockerfile without updates:

```bash
# Create RELEASE/source once; resume existing progress instead of recreating it.
mkdir -m 700 "$RELEASE"
mkdir "$SOURCE"
git -C "$WORK" archive "$REV" | tar -xf - -C "$SOURCE"
docker buildx build --platform linux/amd64 --file "$SOURCE/Dockerfile" \
  --tag "$LOCAL_IMAGE" --load "$SOURCE" > "$RELEASE/build.log" 2>&1
docker image inspect --format '{{.Id}}' "$LOCAL_IMAGE" > "$RELEASE/image-id.txt"
docker image inspect --format '{{.Size}}' "$LOCAL_IMAGE" > "$RELEASE/image-size-bytes.txt"
test "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$LOCAL_IMAGE")" = linux/amd64
CID=$(docker create "$LOCAL_IMAGE")
trap 'docker rm "$CID" >/dev/null 2>&1 || true' EXIT
docker cp "$CID:/opt/job-agent/app.jar" "$RELEASE/app.jar"
python3 - <<'VERIFY'
import os, zipfile
from pathlib import Path
p=Path(os.environ['RELEASE']); src=Path(os.environ['SOURCE'])
with zipfile.ZipFile(p/'app.jar') as jar:
    for v in (41,42,43):
        files=list((src/'src/main/resources/db/migration').glob(f'V{v}__*.sql'))
        assert len(files)==1
        assert jar.read('BOOT-INF/classes/db/migration/'+files[0].name)==files[0].read_bytes()
VERIFY
docker rm "$CID" >/dev/null
trap - EXIT
test "$(docker image inspect --format '{{.Id}}' "$LOCAL_IMAGE")" = "$(cat "$RELEASE/image-id.txt")"
aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY" > "$RELEASE/ecr-login.log" 2>&1
docker tag "$LOCAL_IMAGE" "$REPOSITORY:$TAG"
docker push "$REPOSITORY:$TAG" > "$RELEASE/push.log" 2>&1
aws ecr describe-images --repository-name job-agent-p5a --image-ids "imageTag=$TAG" \
  --query 'imageDetails[0].imageDigest' --output text > "$RELEASE/ecr-digest.txt"
```

Verify the returned digest against push output and local RepoDigests; record
revision → image ID → registry digest and size. An uncertain push is resolved by
reading the same tag/digest, without rebuilding/overwriting it. Build networking:
pinned Temurin registry layers, Ubuntu package indexes/packages and existing Maven
repositories; publication uses ECR authentication and registry endpoints. No new
scanner/service or routine scan is included under Monday maintenance. Earlier
artifact-specific risk acceptance does not transfer to this new image; mandatory
CI/security results remain required and the lack of a new image scan is explicit.

3. Save each affected Scheduler GetSchedule request privately, stripping response-only
   fields. For each enabled launcher, change only State to DISABLED using
   `aws scheduler update-schedule --cli-input-json file://...`; read it back.
   Preserve expression, timezone, target, retry policy and DLQ. The only enabled affected schedule is default/job-agent-p5a-batch-tue-thu;
   default/job-agent-p5a-gmail-hourly remains DISABLED.
4. Use the captured current migration definition job-agent-p5a-migrate:24; retain only ECS registration
   input fields and replace the single job-agent container image with
   `$REPOSITORY@$(cat "$RELEASE/ecr-digest.txt")`. Compare source/request/read-back
   after masking image: everything else must match. Register one new revision:

```bash
aws ecs register-task-definition --cli-input-json "file://$RELEASE/register-migration.json" \
  --query taskDefinition.taskDefinitionArn --output text > "$RELEASE/migration-definition-arn.txt"
aws ecs run-task --cluster "$(cat "$RELEASE/ecs-cluster.txt")" \
  --task-definition "$(cat "$RELEASE/migration-definition-arn.txt")" \
  --launch-type FARGATE --count 1 --client-token "corrections-$REV-migrate" \
  --started-by corrections-8ac78e0-migrate --network-configuration "file://$RELEASE/network.json" \
  --query '{failures:failures[].reason,tasks:tasks[].taskArn}' > "$RELEASE/migration-run.json"
select_sql "SELECT version,success FROM public.flyway_schema_history WHERE version IN ('41','42','43') ORDER BY version::integer"
```

Persist launch intent before RunTask, then save task ARN and poll **that task** until
STOPPED; require exact registry digest and exit 0 before the Flyway SELECT above.
Flyway applies only genuinely pending versions. If inventory shows none pending,
skip registration/run rather than manufacture a migration. Nonzero/unknown result
stops dependent work; do not repair history, rerun blindly or downgrade migrations.

5. ACL requirements from merged migrations, to compare with actual catalog evidence:

| Role | Necessary rights / operation |
| --- | --- |
| job_agent_app | V41 SELECT/INSERT/UPDATE source_item_facts; V42 SELECT telegram_intake_boundary and EXECUTE telegram_new_arrival(bigint). Migrations grant these if role exists. |
| job_agent_page_reader | V41 SELECT(source_item_id,facts) source_item_facts and EXECUTE source_facts_projection(jsonb,boolean). Both are explicitly granted by V41 if role exists. Verify effective rights/owner and a bounded projection through existing reader credentials. |
| job_agent_telegram_worker | Existing eight process/reconcile/claim/complete functions: four legacy plus four browse signatures. V41–V43 add no runtime EXECUTE signature; do not run upgrade by habit. Verify existing effective ACLs without rotating secret. |
| feedback writer / PUBLIC | No added source-facts or snapshot access. source_fact_text helper stays private to its owner; never grant it to reader/PUBLIC as a workaround. |

Only demonstrably missing approved grants may be added under the owning migrator;
otherwise no separate GRANT write is needed. No blanket reader bootstrap/upgrade,
account bootstrap, reactivation/relink, SSM recreation or credential rotation.

6. Reuse complete effective inputs from the previous successful release, not its
   earlier partial override. Reconcile with current metadata; change only image_digest
   and the **temporary** enable_recurring_batch=false to keep the paused schedule
   disabled throughout apply. Preserve the original value separately for restoration.
   Retain account-foundation=false, both Telegram flags=true, other flags, schedules,
   queues, IAM scopes, website authentication and default throttle. Reuse the unchanged
   session ZIP only after matching deployed hash; use locked provider cache/backend.

```bash
export TF_DATA_DIR="$RELEASE/tfdata"
terraform -chdir="$SOURCE/infra/terraform" init -input=false -lockfile=readonly \
  -backend-config="$PREVIOUS/backend.json" -plugin-dir="$OLD/terraform/data/providers"
terraform -chdir="$SOURCE/infra/terraform" validate
terraform -chdir="$SOURCE/infra/terraform" plan -input=false -detailed-exitcode \
  -var-file="$RELEASE/release.tfvars.json" -out="$RELEASE/corrections.tfplan"
terraform -chdir="$SOURCE/infra/terraform" show -json "$RELEASE/corrections.tfplan" > "$RELEASE/plan.json"
shasum -a 256 "$RELEASE/corrections.tfplan" > "$RELEASE/plan.sha256"
```

Plan exit 2 means changes, not failure; capture it explicitly under set -e. Use
native CLI credential export in memory for Terraform, following the established
credential_session convention without importing the incomplete boto3 directory:

```bash
tf() {
  python3 - "$@" <<'TF'
import json, os, subprocess, sys
r=subprocess.run(['aws','configure','export-credentials','--profile','job-agent',
                  '--format','process'],capture_output=True,text=True,check=True)
c=json.loads(r.stdout)
assert c['Version']==1 and all(c.get(k) for k in ('AccessKeyId','SecretAccessKey','SessionToken'))
e=os.environ.copy()
e.update(AWS_ACCESS_KEY_ID=c['AccessKeyId'],AWS_SECRET_ACCESS_KEY=c['SecretAccessKey'],
         AWS_SESSION_TOKEN=c['SessionToken'])
raise SystemExit(subprocess.run(['terraform',*sys.argv[1:]],env=e).returncode)
TF
}
```

Define tf before the plan commands and call `tf -chdir=...` in place of `terraform`
for init/validate/plan/show/apply. Export output is never printed or saved. The wrapper
uses only Python standard-library imports. No init, plan or credential export ran
in this read-only preparation.
Expected: existing application task image revisions, current migration image kept at
new digest, page + feedback shared archive (handler.py/app.js), worker archive
(telegram_browsing.py). Ingress/session sources and Terraform definitions have no
tracked changes versus the prior C1/C2 revision; unexplained hash/config changes need
concrete disposition. Exact resource counts await the saved plan. No standing new
infrastructure is expected. Stop after A for one review/authorization of B.

### Final grouped A authorization request — read-only inventory completed

Target account/region: 212857059160/us-east-1; release revision
8ac78e0a18f8c5e83d19b59028ac8b02064c55c3. All three mandatory CI jobs were already
confirmed successful; no repeat CI/test/audit/scan is proposed.

Approve A as one sequential block, using the concrete commands above plus these
prepared-input steps, with no command-by-command business approvals:

1. Check immutable ECR tag availability, freeze the exact revision, build once,
   verify matching V41–V43 JAR bytes, push once and record the same image's digest.
   Tag: release-telegram-corrections-8ac78e0a18f8c5e83d19b59028ac8b02064c55c3.
2. Before migration, record/compare the existing batch schedule, disable only it,
   and drain dispatched tasks. Leave the disabled Gmail schedule untouched.
   Prepared local request/network contain no credentials:

```bash
export PREP=/private/tmp/job-agent-corrections-preparation
cp "$PREP/network.json" "$RELEASE/network.json"
printf '%s\n' job-agent-p5a-batch > "$RELEASE/ecs-cluster.txt"
# Compare current GetSchedule with the recorded request before this write.
aws scheduler update-schedule --cli-input-json "file://$PREP/batch-paused.json"
aws scheduler get-schedule --name job-agent-p5a-batch-tue-thu --group-name default \
  --query '{state:State,target:Target.EcsParameters.TaskDefinitionArn}'
aws ecs list-tasks --cluster job-agent-p5a-batch --desired-status RUNNING --query taskArns
# If tasks exist, inspect/wait for those tasks; do not terminate or duplicate them.
```

3. Prepare the register input from verified :24; the read-back comparison must show
   image as the sole changed input field:

```bash
python3 - <<'REGISTER'
import json, os
from pathlib import Path
p=Path(os.environ['RELEASE']); prep=Path(os.environ['PREP'])
t=json.loads((prep/'migration-source-private.json').read_text())
assert t['taskDefinitionArn'].endswith('/job-agent-p5a-migrate:24')
fields=('family','taskRoleArn','executionRoleArn','networkMode','containerDefinitions',
        'volumes','placementConstraints','requiresCompatibilities','cpu','memory',
        'pidMode','ipcMode','proxyConfiguration','inferenceAccelerators',
        'ephemeralStorage','runtimePlatform','enableFaultInjection')
r={k:t[k] for k in fields if k in t}
assert len(r['containerDefinitions'])==1 and r['containerDefinitions'][0]['name']=='job-agent'
r['containerDefinitions'][0]['image']=os.environ['REPOSITORY']+'@'+(p/'ecr-digest.txt').read_text().strip()
(p/'register-migration.json').write_text(json.dumps(r,indent=2))
REGISTER
```

   Register one revision/run one migrator using the earlier exact commands; poll
   that ARN through timeout until its actual outcome is known. Require same digest,
   exit 0 and successful V41/V42/V43. Do not execute intake activation in A.
4. Verify effective app/page-reader ACLs created by migration and worker's unchanged
   eight grants. Probe the bounded facts projection using the existing reader
   secret ARN via Data API without reading its value. No standalone GRANT/worker
   upgrade is expected; only missing explicitly listed additive grants are in scope.
5. Prepare complete private Terraform inputs and one saved plan: existing backend,
   pinned provider cache, new digest, unchanged effective settings, with only the
   temporary recurring-batch flag false. Review actual plan changes and preserve
   pause until separately approved B. Use the standard-library tf credential wrapper.

**A stops at the saved-plan review.** It does not include apply, boundary activation,
schedule restoration, source collection, Telegram configuration or acceptance.
The batch schedule remains explicitly paused between A and B; record its prior
ENABLED state and report that pause in the A handoff. No new freshness gate/snapshot,
credential rotation, historical backfill or new paid resource is included.

Counts requested for A: 1 image build, 1 immutable push, 1 migration definition
registration, 1 migrator execution, 1 schedule disable, 1 saved plan, 0 apply,
0 activation, 0 collection, 0 routine scan. Block B restores the schedule using
its post-apply Target, never the saved :19 Target. Stop on concrete gate failure or
uncertain write; inspect the same operation before retrying. No automatic rebuild,
second migrator, second plan, destroy or unrelated changes are authorized by A.

### B — reviewed apply, activation, restoration, genuine-new-intake acceptance

1. Review saved plan SHA/source/state against A. Allow only reviewed task image and
   Lambda updates and their necessary task-ARN references; keep paused launchers
   DISABLED. No unexpected deletes, identity/secret/SSM/IAM-scope, queue, flag or
   website/throttle changes. Apply once: `terraform -chdir="$SOURCE/infra/terraform"
   apply -input=false "$RELEASE/corrections.tfplan"`. Verify completion and actual
   Lambda update success; merely registering task definitions is not running code.
2. With ingestion still paused and no old task active, read the boundary. If empty,
   invoke the reviewed function through the migrator, then read back; if present,
   preserve exactly the same timestamp/ceiling:

```sql
SELECT started_at, vacancy_ceiling FROM public.telegram_intake_boundary;
-- Only when the preceding SELECT returned no row:
SELECT * FROM public.telegram_start_corrected_intake();
SELECT started_at, vacancy_ceiling FROM public.telegram_intake_boundary;
```

Repeated invocation preserves the boundary. Never manually insert/delete/reset/move
it. New means first system observation after activation, not refreshed source date,
source update, replay or reevaluation. Old rows remain historical without backfill,
deletion or reevaluation/reassessment, across **all** sources (approved D1 policy).
3. Restore every paused schedule to its recorded prior State using the **post-apply**
   GetSchedule request, changing only State. Never restore an old Target containing
   an obsolete task ARN. Read back State, schedule expression and corrected target.
   Restore the local effective-input recurring flag to its recorded original value.
   The manual final restoration may leave Terraform's stored State field temporarily
   DISABLED; next normal refresh reconciles it to actual/original desired ENABLED.
   No second plan/apply is required for restoration. If blocked before safe corrected
   activation, report exact paused schedules; do not silently leave them disabled
   or resume mixed-version ingestion just to clear the pause.
4. Webhook/commands were already verified for message + callback_query and this
   release changes neither ingress parsing nor those settings. No register,
   configure-commands, token entry, linking or bootstrap is planned.
5. Prefer the next ordinary scheduled collection for acceptance: zero extra collection.
   If immediate new intake is authorized with B, one existing batch task override is
   `{"containerOverrides":[{"name":"job-agent","command":["--mode=scheduled-batch"]}]}`.
   Use the newly deployed batch task ARN and existing launch network. This command
   also runs existing Gmail/enrichment/source channels under their existing budgets;
   its process deadline is 24 minutes, pipeline 50 events/10 minutes, and Himalayas
   reads three first-page filters (DE/AT/Worldwide), up to 20 rows each before dedup.
   It evaluates both profiles and respects the existing Berlin-date idempotency slot;
   a completed slot may make it a no-op. Do not reset the slot to force collection.
   A Himalayas-only `--mode=himalayas-intake` uses the same three bounded pages but
   does not itself complete both profile evaluations; do not present it alone as
   end-to-end acceptance. The current batch source is :19; after apply use its new deployed revision
   with the verified existing network, never the old :19 image. No new collection was performed during preparation.

Bound acceptance to the genuinely new records created by that one collection/normal
slot and a few owner interactions: inspect source facts and DE/AT compatibility;
For review vs Needs assessment; stable N/M and dynamic eligible-undecided K;
Details/Collapse retain vacancy; Save confirmation persists until explicit Next;
My decisions/revision and website show the committed result; old vacancies stay out
of both browsing lists. Source compatibility is not personal work authorization.
If no genuinely new relevant vacancy arrives, report that live coverage limit and
wait for normal intake; do not reclassify old rows or inject production fixtures.

### Counts, costs and forward recovery

Proposed maximum coordinated sequence: **one local linux/amd64 build, one immutable
ECR push, one migration run for pending versions, one saved plan, one apply**;
zero routine scans, backfills, bootstrap/linking/secret rotations and new standing
resources. Optional immediate acceptance adds one existing scheduled-batch task,
not another migration. Network usage: GitHub CI, build registries/package/Maven
endpoints, existing AWS endpoints; ordinary acceptance collection also contacts its
existing approved source providers. No Telegram configuration writes are necessary.

Incremental usage is local build CPU/storage, added ECR artifact storage, one short
Fargate migrator, Aurora active compute/I/O while migration/acceptance runs, existing
Lambda/SQS/CloudWatch usage and optionally one normal-budget batch. Exact cost
cannot be asserted before task duration/image size are known; no new paid service,
snapshot or retention change is proposed. No backup-freshness gate is introduced.

Recovery is forward: preserve migration history, boundary, source versions, identities,
feedback/UUIDs, queues and snapshots. Stop dependent actions on uncertain write results
and inspect the same task/apply/publication; never launch a second migrator blindly.
Do not deploy old evaluation code against the activated boundary as an automatic
rollback. Preserve the browser path; report schedule pause explicitly until safely
restored. Another corrective image/plan or transport shutdown is an incident-specific
owner decision, not an automatic retry/destroy cycle. Real callback/decision behavior
and unavailable/concurrent-delivery branches remain owner acceptance, not inferred
from CI, authentication probes or merged SQL.


### Block A execution checkpoint — 2026-12-05, stopped before build

The owner authorized the complete A block for revision
8ac78e0a18f8c5e83d19b59028ac8b02064c55c3. Target account and ECR immutable/tag-absence
checks succeeded. Frozen Git archive was saved locally, but source extraction stopped:
the system Python tarfile.extractall API rejected the filter keyword. This is a local
preparation-script compatibility error, not a build, migration or application failure.
No build, push, schedule mutation, task registration/run, GRANT or Terraform operation
started. The batch schedule was read back ENABLED after the stop; Gmail remains
DISABLED. No CI, scan, tests or inventory were repeated. Private evidence and original
failure are retained in /private/tmp/job-agent-corrections-release-8ac78e0/.
Remaining A work: compatible local archive extraction, one build/content verification,
one push, batch pause/drain, image-only task registration from :24 and one migrator,
ACL verification, then one saved plan. Do not initialize a second release or discard
this checkpoint; build_count and all production mutation counts are zero.


### Block A completed — 2026-12-05; batch explicitly paused until B

After the owner's continuation instruction, system tar unpacked the saved Git archive
in the existing isolated source directory. The original Python tarfile failure and
zero-write checkpoint remain in private execution history; account/ECR checks, CI,
audits and scans were not repeated. No extra build/push/migration run was introduced.

- Release revision: `8ac78e0a18f8c5e83d19b59028ac8b02064c55c3`.
- Exactly one linux/amd64 build; local image ID
  `sha256:85545f77a46f059fecd71f1053720100fc222918c51e754529897d1794595e91`.
  Local size 370473299 bytes; registry size 143994546 bytes.
- V41/V42/V43 JAR contents matched exact frozen-revision SQL bytes. One immutable
  ECR push completed; registry/push/RepoDigests agreed on
  `sha256:5f4a0a15158de9a9907c29a63f9e809b3de99c79227a1bde4b0e891c2ba29a9d`.
- Batch schedule's complete configuration and prior ENABLED state were saved;
  only its State was changed to DISABLED. No active tasks remained before migration.
  Gmail remained DISABLED and was not modified.
- Registered `job-agent-p5a-migrate:25` from verified :24, changing only image.
  Exactly one task, `036298eb926f4a63a0c12b72121a87f1`, used the published digest
  and exited 0. Flyway read-back confirmed successful V41, V42 and V43.
- Effective app facts/boundary/new-arrival and page-reader facts/projection privileges
  passed; actual reader-secret Data API projection probe passed. Function ownership
  is job_agent_migrator; helper stayed private to reader. All eight worker EXECUTEs
  remained available. Zero standalone GRANT writes, worker upgrade, bootstrap or
  credential/secret operations were needed.
- Locked cached-provider init (AWS 6.71.0/archive 2.8.1) and validate succeeded.
  Exactly one saved plan: `/private/tmp/job-agent-corrections-release-8ac78e0/corrections.tfplan`.
  SHA-256: `2572946beb4146f25fc974b5b086d560d755c360048268cf2bf122489ceb6431`.
- Plan: nine existing ECS task-definition replacements and eight in-place updates:
  three Lambda archives (worker/page/feedback), two scheduler targets, two dependent
  scheduler IAM policies and one dependent batch-launch DLQ policy. ECS empty-array/
  optional-field differences are API normalization; effective container changes are
  image only. Lambda archive contents matched the frozen release source; environment
  values did not change. Policy references stay within existing task/cluster/role/DLQ
  contracts; computed ARN-dependent policy JSON is finalized at apply.
- No new standing resources or unexpected deletions. Effective inputs differ only
  by the release digest and explicit temporary recurring-batch=false; account
  foundation remains false, Telegram flags true, other flags/settings retained.
  Both planned schedules stay DISABLED. No apply, boundary activation, collection,
  webhook/command mutation, commit, Git push or PR occurred.

**Actual final schedule read-back: batch DISABLED; Gmail DISABLED.** Batch remains
intentionally paused pending separately approved block B. B must review/apply this
saved plan, activate/preserve the boundary after corrected deployment, then restore
batch to its recorded ENABLED state using the post-apply Target. Never restore the
old :19 task ARN. This A checkpoint is not live menu/selection/counter acceptance.
Private execution-summary.json, execution-history.jsonl, migration-content.json,
Flyway/ACL/read-back evidence, plan-review.json and original failures remain together
under `/private/tmp/job-agent-corrections-release-8ac78e0/`.


### Block B executed — 2026-12-05; visible owner acceptance pending

The owner authorized review and one apply of the exact saved corrections.tfplan.
The saved plan hash remained unchanged. Before apply, the two IAM policies were
confirmed to use unchanged pinned Terraform definitions: only the ECS task revision
Resource references change; existing actions, cluster condition and PassRole scope
remain intact. The launch-DLQ policy is an equivalent recomputation with the same
scheduler principal, queue, source ARN and source-account conditions. All three Lambda
archives had already been matched byte-for-byte to the frozen release revision.
No alternate plan was generated.

- One saved-plan apply exited 0: Terraform reported 9 added, 7 changed, 9 destroyed.
  The adds/destroys are the reviewed nine ECS task-definition replacements, not
  standing-resource creation/deletion. The planned DLQ-policy recomputation had no
  effective policy expansion. Post-apply read-back confirmed all nine ECS task images
  and all three Lambda CodeSha256 values, Active/Successful status. Actual deployed
  IAM documents equal the prior policies with only the new task ARNs; the DLQ policy
  is semantically equivalent. Batch stayed DISABLED throughout rollout.
- The boundary SELECT returned no row. The protected migrator invoked only
  telegram_start_corrected_intake() and verified the returned/read-back row:
  started_at `2026-12-05 15:09:58.081077+00`, vacancy_ceiling `1370`.
  No manual insert/reset/move, historical backfill or reevaluation was performed.
- Restored only batch from its preserved prior ENABLED state, using the deployed
  `job-agent-p5a-batch-pipeline:20`, preserving the full timing/settings. The final
  actual read-back is **batch ENABLED; Gmail DISABLED**. Batch remains weekdays
  19:00 Europe/Berlin. Local release.tfvars.json desired recurring flag was restored
  true; the paused applied inputs remain separately saved. Terraform's saved plan
  and recorded apply state are not rewritten; the next normal refresh reconciles
  the explicitly authorized post-apply schedule-state restoration.
- Exactly one bounded acceptance task ran the existing --mode=scheduled-batch on
  :20, task `ac19b08520ba4d59936b9f761ad8ac38`, with the released image digest and
  existing source/processing limits. It exited 0; today's scheduled slot is COMPLETE.
  No repeated collection, expanded source/limit, fabricated new arrival or reset slot.
- Actual new arrivals: **25**, including **11 Himalayas and 14 LinkedIn**. Both
  profiles produced evaluation rows (50 rows total). New Himalayas facts were stored
  for all 11: employer/contract/skills present for 11, salary for 3, explicit arrangement
  field for 1. Missing fields are not claimed to be absent in the original source.
- Actual owner-namespace list admission: DE NORMAL 6 / ASSESSMENT 14; AT NORMAL 1 /
  ASSESSMENT 17. Both lists contain zero historical entries. Evaluation evidence
  includes Hima CONFIRMED, UNKNOWN and AT INCOMPATIBLE branches and excluded roles;
  detailed grouped outcomes remain in the private acceptance-evidence.json.
- No repeat CI/build/push/migration/scan/audit, bootstrap, linking, credential rotation,
  webhook/command mutation, Git commit/push or PR. Existing private release history,
  initial failures and every completed mutation remain in execution-history.jsonl.

Backend release execution is complete, **not user acceptance**. Ask the owner to send
/start to JobAgtBot and check real cards, For review / Needs assessment, N/M and dynamic
K, Details/Collapse, decision confirmation, explicit Next, My decisions and the same
saved decision on the website. Do not infer button/counter/delivery behavior from
these SQL counts or manufacture failures to claim recovery acceptance. No concrete
backend blocker was observed; unexercised visible/concurrent-delivery branches and
Phase 9 closure remain separate. Private execution-summary-B.json contains the exact
apply/boundary/schedule/task/result linkage without secret values or private user IDs.

## AUTHORITATIVE — V44–V46 rollout clarification, 2026-12-06

This section controls the next coordinated Back-navigation, shared-reasons and
working-message rollout. It supersedes any earlier implication that compatible
Telegram archives may be deployed in arbitrary order. Earlier preparation, failure
and execution evidence remains unchanged; do not repeat completed V41–V43 operations.
This runbook is a procedure, not authorization for production actions.

Required order:

1. Read actual Flyway history and apply only pending V44–V46 through the established
   migrator path. Do not assume their production state or rerun applied migrations.
2. Deploy the compatible worker archive first, retaining the old ingress archive
   while the worker update completes. Existing queued legacy payloads remain supported.
3. After the worker update has completed, deploy the new ingress archive. Only then
   allow ingress to enqueue command_message_id payloads. Never enable those payloads
   against an old worker or pre-V46 SQL.

Shared telegram_shared.py is included separately in both archives; it is not an
independently deployed service or release step. The worker's other modules are also
packaged inside its archive.

**Ordering is not enforced by current Terraform.** In infra/terraform/telegram.tf,
each Lambda depends on its own IAM policy and log group. There is no dependency
ordering ingress deployment after worker deployment; the mapping's reference to the
worker does not order ingress. An ordinary combined apply may update both in parallel.
The authorized release procedure must explicitly stage worker deployment and its
completion before the ingress update/new-payload admission. Account for these ordered
stages in the concrete release execution plan; do not rely on resource declaration
order or claim that one combined apply guarantees compatibility. No Terraform or
runtime change is included in this documentation correction.

Accepted O1 delivery limitation: if insufficient invocation time remains after HTTP
to record completion, a message actually delivered can leave its receipt SENDING
and later become UNCERTAIN. When no confirmed message binding was recorded, a fresh
ordinary Start can authorize another send and create a duplicate. A successful HTTP
response is not proof of persisted completion; do not claim exactly-once delivery or
blindly repeat an uncertain send. Use the existing ordinary-Start recovery contract.

Retain the final acceptance checklist in docs/TELEGRAM_WORKING_MESSAGE.md, including
Back/Next, multiple reasons on both interfaces, repeated Start/deleted-message
recovery, cold versus warm timing and owner installation of the existing approved
PNG through BotFather. Phase 10.1 remains open until coordinated release and owner
acceptance. No production operation was performed by this clarification.
