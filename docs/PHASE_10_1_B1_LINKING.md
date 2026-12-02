# Phase 10.1-B1 Telegram connection contract

Status: local implementation, pending independent review and coordinated release.
V35 is additive. B1 does not deploy Telegram transport, worker credentials or a
website administration panel. The existing browser path remains available.

## Protected operator workflow

Use `infra/page/prepare_telegram_links.py` only from a reviewed operator session.
It reuses the `prepare_accounts.py` credential convention and requires its eight
`PAGE_*` target/identity variables. Preflight checks the AWS account, exact cluster
ARN and Data API, independent Cognito owner identity/group, owner feedback subject,
and successful V34 and V35 migration records before mutation. The existing
`TELEGRAM_EXPECTED_BOT_ID` and `TELEGRAM_BOT_USERNAME` are required for
issue/confirm and must be independently verified by the operator against the
intended bot before use. They are target evidence, not worker credentials.
The privileged migrator credential is an administrative limitation, not a runtime
credential or protection against a malicious database administrator. Never run
real issuance or confirmation from an AI-agent session.

Operations are `owner-account`, `create-tester --key UUID --expiry absolute-ISO-8601`,
`issue --account UUID --bot numeric-id --bot-username verified-name --user
numeric-id --purpose OWNER_CONNECT|TESTER_CONNECT`, `inspect --link UUID`,
`cancel --link UUID`, `cancel-open --account UUID`,
`confirm --link UUID --bot numeric-id --user numeric-id
--purpose ...`, `disconnect-owner --account UUID`, and `revoke-tester --account
UUID`. Confirmation reads its 64-hex-character code from hidden terminal input.
The operator obtains the owner UUID with `owner-account` after the same verified
target/identity preflight; it reads `account_actor_for_cognito` for the verified
owner subject and an existing owner BROWSE grant. It fails closed if unavailable.
No raw SQL or new administration service is required. Non-success results exit
nonzero. Operator output must not be captured in logs:
successful issuance prints a single deep link containing the raw token. Lost raw
token requires cancellation and new issuance. If the issuance response or public
link ID was lost, `cancel-open --account UUID` atomically cancels the account's
one open link without needing that ID; then issue a new link. If no open link
exists, it returns `NOT_FOUND`. An uncertain code delivery also requires
cancellation and new issuance. `inspect --link UUID` is protected but is not a
pure read: it may lazily expire an overdue link and clear its verifier.
If the tester-creation response was lost, replay its original UUID key and
exact absolute expiry to recover the same tester account UUID without extending
the grants.

Obtain the intended Telegram numeric user ID through independent trusted evidence
before issuing a link. A supplied bot username is only a deep-link destination;
the numeric bot ID is the database identity and must match the configured bot.
The operator sends the link through the intended independent channel. The bot
shows the capture code only in the candidate's private chat. The person returns
the code through an independently known channel. After confirmation they send
`/status`; B1 sends or enqueues no notification.

The tester request key is a UUID. The canonical fingerprint is SHA-256 over UTF-8
`v1|<key>|<UTC epoch microseconds>|alex-at:BROWSE,DECIDE;alex-de:BROWSE,DECIDE`.
An identical replay resolves before checking whether the expiry is now past;
it returns the original account without grant extension. Another request using
the same key returns `CONFLICT`. At most one ACTIVE tester is allowed. V34's
global Telegram identity uniqueness remains after revocation. Relinking a
revoked pair returns `IDENTITY_REVOKED`; reviewed same-account reactivation is
reserved for 10.1-D.

## SQL interface and transaction boundary for B2

The B2 worker needs only `EXECUTE` on
`public.telegram_capture_link(text,bytea,bigint,bigint)` and
`public.telegram_connection_status(text,bigint,bigint)`. B1 deliberately does
not create the worker role or secret. No direct account/link/identity/audit table
access or administrative function execution is permitted. Grant these two
functions only after migration, role/secret review and isolated role verification.

At admission, B2 uses a deny-only numeric-user allowlist built from independently
verified owner, tester and pending expected IDs. Configure it before sending a
link. Retain users with expired grants so they can request `/status`. Empty,
invalid or unavailable configuration fails closed; strangers are silently
rejected before queue or database access. Allowlist removal is not revocation:
PostgreSQL remains authoritative. B1 does not provision this allowlist.

