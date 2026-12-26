# Custom HTTPS domain transition

Owner decision, 2026-12-26. Target **https://jobs.alexsablin.dev** before
Phase 10.4. This runbook is for a separately authorized installation. The local
change does not establish that the domain is live. Keep the existing AWS URL
available throughout stabilization. [Retirement](#retirement-assessment)
requires a separate decision.

## Boundaries

One backend PR, no frontend release. Both names route to the same regional HTTP
API in us-east-1, with a root mapping to the existing automatic $default stage.
No additional distribution, hosting, hosted zone, account or storage service.
The [session contract](adr/0011-bounded-browser-sessions.md) uses exact gateway
domain selection on the proxy and authorizer. No Host/forwarded trust, origin
reflection, CORS relaxation, broader HSTS policy, token transfer or record
migration. Keep the Page environment unchanged. Session PAGE_URL remains the
execute-api HTTPS origin without a trailing slash. Host-only cookies isolate
browser sessions, but do not bind manually copied credentials server-side.
Finish any pending writes on the original origin before switching. Each host
has separate browser storage and needs its own login and logout.

HTTPS siblings (apex, www and jobs) are same-site but distinct origins.
A browser can send cookies to jobs on a sibling-initiated request. SameSite
alone is insufficient. Require the exact gateway domain and mutation Origin,
route-specific intent or CSRF, host-only __Host- cookies and no credentialed
cross-origin response access. Check the actual gateway as well as Lambda.

## Production order and hard stops

1. **Review and authority.** Verify the exact reviewed head, merge base and
   source digest. Compute the temporary backend RELEASE_AUTHORITY_APPROVAL
   with infra/release/authority.py against that base (the Git helper strips
   surrounding whitespace). Check that no other approval is occupied. Owner
   sets the exact repository variable **before the first PR CI trigger**
   (before pushing to an existing PR, or before opening a new one). Retain
   through main release verification only. Recompute on any base/head change.
   Require green CI including connected compatibility against the pinned
   frontend, current security checks and zero open new-code Sonar findings.
   Verify the deployment baseline used for main CI still produces the same
   fingerprint. No change to plan_scope, role trust, workflows or protections.
2. **Organizational freeze (Option A).** Leave GitHub Actions and automatic
   delivery enabled. Confirm both repositories are frozen for merges. Require
   zero running, queued or waiting conflicting workflows and no planned manual
   production dispatch, restore, release rerun or concurrent infrastructure
   operation. Maintain these restrictions through D2 and IAM installation. Choose a window clear of scheduled
   processing and BUG-012 verification. Do not pause or trigger them. Recheck
   both heads, protections, queues, latest successful deployment, completed
   journal, absence of recovery_required, release/active.json and state lock.
   Compare the private release/last.json and configuration.json content hashes
   and ETags, account, region, API, stage, Cognito client, resource inventory,
   pointer body/ETag, frontend revision and all asset hashes to the approved
   receipt. Check the original HTTPS origin in both repositories. Reconcile
   any differences before proceeding. Never publish state, plans or inputs.
   Monitor both queues and locks throughout. On conflict stop advancing at the
   next safe checkpoint. Never interrupt an uncertain apply blindly. Reconcile
   workflow identities, controller journal, locks, live infrastructure and
   state before resuming. Keep Terraform locking enabled throughout.
3. **Reproduce the installed runtime.** The authorized D2 operator uses the
   pinned reviewed PR, production backend configuration, Terraform 1.17.1,
   locked AWS 6.71.0 and archive 2.8.1. Verify lockfile digest, state key,
   VersionId, ETag, serial and lineage and absence of conflicting resources.
   Use the controller's exact input construction in Controller.prepare and
   stage_archives. Copy private inputs, pin last.json image_digest, actual
   release_telegram_mapping_enabled, release_telegram_ingress_concurrency
   and frontend_release_bucket. Fetch the four existing artifact keys from
   last.json. Compare SHA-256 with that manifest and live Lambda CodeSha256
   (including any additional functions sharing the Page archive). Set
   release_archive_paths to the following paths relative to infra/terraform.
   Never substitute rebuilt archives or the candidate Session ZIP.

   | Manifest key | Path |
   |---|---|
   | page | `./.vacancy-page.zip` |
   | session | `./../page/session/.session.zip` |
   | worker | `./.telegram-worker.zip` |
   | ingress | `./.telegram-ingress.zip` |

4. **D2 saved plan.** Source tests establish configuration intent. Offline
   validate checks schema and references. Only the reviewed production saved
   plan establishes actual changes. Within the existing Cognito client compare
   before/after fields and allow only callback_urls and logout_urls to change.
   Use the owner installation identity, with separately
   verified creation, read, tagging and Cognito rights. Use only a temporary
   `-var=custom_domain_primary=false` override with the pinned inputs. Do not
   persist the override. Record the private input and saved-plan hashes.
   Inspect the complete private plan JSON. Require exactly these managed
   changes, no drift, imports, replacements, deletions, unreviewed unknowns,
   Lambda changes, webhook, IAM, task or schedule changes. The primary output
   must still resolve to the original AWS URL. Stop on any mismatch.

   | Address | Only allowed D2 action |
   |---|---|
   | aws_acm_certificate.jobs[0] | Create one public DNS-validated certificate for jobs.alexsablin.dev |
   | aws_acm_certificate_validation.jobs[0] | Create validation waiter, 45 minutes |
   | aws_apigatewayv2_domain_name.jobs[0] | Create Regional TLS 1.2 domain using that certificate |
   | aws_apigatewayv2_api_mapping.jobs[0] | Create root mapping to the pinned API and $default |
   | aws_cognito_user_pool_client.page[0] | Update in place, adding only https://jobs.alexsablin.dev/auth/callback and https://jobs.alexsablin.dev/ to the respective URL sets |

   Preserve the old callback and logout URLs, OAuth settings and client ID.
   Recheck head, locks, serial/lineage, assets, private inputs and plan hash
   immediately before the separately authorized saved-plan apply. Keep state
   locking enabled. The installation actor performs all initial reads.
5. **DNS validation during apply.** In Porkbun open DNS records for alexsablin.dev.
   Save prior exact jobs records and TTLs. The observed parking wildcard and
   jobs answer do not prove an explicit jobs record exists. Do not edit the
   wildcard, apex, www, mail, nameservers or unrelated subdomains. Check CAA
   and any existing validation record. In ACM DescribeCertificate for the new
   ARN select the exact domain's ResourceRecord. Verify type CNAME. If Name
   is `_TOKEN.jobs.alexsablin.dev.`, enter Host `_TOKEN.jobs` (Porkbun appends
   the zone), Answer equal to the full Value, for example
   `_VALUE.acm-validations.aws.`. Use the actual returned values. Stop if a
   different record conflicts. Verify the resulting FQDN and target on all
   authoritative servers and a recursive resolver. A validation child may
   suppress inherited wildcard parking at jobs until routing is installed.
   Wait for ISSUED, AVAILABLE and the correct mapping. **Retain validation**
   throughout the certificate lifecycle. Monitor renewal notices, DNS and
   expiry. Keep the certificate in use.
6. **Install the read delta below** after reconciling D2 state and before
   either release role needs to refresh it. Verify the mapped domain before
   changing routing, for example with
   `curl --connect-to jobs.alexsablin.dev:443:TARGET:443 --fail https://jobs.alexsablin.dev/`
   using the actual Regional target. Require 200 without redirects, trusted
   chain, valid dates, hostname and pinned assets. Never disable verification.
7. **Route.** Before routing and again before merge, verify D2 state,
   IAM readback, both queues, absence of release and Terraform locks, the
   reviewed revisions and the unchanged pointer. Confirm both origin variables
   are still on AWS before transition. Replace only an explicit conflicting jobs record if necessary.
   Type CNAME, Host `jobs`, Answer the exact API Gateway
   domain_name_configuration.target_domain_name (hostname only), TTL 600
   seconds if available. No URL forwarding. Verify authoritative and recursive
   CNAME answers, allow the previous TTL to expire and repeat HTTPS checks.
   Until Session ships, use only AWS for login. The old Session package checks
   the AWS Origin, even though static content is already available on jobs.
8. **Switch monitoring then merge.** Under the freeze change backend then
   frontend FRONTEND_SITE_ORIGIN to `https://jobs.alexsablin.dev` without a
   slash. Read back both on jobs. Recheck pointer and content before owner
   merge. Permit only the reviewed backend merge and its automatic delivery.
   Ordinary main CI packages the new Session. Normal CD defaults to true.
   Expect the five installed addresses to be no-op, only page_session code
   and environment plus telegram_worker environment to update in place, and
   vacancy_page_url to change. Worker depends on Session so new links follow
   its update. The Worker ZIP stays identical. No Page, ingress, Java, DB or
   schedule change. Prepare runs the normal plan. Deploy checks state and the
   frontend fence, runs its diagnostic refresh-only plan and applies only
   the bound release plan. No manual gate is added. A differing automatic
   release result is an incident to reconcile, never a reason to widen guards.
9. **Acceptance.** Complete the checklist below. Confirm main CI, release
   baseline and journal, remove only the matching temporary fingerprint and
   lift the freeze. Confirm ordinary refresh on the next real release. No
   test-only deployment or recurring approval.

## Exact read delta and recovery

The 2026-12-26 preflight found the release-role reads missing. After D2,
compare the private raw Terraform state with ACM and API Gateway readback.
Require the pinned account, certificate ARN, hostname, mapping ID, API and
stage. Verify the live certificate is ISSUED and attached to the AVAILABLE
Regional TLS 1.2 domain. Verify the mapping has no key and routes to the
pinned API's $default stage. Recheck lineage, serial and configuration hash.

From the reviewed checkout use a trusted Python environment with the release
dependencies. Set PRIVATE_DIR to a protected directory outside Git holding
state.json (the reconciled raw Terraform state with top-level resources, not
show JSON) and configuration.json (the pinned controller configuration).
Use a new private directory per installation attempt. Keep the inputs private.
This offline step prints only the policy SHA-256 and refuses to overwrite.

```bash
(
  set -eu
  umask 077
  python3 -B - "${PRIVATE_DIR:?private directory required}" <<'PYTHON'
import json
import sys
from pathlib import Path
from infra.release.bootstrap import custom_domain_policy
from infra.release.core import digest, encoded

root = Path(sys.argv[1]).resolve(strict=True)
if root.is_relative_to(Path.cwd().resolve()):
    raise SystemExit("Private directory must be outside the checkout")
state = json.loads((root / "state.json").read_bytes())
config = json.loads((root / "configuration.json").read_bytes())
data = encoded(custom_domain_policy(state, config["api_id"]))
target = root / "job-agent-release-jobs-read.json"
with target.open("xb") as output:
    output.write(data)
if target.read_bytes() != data:
    raise SystemExit("Policy readback mismatch")
print(digest(data))
PYTHON
)
```

Install only the unedited output after separate authorization. Version
2012-10-17 must contain exactly two Allow statements, each restricted by
StringEquals on aws:RequestedRegion = us-east-1. Compare the rendered
resources with the live readback. Permit only acm:DescribeCertificate and
acm:ListTagsForCertificate on the exact certificate ARN, and apigateway:GET
on the exact /domainnames/jobs.alexsablin.dev ARN and its single
/apimappings/{id} ARN. Never fill in IDs by hand. Recheck the file digest
immediately before installation. Read the default policy version back, decode
the document, compare it with the rendered JSON and verify both attachments.

An absent installation contributes no reads to normal bootstrap. Standalone
rendering always requires the full set. Incomplete, deposed, ambiguous or
tainted state may block ordinary bootstrap regeneration too. Reconcile
actual state and live resources, confirm certificate and mapping identities,
resolve incomplete or tainted instances under an authorized plan and render
successfully before continuing. Never edit state to manufacture a valid set.

The existing mapping has an ID. No collection listing is assumed. If the
provider actually needs a collection GET or another action, stop and present
the denied action and exact path. Do not grant a wildcard. Preserve the old
role documents and attachment lists. Check policy quotas, boundaries and
owner authority. Use a single new, separately named customer-managed policy
(job-agent-release-jobs-read) with only this delta. Require name absence or
an exact verified same-operation replay. Attach only to the two roles.
Never rewrite installed inline policies or rerun the full bootstrap installer.
Future policies() rendering includes these reads. Compare effective statements
and reconcile duplicate attachments before any future bootstrap migration.

Verify policy version/hash and attachments, simulate each allowed read and
denials for foreign certificates, other hosts and mappings and write/delete
on these resources. Confirm existing API access and trust unchanged. Verify
actual reads in the respective release jobs. Simulation is insufficient to
establish effective access. On uncertain writes read back first. For abort
detach only verified new attachments and delete only the matching unattached
policy under separate approval once no refresh needs it. Never revoke required
reads while the new resources remain in managed state.

## Recovery matrix

Keep both queues frozen until state, source and routing agree. Preserve the
private approval, artifacts, journal, Terraform and DNS evidence. Never clear
an uncertain lock, force-unlock, edit state by hand or replay a blind write.

| Failure | Response |
|---|---|
| Validation delayed or failed | Keep AWS primary. Check name suffix, value, CAA and ACM status. On timeout reconcile certificate, waiter, client and state. A fresh exact residual plan needs renewed authorization. Do not request a duplicate certificate. |
| Partial apply or Cognito error | Compare actual resources and URL sets to pre-state, state serial and plan. Check AWS login. If ownership, import or update outcome is unclear, stop for explicit reconciliation. Continue only from the same head with an approved residual plan, or abort. |
| IAM incomplete | No merge. Read back policy and attachments, resolve missing rights without increasing scope. Keep required reads until state is reconciled. |
| DNS/TLS or static mismatch | Keep AWS for healthy sessions. Before withdrawing routing restore both repository origins and verify. Restore only the recorded jobs record, or remove only the new exact CNAME if none existed. Retain validation. Confirm actual answers, since wildcard inheritance can change. |
| One GitHub update succeeded | Keep freeze. Finish and read back both only if both hosts pass static checks, otherwise restore both prior values. Do not merge on a split configuration. |
| Installed, PR abandoned or rejected | Old main can propose destructive changes. Restore GitHub origins first, withdraw jobs routing, wait out caches, verify AWS. With separate owner approval use the pinned pre-change main and identical artifacts/inputs for an exact saved abort plan. Allow only removal of the migration-created resources actually present and restoration of the original Cognito URL sets. Reject every other change. Verify state, DNS, client and AWS recovery. Clean up the matching IAM delta and fingerprint only when safe. |
| Cutover release failure or uncertain lock | Inspect the original release, owner, journal, live hashes, saved plan, state and pointer. Use [existing recovery](FRONTEND_DELIVERY.md) only. Never deploy a competing release. For known pre-apply failure reconcile and resume or abandon through the controller. An unknown apply remains locked until proven. |
| Post-merge routing or Cognito fault | Use AWS only after confirming it works. Return both checks to AWS if necessary. A canonical-link reversal requires reviewed configuration delivery. Do not drop a working callback. Reconcile any installed-but-unreleased state before unfreezing. |
| Shared Session fault | Both names can fail. Infrastructure classification precludes automatic Lambda rollback. Resume verification of the original operation only when safe. For confirmed apply done, smoke_failed, no rollback intent and verified owned lock, the owner's accept-failed-request requires the original SHA/run, actual hashes, plan/state, restored processing, Flyway and ACL checks. It records recovery_required and a failed outcome. Deliver a reviewed forward fix through the controller. Never declare success from that recovery marker. |

## Separately authorized live acceptance

- Verify authoritative DNS, regional mapping, certificate chain/SNI, expiry,
  both HTTPS roots, no redirect, CSP, nosniff, fresh HTML and immutable versioned
  JS/CSS. Verify X-Frontend-Version, exact bytes against pointer hashes, revision
  marker and the icon actually referenced by the client. Check /config.
- Verify anonymous denials for vacancies, Skills, Source Report and Market
  Analysis. On each host verify fresh owner login, correct callback and return
  host, authenticated reads and four screens, refresh, expiry and logout.
  Check host-only Secure/HttpOnly/SameSite cookies, independent sessions,
  rejection after revocation and no cross-host login. Confirm valid trusted
  gateway contexts via successful proxy and authorizer behavior. Verify foreign
  Origin and missing-CSRF rejection without changing real decisions. Never
  export cookies, tokens, state or private page bodies.
- From both HTTPS sibling origins (apex and www), use an authorized controlled
  probe with an isolated session. Verify denial even with valid CSRF and a
  session cookie on the target. Use a harmless synthetic request with no
  business write, never inject credentials into sibling pages. Inspect OPTIONS,
  successful reads and denials for unexpected Access-Control-Allow-Origin or
  Access-Control-Allow-Credentials. Check __Host-, Secure, HttpOnly, SameSite=Lax,
  Path=/ and no Domain. Confirm logout on one host leaves the other intact.
- Open an existing AWS link and a newly generated jobs link, including the
  Skills deep link. Check ongoing Telegram delivery and unchanged registered
  AWS webhook with owner authorization. The root mapping exposes the same
  secret-protected route on both hosts. Do not send live test updates or
  change registration without approval.
- Verify both pipeline origins and protections, connected check on the exact
  consumer, deployment marker, completed journal, released locks, updated
  Session ZIP/hash, unchanged Page, Worker and ingress bytes, expected URLs,
  pointer and ETag, no unexpected pauses, billing or provider activity.
  Observe the next normal frontend publication independently.

## Retirement assessment

After migration, inventory wildcard dependencies and confirm explicit DNS
records for every needed service. The owner intends to remove unnecessary
Porkbun wildcard parking only after that check and separate authorization.
Preserve apex, www, mail, validation, jobs and nameservers. Wildcard removal
does not replace sibling-origin protections.

After seven verified days, reassess with the owner. There is no timer.
The intended sole public application address is jobs.alexsablin.dev.

| Dependency | Consequence |
|---|---|
| Terraform vacancy_page_url and Worker TELEGRAM_WEBSITE_URL | New links switch at cutover. telegram_browsing renders website buttons, comparison links and assessment query parameters with #skills. telegram_digest adds #skills. Historical Telegram messages, bookmarks and shared links remain on AWS. Cached messages can outlive stabilization. |
| Session PAGE_URL, OAuth login/exchange/return and Cognito | AWS recovery still needs both URL pairs. Page retains its unused PAGE_URL. Existing host-only sessions, in-flight callbacks and pending writes cannot move to jobs automatically. |
| Gateway, Lambda, IAM and webhook | Disabling execute-api affects the **entire** HTTP API. The operator validates the AWS webhook URL. Keep it and secret-token verification. Changing the registration, operator checks or machine clients needs separate approval and readback. Domain reads remain necessary for Terraform. |
| Publication and monitoring | Verify both FRONTEND_SITE_ORIGIN values, backend contract.live and controller smoke, frontend scripts/release.py, Terraform outputs, operator probes, external bookmarks and any owner monitors. API-stage alarms aggregate hosts. No proof of absence of external consumers. Redirects fail release checks. |

First inventory residual browser and machine traffic without logging query
strings or credentials. Decide the support window for historical links, whether
to offer a fixed signpost and which recovery endpoint replaces AWS. If required,
redirect only an anonymous safe root GET to a fixed jobs URL after checking
fragment inheritance. Never forward query strings, OAuth callbacks, cookies,
authorization, state, write requests or arbitrary targets. Deep links can lose
context. A server cannot inspect a fragment. Prefer an explicit clean link
when safety is uncertain.

Retire legacy browser entry and login separately from webhook service. Review
per-host route behavior, let sessions and flows drain, replace recovery config
and remove only the legacy Cognito pair and browser allowance. Migrate and
verify the webhook and all other clients before considering a separately
reviewed API endpoint disable. Disabling now is unsafe. With the default
endpoint disabled old links fail and cannot redirect there. Expect a future
Session/route, operator and Terraform change with a new D2 review where needed.
Reusing this API and certificate implies no additional hosting subscription.
Traffic, logs and future release checks remain usage-based.

## Cost and scope

Expect two principal plans/applies (installation and normal delivery), one
normal refresh-only plan, one IAM amendment and one coordinated acceptance.
No production Java build or push if the baseline is available. CI still builds
its bootstrap test image per run. Baseline lookup failure can select all
components. Stop and report unexpected Java selection, a frontend dependency,
extra infrastructure cycles or cost expansion. Integrated non-exportable public
ACM and existing regional routing require no new hosting or paid DNS zone.
Estimated incremental AWS installation cost below USD 1, excluding normal
domain renewal, ongoing requests, logs and CI usage. This is not a billing
measurement. No purchase is authorized.
