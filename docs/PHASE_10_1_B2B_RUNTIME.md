# Phase 10.1-B2b Telegram connection runtime contract

Status: local implementation awaiting independent review. V37 only aligns the
two V36 pending-account selectors with the V35 status resolver. V34-V36 and
the existing browser path are unchanged. No Telegram or cloud operation has
been performed by this increment.
The owner approved the exact EN/DE/RU connection copy in
`infra/telegram/telegram_messages.py` during the final B2b corrections. Code
messages have a blank line and interpolate `{code}` once. Human-facing
"restore access" guidance adds no automatic grant extension or reactivation.

## Archive and configuration boundary for B2c

Build two separate Python standard-library archives. The ingress archive
contains `infra/telegram/telegram_ingress.py` as handler
`telegram_ingress.lambda_handler` and the **same source file**
`infra/telegram/telegram_shared.py` at archive root. The worker archive contains
`telegram_worker.py` as handler `telegram_worker.lambda_handler`, plus
`telegram_shared.py`, `telegram_http.py` and `telegram_messages.py` at root.
Do not fork the validator. Runtime boto3/botocore comes from the Lambda runtime;
no new dependency is packaged. Imports make no network or credential call.

Ingress environment: `TELEGRAM_BOT_ID` (pinned canonical positive decimal),
`TELEGRAM_WEBHOOK_SECRET_PARAMETER`, `TELEGRAM_ADMISSION_PARAMETER`,
`TELEGRAM_QUEUE_URL`. It needs only one SSM GetParameters call with decryption
for the two named SecureStrings and SQS SendMessage to its FIFO queue. It has
no bot token, database secret or Aurora permission. Worker environment:
`TELEGRAM_BOT_ID`, `TELEGRAM_BOT_TOKEN_PARAMETER`, `TELEGRAM_CLUSTER_ARN`,
`TELEGRAM_DATABASE=job_agent`, `TELEGRAM_WORKER_SECRET_ARN`,
`TELEGRAM_QUEUE_URL`. It needs SSM GetParameter for its bot token, Data API
ExecuteStatement against the exact cluster using the dedicated B2a worker DB
credential, queue receive/delete/change visibility through the event source
mapping, and outbound HTTPS only to `api.telegram.org`. It has no webhook
secret, allowlist write authority or administrative/page credential.

The ingress Lambda timeout is 15 seconds. One SSM GetParameters call uses
2-second connect and 3-second read socket timeouts. Its SQS client uses the
same values. Worker timeout is 60 seconds; its Data API client uses 2-second
connect and 8-second read timeouts. Both use `total_max_attempts=1`, including
the initial attempt. Worker working deadline is the earlier of 50 seconds
from entry or context remaining time minus 5 seconds; it needs at least 25
seconds before reply claim and checks budget before HTTP. Socket timeouts are
not hard total network bounds: DNS and runtime behavior may take longer.
Lambda timeout is the final backstop.

## Admission, normalization and queue

HTTP API webhook events accept JSON, including base64 bodies. Ingress checks
body representation and 64 KiB decoded size, then missing secret header,
configuration, constant-time secret match, content type/strict JSON and
message shape, command semantics, admission, then SQS confirmation. Missing
header gets 403 without SSM. Bad configuration/queue uncertainty gets 503;
malformed supported messages get 400; non-private, sender-less, bot-originated,
sender/chat-mismatched and over-256-character message forms are unsupported
and get empty 200. Unsupported commands and unlisted users also get empty 200.
Any non-2xx webhook response can trigger Telegram retries.
Cold-start traffic supplying a header can cause one SSM read. A cache entry is
valid for less than 60 seconds; failed refresh never serves stale values.

The SSM admission SecureString is a nonempty JSON array of at most 16 distinct
canonical positive decimal user-ID strings. It is a deny-only edge filter;
PostgreSQL remains authoritative. It does not impose a hard cost cap.
Ingress handles ordinary private `message` only, ignores forwarding/via-bot
markers, and requires an offset-zero bot-command entity covering exactly the
command. Full accepted text is `/start`, `/status`, or `/start ` followed by
one ASCII space and one 43-character base64url token. The first two normalize
to STATUS; the latter to START_LINK with SHA-256 of the ASCII token bytes.
Other text is unsupported. Current supported messages are never rejected for
old age at ingress.

Queue JSON is exactly `v=1`, `bot_id`, `update_id`, `kind`, `user_id`,
`private_chat_id`, `message_date`, and `token_digest` only for START_LINK.
The digest is 64 lowercase hex characters and converts to SQL bytea through
`decode(:digest,'hex')`; STATUS passes SQL NULL. No raw text, token, headers or
whole update enters the queue. The JSON is at most 16 KiB. FIFO group ID is
`bot:user`; deduplication ID is `bot:update_id`. `message_date` is immutable
transport metadata and is deliberately absent from V36's normalized-command
fingerprint. The worker revalidates the exact schema and bot ID. Poison input
is acknowledged without SQL or sending. Queue and DLQ are sensitive and need
encryption and narrow receive/redrive authority.

## Worker state and delivery evidence

The worker checks the original Telegram `message_date` before first SQL,
before claim and immediately before HTTP send: age above 300 seconds is
silently acknowledged, and dates more than 60 seconds in the future are
poison. SQS or DLQ movement cannot reset age. If age expires after claim,
the worker makes a bounded completion attempt without HTTP; an ordinary
PENDING receipt may remain until later age rejection. Receipts have no
automatic cleanup or reaper. Operator `stats` from B2a provides aggregate
count/oldest/bytes for diagnosis.

