# Telegram working message — Phase 10.1 checkpoint 3

**Current ordinary-Start contract:** V47 in [Reliable ordinary Start](TELEGRAM_START_RECOVERY.md)
supersedes the same-ID repeated-Start rule below: each fresh ordinary Start sends a
new Menu, followed by fenced best-effort old-message/command cleanup. Normal navigation
reuses the newly bound message. Help/link/status are unchanged. V46 implementation and
verification below remain historical evidence, including the later observed recovery
failure; they are not the current ordinary-Start acceptance contract.

Base: `d6cf181a1da82c1ebb95eb08b54ffd6cf719d434`, merged Back navigation and shared
clarification reasons (PR #104). Branch: `codex/telegram-working-message`.
V46 is the next additive migration. Applied migrations are unchanged.

## Binding and recovery

The existing navigation message ID is the confirmed working-message binding.
Menu, card, Details/Collapse, draft reason toggles, saved confirmation and Menu use
edits against it. Ordinary Start and Help retain the binding and supersede old
pending/sending receipts under the existing account lock and generation fence.
Start opens Menu with access to pending decisions/results; it never submits feedback.
Link-token Start and the independent status transport retain their v1 contracts.

Without a confirmed ID, the first Start claims one send attempt. Redelivery of that
update reconciles its receipt and does not authorize another send after uncertainty.
A fresh explicit Start can authorize a new claim when no confirmed binding exists.
This may produce a rare duplicate after an uncertain initial delivery; exactly one
visible message is not promised. With a confirmed ID, an uncertain edit retains that
ID and never immediately falls back to send.

Accepted O1 limitation: after the HTTP attempt, insufficient remaining invocation
time may prevent recording completion. A message actually delivered by Telegram can
therefore leave its receipt SENDING; a later claim can classify it as
UNCERTAIN. If no confirmed message binding was recorded, a subsequent fresh ordinary
Start can authorize another send and produce a duplicate. This also applies when
HTTP reported success but the completion could not be persisted. Delivery is not
exactly-once; the invocation reserve does not eliminate this uncertainty window.

Only structured HTTP 400 edit responses with exact descriptions `message to edit
not found` or `message can't be edited` authorize replacement. The fenced completion
returns PENDING, clears the unusable target and records replacement_used. A new claim
UUID authorizes one replacement send. A replacement failure/uncertainty is terminal
for that update; even proven non-delivery does not authorize another replacement.
The ordinary three-claim limit remains; a definitive failure on the third edit may
consume one fourth claim for the sole replacement. No unlimited retry is introduced.
Stale generations/claim IDs cannot rebind the message or authorize replacement.

`message is not modified` is success only for a structured edit response and its exact
known bound message ID. Successful edits returning a different ID are uncertain.
429, invalid content, token/auth failures and unstructured errors are not deletion
proof. Callback edit failures do not authorize replacement; ordinary Start recovers.

## Command identity and deletion

Authenticated ingress validates the ordinary command's positive 64-bit message ID
and passes it as command_message_id in the existing v2 queue payload. Worker and SQL
validate the optional field; its presence/value participates in the fingerprint.
Legacy queued v2 commands without the field keep their old fingerprint and work
without command deletion. Callbacks cannot carry this field. Source command dates
and existing received_at/replay semantics are unchanged.

After a confirmed SENT completion for ordinary Start, worker makes one best-effort
bounded deleteMessage call for the incoming command if its ID is available. It does
not delete linking commands, status commands or Help. Failure is harmless and does
not modify navigation, feedback or the saved result. Stale/uncertain completion and
receipt replay do not trigger deletion. No mandatory chat cleanup or new command,
Finish button, session TTL or user-facing copy is added.

## Bounded latency evidence

Local settings: worker timeout 60 seconds, worker budget at most 50 seconds with
invocation headroom; FIFO mapping batch_size=1, maximum concurrency=2; queue visibility
360 seconds. Existing failed/budget paths defer visibility by 30 seconds. SDK clients
use one total attempt, connect timeout 2 seconds and Data API read timeout 8 seconds.
These settings identify possible delay sources, not the cause of the owner's
observed 30–40 seconds. No production logs/settings/metrics were read in this task.
No tuning, permanent warming, capacity increase or new monitoring resource is added.

Minimal TELEGRAM_TIMING JSON records measure ingress configuration and enqueue;
worker queue age (since ingress received_at) and command age; token retrieval; database process/reconcile/claim/
complete (including resume latency within the call); callback acknowledgement;
Telegram screen delivery; command deletion and deferral, including budget/token
failure paths and visibility-call duration. Fields are stage,
duration_ms, attempt, outcome category, and a hash correlation marker derived from
bot/update identity. Worker attempt is the bounded SQS receive count (default one).
No actor/chat/message IDs, contents, raw errors or secrets are
logged. Infrastructure Lambda REPORT remains available at release acceptance.
Worker screen HTTP reserves ten seconds for bounded completion; completion retries
only the identical fenced SQL outcome and never repeats uncertain Telegram HTTP.

The exact delay remains unestablished. Tuning is deferred until a bounded live cold/
warm measurement can correlate these stages with Lambda REPORT and existing metrics.
Any production read-only diagnostic group requires its separate explicit approval
and a fixed UTC interval; there is no polling or cloud call in this implementation.

## Verification and release

Evidence and the full execution/correction history live outside Git under
`/private/tmp/job-agent-working-message-evidence/`. Initial offline run had two timing
wrapper errors on mock acknowledgement return values; the wrapper now classifies
nonstandard results as OTHER without changing the action. The subsequent Telegram
run passed all 73 tests. The six focused working-message tests passed again after
adding completion-budget coverage. After the full not-modified response and deferral
timing/receive-count changes, only affected tests were repeated: 17 worker tests and
six working-message tests passed. Mocked SDK configuration tests are not real-SDK
service validation. No dependencies had been installed at that stage.

The grouped checks were approved. The original Python 3.12 had neither boto3 nor
botocore. Importing the SQL harness revealed its existing SDK fallback; no PostgreSQL
suite was executed through that fallback under the owner's explicit no-stub rule.
The former session-deps environment also lacked botocore.exceptions. Both proposed
Python PostgreSQL runs were initially UNRUN. This historical blocker was resolved
with the owner's subsequent explicit authorization for an isolated SDK installation.

Final local verification: Python 3.12.16 in the private evidence sdk-venv uses real
boto3 1.43.123, botocore 1.43.127, jmespath 1.1.0, python-dateutil 2.9.0.post0,
s3transfer 0.19.3, six 1.17.0 and urllib3 2.8.0. Only these SDK dependencies were
installed, using binary wheels and exact versions/hashes extracted from
infra/page/session/test-requirements.lock; system Python was untouched. The import
probe verified that the harness retained the actual boto3 client function and
botocore ClientError class, without activating its fallback. This establishes real
SDK imports, not live AWS service validation. No AWS credentials or APIs were used.

The agreed main PostgreSQL sequence passed all 36 tests in 37.061 seconds. The
reordered sequence passed all five in 5.955 seconds. Both used the same isolated
SDK environment, separate sequential local postgres:17.11-alpine containers,
JOB_AGENT_TEST_NO_PULL=1 (harness passes --pull=never), and registered cleanup.
These runs include the three new working-message cases, held-account-lock
Start/callback race, legacy linking/status, shared reasons, history, authorization,
Back/counters and exact retry. No corrections or affected reruns were needed in
this final verification. Maven and successful offline Telegram tests were not repeated.
Exact environment versions, executed commands and results are in HANDOFF.json and
sdk-versions-import-19.json; logs postgres-main-20.log and postgres-reordered-21.log
retain the executed evidence. Earlier failed/blocked results remain in the history.

Independent offline Maven first failed applying V46: CASE in the claim-limit IF
expression needed parentheses. The isolated migration was rolled back. After that
single correction, the affected six Surefire ITs (92 tests) and BatchStartupIT (21)
passed, BUILD SUCCESS. LocalImagesOnlyPullPolicy was confirmed in both phases. No
images or dependencies were downloaded by Maven. The later authorized SDK wheel
downloads are recorded separately above. JaCoCo retained two class/execution-data
mismatch warnings (CandidateInput and AssessmentOutcome); no fresh coverage claim.

Tracked git diff --check and no-index whitespace checks for all three new source/
documentation files passed. The first whitespace wrapper misinterpreted normal
no-index exit 1 despite empty diagnostics; the checker was corrected without a
source change. At that verification checkpoint, the separate release-runbook SHA256
was unchanged; the subsequent owner-authorized rollout clarification preserves its
prior edits and appends the required procedure. Existing
untracked bytecode directories are preserved and excluded from the patch.

The required coordinated rollout applies genuinely pending V44–V46 first, deploys
the compatible worker archive before the new ingress archive, and only then allows
ingress to enqueue command_message_id payloads. Read actual Flyway state at release;
do not rerun already applied migrations. Shared code is packaged inside each archive,
not deployed as an independent component.

Terraform does not currently enforce worker-before-ingress archive deployment:
infra/terraform/telegram.tf gives each Lambda dependencies on its own IAM policy and
log group, with no ingress dependency on worker deployment. The event-source mapping's
worker reference does not order the ingress update. A combined apply can update them
in parallel. The release therefore requires explicit ordered deployment stages:
keep ingress on its old archive while updating the worker, establish completion of
that update, then update ingress and allow the new payloads. Reflect those stages in
the authorized release procedure; do not claim the existing graph guarantees order.
This documentation clarification does not change Terraform or authorize deployment.

Runtime function signatures remain the same eight narrow EXECUTEs; no worker
upgrade, role provisioning, bootstrap, linking or credential rotation is required.
Do not enable new ingress payloads against pre-V46 SQL. Forward recovery retains
receipts, bindings, snapshots and pending decision payloads; do not reset private
state or blindly repeat an uncertain send. Existing old UI buttons remain protected
by their existing generation/context/authorization checks.

Owner acceptance after coordinated release must include:

- Back/Next with original counters and visited rejected cards;
- multiple clarification reasons on both Telegram and the website;
- repeated Start creates a new Menu with best-effort old-message cleanup; normal
  navigation/Help reuse the current message; pending/result access remains available;
- deleted-message recovery, uncertain initial send and honest duplicate limitation;
- Menu/card/Details/reasons/confirmation/Menu on one confirmed binding;
- cold versus warm response timing, without claiming an unmeasured improvement;
- owner installation through BotFather of the existing approved PNG
  `docs/design/telegram-job-agent-ai-avatar.png` (no regeneration).

Phase 10.1 remains open until coordinated release and owner acceptance. No production,
AWS/Telegram calls, Terraform, deployment, release-image builds/scans or Git publication occurred.