Capture accepts the configured canonical bot ID, SHA-256 digest of the
single-use start token, positive 64-bit user ID and equal private-chat ID. A
worker never supplies or guesses purpose: SQL reads the link's stored purpose
and verifies that it matches the locked account role. A
wrong user returns `MISMATCH` without audit or receipt. A successful capture
returns `OK`, public link UUID and a 64-hex-character code once. Repetition
returns `ALREADY_CAPTURED` and no code. B2 must commit capture and its transport
update receipt in **one transaction**; never split them into Data API autocommit
calls. Send the code to that private chat only after commit. A crash after commit
can lose the code. An uncertain code-bearing send is never blindly retried;
the operator cancels and issues a new link. No code or token enters receipts,
queues, DLQ, logs or reply intents. The verifier is
`sha256(UTF8(<lowercase canonical link UUID> || ':' || <lowercase 64-hex code>))`.

`telegram_connection_status` returns one static state and no identifiers:
`PENDING_CONFIRMATION` for the valid captured pair, `ACTIVE` for an active
identity/account with a current BROWSE grant, or `GRANTS_EXPIRED` when at least
one non-revoked BROWSE grant exists but all such grants expired. It returns no
row for unknown, suspended, revoked, cancelled, lapsed, or no/only-revoked
grants. An existing identity pair takes precedence over another account's
pending link; pending cannot mask a denied identity. B2 must re-resolve actor
and grants for every protected command; link
possession and allowlist admission never grant vacancy access.

`telegram_confirm_link(uuid,text,text,bigint,text)` is operator-only. Its fifth
wrong code returns `LOCKED`, committing the attempt; a later correct code cannot
unlock it. A malformed code that reaches SQL during a valid captured window
also consumes an attempt. The operator tool validates code shape before SQL;
the long code should be pasted through hidden input rather than retyped.
Expected-user mismatch or deadline failure does not consume an
attempt. Capture deadline is 15 minutes after issuance; confirmation deadline
is 30 minutes after capture. SQL uses `statement_timestamp()` for each call and
lazy terminal expiry. It locks account, link, then identity state; global unique
indexes guard concurrent claims across different accounts. There is no cleanup
scheduler, rotation, resend, grant extension or reactivation in B1.

Operator outcomes are bounded to `OK`, `REPLAY`, `NOT_FOUND`, `EXPIRED`,
`CANCELLED`, `WRONG_STATE`, `LOCKED`, `MISMATCH`, `IDENTITY_REVOKED`,
`IDENTITY_IN_USE`, `ACCOUNT_SUSPENDED`, `LIMIT_REACHED`, `CONFLICT`,
`ALREADY_CAPTURED`, `WRONG_CODE`. The operator-only `cancel-open` has the same
account/link locking order and returns OK, NOT_FOUND or EXPIRED. Create uses OK/REPLAY/CONFLICT/EXPIRED/
LIMIT_REACHED/MISMATCH; issue uses OK/NOT_FOUND/ACCOUNT_SUSPENDED/MISMATCH/
CONFLICT/IDENTITY_IN_USE/IDENTITY_REVOKED; capture uses OK/NOT_FOUND/MISMATCH/
ACCOUNT_SUSPENDED/EXPIRED/ALREADY_CAPTURED/CANCELLED/LOCKED/WRONG_STATE; confirm
uses OK/NOT_FOUND/MISMATCH/ACCOUNT_SUSPENDED/EXPIRED/WRONG_CODE/LOCKED/
IDENTITY_REVOKED/IDENTITY_IN_USE/CANCELLED/WRONG_STATE. Cancel and revocation
return OK or safe replay/terminal outcomes. Audit records only event type,
link/account references, outcome and timestamp. It contains no token, code,
digest, verifier or raw exception text.

## Release and recovery

B1 has zero image builds/pushes, Terraform plans/applies, AWS/Telegram calls,
production migrations or secrets provisioned. B1 and B2 are separate PRs with
no intermediate deployment. B2's migration numbers follow merged B1 to avoid
collisions. Coordinated release order: migration and existing owner-account
prerequisites, reviewed operator bootstrap/verification, narrow worker grant,
then transport activation. Recovery retains additive migrations, identities,
feedback and the browser path while transport stays disabled. Do not roll back
historical data to undo a Telegram message. Phase 9 remains open.