Only `telegram_process_update`, `telegram_reconcile_update`,
`telegram_claim_reply` and `telegram_complete_reply` are called, with
parameterized Data API fields and strict result shapes. PROCESS `OK` with
CONNECTION_CODE requires a 64-lowercase-hex code and UUID capability, held
only in worker memory for one claim. `REPLAY` reconciles. `SILENT`, `INVALID`
and `CONFLICT` acknowledge without sending. Reconciliation `FOUND/PENDING`
claims with NULL capability: an ordinary reply may proceed, while a lost code
is marked UNCERTAIN. `FOUND/SENDING` likewise becomes UNCERTAIN; terminal
states acknowledge. A momentary NOT_FOUND after REPLAY defers through SQS.
One same-identity process retry is allowed after uncertain processing and a
NOT_FOUND reconciliation. Claim uncertainty is never retried in invocation.
Complete may retry twice with the exact same claim UUID and arguments, but
never causes another HTTP send. Unknown/malformed mutation results are
uncertain, never fabricated success.

Claim commits before the HTTP request. Replayed SENDING is UNCERTAIN, not a
send permit. The HTTP client uses a fixed `api.telegram.org` HTTPS destination,
default certificate verification, an explicit `connect()` before request,
3-second connect and at most 8-second subsequent socket timeouts reduced by
remaining monotonic budget, and a 16 KiB response bound. It sends plain text
without parse mode or redirects; code replies use `protect_content=true`.
Connect/TLS failure before request bytes proves nondelivery. Failure after
request begins, 5xx, redirect, malformed success or read timeout is
AMBIGUOUS. HTTP 200 requires `ok=true` and a positive integer message ID.
Valid 429 gives PROVEN_NOT_DELIVERED with validated `retry_after`; an ordinary
retry deferral is capped at 60 seconds and never sends before a longer required
wait or beyond age allowance. 400/403 and other definite 4xx are PERMANENT;
401/404 emit only the constant `TELEGRAM_WORKER_TOKEN_CONFIG` diagnostic. A code
reply gets exactly one HTTP attempt even after proven nondelivery; recovery
is operator cancellation and reissuance, not resend.
Lost or uncertain code delivery emits only `TELEGRAM_WORKER_CODE_REPLY_UNCERTAIN`.
Neither diagnostic includes exception text, URLs, credentials, codes,
capabilities or identities.

The worker reports `batchItemFailures`. Poison, unsupported, denied and
terminal states acknowledge. Transient infrastructure/budget/resume work
uses the actual receipt handle for ChangeMessageVisibility, initially 30
seconds, and reports the item failed. If visibility update fails it still
reports failure. An unexpected FIFO batch stops after the first retryable
item and reports that item plus all unprocessed items. No raw exception or
response body is logged or re-raised with chained context. No HTTP resend
follows uncertain completion; redelivery reconciles durable state.
If an ordinary reply is still fresh but budget falls below the send threshold
after claim, the worker completes it as proven non-delivery where possible.
A SQL `PENDING` result is deferred and reported failed, never silently
acknowledged for budget alone. Actual age expiry after claim is acknowledged
because a later receive cannot make the command fresh again.

## B2c release settings and recovery

B2c keeps resources off by default, provisions webhook-specific throttle
initially 2/s with burst 5, and configures ingress 15-second/worker 60-second
timeouts. SQS event source: FIFO batch size 1, maximum concurrency 2,
ReportBatchItemFailures, visibility 360 seconds, maxReceiveCount 6, source
retention 4 days and encrypted FIFO DLQ retention 14 days. No reserved
concurrency or hard spending cap is assumed. Restrict operator redrive and
respect retained update receipts; FIFO enqueue time resets on DLQ movement.
Configure webhook with `allowed_updates=["message"]` only after independent
BotFather creation/token setup, getMe verification against the pinned bot ID,
SSM/IAM review, V37 migration, worker-role provisioning and partial-provisioning
recovery. B2a's worker-role recovery gap remains for B2c before real use.
At B2c acceptance, measure a cold Aurora resume against worker timeout,
30-second visibility deferral and maxReceiveCount 6. Repeated cold resumes
may exhaust receives before the database becomes usable; inspect receipt
states and queue/DLQ movement rather than assuming this timing is safe.
Alarms must fit the agreed allowance; no unapproved SNS addition. Merge alone
does not activate transport. Recovery disables ingress/worker while preserving
identities, receipts, feedback and the website. Phase 9 remains open.

## Local verification history

On 2026-12-03, 28 offline Python tests passed after the final narrow
configuration and HTTP-construction fixes. Three isolated PostgreSQL tests
passed in normal order and again in a reordered run. The focused offline
Maven command passed 92 Surefire and 21 Failsafe tests; Flyway applied V37.
`git diff --check` passed. After that successful run, the B2b PostgreSQL test
was strengthened to reapply V37 after granting EXECUTE. The affected test
passed alone and all three ACL/selector tests passed in the agreed reverse
order; the successful Maven suite was not repeated because production SQL and
Java did not change. No live Data API/Telegram acceptance, cloud provisioning,
deployment, image build or broad suite was executed.

Final review corrections on the same date: unsupported but authenticated
message forms now return empty 200; low execution budget after an ordinary
claim no longer acknowledges a retryable PENDING receipt; constant token/code
delivery diagnostics and the owner-approved copy were added. The B2b SQL
fixture now fixes opposing account/link UUID order and proves that the old
link ordering selected a different account. All 32 focused offline Python
tests passed. The deterministic PostgreSQL test passed alone, then all three
selector/ACL tests passed in reverse order. `git diff --check` passed. No
production SQL or Java changes followed the previously successful Maven run.
