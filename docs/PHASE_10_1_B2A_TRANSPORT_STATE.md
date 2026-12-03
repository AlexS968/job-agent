# Phase 10.1-B2a Telegram transport state contract

Status: merged in [PR #92](https://github.com/AlexS968/job-agent/pull/92),
main merge `db2014041373ecf033f03a7000bacb0009aa7852`. B2a adds V36 and
protected worker credential tooling. It sends no messages and performs no cloud provisioning.
The B1 direct-capture/status worker grant recommendation is superseded by this
four-function interface; V35 is not changed.

## Processing and exact normalization

The future B2b ingress admits only independently allowed numeric users before
queue or database access. It parses Telegram text without storing the original
update body. `/start <token>` becomes `START_LINK` with the 32-byte SHA-256 token
digest; `/status` and payload-less `/start` become `STATUS` with a SQL NULL
digest. Unsupported commands do not call SQL. Bot ID is canonical positive
decimal, update ID is a nonnegative bigint, and user/private-chat IDs are
positive equal bigints. SQL rejects invalid shapes with `INVALID` and no row.

`telegram_command_fingerprint(text,bigint,text,bytea,bigint,bigint)` returns
SHA-256 bytes of the UTF-8 string
`v1|<bot>|<update>|<kind>|<lowercase digest hex or ->|<user>|<chat>`.
The literal `-` is used **only** for a NULL `STATUS` digest. `START_LINK`
requires exactly 32 digest bytes; `STATUS` requires NULL. Any NULL mandatory
field, wrong kind, noncanonical bot, out-of-range/negative ID, nonprivate chat
or mismatched digest returns SQL NULL. This normalized fingerprint is persisted,
not raw command text, token or code.

`telegram_process_update(text,bigint,text,bytea,bigint,bigint)` returns
`(outcome,message_key,ui_locale,confirmation_code,claim_capability)`. It holds
an update-scoped transaction advisory lock, checks the unique `(bot_id,update_id)`
receipt key, then invokes V35 capture/status and writes the receipt in the same
SQL statement. `OK` returns a stable key and validated account locale (`en`
fallback). A first successful capture alone returns a 64-character code and
random UUID capability. The capability is bound to the exact bot/update receipt
by a stored SHA-256 verifier; neither its raw value nor the code is saved.
`REPLAY` and `CONFLICT` return no code, capability, message or destination.
Malformed input and unauthorized/unknown senders return `INVALID` or `SILENT`
without a receipt. A legitimate V35 lazy expiry/audit transition may still
commit even when no receipt is written.

Message keys are `CONNECTION_CODE`, `LINK_UNUSABLE`,
`STATUS_PENDING_CONFIRMATION`, `STATUS_ACTIVE`, and
`STATUS_GRANTS_EXPIRED`. `LINK_UNUSABLE` is neutral for already captured,
expired, cancelled or locked links. Other rejected link states are silent.
B2b supplies reviewed English/German/Russian prose for these keys, using only
the SQL locale and never Telegram `language_code` as authority. It must not
repeat a lost confirmation code or synthesize one.

## Reconciliation and delivery

`public.telegram_update_receipts` stores bounded command identity, link and
account references, key/locale, `PENDING|SENDING|SENT|UNCERTAIN|FAILED_PERMANENT`,
at most three attempts, fenced claim UUID/time, optional Telegram message ID,
timestamps and a transient code-claim verifier. It stores no raw token, code,
capability, arbitrary text, HTTP body or Telegram profile data. Receipts are
retained indefinitely until a separately reviewed retention policy exists.

`telegram_reconcile_update(text,bigint,text,bytea,bigint,bigint)` returns only
`(FOUND,delivery_state)` for the exact normalized fingerprint, or bounded
`NOT_FOUND|CONFLICT|INVALID` with NULL state. It cannot reveal a different
actor's receipt, destination, code or capability. B2b disables automatic SDK
retries for processing and claiming mutations, uses explicit client timeouts
and one total SDK attempt, and reconciles an uncertain processing result with
the identical normalized identity. A momentary `NOT_FOUND` does not prove that
the first statement ended. Any explicit retry uses the same bot/update ID.
If the first code-bearing response was lost after commit, code delivery is
uncertain/lost; B2b does not replay it.

`telegram_claim_reply(text,bigint,text,bytea,bigint,bigint,uuid)` returns
`(outcome,claim_id,message_key,ui_locale)`. The last argument is the one-time
capability for `CONNECTION_CODE` and NULL for ordinary replies. A missing code
capability changes the receipt to `UNCERTAIN`; a wrong one returns `MISMATCH`.
The verifier is cleared on claim or terminal transition. Code claims recheck
the captured link and deadline. Ordinary claims re-resolve current account,
link and connection authorization; delayed `/status` keys may change from
pending to active or expired, and revoked/suspended identities become silent
`FAILED_PERMANENT`. A successful claim commits `PENDING -> SENDING` before an
HTTP call and returns a fresh fencing UUID. Seeing `SENDING` on redelivery
commits `UNCERTAIN` and never authorizes a blind resend.

`telegram_complete_reply(text,bigint,text,bytea,bigint,bigint,uuid,text,bigint)`
accepts the exact command identity, claim UUID, result and optional Telegram
message ID. Only a matching `SENDING` claim can finish; stale completions
return `STALE`. `DELIVERED` requires a positive message ID and becomes `SENT`.
`PROVEN_NOT_DELIVERED` returns an ordinary reply to `PENDING` only while fewer
than three attempts have been made; the third becomes `FAILED_PERMANENT`.
For code replies even proven nondelivery is `UNCERTAIN`. `AMBIGUOUS` is always
`UNCERTAIN`; `PERMANENT` is `FAILED_PERMANENT`. B2b must classify HTTP evidence:
a read timeout, post-write reset or ambiguous server response never proves
nondelivery. No SQL state promises exactly-once Telegram delivery.

The human recovery rule is: if the code has not arrived within two minutes,
cancel the link with the protected B1 operator tool and issue a new one. There
is no code resend or rotation. The one-time code-claim capability must remain
in the worker's in-memory processing result until claim and never enter a
queue, DLQ, log or replay/reconcile output.

## Privileges, operator steps and release boundary

The runtime `job_agent_telegram_worker` role is a dedicated NOINHERIT login
with no memberships, elevated flags or direct table/sequence access. Its exact
EXECUTE allowlist is `telegram_process_update`, `telegram_reconcile_update`,
`telegram_claim_reply`, and `telegram_complete_reply` with the signatures
above. It cannot call B1 capture/status, administrative linking, Cognito lookup,
bootstrap or receipt statistics. V36 revokes inherited defaults from PUBLIC,
app, page reader and feedback writer. `telegram_receipt_stats()` is operator
only and returns count, oldest timestamp and total table/index bytes.

From a reviewed human operator session, set `TELEGRAM_EXPECTED_ACCOUNT_ID`,
`TELEGRAM_CLUSTER_ARN`, `TELEGRAM_ADMIN_SECRET_ARN`, and
`TELEGRAM_MIGRATOR_SECRET_ARN` to independently reviewed targets. Run
`python3 infra/page/prepare_telegram_worker.py prepare` only after V34-V36
are applied and the exact cluster/Data API and migrator credential pass
preflight. The tool creates the role, grants the four functions, creates one
dedicated Secrets Manager DB credential, and verifies its metadata. Use
`TELEGRAM_WORKER_SECRET_ARN` with `verify` for repeat verification; an existing
role without a secret requires explicit review and `recover`. The script
redacts failures and prints no password. This privileged human tool is not a
runtime credential and does not defend against a malicious database admin.
The `stats` mode uses the same target/migration preflight and prints only
receipt count, oldest timestamp and total bytes, without granting runtime
monitoring access or changing role/secret state.
No provisioning is performed by B2a implementation or tests.

B2b implements ingress, worker, Telegram HTTP client and EN/DE/RU text. B2c
implements Terraform/IAM, SSM bot/webhook secrets, numeric-user allowlist,
webhook activation, alarms and runbook. BotFather creation and safe token setup
remain owner-operated B2 release steps. The reviewed bot design remains
mandatory for C; B2a does not modify its mock. A FIFO message moved to a DLQ
gets a new enqueue time; redrive can extend the overall replay horizon.
B2c redrive rules must respect retained deduplication state. No annual storage
or spending cap is asserted without measurement.

Merge is not activation. Coordinated release applies migrations and existing
owner-account prerequisites before worker grants or transport activation.
Recovery disables transport while preserving identities, receipts, feedback
and the existing website. No production migration, cloud call, Telegram call,
image build/push or Terraform operation occurs in B2a. Phase 9 remains open.

## Local verification and remaining limits

On 2026-12-02, the first operator-test invocation stopped at import because
system Python lacks optional `botocore`; a test-only stub was added and the
four operator tests passed on rerun. The first six-case PostgreSQL run had
five passes and one failure: the concurrent test read an empty `psql` output
line before its gate marker. Its marker reader was corrected, that test passed
alone, and all six tests passed in the agreed reverse order. The previously
successful five PostgreSQL cases were not separately rerun in normal order.
The focused offline Maven invocation passed: 92 Surefire tests and 21 Failsafe
tests, with Flyway applying all 36 migrations. The operator `stats` mode was
added after that run and checked by its focused unit test. `git diff --check`
passed before this documentation-only result update.
No live Data API, Telegram delivery, cloud role/secret provisioning, release
image, deployment, Terraform or broad verification suite was executed.
