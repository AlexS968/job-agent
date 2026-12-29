# Job Agent bug register

## Operational backlog — 2026-12-27

### BUG-013 — ECS recovery comparison rejects provider defaults

The [PR #153 incident](PRODUCTION_RELEASE_AUTOMATION.md) is resolved.
The general comparator still compares serialized container definitions
as strings. In an interrupted apply, absent empty arrays and the differences
between null and empty IPC/PID modes can prevent recognition of completed
work. Limit any permanent change to verified ECS equivalences. Retain strict
checks for image, roles, commands, secrets, permissions and nonempty values.

### BUG-014 — Runtime image review

Open. The operator maintains the findings and follow-up details in the private
operations record. Track remediation separately from the documentation work.

## Phase 10.3 — Advisory alternative and importance display

N5, deferred by owner for frontend follow-up. The current advisory UI renders
incomplete alternatives as “Any alternative (OR)” with unknown results and
MODEL like other confirmed evidence. Distinguish incomplete structures and
model-owned provenance without changing match or exclusion semantics.

## Phase 10.3 — Advisory dictionary expansion

Deferred Skills Inventory UX follow-up. Add name and alias search, assessed/unassessed filtering, demand-based sorting, professional categories and prioritization of skills observed in actual vacancies. This is separate from the V63 dictionary seed. No UI work is included in that release.


## December 19, 2026 — independent delivery follow-ups

- N1 (terminal deployment retry): B2 checks the journal phase before acquiring
  the release lock. Focused tests cover completed, restored, abandoned, failed and
  missing journals, both absent and foreign-owned locks. [B2 deployed](https://github.com/AlexS968/job-agent/actions/runs/50550464954). For an existing pre-B2 terminal own-lock leak, the documented
  `prepare` action for the original SHA/CI run reconciles the terminal lock.
- Empty immutable frontend objects previously returned HTTP 200, with long-lived
  caching for JS/CSS. B2 returns an explicit 503/no-store for empty objects;
  packaged handler regression covers HTML/JS/CSS and the unaffected API boundary.
  Production verification is pending.
- Known recovery limitation: pre-F1 immutable releases lack the source-revision
  marker. They can still be restored through the frontend emergency workflow;
  backend compatibility checks require a marked version and fail closed until
  its restoration. No retroactive asset rewrite is needed.

This is the shared register for confirmed defects and owner-reported behavior gaps.
Keep one entry per problem, update its evidence and status, and add the fixing PR
and verification when resolved. Do not remove historical evidence or label an
unimplemented requirement as working.

Current owner disposition, 2026-12-10: BUG-001/003 are implemented/deployed but
remain OPEN — awaiting suitable new production observations. The owner accepted
the final website UI 4/4 and authorized pure offline Phase 10.3 A without waiting
for new LinkedIn arrivals. Include both checks at every implementation checkpoint
close, after deployment where applicable; record PASS/FAIL/NO_SUITABLE_DATA and
carry an empty window forward. No background polling, acceptance-only acquisition,
historical processing or automatic closure. See the current MASTER_PLAN disposition.

Historical disposition, 2026-12-09: BUG-002/004's V48 website/current/archive increment
was deployed in automated run 48283052944 and owner-accepted. BUG-001/003 remain
the next retained Phase 10.2 increment before 10.3. BUG-005/006 and portfolio README
and the custom domain are deferred until between 10.4 and 10.5. The domain name,
registrar and annual budget are not selected; placement was explicitly agreed.
Outbound-link/new-tab and existing-avatar UI improvements belong to suitable later
UI work. Secure Telegram-to-website sign-in handoff is last in the entire backlog.
No historical acquisition, enrichment, backfill or reevaluation is authorized.

Historical owner decision, 2026-12-01: fix the following bugs in **Phase 10.2**, after Telegram.
They are explicitly deferred rather than silently expanding Phase 9C. A separate
audit may identify release-blocking security or data-integrity findings; report
those to the owner rather than assuming this deferral accepts them.

## BUG-001 — Salary in acquired text is reported as unknown/not stated

- Status, 2026-12-10: OPEN — deployed, awaiting suitable new-content production
  observation. The bounded check found no eligible new work/pay example; this is
  NO_SUITABLE_DATA, not PASS/FAIL. The owner permits offline 10.3 A and rechecks at
  checkpoint close. See [salary/link handoff](PHASE_10_2_LINKEDIN_FACTS_LINKS.md).
- Evidence: the real Bright Data trial saved a description containing an annual
  USD 210,000–300,000 range, while current DE/AT evaluations retain SALARY_UNKNOWN.
  The page can consequently say that salary was not stated.
- Expected: extract stated amount/range, currency, period and provenance. Separate
  absent salary from an unsupported comparison with the owner's preference. Do not
  invent exchange rates or treat an uncomparable salary as an absent source fact.
- Verify: explicit/missing/ambiguous ranges, different currencies and periods,
  retained source wording and truthful card explanations.

- F1–F6 review corrections, 2026-12-09: enrollment-only future eligibility;
  authoritative persisted salary-facts-v2 / evaluation-v2; truthful unavailable
  facts after isolated failure, without another acquisition submit. Focused Java,
  runtime-role SQL and EN/DE/RU presentation checks passed across documented runs.
  F1–F6 review was resolved before the merged PR. Genuine new-content acceptance
  remains pending; synthetic fixtures and historical display do not close BUG-001.

## BUG-002 — Vacancy page is difficult to read and opens on a misleading scope

- Status: increment 1 reviewed, deployed with V48 and owner-accepted on 2026-12-09
  (run 48283052944). Separate physical-phone website acceptance is not independently
  evidenced; the phone screenshot showed Telegram. Portfolio README is deferred
  until between 10.4 and 10.5; domain selection remains an owner decision.
- Evidence: inline filters wrap without a usable layout; cards repeat uncertainty
  and publication text, expose internal source IDs and display raw timestamps. The
  initial candidate scope previously displayed zero despite stored observations.
- Expected: default to all active/unarchived observations, then allow optional
  filters. Provide readable desktop/mobile filters and compact card summaries;
  keep detailed provenance available on demand. Add explicit page navigation,
  result counts and bounded visible cards. Existing requests already use 20-row
  offset/limit pages with More; never fetch the entire result set automatically.
- Related agreed delivery: a memorable HTTPS custom domain. Select its spelling,
  availability and purchase/renewal cost with the owner before purchase; migrate
  OAuth/session origins together without weakening the private boundary.
- Verify: fresh visit/reset defaults, empty/error/loading states, page transitions,
  filter/profile invalidation and pending-decision preservation on desktop/mobile.

## BUG-003 — Some LinkedIn alert links are not recognized

- Status, 2026-12-10: OPEN — actual incident evidence recovered, correction
  independently reviewed and deployed in release 24ce0895. No saved alert received
  in the bounded post-release window: NO_SUITABLE_DATA. Suitable new-alert
  production observation remains pending; owner permits offline 10.3 A and checks
  this follow-up at checkpoint close. The historical incident row stays unchanged.
- Evidence: the 2026-12-01 intake read one fresh alert, recognized nine cards and
  created seven vacancies, but exited 1 with review_required=1 because the alert
  included unsupported links. Valid cards remained durable.
- Expected: identify which link forms are real postings and which are navigation
  or unsupported destinations. Support legitimate forms without loosening URL/job
  ID validation; explain genuinely unresolved cases. Do not silently drop postings,
  falsely mark a message complete or replay external actions.
- Verify using anonymized/synthetic examples; preserve original failure evidence.

- Local evidence inspection, 2026-12-09: the incident summary remains, but original
  MIME/HTML and rejected href values are unavailable. No new accepted URL form is
  guessed. A narrow conflicting-identity rejection is prepared; it does not prove
  the incident fixed. BUG-003 remains open pending anonymized actual link evidence.

- F1 compatibility hardening retains valid decoded paths and ignores empty/non-numeric
  query identity noise with a valid path ID. Conflicting valid numeric IDs stay
  rejected. These corrections do not establish which forms failed in the incident.

- Evidence recovery and correction, 2026-12-09: the explicitly approved bounded
  metadata SELECT and one original-message Gmail read identified the remaining
  HTML navigation form `/comm/jobs/jam/manage/<10-digit-alert-id>`. Its two anchors
  are alert management, not missing postings; all nine distinct numeric posting
  identities in the retained HTML subset already parse. The minimal anonymized
  fixture retains routes/order only, with IDs, text and tracking values replaced.
  The parser ignores the evidenced navigation shape while preserving URL/identity
  validation and unknown-link review. The old eight-unsupported NEEDS_REVIEW row
  is unchanged; no full-MIME replay, historical repair or production closure is
  claimed. The new PostgreSQL regression proves 9 cards/7 new vacancies, durable
  replay and mixed unsupported-card review. See the current
  [handoff](PHASE_10_2_LINKEDIN_FACTS_LINKS.md#final-websiteincident-link-increment--2026-12-09).

## BUG-004 — Historical inventory returns in the normal daily list

- Status: increment 1 reviewed, deployed and owner-accepted (V48, run 48283052944).
  The existing V42 boundary is the approved cohort; no new cutoff is introduced.
- Prepared behaviour: Current delegates to V42; Historical archive is its complement.
  My decisions spans cohorts within owner/profile namespaces. No historical records
  are updated and opening alone saves no decision. Current/archive behaviour belongs
  to the accepted website release; no boundary was created or moved by this closeout.
- Expected: retain the historical cohort in storage and make it accessible through
  an explicit archive/history view or filter, while opening the normal daily view
  on the new active inventory. Define the cutover cohort explicitly during design;
  do not infer it from which cards happened to render or destructively delete it.
- Archive state is separate from Interested/Not a fit/Needs clarification. Opening
  a posting alone does not fabricate a saved decision or change reviewed state.
- Historical postings must not be automatically submitted to Bright Data. Acquired
  descriptions must not be fetched again simply because a card is reopened.

## BUG-005 — Monthly free-credit operation requires manual accounting renewal

- Status: open; owner-deferred until between 10.4 and 10.5.
- Current: durable reservations, owner-confirmed checkpoints, no automatic paid
  overage and exhaustion gating work. Renewal is manual; the runtime does not
  discover provider period resets or unreported external account use. The current
  allowance also retains a two-credit rounding safety margin.
- Owner target: enrich new daily postings within the account's verified 5,000
  monthly free credits, account for actual consumption and renew automatically
  after a verified provider reset. Avoid an unexplained premature stop or an
  assumed refill; do not double-count outstanding cross-period work. Historical
  postings remain excluded and paid continuation requires explicit approval.
- Until fixed: report the actual checkpoint/expiry/buffer honestly. A working
  allocation for the current confirmed period is not proof of monthly automation.
- Verify reset evidence/timezone, concurrent reservations, delayed accounting,
  other account use, prior-period pending jobs and exhausted/unknown budgets.

## BUG-006 — Exhaustion warning is visible on the page but not delivered

- Status: open; owner-deferred until between 10.4 and 10.5, reusing the existing
  Telegram identity/delivery boundary.
- Current: unresolved budget conditions create durable deduplicated notices shown
  on the protected page. There is no delivered push warning.
- Expected: send the owner a deduplicated warning when the actual available free
  allowance is exhausted and request a decision about paid continuation. Identify
  missing/stale accounting or an operator trial allocation separately from account
  exhaustion. Retain pending work and keep intake and existing results available.
- Verify delivery/retry/idempotency and recovery without reviving retired email or
  automatically funding the provider account.

## BUG-007 — Authenticated vacancy-list requests return repeated HTTP 502

- Status: current authenticated browsing passed in the owner-accepted V48 release
  (run 48283052944). The historical 502 root cause remains unproved; do not describe
  the response-size correction as a conclusively established cause. Preserve this
  incident record; investigate narrowly if the failure recurs.
- Evidence: the owner-provided 2026-12-01 19:58:01 Chrome screenshot shows Signed in
  and repeated GET /vacancies failures with HTTP 502, including read-recovery
  attempts. The in-app check also observed a vacancy-list loading timeout while
  the board diagnostics loaded. A subsequent same-origin authentication refresh
  succeeded (HTTP 200, ACTIVE, unchanged deadline).
- Expected: authenticated supported vacancy-list requests load bounded results or
  return an honest bounded recoverable error. A successful session refresh must
  not be represented as fixing this separate list-read failure.
- The handler could return HTTP 502 when 20 serialized cards exceeded its 64,000-byte
  bound even after excerpt truncation, and the browser retried that response until
  its recovery deadline. F1 locally shortens excerpts to 600 characters when needed,
  then removes trailing cards until the serialized body fits, with `nextOffset`
  based on the number returned. Other card fields remain intact. A card or response metadata
  that cannot fit yields a terminal HTTP 413 with a distinct safe code. Preserve
  production request/error evidence; investigate other handler, integration and
  timeout behavior if the observed failure remains after deployment.
- Increment 1 adds concise list/date projections, bounded display text and on-demand
  Details so oversized display fields do not silently skip a vacancy or block later
  list entries. Full Details/global metadata can still return explicit terminal 413;
  original links and list navigation remain available. This implementation was
  deployed and authenticated browsing accepted; this does not prove 502 causation.
- Fixing scope/phase is for Architect/owner triage during the agreed audit cycle.

## BUG-008 — Other protected reads can still return size-related HTTP 502

- Status: deterministic size-path corrections reviewed and deployed with V48;
  the outstanding bounded authenticated route check passed on 2026-12-09.
- The owner executed one same-origin
  `GET /linkedin?profile=alex-de&limit=1&offset=0` in the already signed-in browser
  and reported `{"status":200,"structureOK":true}`. The supplied check validated
  profile `alex-de`, an items array and at most one returned item. No response
  body, cookie or token was exported; the assistant did not independently repeat it.
- The accepted Source Report UI uses `/yield` and `/quality`; that earlier UI
  acceptance is reused, without inventing separate status captures.
- The old deterministic size-related 502 branches were replaced by bounded pages
  or truthful terminal 413 errors. A pathological terminal 413 remains an explicit
  limit, not a successful page. The owner read does not prove all-profile,
  maximum-volume or every pathological response case; retained offline tests
  support those code paths. No historical 502 cause is declared proven.
- This resolves the specific route-evidence item for Phase 9 closure. Reopen a
  narrow defect if an actual unexpected failure recurs; no repeated broad suite,
  collection or new deployment was performed to close it.


## BUG-009 — Skills Save is rejected before SQL because the writer flag is absent

Status: **LOCAL CORRECTION VERIFIED; release and owner acceptance pending**
(2026-12-13). The owner reported Skills Save 403. At merged PR #122 base
`ad6a302fc2af155f990bafaf9fb7482d9cf6a812`, the page Lambda declares
PAGE_FEEDBACK_ENABLED but the feedback Lambda handling POST /feedback does not.
The shared handler requires that flag for legacy and v2 assessment writes, so
editing can be offered while Save is rejected before SQL.

The local correction wires the existing enable_vacancy_feedback toggle into the
writer environment; no auth, CSRF, namespace, SQL/IAM privileges, migration or UI
change. A regression derives its environment from the actual Terraform declaration
and calls the real handler with mocked Data API transport. It failed before the
one-line fix and passed afterward; missing/false flags and unauthorized actors
remain rejected without a SQL call. See [the configuration handoff](SKILL_MATCH_HANDOFF.md#skills-save-authorization-configuration-correction--2026-12-13).

No production state was inspected or changed, and the owner's retained request was
not accessed/replayed. Keep this bug open until the reviewed release is applied
and the owner retries the original retained Save, confirms success, then checks
reload and History. Do not infer that the original assessment was saved.

## Related accepted security follow-up

The owner temporarily accepted the recorded 29 Medium and 8 Low release-image
findings on 2026-11-30, with reassessment/remediation due at the end of Phase 10.
See MASTER_PLAN.md and PHASE_9C_LINKEDIN_ENRICHMENT.md for exact artifact identity,
evidence and limits. This is not a waiver for new audit findings.

## Owner security maintenance decision — 2026-12-03

- Routine vulnerability review and consolidated remediation: Mondays, at most once per week, Europe/Berlin. First next window: 2026-12-07. This is a working policy, not an installed scheduled job. Mandatory CI checks remain enabled.
- The owner prioritizes completing Telegram activation and accepts deferral of the current noncritical findings for the exact B2 image below. This includes the three scanner-fixable Medium findings; no immediate package removal, Dockerfile change, rebuild or rescan is required solely for these findings.
- Revision: `1bd842f7458f176ea51dbe5018b6cbfb6a8d3b00`. Local image: `sha256:a66dd9af1a003c0c1c08fba241ee091d1e6f126f302a3365799296c235171c9d`. ECR digest was not yet assigned when this decision was recorded.
- Historical Docker Scout 1.28.0 results for the image reviewed at that time: 0 Critical, 0 High, 38 Medium, 9 Low. All 47 findings were assessed in the implementation triage. No confirmed severe application-reachable exploit path was identified; native-library reachability is not completely proven absent. Acceptance is a bounded risk decision, not a vulnerability-free claim.
- Preserve the original SARIF and build evidence at `/private/tmp/job-agent-b2-release.8GGjzA/`; this temporary path is not a durable archive. Preserve evidence with the release record before temporary files are lost.
- Monday follow-up: consolidate SASL/Expat fixes and any justified base-image/package changes into one maintenance cycle. Package purging and a distribution change are not prerequisites for this release.
- Exception: a concrete severe applicable exposure or incident requires immediate owner escalation. This acceptance does not cover a different image, newly established severe exploitability, disabled CI, or unrelated production changes.

## Phase 10.2 increment 1 evidence

See [website/archive handoff](PHASE_10_2_WEBSITE_ARCHIVE.md) for local results,
limitations and the migration-before-page release requirement. BUG-001/003 and
BUG-005/006 remain deferred; no historical extraction or paid collection was run.

## Skills matching v2.0 — accepted publication follow-ups (2026-12-12)

The affected independent re-review reported no blocking source defects and readiness
for commit/PR. The Architect accepted publication preparation, authorized by the
owner on 2026-12-12. These observations remain open; this is not a fix claim or
blanket release acceptance. See [the implementation handoff](SKILL_MATCH_HANDOFF.md).

| Review ID | Known behavior / limitation | Disposition and next review point |
| --- | --- | --- |
| O1 | Shared population omits the supported source/input-version allowlist. No unsupported current version was identified in the review. | Non-blocking for this PR; restore or explicitly revise the admission contract before adding a source/input version. |
| O2 | Pending priorities can retain requirement importance from before a source-scoped override. | Non-blocking, labelled retained requirements; revisit pending-priority override freshness in the next matching correction. |
| O3 | Local ranking/priorities cost is significant at 602 synthetic observations; production scale is unverified. | Keep the performance/release assessment and R4 gate open. Local timings are not production throughput. |
| O4 | Java default classification uses matched alias text; SQL uses canonical names. They agree for the current dictionary. | Align or verify both paths before introducing aliases that affect classification. |
| O5 | Explicit zero does not prefill for an existing v2 Not-assessed record; an unchanged legacy-only Save can create an explicit v2 Not-assessed record and suppress migration suggestions. | Known non-blocking UX limitations; correct and test in the next Skills UX correction. No implicit numeric level is inferred. |
| O6 | The trusted app batch role can execute the namespace-parameterized SECURITY DEFINER population helper and see latest owner decisions. | Record the trusted-batch ACL rationale; reconsider before changing that role's trust boundary or account model. |
| O7 | DECISIONS defaults to skill-match grouping; historical decisions appear under Other observations. | Current behavior recorded for this PR; NEWEST/OLDEST remain explicit chronological choices. |
| O8 | Browser acceptance used 32 synthetic dictionary entries in isolated PostgreSQL and seeded score records. | Evidence clarification, not production dictionary expansion or a live full-stack scoring claim; calculation/persistence has separate Java integration evidence. |

PR CI/Sonar, release security/artifacts, production effective grants and Flyway
history (including any independently applied V56), deployment and live acceptance
remain separate gates. The original owner save incident's cause remains unproven.
Digest stays disabled. Existing B/C, real gold, recall, R4 and BUG-001/003 gates are
unchanged.

## Skills assessment export — explicit scope and deferred Frequency (2026-12-13)

Owner-approved frontend scope: **Copy Skills assessments** exports every inventory
row with assessment fields; **Vacancy frequency is not included.** Complete means
all inventory assessment rows, not every column on screen. Frequency export is a
separate deferred enhancement requiring a backend snapshot/revision contract for
the Interested-vacancy sample, profile union and evidence completeness. Assessment
revision heads alone cannot prove frequency consistency. Larger inventories beyond
the existing offset range also need a separately agreed continuation contract; the
frontend must refuse partial export. No Python/SQL change in this increment.

Uncommitted editor lifecycle/export implementation and focused browser/Node
verification are recorded in `docs/SKILL_MATCH_HANDOFF.md`. This is not deployment,
native Word/Excel acceptance or proof that the owner's original retained Save has
succeeded. BUG-009 and other live acceptance requirements retain their own gates.


## Skills exclusion review follow-up X6 — Ranking freshness alignment

Owner disposition, 2026-12-13: record as an explicit follow-up for this increment;
no ranking formula/default change is included in the exclusion patch. The ranking
helper can use a retained result when the stricter requirement-context or
valid-since checks used by exclusion/Details no longer qualify that result. A
vacancy may reappear in NORMAL with a stale ranking position. Visible freshness
and exclusion state remain authoritative; ranking does not establish a current
mandatory BLOCKER. Align the freshness predicates in a separately scoped matching
correction and verify ordering/reappearance across all supported sorts. See
[the exclusion contract](SKILLS_EXCLUSION_CONTRACT.md). Not fixed by this task.


## Skills exclusion review R2 — Unicode Details can lose graceful truncation

Owner disposition, 2026-12-13: LOW–MEDIUM, non-blocking; accepted as a known
limitation for this release. **DEFERRED, NOT RESOLVED.** No R2 implementation or
additional R2 tests are included in the final R1 correction.

The SQL Details bound counts 24,000 UTF-8 octets, while response serialization
uses ensure_ascii. Cyrillic can expand from 2 to 6 bytes per character and emoji
from 4 to 12. A 20-item fixture containing `😀Пример` repeated 60 times is about
19.2 KB at the SQL boundary and 57.6 KB serialized. Together with the surrounding
card it can produce 413 VACANCY_CARD_TOO_LARGE. Previously the attachment path
trimmed comparison items to a serialized 22 KB with pageTruncated/nextOffset.
The 64,000-byte response bound still holds. Likelihood is low for mostly ASCII
DE/AT text. A future scoped fix may restore serialized-size item trimming before
the final exact-card size loop, or make the SQL bound escape-aware. Current
release acceptance does not mean graceful truncation has been restored.


## Skills minimal correction N2 — Adjacent Java+Kotlin recognition

Owner disposition, 2026-12-13: LOW, accepted deferred limitation; not resolved by
this increment. The symbol-aware alias lookbehind also rejects `+` and `#` before
multi-letter aliases. In `Java+Kotlin`, Java is retained but Kotlin is no longer
matched. This compact notation is rare in postings. A future narrow correction
could restrict the extra symbol boundary to single-letter aliases. Do not expand
the current C++ fix or change its tests to claim this case is covered.


## BUG-010 — Flat vacancy representation can reduce skill evidence

Status: focused correction prepared locally; release and real-source acceptance
pending. The LinkedIn Bright Data adapter formerly passed `.text()` into both
primary storage and supplementary capture, losing headings and line structure.
The new supplementary capture preserves public HTML structure or original plain
lines, while the existing primary description identity and previously stored
source revisions remain unchanged. `DictionaryRequirementScanner` has a distinct
2,048-character evaluation line guard; active production `ScoringRequirements`
does not share that guard. The evaluation scanner result cannot be attributed to
the active v2 algorithm. No historical recapture or real vacancy was processed.
The focused correction proved structured About You/C++14 evidence is
REQUIRED and yields a BLOCKER at owner level zero under active ScoringRequirements.
The isolated SQL regression preserved historical calculation rows. Future
source exclusions can change as a consequence of the intended structural
correction. Live capture acceptance remains pending. See
[production LLM correction handoff](history/PRODUCTION_LLM_CORRECTIONS.md).

Historical evidence from the [evaluation scanner analysis](MODEL_COMPARISON_REPORT.md#5-dictionary-control-and-source-fidelity):
20/30 descriptions occupied one physical line. All 16 truncated documents
hit the 2,048 UTF-16 unit segment guard. In-dictionary recall was 8/72
against the original reference and 8/85 against the expanded reference.
These counts describe the evaluation scanner on the frozen layout. Later
capture changes do not repair that snapshot or measure live v2 recall.

## BUG-011 — Advisory importance depends on dictionary membership

The dictionary-dependent interpretation was replaced in
[PR #149](https://github.com/AlexS968/job-agent/pull/149).
[PR #153](https://github.com/AlexS968/job-agent/pull/153) now takes importance
from the model for grounded qualifications. Dictionary changes can affect
resolution and profile comparisons. They leave the stored model label intact.
Previously discarded groups cannot be recovered from diagnostics.

The AWS Certified Developer – Associate title retains its en dash. Other
spellings can enter through source-backed LINK. The deferred inventory UX
should explain why a REST APIs assessment does not cover API design or
development. See the [advisory dictionary handoff](PRODUCTION_LLM_HANDOFF.md).

### Advisory quality follow-up observations

The earlier heading and cue interpreter has been retired. Check employer-stack
classification against the supporting quote when reviewing advisory suggestions.

- N3: standalone years remain descriptive pending an applicability decision.
- N4: a stored document that repeatedly throws during projection can block
  later work in the ordered comparison queue. Tracked in BUG-012 below.
- N7: the client displays Unknown and retains the negation indicator. Detailed
  reasons for uncertain importance remain future UX work.

## BUG-012 — Advisory comparison drain can stop after partial progress

On 2026-12-25 four of seven historical rows were updated before a generic
deferral. Three old projections remained. Their full eligibility and the
exception are unknown. Deterministic Skills processing continued.

[PR #150](https://github.com/AlexS968/job-agent/pull/150) shipped the recovery
path included in the deployed revision. The worker advances past
invalid stored documents and unsupported anchors after rollback, keeps the
failed keys stale and records sanitized progress. Database and transaction
errors still terminate the drain. The eight-second interval does not
establish a timeout. Aggregate SELECT diagnostics expose observable drift,
not definitive eligibility. Keep open for [production readback](PRODUCTION_LLM_HANDOFF.md#comparison-refresh-recovery).
