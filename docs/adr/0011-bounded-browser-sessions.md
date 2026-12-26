# ADR 0011: bounded server-side owner sessions

Status: accepted design; implementation locally focused-verified, review/CI and cloud acceptance pending.

## Decision

Use the existing Python page deployment plus one session Lambda and one on-demand,
encrypted DynamoDB table. Cognito Lite password/TOTP remains the sign-in authority.
An opaque 256-bit `__Host-` Secure/HttpOnly/SameSite=Lax cookie names a session;
only its SHA-256 hash is stored. OAuth tokens never reach JavaScript or browser
storage. The server stores the refresh token and validated minimal access claims;
the access/ID token bodies are discarded after verification. Session rows and tokens
are protected by DynamoDB encryption and the session-only IAM role, not SQL roles.

The absolute lifetime is two hours from successful callback completion. Refresh
and activity do not extend it. DynamoDB TTL only cleans up expired records. Every
new authorization uses a strongly consistent item read, checks active state and both
session/access expiry, and requires validated owner membership. API Gateway REQUEST
caching is disabled. The authorizer performs no OAuth calls or refresh effects.
It returns only versioned issuer/subject, owner membership and expiry context.
Reader/writer Lambdas accept this context only; browser identity headers and the
former JWT-header route are not alternate authorities.

Server-side code+PKCE uses five-minute browser-bound flow state, an atomic callback
claim and a transaction coupling flow completion to session creation. Cancellation
fences callback completion; a completed flow retains the resulting session hash so
logout can revoke a session even after a lost callback response. Callback/code
exchange is single-use. An uncertain exchange requires a fresh sign-in, never an
automatic exchange replay. Redirects are fixed; token/JWKS HTTP redirects are denied.

Refresh conditionally claims one owner with a 25-second lease, makes one OAuth
request and verifies RS256 Cognito access claims with PyJWT/cryptography. Explicit
issuer, client_id, token_use, signature, time and owner-group checks are required.
An abandoned lease or uncertain response becomes uncertain and requires sign-in;
no automatic reuse of a possibly rotated token. Logout/revocation changes the item
version and removes token material, fencing late refresh. Already admitted requests
may finish: logout does not cancel a committed feedback write.

All mutations require exact Origin and non-simple headers. Feedback, refresh and
logout require session-bound CSRF; login requires same-origin explicit login intent.
Callback instead requires browser-flow binding and state. Session bootstrap works
while access is expired and returns only identity/expiry/CSRF metadata. Expired,
refresh-required and temporary storage/provider failures remain distinct. Protected
reads may recover once after refresh; feedback writes are never automatically
replayed. Existing issuer/subject pending-decision namespaces, UUIDs, payloads,
explicit rejected-request retirement and owner isolation are preserved.

## Consequences

One Lambda and one pay-per-request table add billable operations, without Aurora
authentication wakeups or always-on infrastructure. No free-tier or zero-cost claim.
Linux native JWT dependencies require a reviewed pinned bundle and artifact checks.
No DB migration, new SQL grant, schedule change or application image is required.
A fail-closed shared rollout must switch the authorizer, context consumers, lifecycle
routes, callback and browser assets together. This is separate from cloud acceptance.
See the [page release procedure](../PHASE_6A_PAGE.md#phase-9c-step-5-bounded-browser-sessions).

References reviewed once on 2026-11-30:
[AWS HTTP API authorizers](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-lambda-authorizer.html),
[Cognito refresh rotation](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-refresh-token.html),
[DynamoDB transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html).
The approved PyJWT documentation fetch failed; no second external lookup occurred.
A separately approved release-note check and final Linux import/dependency audit
subsequently passed; results and limits are recorded in the page release procedure.

Review clarification (superseded for rotation by the Lite correction below): the
initial design explicitly excluded `ALLOW_REFRESH_TOKEN_AUTH` while enabling
rotation; hosted OAuth code sign-in is unchanged. A new session for the
same subject is also a new browser authority. Compare existing session-stable
metadata in memory, fence old operations and restore the app owner namespace via
an explicit callback. Reconcile terminal refresh results through the authoritative
session endpoint; bounded concurrent-refresh polls and temporary storage failures
are not proof of logout. Feedback POST is never replayed automatically.


## Lite compatibility correction — 2026-11-30

The account's UpdateUserPoolClient call rejected refresh-token rotation with
`FeatureUnavailableInTierException` in Cognito LITE. Keep LITE and explicitly set
rotation to DISABLED; retain the reviewed `ALLOW_USER_SRP_AUTH` explicit flow and
hosted OAuth code+PKCE. Server-side refresh uses `/oauth2/token`, not the
`REFRESH_TOKEN_AUTH` SDK flow. A successful response may omit `refresh_token`;
the existing runtime retains the previously stored token. Refresh changes access
expiry, never the absolute two-hour session deadline. No token/client secret is
added to the browser. CSRF, authoritative revocation, conditional refresh ownership
and logout/callback fences remain unchanged. An uncertain refresh still requires
sign-in; disabling rotation does not authorize blind retries.

This is a local compatibility correction, not an AWS-verified recovery. The partial
rollout left private routes behind the old JWT authorizer while feedback expects
cookie context and fails closed. After merge/CI, create a fresh recovery plan with
`AWS_PROFILE=job-agent` and the retained private release overrides; never reuse the
failed saved plan. Restore the complete cookie boundary and verify hosted login,
access-only refresh, absolute expiry, logout and denied access. Reuse the reviewed
image/session ZIP; do not repeat V30–V33 migrations or completed grants. See the
[recovery record](../PHASE_6A_PAGE.md#cognito-lite-partial-rollout-recovery--2026-11-30).

## Transitional origin selection (2026-12-26)

For [the domain transition](../CUSTOM_DOMAIN.md), the proxy and uncached REQUEST
authorizer both require the exact gateway domain. The configured execute-api
PAGE_URL remains the recovery origin. The only permitted additional origin is
https://jobs.alexsablin.dev when explicitly enabled. Client Host and forwarded
headers cannot select it. Login, exchange and callback use the selected origin.
Keep existing Origin, login intent, CSRF, owner, state, PKCE and expiry checks.

Host-only cookies isolate browser sessions. A manually copied bearer credential
has no server-side host binding. No origin is stored in either record type and
no cross-host synchronization occurs. Finish pending writes on their original
host before switching. Separate sessions require separate logout.

### Same-site sibling origins

HTTPS alexsablin.dev, www.alexsablin.dev and jobs.alexsablin.dev are same-site
but cross-origin. SameSite=Lax alone cannot prevent a sibling from sending a
request with a jobs cookie. A Secure, Path=/, host-only __Host- cookie prevents
a sibling from setting that cookie for jobs. Both gateway paths select the
target from requestContext.domainName. For mutations check exact Origin plus
the existing route-specific login intent or session CSRF token. A valid token
cannot compensate for a foreign Origin. For reads preserve the same-origin
policy and lack of credentialed CORS. Never treat CORS as write protection.
