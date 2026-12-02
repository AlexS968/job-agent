# Phase 10.1-A — account foundation implementation handoff

Status: local implementation on `codex/phase10-1a-account-foundation` from published
`main` `41a8b6e3a17246f63f9c620420f954c532b35638` (PR #89). This is not a
deployment or an accepted multi-user service. The owner-approved lean variant in
the separately retained Phase 10.1 connection plan governs the later transport.

V34 adds immutable internal account IDs, unique feedback namespaces, external
Cognito/Telegram bindings and per-profile browse/decide grants. Telegram user and
private-chat IDs are separate 64-bit values. Grant `expires_at` and revocation are
checked in PostgreSQL by the actor resolvers; the Telegram lookup function receives
no runtime role grant in this increment. A later verified Telegram adapter must
provide the actual bot, user and private-chat identity. Callback data cannot supply
an actor. Testers have their own feedback namespace and cannot use the owner-only
web authorizer. Neither raw invitations nor a website administration panel exists.

The current browser remains backed by its verified cookie authorizer. With account
checks enabled, `/vacancies`, `/quality` and `/feedback` resolve the Cognito
issuer/sub plus profile and capability through the narrow SQL function. The owner
namespace must equal the existing Cognito sub, so `review-v1` JSON and hashes,
historical feedback and exact pending browser request UUIDs stay unchanged. The
explicit legacy-feedback binding remains owner-only. Owner report predicates
continue to use that namespace and therefore exclude tester decisions.
The account checks on `/vacancies` and `/quality` are preliminary read authorization
at lookup time; a later suspension or grant change does not revoke a response
already in flight. `/feedback` rechecks DECIDE in the INSERT statement snapshot,
after its preliminary lookup. If the grant expires or is revoked between them,
the INSERT adds no row; with no prior exact request, the existing handler returns
fail-closed HTTP 409. A previously committed exact request can still be confirmed
idempotently, without creating another decision. With the flag off, feedback retains the
original SQL, which has no V34 dependency. `/linkedin`, `/yield`, `/source-report`
and `/market-analysis` remain owner-cookie-only; account suspension does not yet
disable those reads. Static assets and `/config` are public as before. No tester
web access is added.

V34 removes inherited batch-role table/sequence defaults from its account objects
and grants no account-table privileges to the app, reader, writer or PUBLIC. The
only new runtime privilege is the reviewed Cognito resolver's EXECUTE. SECURITY
DEFINER functions use a trusted `pg_catalog, pg_temp` search path and qualified
account tables. The Telegram resolver receives no runtime EXECUTE grant here.

## Release order and recovery

1. Review and publish this increment through the normal owner process. Keep the
   existing page runtime active with `enable_account_foundation=false` (default).
2. At the coordinated Phase 10.1 release, carry V34 in the reviewed Java image.
   Apply and verify V34 with the existing migrator; never edit applied migrations.
3. Use the reviewed `infra/page/prepare_accounts.py prepare` operator path with
   the expected account/cluster, existing migrator/reader/writer credential ARNs
   and operator-verified Cognito issuer/sub/pool supplied privately through environment
   variables. It uses the established short-lived `credential_session` handoff,
   pins the exact cluster ARN, independently checks the Cognito sub and owner group,
   and compares stored owner feedback attribution before immutable bootstrap.
   Bootstrap/read-back alone cannot verify the supplied identity. The operator must
   establish control of the intended owner login through the existing trusted
   owner process before supplying issuer, pool and sub; API metadata checks cannot
   prove who is operating the terminal. It checks V34,
   creates the single owner and both profile grants,
   grants only `account_actor_for_cognito` EXECUTE to the existing reader/writer,
   then verifies both roles and capabilities. The tool does not read secret values,
   expose identifiers or grant administrative access to runtime roles. A mismatch
   stops; inspect state before retrying. `verify` rechecks without mutation.
4. Only after owner sign-in, exact pending-request recovery, grant expiry and
   owner-report isolation are confirmed in the release plan, enable the explicit
   Terraform flag and deploy the reviewed page package. A fresh plan is required
   after every configuration or state change. Phase 10.1 transport remains off.

If owner bootstrap or grant verification fails, leave the flag off and preserve
the current web access. If the activated check fails, restore the previous flag
and compatible page package through a fresh reviewed plan. Keep V34 and all
feedback; use a forward correction rather than dropping tables or rewriting
context hashes. Tester grant expiry/revocation denies new lookups but does not
erase historical decisions or retract previously delivered content.
Reactivation after suspension or revocation requires a separate explicit reviewed
operator action; a repeated bootstrap does not silently reactivate an identity.

## Local verification and remaining boundaries

Focused checks cover migration constraints and function access in isolated
PostgreSQL, the owner namespace and pending-browser compatibility, tester expiry,
revocation and report isolation, the guarded INSERT with active/expired/revoked/
browse-only/wrong-namespace grants, effective function ACLs, operator ordering and
denial, and existing page
presentation/recovery behavior. No production migration, bootstrap, AWS or Telegram
call is part of this implementation. Actual Telegram invitation approval, runtime
credential/role, transport, cards and owner-managed tester administration belong
to later 10.1 increments. Broad security/artifact and cloud checks remain the
agreed end-of-phase release gates.
