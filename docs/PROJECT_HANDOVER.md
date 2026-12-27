# Job Agent — Project Handover Summary

## Phase 10.3 — Advisory extraction V5

Local role-aware implementation only. Development D and independent Stage C remain pending. See the [V5 operator procedure](PRODUCTION_LLM_HANDOFF.md).
Live evaluation, publication, deployment and recurring admission are separate gates.
Pause the entire batch for any incompatible rollback. Track BUG-012 independently.

## 2026-12-26 — Custom domain before Phase 10.4

The owner selected jobs.alexsablin.dev on existing Porkbun DNS. This supersedes
earlier placement and selection notes below. [Migration procedure](CUSTOM_DOMAIN.md)
covers the local implementation, temporary two-origin operation, read-only
release-role delta and abort. No installation or public cutover is implied.
Retain the validation CNAME for renewal, monitor ACM renewal notices and keep both
Cognito URL pairs until separate retirement approval. Avoid the advisory batch
and the outstanding BUG-012 production verification window.

## 2026-12-25 — Phase 10.3 model comparison and subsequent delivery

[PR #145](https://github.com/AlexS968/job-agent/pull/145) publishes the
[accepted evaluation](MODEL_COMPARISON_REPORT.md) and synthetic test harness.
Preserve the historical 180 attempts, 30 dictionary controls and corrected
vacancy-level analysis (5,000 paired resamples, seed 1032026). The original
evidence stays private. The pre-cleanup PR snapshot is `adfacfe8`.

The [subsequent implementation](MODEL_COMPARISON_REPORT.md#production-follow-up--2026-12-25)
uses a separate advisory contract. BUG-010 records the historical scanner
limitation and BUG-011 tracks vocabulary-independent interpretation. The local
milestones below are dated checkpoints, not a current deployment inventory.

## Phase 10.3 — Advisory dictionary expansion

The V62 preflight confirmed the 14-skill and 19-form baseline. The local V63 proposal adds 82 skills and retains 245 forms in total. See [the advisory dictionary handoff](PRODUCTION_LLM_HANDOFF.md) for the scope, measurement and recovery procedure.


## December 21, 2026 — Production LLM advisory implementation (local review)

The owner approved advisory Claude Haiku 5.5 extraction and dynamic dictionary
expansion with the deterministic v2 dictionary pinned. The backend V61 and
React implementation are prepared on separate branches for independent review.
Focused offline and isolated PostgreSQL results are in [the handoff](PRODUCTION_LLM_HANDOFF.md).
The consolidated D1–D3/F1–F10 correction and focused checks are in
[the targeted re-review handoff](PRODUCTION_LLM_CORRECTIONS.md).
Production activation, D2 IAM installation, connected browser verification, normal
CI/CD and owner acceptance remain pending. The completed model comparison and
its publication are separate from production integration.

## December 19, 2026 — B2 final independent delivery

Production B1 `b202bb0ac6676d4ed1a638b2e239f78fcf8a47ef` succeeded in [50531483436](https://github.com/AlexS968/job-agent/actions/runs/50531483436); S0 cleanup and
automatic F1 `170707663355df674cc3234fde9d6e39f62e6956` in [50543193696](https://github.com/AlexS968/job-agent-frontend/actions/runs/50543193696) are verified. The frontend
restored the prior immutable PR #16 version in [50545364613](https://github.com/AlexS968/job-agent-frontend/actions/runs/50545364613) and
returned to F1 in [50545934350](https://github.com/AlexS968/job-agent-frontend/actions/runs/50545934350). Readback confirmed all three live
asset hashes and access boundary, unchanged backend packages and journal, and
no release lock. The old embedded UI and legacy approval/signing controls are
retired. The [current operating contract](FRONTEND_DELIVERY.md) supersedes
transitional instructions below.

B2 is prepared from the verified backend main. It removes the temporary backend
browser journey and reader import exception, retains the real synthetic API,
checks out the exact published frontend source revision, corrects N1 and rejects
empty static objects. Independent focused review accepted B2. Consolidated offline verification passed
315 tests, Terraform format/init/validate, workflow syntax and authority checks.
The initial Terraform validate encountered the previously observed sandbox plugin
IPC failure; the affected validation succeeded on a single local retry. Required
hosted CI, owner merge and unattended backend production acceptance remain pending.
The production baseline remains B1/F1 until B2 succeeds. No new
authority, runtime deployment, commit, push or PR was performed for B2.

## December 19, 2026 — B1/F1 correction pass

Independent review accepted the architecture and identified three backend
recovery blockers, one frontend waiting blocker and six related corrections.
The uncommitted correction adds read-only smoke retry, verified failed-installation
handoff on explicit owner dispatch, rollback planning before pause, database
baseline reconciliation after compatible restoration, 30-minute frontend waiting,
producer-bound attempt artifacts, and the agreed O1–O6 guards. The original source
and test receipts remain preserved. Targeted review and broad verification are
pending; no production or S0 setting changed. See [the runbook](FRONTEND_DELIVERY.md).

## December 18, 2026 — independent delivery simplification

S0 first-stage setup completed and read back. Main PR protections, mandatory
Sonar, scoped frontend deploy role, main-only frontend production environment,
backend smoke/snapshot permissions and staged bucket restrictions were verified.
25 IAM Simulator scenarios matched the reviewed expectations. Backend reviewer
and legacy controls stay through B1. Runtime remains the previously verified
backend and frontend PR #16. B1 and F1 are uncommitted in their own worktrees;
review both before B1 publication. See [the runbook](FRONTEND_DELIVERY.md) and
[ADR 0012](adr/0012-independent-automatic-delivery.md). The original embedded
retirement worktree is preserved. No new runtime deployment occurred.


## PR125 combined CI/Sonar correction — 2026-12-14

Uncommitted correction on codex/skills-cpp-targeting-fix, published base 29edb61:
TCP PostgreSQL readiness and all 15 reported Sonar sites, with meaningful operator
coverage and unchanged thresholds/scope. See [the affected-review handoff](PR125_CI_SONAR_FIX_HANDOFF.md)
for exact evidence and limits. Focused checks passed: 8 startup regressions,
2 real-PG reader methods, offline package, 52 Java/operator checks. Operator line/
branch coverage is 98.2%/96.6%; official Sonar measurement remains pending.
Affected independent review precedes the one final full local run with both
browsers. No cloud/production/commit/push/deploy. Earlier sections are historical.

## Local implementation handoff — 2026-12-13

Uncommitted minimal Skills correction from main `e5d5147`: private C++ version/
About You parsing, current NOT_CANDIDATE browse admission, additive V60 freshness,
and bounded stored-only recalculation. See [the focused handoff](SKILLS_CPP_TARGETING_FIX.md)
for exact commands, results, source receipt, release/recovery and deferred gates.
Post-review B1 and the concrete stored-only operator have passed focused checks
(one offline package, 5 Java/PG and 4 launcher tests). The operator now awaits
narrow review; its command and evidence are linked in that handoff. No full local
run has started; the owner explicitly placed it after this narrow review.
Independent review, one owner-approved full local run, publication/CI, agreed release
and live owner website/Telegram acceptance remain required. No cloud/provider calls,
commit, push, deployment or real owner writes were performed by this task. Earlier
handover sections below are historical and do not describe this patch's release.

## Current handoff — 2026-12-10

Main/released revision: 24ce0895b8e2dd8da039f16e0498efcd48861f65; release run
48549659180 completed successfully. Owner UI acceptance: 4/4. The owner explicitly
permits starting pure offline Phase 10.3 A, with BUG-001/003 still OPEN and deployed,
awaiting suitable production observations. B/C retain their separate decisions.
Check the two bugs at every checkpoint close/after real deployment, recording
PASS/FAIL/NO_SUITABLE_DATA under MASTER_PLAN; no extra collection or background
polling. Latest bounded existing-data check had no eligible new salary work or
post-parser alert. Private evidence: /private/tmp/job-agent-phase10-2-acceptance-check/.
Carry these local documentation edits with the next working PR. The dated records
below remain historical; do not revive their old gate or repeat completed audits.

## Historical closeout index — 2026-12-09

Local inspection: branch `codex/fix-release-s3-refresh`, HEAD
`198db9e68c31f5aba552d0c0fd820f67ab8db4ec`; local `main` points to
`f6ad604926e35c24fbc476fb9dd8d980443d12b9`. The worktree was clean before this
documentation task; no branch switch/fetch or source change was performed. The
owner's latest MASTER_PLAN edit was retained separately outside this worktree;
its base hash matched the current file, so that exact update was preserved here
before adding the closeout note. This task's documentation remains uncommitted.

The [Phase 9 reconciliation](PHASE_9A_SOURCE_COVERAGE.md#phase-9-closeout-reconciliation--2026-12-09)
is the current evidence index. Approved read-only production records now establish
search lead 757 -> BVNK official careers/board verification 499 -> active registry
34 -> later attributed import 1899 / vacancy 1549. No new collection or provider
request was made. 9B's first release and 9C's planned session checks were already
accepted/completed; they were not repeated. The V48 website release succeeded in
[run 48283052944](https://github.com/AlexS968/job-agent/actions/runs/48283052944)
and the owner accepted it. Current authenticated browsing passed, without proving
the historical HTTP 502 cause. No independent physical-phone website acceptance
is claimed; the submitted phone screenshot showed Telegram.

**Phase 9 closed within the owner's agreed scope, 2026-12-09.** Independent narrow
review found no blockers. The owner completed its final D1 check and reported
`{"status":200,"structureOK":true}` for one authenticated same-origin
`GET /linkedin?profile=alex-de&limit=1&offset=0`. This is a bounded route check,
not all-profile/full-volume acceptance; no cookies, body or tokens were exported.
The closeout documents remain uncommitted for the next working PR.
BUG-001/003 remain the next retained Phase 10.2 increment before 10.3.
BUG-005/006, portfolio README and the custom domain are deferred until between 10.4 and 10.5.
No historical acquisition, enrichment, backfill, reassessment or reevaluation;
D1, budget reservations and paid-overage denial remain unchanged. Domain placement
is settled; its exact name, registrar and budget remain unselected.
Link/new-tab/avatar UI work belongs to a suitable later
increment. Telegram-to-website sign-in handoff is last in the entire backlog.

Everything below is the **historical 2026-12-01 transfer snapshot**, including its
old pending/audit/route/deployment instructions. It is not a request to repeat
completed work or a current production inventory. Use the dated update above and
MASTER_PLAN for current status; no new comprehensive audit was commissioned.

Snapshot: **2026-12-01**, prepared for the owner-agreed transition to Architect,
Implementation and independent Reviewer environments. Source baseline: merged
`main` at `1091a611c7ab8d96c2efcad01719d284cdd60b35` (PR #87).
The closeout documents, bug register, workflow/instructions and this summary are local, uncommitted work
at preparation time. Their existence does not establish GitHub publication.

**Phase 9 is not officially closed.** The final planned 9C session-refresh check
passed. The workflow/instruction files are now prepared locally for owner review. Next
are publication, owner-requested new environments and the comprehensive Claude
audit of 9A/9B/9C. Authenticated vacancy-list HTTP 502 remains unexplained;
do not equate successful authentication with a working vacancy list.

## 1. Start here and authority

Read this summary, then the relevant linked documents; do not reconstruct the
project from every old chat or rerun successful checks simply to acquire context.

| Source | Purpose |
| --- | --- |
| [MASTER_PLAN.md](../MASTER_PLAN.md) | Authoritative delivery order, owner decisions, current closeout and future phases. It takes precedence over supporting plans. |
| [AGENTS.md](../AGENTS.md) | Shared execution, privacy, Git, model, quota and approval rules, aligned locally in Step 3. |
| [Multi-AI workflow](MULTI_AI_WORKFLOW.md), [CLAUDE.md](../CLAUDE.md) | Prepared coordination and independent-review instructions; files do not establish active environments or a completed audit. |
| [PHASE_0.md](../PHASE_0.md) | Dated requirements/cost/design baseline; proposals are not deployed guarantees. |
| [BUGS.md](BUGS.md) | Shared bug register, owner deferrals and unresolved new findings. |
| [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md), [ADR 0010](adr/0010-multi-channel-vacancy-portfolio.md) | Approved product direction, distinct from current deployment. |
| [Retirement register](SOURCE_ARCHITECTURE_RETIREMENT_REGISTER.md) | Replacement/reconciliation conditions before removing legacy source code. |
| [Phase 9A/9B guide](PHASE_9A_SOURCE_COVERAGE.md) | Channel/report implementation, cloud evidence and remaining coverage gaps. |
| [Phase 9C guide](PHASE_9C_LINKEDIN_ENRICHMENT.md), [page runbook](PHASE_6A_PAGE.md) | Enrichment, budget, page/session contracts and dated release/verification records. |
| [CAREER_EVIDENCE.md](../CAREER_EVIDENCE.md) | Verified milestones and public-safe claims; not a replacement for the existing AI Career Board/Narrative. |

This summary is an index and state snapshot, not another competing master plan.
Read the latest dated evidence before interpreting an older paragraph marked
pending, disabled or proposal. Report contradictions rather than guessing.

## 2. Product and non-negotiable decisions

- Job Agent independently discovers and evaluates vacancies. Gmail/Sheet migration
  is an integration, not the product goal. Priorities are low cost and reliability;
  there is no EU-only hosting requirement.
- LinkedIn alerts are the first/main current channel. Himalayas and verified
  company boards complement them. A direct vacancy remains usable without an
  identified employer career page; employer name alone cannot merge identities.
- Keep Germany, Austria, Remote Europe and Remote Worldwide distinct. Advertised
  geography and remote/hybrid/on-site arrangement do not prove permission to work
  from a country or the owner's personal authorization. Unknown stays unknown.
- Preserve source IDs, original URLs, observations, versions, evaluations and
  append-only decisions. Acquisition, rendering and owner judgment are separate.
- Opening a card/link does not mark it reviewed. Only a successfully saved
  Interested, Not a fit or Needs clarification decision does, per owner/profile.
  Uncertain writes retain their exact request UUID/payload; never auto-replay them.
- Old vacancies remain stored. Do not automatically enroll or bulk submit them to
  Bright Data. A specific old-posting acquisition requires a specific owner request.
  Hiding the old cohort from the daily view is not implemented (BUG-004); do not
  delete it or manufacture decisions to hide it.
- Applications, career-material publication and other actions on the owner's behalf
  require explicit approval. Do not request private CVs before secured storage is
  provisioned and verified. Do not infer permanent paid-provider authorization from
  an old trial, available adapter or successful account login.

## 3. Current architecture and implementation contracts

One modular repository: Java 21/Spring Boot, PostgreSQL, Flyway, Docker and AWS.
Follow [ADR 0001](adr/0001-event-driven-processing.md) and
[ADR 0002](adr/0002-layers-and-naming.md): transactional domain/outbox writes,
HTTP/provider calls outside transactions, Controller → Service → Repository/Mapper,
Entity/DTO naming and MapStruct mappings. No platform extraction or extra service
is justified merely by future possibilities.

- `source`: intake/adapters, source observations, bounded HTTP, employer/board
  verification and durable enrichment/accounting work.
- `vacancy` / `evaluation`: identities, candidate screening, versioned private
  profiles, current inputs and evidence-backed evaluation.
- PostgreSQL is the operational store. The verified LinkedIn cutover is recorded
  in the [Phase 7 guide](PHASE_7_LINKEDIN_INTAKE.md); it does not authorize deleting
  the old Sheet or assuming every historical reconciliation gap is resolved.
- [Outbox/SQS](adr/0009-sqs-outbox-delivery.md) handles committed work with
  idempotent delivery. Preserve independent source failures and pending external work.
- `infra/page/lambda`: protected read/decision handlers and browser assets;
  `infra/page/session`: Python 3.12 session lifecycle/authorizer and DynamoDB store;
  `infra/terraform`: managed cloud configuration.
- Current LinkedIn evaluations use `rules-linkedin-location-v1` and
  `country-linkedin-v1`; other supported sources retain `rules-v3` / `country-v1`.
  Candidate screening uses `java-backend-candidate-v3`. Current selection depends
  on profile version/criteria, actual source observation, Java input fingerprint
  and policy identities; an old result is not current merely because its ID exists.
- V30 adds enrichment/accounting; V31 invalidates inputs on relevant card-evidence
  changes; V32 supports owner/source-context decisions without inventing an
  assessment; V33 adds normalized date facts. Never rewrite applied migrations.
- Known publication timestamp/date, relative wording, alert receipt, first storage
  and availability remain separate. Unknown publication dates sort last in either
  direction, then by first storage newest first. Relative wording is not an exact
  publication instant. Fetch failures/expiry do not prove vacancy closure.

## 4. Deployed state and safe operational continuation

AWS region: `us-east-1`; use **`AWS_PROFILE=job-agent` explicitly**. Existing services
include private Aurora, ECS/Fargate/ECR, SQS/DLQs, Secrets Manager, private S3,
CloudWatch, Cognito, API Gateway, page/feedback Lambdas and the session Lambda/table.

The unified collection schedule is **Monday–Friday, 19:00 Europe/Berlin**. The old
standalone 18:00 Gmail schedule remains disabled; outgoing vacancy-result email is
retired. Do not change schedules or reactivate email while transferring context.

| Artifact/boundary | Verified state |
| --- | --- |
| Published Java image | ECR manifest `sha256:1c1a06ca1a32a7dff2a06be34eb2c45c2d6140eb95e67e4eadc5f5a8b657f925`; reviewed local config ID `sha256:31fc61d7190224ce6a5de7bf5834b61ed7db1f83ced010118139be021721fc04`. |
| Session ZIP | SHA-256 `4059116f2734c7ea8ed9d418707a43c383dae18995888f65188e13e6484a1b1e`; reused when only Cognito HCL/tests/docs changed. |
| Database | V30–V33 applied by one migration task, exit 0; all 33 validated. Missing narrow reader/writer grants were applied and verified. Do not repeat bootstrap, migrations or credential rotation. |
| Authentication | Cognito Lite, rotation DISABLED with explicit zero grace. Server-side code+PKCE, opaque host-only Secure/HttpOnly/SameSite=Lax cookies, fixed two-hour deadline, CSRF, revocation and concurrency fences. See [ADR 0011](adr/0011-bounded-browser-sessions.md). |
| Protected data | Six reads and feedback use cookie REQUEST authorization; no bearer compatibility bypass. Reader and writer remain separate, without session-table access. |
| New LinkedIn enrichment | Enabled with enrollment boundary `2026-12-01T00:00:00Z`, only at new-vacancy intake; existing acquired content is not fetched again or overwritten by weaker teasers. |

The release needed recovery: Cognito rejected rotation on Lite; after PR #86 the
provider rejected a null/returned-zero result; PR #87 fixed that declaration. A fresh
plan then applied with 14 additions, 9 changes and no deletions. The later key
connection reused the image and updated the existing pipeline revision. Preserve
failure evidence; never retry old saved plans after configuration/state changes.

### Working free budget, not automatic monthly operation

The owner confirmed 5,000 free credits, then 4,999 after the one-record trial.
The exact completed snapshot was settled; the last read verified **4,999 remaining,
zero held records and zero allocation reserved outside the working operation**.
The implementation retains two safety credits: currently 4,997 new inputs can be
reserved, with no paid approval. This is a snapshot, not a live account balance.

The working checkpoint expires **2026-12-30T23:59:00Z**, an early manual-review cutoff,
not an asserted provider renewal instant. Automatic monthly renewal and delivered
exhaustion warnings are BUG-005/006, deferred to 10.2. Current notices are durable
and page-visible; they are not push delivery. Unknown/expired accounting pauses new
submissions while preserving intake/results. No automatic funding or paid overage.

Worker ceilings: five batches of at most ten URLs, 48 HTTP calls and 150 seconds per
invocation; these are ceilings, not a delivery promise. Each URL reserves potential
cost before submission. Ambiguous submissions require reconciliation, not a blind
POST retry or counter reset. Do not replace manual accounting with guessed resets.

### Operator guardrails

- Read the latest runbook and actual outputs before any operation; do not guess task
  revisions. Existing operator entry points include `infra/batch/reassess_stored.py`
  and the reviewed enrichment budget/status/reconciliation modes.
- The restricted reassessment task has DB/private DE/AT profile inputs but no
  collection/provider credentials. Progress binds artifact/profile/cursor/budgets;
  uncertain launches consume an attempt and must be reconciled, not replaced.
- Raw plans, private overrides, credentials and detailed release evidence remain
  outside Git. Current applied private overrides are named
  `enrichment-trial-overrides.tfvars.json`; despite that historical filename, they
  contain the enabled secret wiring. The older `release-overrides.tfvars.json`
  contains enrichment=false: do not accidentally revert current state with it.
- Retained evidence is under `/private/tmp/job-agent-9c-release-387ed82/`; it can
  contain private files and is temporary, not a durable/public handover package.
  Never upload that directory wholesale or let an auditor read secret-bearing files.
  Archive necessary sanitized evidence through the owner's normal publication flow.
- This summary authorizes no AWS/provider/mail operation, build, scan or test run.
  Successful operations are not to be repeated just because a new chat started.

## 5. Phase 9 evidence and honest completion boundaries

| Area | Evidence already obtained | Limit / next decision |
| --- | --- | --- |
| 9A direct channels | Himalayas first import/replay exited 0: 52 distinct postings, then 52 unchanged; normal recurring import also observed. PRs #68–70. | Independent employer-board discovery → verification/activation → later attributed import is still an explicit unverified acceptance chain. Do not silently declare it passed or start new work to close it. |
| 9A Source Report | PRs #72–73 deployed; reader periods and owner navigation observed on 2026-11-25. Materialization correction resolved the recorded warm-query timeout. | Observation/overlap counts are sample- and identity-bounded, not total market coverage. |
| 9B Market Analysis | PR #74 deployed; unauthorized request denied, owner viewed completed-month empty production state; nonzero aggregation covered by synthetic PostgreSQL tests. Owner accepted 2026-11-25. | Comparable coverage/skill/employer trends are not established by empty-month verification. |
| 9C implementation | PRs #78–87 cover enrichment, country evidence, decisions, dates, filters, sessions, bounded reassessment, image fixes and Cognito recovery. PR #76 is relevant earlier fingerprint/presentation context. | Merge, local tests, cloud observation and official phase closure are distinct. |
| Stored reassessment | One DE and one AT task STOPPED/exit 0; each examined/created 317 evaluations, no remaining rows. Snapshot includes 316 supported-source vacancies and one synthetic record. | Snapshot shortlist: DE 29 (27 LinkedIn, 2 board), AT 2 (LinkedIn). Counts precede later daily intake and are not a current inventory guarantee. No historical acquisition performed. |
| Owner decisions | Owner confirmed that All current observations displayed cards and a Needs clarification / salary unknown decision persisted. | Not a claim that every decision/recovery/profile combination was exercised live. |
| Real Bright Data path | One fresh LinkedIn posting: one input, one acquired/returned record, zero provider failures, five HTTP calls; scheduled task STOPPED/exit 0. Full provider description saved: 1,903 characters, untruncated, matching current DE/AT fingerprints. Owner-confirmed one-credit charge settled. | US role is NEEDS_REVIEW, not a DE/AT recommendation. Salary in text still yields SALARY_UNKNOWN (BUG-001); provider-derived relative date and availability remain uncertain. |
| Session closeout | Login/reload retained authority/deadline; logout gave ENDED and private API Unauthorized; re-login worked. Owner's 2026-12-01 Chrome check: refreshHTTP=200, session=ACTIVE, expiryUnchanged=true. | No physical two-hour wait; automated expiry-enforcement tests remain evidence for that boundary. Hosted SSO reuse is not a new independent MFA test. |
| Vacancy list | Authenticated screenshots show repeated /vacancies HTTP 502; in-app observation also showed timeout while diagnostics loaded. | BUG-007: cause/closure impact untriaged. Authentication success does not resolve it. |

Latest source-head CI evidence already checked: PR #87 head
`81e7452ec844b186d9d079e9b8bc3c87d775e16d`,
[run 46525358798](https://github.com/AlexS968/job-agent/actions/runs/46525358798),
success. Earlier scoped results/failures are in the linked implementation/runbooks;
do not sum overlapping runs into one clean full-suite result. No new build, broad
suite, Sonar inspection or cloud check was run to prepare this handover.

### Security record

The targeted image correction removed 25 fixable findings. Reviewed exact image:
0 Critical, 0 High, 29 Medium and 8 Low Docker Scout findings. The owner temporarily
accepted the recorded residuals on 2026-11-30, with reassessment/remediation due at
the **end of Phase 10**; this is not a waiver for new findings. ECR reported two
distinct libssh CVEs as four entries, while the installed version matched Ubuntu's
published fixed version; this discrepancy is recorded, not silently suppressed.
The session ZIP's pinned dependencies/imports and prior audit have their own scope,
not a blanket guarantee about future managed-runtime findings. Use the existing
security records before proposing another scan or claiming a clean artifact.

## 6. Open bugs and explicit deferrals

The owner deferred BUG-001–006 to **10.2**. The [bug register](BUGS.md) owns details
and fix verification; this table is only a navigation aid.

| ID | Problem | Status |
| --- | --- | --- |
| BUG-001 | Salary extraction and misleading absent-salary wording. | Open, 10.2. |
| BUG-002 | Page layout/card text/default scope; discoverable pagination and related domain delivery. | Open, 10.2; current fetches already use 20-row pages plus More. |
| BUG-003 | Unsupported links in a fresh LinkedIn alert; valid cards persisted but intake exited 1. | Open, 10.2; failure retained, no automatic import replay. |
| BUG-004 | Historical cohort is not archived/hidden from normal daily browsing. | Open, 10.2; do not claim old records disappeared. |
| BUG-005 | Manual monthly budget renewal, external-use visibility and safety-margin behavior. | Open, 10.2; present period has a working manual allocation. |
| BUG-006 | Budget warning is shown on the page but not delivered to the owner. | Open, 10.2; future Telegram identity/delivery boundary can be reused. |
| BUG-007 | Repeated authenticated vacancy-list HTTP 502/timeouts. | Open, unknown cause; Architect/owner audit triage, no silently assumed deferral. |

The separate unverified 9A employer-board chain is an evidence/acceptance gap,
not a newly invented bug or automatic authorization for extra implementation.
Missing source facts remain unknown even after all software defects are fixed.

## 7. Roadmap after audit

1. **10.1 Telegram:** private owner review on demand; enough source evidence and the
   original link; the same DE/AT decision history as the web; idempotent saves and
   explicit reason handling. Associate Telegram with a stable internal identity.
   Reports remain on the website. Do not expand to public/multiuser service now.
2. **10.2:** agreed page redesign, bug work, memorable HTTPS domain and portfolio
   README with current system/AWS/CI/CD/data-flow diagram links. Domain spelling,
   availability and purchase/renewal cost are not selected or paid.
3. **10.3 skills:** aggregate skills appearing in at least two distinct Interested
   vacancies; owner has/lacks/not-assessed inventory; evidence-backed comparison.
   The discussed 70%/30% example is not an approved fixed suitability threshold.
4. **10.4 applications/outcomes:** secured CV versions, tailored drafts and explicit
   approval before sending; preserve vacancy/application/document provenance.
5. **10.5 AI career analysis:** postponed until feedback/skills/outcomes exist;
   citations and owner decisions, reviewed provider/cost before integration.
6. **Optional semantic/ML:** Phase 8 checkpoint after 10.1 on owner-reviewed examples;
   later Phase 11 is conditional on measured benefit. Neither automatically blocks
   later functionality. Phase 12 is invited users/configurable profiles/isolation.

The expected career-consultation source list has not been supplied/approved here.
Do not treat an estimate of 100 sites as 100 authorized adapters. No new paid source,
LLM provider, career tracker or shared platform is approved by this roadmap.

## 8. Transfer roles and working rules

Agreed target: **Architect — ChatGPT**, **Implementation — Codex**,
**Reviewer — Claude Code through the owner's Claude desktop environment**.
Job Agent Supervisor duties pass to the Architect; cross-project coordination stays
with the existing Master Project Coordinator. This agreement does not create chats.

- Step 2 produced this summary. Step 3 prepared the workflow, aligned AGENTS.md
  and created CLAUDE.md locally. Owner review/publication and actual new role
  environments remain pending; no independent audit has run.
- Preserve old sessions/worktrees/stashes and agreed local edits until the owner
  confirms transfer/publication. Never infer that a deleted remote branch means its
  local worktree or evidence can be deleted.
- Architect scopes/plans and consolidates findings. Implementation proposes a short
  plan, makes scoped changes, verifies and hands off uncommitted work. Reviewer
  audits independently rather than implementing/self-approving corrections.
- Owner performs push, PR creation, merge and remote deletion. The planning/review
  chat may make a requested local commit after review; implementation must not.
- Use one complete small increment within remaining shared five-hour quota,
  including handoff/review/fixes/checks and reserve. No invented quota estimate,
  unverified multi-day patch, silent scope expansion or automatic agent spawning.
- Default GPT recommendation where available: GPT-6.1 Sol/Medium; propose stronger
  architecture/security/debugging models for a concrete reason and let the owner
  choose. Claude uses the owner-selected environment/model and allowance.
- Ask explicitly before resource-intensive checks/builds/scans/external executions,
  with concrete purpose, impact and bounds. Collect review findings together;
  repeat passed checks only for a new risk or required gate. Explain operations in
  plain Russian to the owner; all repository content remains English.
- Prefer a shared immutable-image release and final reviewed Terraform plan/apply;
  an extra deployment needs an explained dependency, not just another local PR.
  Keep the end-of-phase code/dependency/exact-image security gate.
- Existing AI Career Board/Narrative synchronization is not verified. Local evidence
  must not be presented as completed external synchronization or published claims.

## 9. Next action and remaining source gaps

Review/publish the prepared workflow/instruction package, establish the
owner-requested new environments, then run **one comprehensive independent Claude
audit of 9A/9B/9C**. Review actual
integrated code, architecture, tests, security and regressions, not only PR #87 or a
summary. Useful PR entry points: #59/60, #68–70, #72/73 (9A), #74 (9B), and #76,
#78–87 (9C/context); trace reused code as needed. The earlier 9C-only audit prompt is
superseded. Do not claim an audit ran merely because its prompt was prepared.

Architect/owner decide confirmed findings and the old 9A evidence gap; discuss
architectural changes before assigning fixes. Codex fixes agreed findings in small
increments and Claude re-reviews affected changes. Do not pull every deferred 10.2
bug back into Phase 9 or silently accept new critical security/integrity findings.
Officially close Phase 9 after this review/decision cycle, then begin Telegram with
an agreed phase release plan. No official closure or role migration is claimed here.

Source coverage for this handover: current repository/history and retained
allowlisted release-result metadata, the owner decisions in the existing
**Supervisor JA** chat, and recent final handoffs/check evidence read from
**Implementation Chat**. A separate older architect conversation was not identified
in the inspected active-chat inventory/history pages; its complete history and
archived chats were not imported. The owner can supplement any decision missing
from the authoritative repository before retiring old sessions. No other-project
messages, private credentials, raw mail or CVs were imported into this document.

Known documentation distinction: older target/phase diagrams still contain
Tuesday/Thursday, JWT or SNS-result labels. Current deployment uses the weekday
19:00 schedule, cookie session authorization and retired result email described
above. Treat these diagrams as dated design, flag them for reconciliation, and do
not reconfigure production to match an old drawing.
