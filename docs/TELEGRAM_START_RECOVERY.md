# Reliable ordinary Start — corrective checkpoint

Base main: `6dd010cd4c2eae6933404d40b458f51e3d0e47f9`.
Branch: `codex/telegram-start-recovery`. New additive migration: V47.
Applied V34–V46 are unchanged. This supersedes only ordinary Start's V46 binding rule.

## Current contract

Each fresh explicit ordinary /start authorizes one fenced sendMessage with Menu.
It does not attempt to edit the old message first: an accepted old-message edit did
not restore visible history during live acceptance. Redelivery of that same update
is replay, not authorization for another send. Proven non-delivery is terminal for
that update too; a fresh ordinary Start authorizes recovery. There is no special
command, mandatory manual cleanup, new TTL or change to profile/decision policy.

The previous confirmed binding remains until the matching claim/generation records
confirmed delivery. Pending/result access remains in Menu; Start never submits
feedback. Uncertain delivery or completion does not authorize cleanup or blind send.
Another fresh Start can recover, with the existing acknowledged possibility of a
duplicate message after uncertain delivery. Normal Menu buttons, cards, Details,
Back/Next and reasons keep editing the current confirmed working message. Help,
link-token Start and status keep their existing contracts.

V47 adds previous_message_id and cleanup_claimed to the private receipt table. A new
ordinary Start receipt has no edit target and captures its previous binding. Successful
completion binds the delivered message and records its confirmed ID on that receipt.
The existing complete(jsonb) entrypoint accepts a separate CLEANUP authorization only
for a SENT ordinary Start, exact fingerprint/claim, current generation/current binding
and current actor authorization. It returns safe previous/command cleanup targets once;
repeated, stale or uncertain authorization returns no actionable IDs. No new runtime
entrypoints, direct table rights or grant upgrade are needed; the worker keeps eight
EXECUTEs. A legacy queued command with no command_message_id still works.

Only after that authorization does worker best-effort delete the previous message
and incoming command. It excludes the newly confirmed message, validates/deduplicates
target IDs and does not retry uncertain cleanup authorization/HTTP calls. A generation
advance before authorization makes cleanup stale. Targets identify the old message
and the incoming command, never the new binding; later navigation edits the new ID,
not these retired targets. Telegram message IDs identify distinct messages within
that chat. Failure of either delete does not invalidate the new menu or saved data;
it may leave an older message with obsolete, generation-fenced buttons. Exactly one
visible message is not promised after uncertainty/cleanup failure.

## Diagnostics and evidence limits

Constant outcomes distinguish HTTP_CONFIRMED, NOT_MODIFIED, MESSAGE_UNUSABLE,
RATE_LIMIT, AUTH_CONFIG, REQUEST_REJECTED, NOT_DELIVERED and HTTP_UNCERTAIN.
Method is represented by constant stage names telegram_send_result versus
telegram_edit_result, plus previous_delete_result/command_delete_result. Existing
bounded duration events remain. No raw HTTP body/description, URL/token, contents,
actor/chat/message IDs or exception text is logged. Unknown reason strings map to a
constant uncertainty category. The earlier failed live request's exact HTTP status
remains unknown; the new diagnostics do not retroactively establish it.

## Focused verification status

Uncommitted implementation. Evidence/history: /private/tmp/job-agent-start-recovery-evidence/.
Offline tests executed: working-message 11, worker 17, browsing 19 and decisions 5
passed. Existing Help replacement regression was retained as Help; ordinary Start
now tests direct new send even if an old edit would return success. Other cases cover
replay, all failure classes, completion/cleanup uncertainty, stale cleanup, duplicate
cleanup targets, exclusion of the new ID, independent delete failures, safe diagnostic
categories and the existing completion budget. No production operation was performed.

Real SDK/harness import was verified with the existing isolated Python environment
(Python 3.12.16, boto3 1.43.123, botocore 1.43.127); no SDK stub or installation was used.
The approved PostgreSQL main run executed 40 tests: 39 passed and one existing C1
fixture still expected three ordinary-Start retries. Its retry section now explicitly
uses Help, preserving the unchanged three-attempt contract. That affected test passed
on its own; the reordered six-test run also passed. The main run was not repeated.
Docker used existing images with --pull=never. The approved offline migration-count
Maven run used LocalImagesOnlyPullPolicy and passed: 92 Surefire tests and 21
BatchStartupIT tests, no failures/errors/skips (BUILD SUCCESS). Existing JaCoCo
execution-data/class mismatch warnings remain; this run makes no fresh coverage claim.
New SQL regressions cover prepared multi-reason recovery without automatic feedback,
prior-binding retention, one-use runtime cleanup, current-ID exclusion, stale generation
and completion, and concurrent Starts under the existing held-account-lock harness.
All fixture mutations use rollback or existing registered committed-fixture cleanup.
Seven Java migration-count assertions were updated to 47; unrelated suites are excluded.

## Revised release and acceptance note

**Replace the old acceptance rule:** repeated ordinary Start produces a new Menu,
then best-effort cleans up the old message and incoming command; normal navigation
reuses that new working message. Repeated Start does not promise the same message ID.
Include cleared-history recovery even when the previous server-side edit would be
accepted. The owner need not clear chat again or use a special recovery command.

A later explicitly authorized coordinated release needs a migration-capable artifact
containing V47 and the compatible worker/shared code. Apply V47 before the new worker;
its queue/claim response shape remains compatible, but the new worker requires the
CLEANUP transition. Ingress payload, Help/link/status, website feedback and credentials
are unchanged; no ingress update, webhook registration, collection, backfill, grant
upgrade or binding repair is required by this correction. Preserve the separately
recorded release-only Terraform ordering patch for repository reconciliation; it is
not silently folded into this branch. Production rollout/build/scan/apply is outside
this implementation task. Phase 10.1 remains open until corrected live acceptance.
