# Job Agent: Complete delivery plan

## Phase 10.3 — CLOSED

**Advisory Extraction V5.1 — IN PRODUCTION** · **Regular LLM processing — ACTIVE**

On 2026-12-27, [PR #153](https://github.com/AlexS968/job-agent/pull/153) shipped in
[production release 52156388168](https://github.com/AlexS968/job-agent/actions/runs/52156388168). The weekday batch extracts skills
from eligible vacancies, records supporting quotes and compares applicant
qualifications with the owner's assessed inventory. The owner can review
unknown skills and link or accept them. Deterministic Skills v2 continues
to control ranking and exclusion.

See [production settings and operating procedures](docs/PRODUCTION_LLM_HANDOFF.md)
and the [release record](docs/PROJECT_HANDOVER.md). The dated planning decisions
below describe earlier milestones. The current release record takes precedence
for Phase 10.3.

## Current delivery priority

Prepare the project documentation, architecture diagrams and synthetic product
examples before starting another feature. This priority supersedes the README
placement in the phase table below. Verify scheduled processing separately
from extraction accuracy. Keep personal materials and interview notes private.

## 2026-12-25 — Phase 10.3 model comparison and subsequent delivery

The owner accepted the [bilingual evaluation](docs/MODEL_COMPARISON_REPORT.md).
Independent review closed M1–M4. On 22 matched vacancies the original-reference
recall difference (Qwen − Claude) was +0.68 pp, approximate 95% paired interval
[−6.41, +7.60] pp. Availability and latency favored Claude. The study did
not establish semantic superiority or support automatic model-driven exclusion.

The later [production advisory path](docs/PRODUCTION_LLM_HANDOFF.md) uses Claude,
owner-reviewed discovery, V63 and versioned reinterpretation (#146–149).
Deterministic Skills v2 stays pinned. [ADR 0013](docs/adr/0013-model-comparison-outcome.md)
retains its historical proposal status. Earlier local implementation notes below
describe their respective checkpoints. Publication of the evaluation changes
no runtime behavior and supplies no new production accuracy measurement.

## Phase 10.3 — Advisory dictionary expansion

The owner approved a one-time advisory dictionary seed with 96 skills. V63 shipped in [PR #148](https://github.com/AlexS968/job-agent/pull/148) and was verified in production. The deterministic dictionary remains pinned. See [the Phase 10.3 handoff](docs/PRODUCTION_LLM_HANDOFF.md).


## December 19, 2026 — independent delivery transition

Owner-approved D1/D2 replaces manual frontend promotion and routine backend release
approval with green-PR merge authorization. B1 backend `b202bb0` deployed in
[run 50531483436](https://github.com/AlexS968/job-agent/actions/runs/50531483436); the S0 cleanup retired legacy signing, admission,
embedded serving and manual production controls while preserving protected main and
D2 authority review. F1 frontend `1707076` published automatically in
[run 50543193696](https://github.com/AlexS968/job-agent-frontend/actions/runs/50543193696). The immutable previous-version restore and return to F1
succeeded in [run 50545364613](https://github.com/AlexS968/job-agent-frontend/actions/runs/50545364613) and [run 50545934350](https://github.com/AlexS968/job-agent-frontend/actions/runs/50545934350); the
frontend version, asset hashes, backend packages and release lock were read back.

[PR #144](https://github.com/AlexS968/job-agent/pull/144) completed B2 in
[production run 50550464954](https://github.com/AlexS968/job-agent/actions/runs/50550464954).
The [release runbook](docs/FRONTEND_DELIVERY.md) describes the connected browser
check and the independent deployment model.

## Historical delivery order — 2026-12-09

This dated disposition supersedes conflicting sequencing and pending-release
wording in the historical records below and in supporting documents. Keep those
records as evidence; do not repeat already completed implementation, audits or
cloud operations just because an older status was not updated.

### Owner-approved B product and technical dispositions — 2026-12-10

After the limited S1-R confirmation (READY FOR S1/S2), the owner approved the
following combined disposition. It supersedes earlier 'unresolved/proposed'
wording for these choices; it does not claim the code already implements them.
S1/S2 are not reopened. A+B remain one PR; C is the second PR, with no A-only
publication/deployment.

1. Unconstrained TECHNOLOGY requirements may be COVERED at BASIC or above, with
   the actual level shown. Explicit higher proficiency/years/version constraints
   still require matching evidence; do not extend this threshold to languages.
2. N1: identical supported version evidence may confirm that constraint. Different
   version strings alone yield NOT_ASSESSED, not GAP; no inferred compatibility or
   generic numeric ordering. Other proven constraint failures retain their rules.
3. N6: LANGUAGE never becomes COVERED merely from BASIC/GOOD/EXCELLENT. Automatic
   confirmation requires comparable explicit employer and owner language levels;
   otherwise NOT_ASSESSED. Missing employer minimum is not silently assigned one.
4. R2: a bare known-skill bullet outside requirement scope is a source mention,
   displayed separately. It does not enter required/preferred demand or requirement
   coverage denominators. Do not remove genuine unknown-strength requirements in
   a requirements section or erase original evidence.
5. Demand counts use the selected profile; an explicit All profiles view counts
   the union of distinct Interested vacancy identities once. Inventory remains
   owner-scoped, not copied independently between profiles.
6. Initial inventory is manually assessed on the protected website in demand-rank
   order. Every edit has history. Initial aliases are a versioned reviewed file
   confirmed by the owner through the normal PR flow; no separate alias editor.

N2 is mandatory B work before persisting/exposing affected assessments: merge/split
requires explicit owner remapping with a new assessment revision and retained old
history. Do not silently drop old-ID entries or automatically copy a level to a
new/split skill. Until confirmed, report remap-needed/NOT_ASSESSED with old/new ID
lineage visible; conflicting inputs need owner resolution. No ID reuse.

N3 is mandatory B work before exposing affected counts: derive strength from the
skill's validated strength evidence and applicable scoped heading, with clause-
level negation and conservative ambiguous-scope handling. Add fixtures for isn't
required, not strictly required, nicht unbedingt erforderlich, no longer required,
not a must and cues belonging to another skill in the same quote. No false REQUIRED
claim may be justified by a cue from a different skill. This is Java-only work,
not authorization for a model call.

N4/N5 and R1/R3 remain named recall/completeness limits for B's baseline; R4 section
scan cost remains a pre-C review item. Do not label them fixed or owner-accepted
without evidence. N7 retains exact final-edit test/run coverage. Record a focused
B fix/test disposition for N1/N2/N3/N6/R2, rather than closing them by prose alone.

Digest time/timezone still needs owner selection before enabling delivery. Do not
reuse the one-time BUG-001 reminder's time as a digest choice. Private gold labels
and their source-access approval remain required for the real B baseline; synthetic
labels are not owner-labelled real data. None of these decisions authorizes cloud/
provider calls, historical processing, invitations or a change to release authority.

### Owner disposition — 2026-12-10: begin offline 10.3 A, retain observation

The owner accepted the final website UI checks (4/4: brand icon, posting new tab,
conditional Apply new tab, working page/Details/navigation after return).
The release for `24ce0895b8e2dd8da039f16e0498efcd48861f65` completed successfully in
[run 48549659180](https://github.com/AlexS968/job-agent/actions/runs/48549659180).
V49 was released earlier as `0d022587` in run 48399203209. These are deployment
records, not real-data closure of BUG-001/003.

The approved bounded existing-data SELECT on 2026-12-10 found zero eligible new
salary work in its post-V49 window, zero acquired v2 salary examples, and zero
saved alerts received in its post-parser-release window. The windows/limits are
retained in private evidence under `/private/tmp/job-agent-phase10-2-acceptance-check/`.
No collection, provider acquisition, mailbox read, historical repair or data write
was performed for this check. Absence of suitable data is not a failed regression
and is not a passed production case.

The owner explicitly approved removing this wait as a blocker to pure offline
Phase 10.3 checkpoint A. Implementation/deployment/UI work for 10.2 is complete;
BUG-001/003 stay OPEN — deployed, awaiting suitable production observations.
This dated disposition supersedes earlier mandatory waiting language. It does not
activate B/C, models, private-document access or any unrelated phase.

At the end of each agreed implementation checkpoint/increment, and after its real
deployment when one exists, include both bugs in the completion checklist. Reuse
retained observations first. If still open, check suitable new ordinary data with
one bounded read using the approved check's scope; do not introduce background
polling, broader reads or a collection solely to manufacture acceptance. An offline
checkpoint does not require a deployment for this purpose. Required access/session
and any broader external-read approvals still apply; routine missing data does
not require another audit or repeat of successful suites.

Record the check date, release boundary, bounded data window, examples inspected
and result for each bug: PASS, FAIL, or NO_SUITABLE_DATA. Close BUG-001 only when a
new eligible source with stated pay agrees with stored facts/evaluation and the
website/Telegram presentation, including truthful non-comparability. Close BUG-003
only when a suitable new alert's evidenced management links do not cause false
unsupported review while valid postings remain durable. Counts alone do not prove
that the management form occurred; use a separately authorized minimal message
read if needed. Unknown link forms must still produce truthful review.

NO_SUITABLE_DATA carries the open follow-up to the next checkpoint without
blocking A. A real failure gets a concrete defect/scope disposition before further
work relying on that behaviour. Keep all existing no-backfill and spending controls.
The already scheduled salary reminder remains a one-time reminder; this checklist
adds no recurring automation or silent production access expansion. Publish these
notes with the next working PR, not a standalone documentation release.

### Phase 9 acceptance reconciliation — 2026-12-09

The missing 9A chain is now established by approved bounded production SELECTs:
search lead `757` / attempt `400` -> BVNK official careers verification `499` ->
active verified registry `34` -> later attributed `greenhouse:bvnk` observations
`1899`–`1901`, linked to vacancies `1549`–`1551` on 2026-12-07. See the
[closeout evidence and limitations](docs/PHASE_9A_SOURCE_COVERAGE.md#phase-9-closeout-reconciliation--2026-12-09).
No source activation, provider request or collection was performed for this check.
9B owner acceptance, completed 9C session/accounting checks and the accepted V48
website release are reused. Following the owner's instruction to complete Phase 9,
the independent narrow review found no blockers. The owner then completed the last
route check: authenticated same-origin `GET /linkedin?profile=alex-de&limit=1&offset=0`
returned `{"status":200,"structureOK":true}` on 2026-12-09. **Phase 9 is closed within
its agreed evidence-bounded scope.** BUG-007 historical 502 causation remains
unproved; the route check is not a full-volume, all-profile acceptance claim.
No broad audit or successful suite was repeated. Documentation publication remains
pending with the next working PR.
The historical pending statements below are superseded by this dated reconciliation;
the owner's retained Phase 10.2 work and later deferrals below are unchanged.

### Completed current release

Phase 10.1 is owner-accepted, including the Telegram avatar. The first real
automated website release completed successfully for application revision
`d72bc336dc0b2cb10914d12af5bcc98dfb2800b6`, with V48, verified artifacts and restored
operational states. The owner accepted and closed the website/current/archive
increment on 2026-12-09. See the [release record](docs/PRODUCTION_RELEASE_AUTOMATION.md#first-real-automated-release-completed-and-accepted--2026-12-09)
and [Actions run 48283052944](https://github.com/AlexS968/job-agent/actions/runs/48283052944).
The S3 permission correction and closeout were subsequently merged in PR #117;
that source/documentation publication is not another application deployment.
A separate physical-phone website layout check was not independently evidenced;
the submitted phone screenshot showed the Telegram chat. Do not report it as a
passed mobile check or reopen the owner-accepted release on that basis.

### Phase 10.2 delivery and observation handoff

The salary-facts change and evidenced LinkedIn management-link correction are
implemented, reviewed and deployed. The owner accepted both website follow-ups:
new-tab outbound links and the existing Telegram avatar in the site header.
BUG-001/003 are retained as production-observation follow-ups, with the explicit
2026-12-10 owner disposition above permitting pure offline 10.3 A now.
Do not manufacture new provider work or process historical data to close them.

B/C retain their own product, resource and activation decisions. The owner moved the
[HTTPS domain transition](docs/CUSTOM_DOMAIN.md) ahead of 10.4 on 2026-12-26.
Local implementation is approved. Installation, acceptance and subsequent
retirement of the AWS address are separate decisions.

### Agreed sequence after that gate

1. **10.3 — skill demand, owner proficiency and explainable matching:** use a
   deterministic admission funnel, versioned schema-v4 requirement groups and
   alternatives, Java-derived EN/DE strength, owner levels NOT_ASSESSED/NONE/BASIC/
   GOOD/EXCELLENT, Interested-sample demand counts and Java comparison counts.
   Add bounded cached LLM extraction for eligible new work and labelled
   dictionary-only fallback; daily Telegram digest only for new unassessed skills.
   See the [10.3 implementation plan](docs/PHASE_10_3_SKILLS_MATCHING_PLAN.md).
2. **10.4 — evidence-grounded application preparation and outcomes:** reuse
   requirement evidence and approved career facts for fit/gap explanations,
   employer questions and CV bullet selection with validated fact IDs/versions.
   Owner-reviewed drafts/export and application outcomes remain traceable;
   cover letters follow only if useful. No automatic sending or invented skills.
   See the [10.4 implementation plan](docs/PHASE_10_4_GROUNDED_APPLICATIONS_PLAN.md).
3. **Between 10.4 and 10.5 — deferred work:** BUG-005 provider free-credit renewal /
   accounting evidence, BUG-006 Telegram budget/accounting notifications and the
   portfolio README. Existing reservations, paid-overage denial and safety
   controls remain active. Establish provider evidence before promising automatic
   renewal. These items no longer block 10.3/10.4.
4. **10.5 — evidence-linked career analysis:** use stored skill, market and outcome
   evidence with cited retrieval; select any RAG mechanism when designing this
   phase, without prematurely requiring embeddings, pgvector or a new service.
5. Continue the already agreed later project phases. Optional Phase 11 and
   invitation-only/profile Phase 12 retain their existing scope. Keep the final
   sign-in follow-up at the end if further project stages are added.

**Last item in the entire project backlog:** secure Telegram-to-website sign-in
handoff without repeated credential entry. Schedule it after every already planned
project phase, including later additions, not immediately after 10.5. It must
establish a verified, account-bound browser session; an ordinary URL is not an
authentication mechanism. No implementation or deployment is authorized now.

### Detailed 10.3/10.4 planning disposition — 2026-12-09

The owner requested both phase plans be recorded together for Claude's independent
architectural review before implementation. This replaces the earlier narrow
10.3 inventory-only description: automatic comparison of new vacancies against
the owner's confirmed proficiency is part of the product goal. It does not
replace salary/country checks with an opaque suitability score. Application-level
LLM integration, its bounded execution and meaningful evaluation are portfolio
and product requirements; AI-assisted code generation is not equivalent.

The [10.3 plan](docs/PHASE_10_3_SKILLS_MATCHING_PLAN.md) records the discussed
requirements, three logical checkpoints in two implementation PRs (PR 1: A+B,
PR 2: C), including an end-of-A narrow contract review before B, acceptance,
cost/recovery and open choices. The [10.4 plan](docs/PHASE_10_4_GROUNDED_APPLICATIONS_PLAN.md) records
the downstream approved-facts/drafting workflow and its private-storage gate.
They are planning documents for review, not shipped capabilities or production
activation. Existing extraction is a manual pilot; do not describe it as an
active automatic new-vacancy process. Required/preferred strength is derived by
versioned Java EN/DE rules from validated evidence; LLM semantic correctness still
needs evaluation. Missing source text is explicit, never zero requirements.

Confirmed direction: requirement alternatives and additional kinds; owner levels
NOT_ASSESSED/NONE/BASIC/GOOD/EXCELLENT with revisions; distinct Interested counts
listed from two vacancies; Java matching with unknown/related states and counts,
not percentages; reusable versioned extraction; labelled dictionary fallback;
conditional daily new-unassessed-skill digest. Coverage outcomes are COVERED,
GAP, NOT_ASSESSED and RELATED_ONLY; STRENGTH_UNKNOWN is a summary bucket only.
OR precedence is COVERED > NOT_ASSESSED > RELATED_ONLY > GAP. BASIC-and-above
coverage for unconstrained technologies is proposed for owner confirmation;
explicit years/versions/qualification constraints still need evidence. Proposal:
soft competencies are display-only without levels; inventory-level controls apply
initially to technologies, languages and certifications, without treating a level
as proof of a formal qualification. Unknown country/pay must not be
silently treated as disqualification, and prior vacancy rejections must not create
unapproved broad rejection rules.

Still to decide: provider/model, daily/aggregate budgets and price-review validity;
per-profile versus combined demand counting; owner gold-set labelling and private
evidence location; alias confirmation; digest time; future beta inventory rules;
and 10.4 private-document storage/access/export and privacy terms. Proposed quality
thresholds require explicit approval with defined denominators and absolute error
counts. The owner confirms local qwen3:14b/Ollama is already installed and is
included in the dictionary/cloud/local comparison. It is laptop-only/offline or
development evaluation, not reachable from AWS; execution requires authorization.
Rule suggestions inferred from rejection reasons are a deferred owner wish:
revisit after enough decisions establish repeatable patterns, with a sample
threshold and every resulting rule explicitly approved before use.

No new paid call, historical extraction/backfill, document upload, resource,
provider activation or deployment is authorized by recording these plans. A live
run on retained historical gold texts requires an explicit owner decision before
checkpoint C: exact texts/hash, maximum calls/attempts including retries, numeric
USD ceiling/expiry and private response storage/access/retention. The required
dictionary-versus-cloud comparison cannot be produced without those authorized
calls or verified equivalent retained responses (none claimed today).
**December 21 owner disposition for C.** The experimental model comparison is
complete. Claude Haiku 5.5 is the approved operational advisory candidate with
no LLM-driven exclusion or ranking. Production implementation requires the
complete dynamic dictionary loop in the backend and independent React PR.
The deterministic v2 dictionary and policy remain pinned. Use a single bounded
paid attempt per eligible future source, with no automatic uncertain retry and
no permanent three-item cap. The three-attempt maximum applies only to initial
controlled validation. The reviewed implementation and release gates are in
[Production LLM handoff](docs/PRODUCTION_LLM_HANDOFF.md). Owner-approved
D1–D3: single-owner shared dictionary; immutable first-activation cutoff,
seven Berlin calendar days and newest eligible work first; no paid work for
manual owner rejection or baseline ineligibility. Controlled attempts count
all outcomes, and bounded retry applies only to proven non-billable transient
rejections. See [the correction handoff](docs/history/PRODUCTION_LLM_CORRECTIONS.md).
The earlier C planning
paragraphs below are dated proposals where they differ from this disposition.

Use existing infrastructure where feasible and the automated pipeline; C adds
reviewed secret/container/IAM wiring. Phase 10.3 has exactly
two implementation PRs: A+B dictionary-first with provider calls disabled, then C
for provider-neutral interface, trigger, period budget/two-layer cache and
price-gate replacement. A is pure Java/unit tests: new v4 package/schema/validator,
bounded NFC dictionary scanner, EN/DE strength/constraint resolver, immutable skill
IDs, complete matching truth table/property tests, synthetic fixtures and gold
labelling template. Keep the v3 pilot frozen. No migration, Spring, DB, network or
provider. A may start under the 2026-12-10 owner disposition above; BUG-001/003
observation is checked at checkpoint close rather than an indefinite start gate.

Record the preferred C design in A: one PENDING public extraction-work row for
every newly persisted text-bearing public source revision, created in that same
transaction; eligibility is evaluated only at drain time. No historical enrollment
or profile-dependent insertion. Then bounded drain inside the existing batch run;
not a gateway call inside the transactional per-profile SQS evaluation handler.
Existing SQS accepts only two event types, consumes each message once and has
120-second visibility/3 receives; batch bounds are 900 seconds/50 events. One
20-second provider attempt per drain item, durable retries; review the proposed
120-second sub-budget with a 10-second completion reserve and a 30-second attempt
envelope (at most three in the full sub-budget), plus remaining-time checks.
No silent runtime/visibility increase. C needs new period-keyed budget rows and
owner-created secret plus reviewed Terraform/container/IAM wiring; those do not
already exist. Lost response means assume billed, retain full reservation and
block automatic repeats of that work; unrelated work can continue within caps.
An owner-authorized new capped attempt is not a recovered lost response.

Separate cached raw validated provider output (public revision, prompt hash,
schema/model) from freely recomputed dictionary/lexicon interpretation and private
inventory matching. No paid repeat on dictionary edits. Extraction prompts have
only title/location/description/workplaceType/salary, with private-canary tests.
Keep the complete 24,000-byte request ceiling; refuse oversized requests with
explicit incomplete status rather than silently clip.

Independent technical review and its confirmation are recorded separately from
the interview-preparation advice. Final confirmation: ACCEPTED, plan incorporation
only; no new contradiction blocks A. A1-A6, C1-C9 and evaluation/10.4 corrections
are incorporated; L1/L2 wording is tidied below/in the linked plans. This is not
approval of model calls or activation. The owner has since authorized pure offline
A under the separate 2026-12-10 observation disposition. OR and AND properties use their own documented orders; their
truth-table outcomes are unchanged. A adds quoted
level/years/version constraints, bounded AND-of-OR nesting, partial/empty-group
handling, immutable ID lineage and outcome property tests.

In B, assess the initially empty inventory by demanded skills and record the
no-provider gold-set baseline first. Telegram card/digest comes last in B, not C.
Gold comparison separates raw model fidelity, Java interpretation and end-to-end
matching. False-REQUIRED percent is descriptive, not a small-sample pass line;
zero negation/injection errors on explicit fixtures are the proposed safety gates.
Before C, accept provider text-handling/retention/source provenance and the bounded
call/USD exception. Verify local qwen thinking disabled, explicit context size,
temperature/seed, digest/quantisation and shared-validator outcomes at execution;
these are checks, not claims about a completed local run.

Proposed 10.4 first release: manual approved facts/bullets in the private owner-scoped
DB, deterministic selection and streamed non-persisted export, no CV upload or S3
file. Confirm privacy, grants, retention, language and bounded export format before
its A. Later stored documents require separate storage review. All LLM owner prose,
including fit/gap explanations, needs fact citations and scoped number/date/
technology/seniority/intensity/ownership checks with reviewed normalization; no
first-release translation. The model must beat deterministic selection or its
10.4 sub-scope is explicitly deferred. Accepted live 10.3 extraction can independently
meet the portfolio LLM goal; neither a pilot nor a fixture alone does so. Manual
applications need not wait for 10.4. The deferred block and final sign-in item
below keep their agreed positions. Publish these local planning edits with the
next suitable working PR; do not create a documentation-only release for them.

### Storage constraint for later document features

The owner-approved S3 ListBucket grant permits key-name listing of the current
private service-data bucket. No resumes, personal documents or person-named files
may be stored there under that acceptance. Review document storage and the grant
again before Phase 10.4 (or another phase) introduces private CV/documents. The
future S3 document architecture below is planned, not permission to ignore this
condition or upload personal files now.

## Historical delivery records and original phase contracts

Status: 2026-11-28. Phase 5 is closed for its agreed AWS delivery scope: a controlled two-profile batch exited 0 on 2026-11-11, and EventBridge Scheduler invoked RunTask at 19:00:49 Europe/Berlin on 2026-11-12. Both runs produced DE/AT `PUBLISHED` markers and delivered both emails; Aurora returned to 0 ACU. The 2026-11-12 stopped-task record was unavailable, so its exit code was not independently checked. The earlier Scheduler PassRole failure was corrected. Phase 6 closed on 2026-11-15 under the owner-agreed criterion: an earlier controlled combined publication was verified, and the replacement image passed a controlled startup/no-replay run and returned Aurora to 0 ACU. Full publication on that image and its ordinary scheduled invocation were not observed. Earlier Phase 5 database, restore, SQS and security milestones remain documented in the Phase 5 records. Phase 3 and Phase 4 are not declared complete. This is the authoritative development entry point. `PROJECT_PLAN.md` and `FIRST_INCREMENT.md` contain supporting detail; this plan takes precedence in a conflict.

Latest Phase 9 closeout update, 2026-12-01: the final real browser refresh passed (HTTP 200, ACTIVE, unchanged absolute deadline). The remaining planned session check is complete. Known bugs are tracked in [docs/BUGS.md](docs/BUGS.md), including newly observed authenticated vacancy-list HTTP 502 requiring audit triage. The handover and workflow/instruction package are now prepared locally; next are owner review/publication, requested new role environments and the independent comprehensive Claude audit of 9A/9B/9C before official Phase 9 closure; no whole-phase completion is claimed here.

Project transfer entry point: [Project Handover Summary](docs/PROJECT_HANDOVER.md), prepared locally on 2026-12-01 for Step 2. It indexes current decisions, deployed state, verification evidence, bugs and source-coverage limits. Step 3 has now prepared the [Multi-AI Development Workflow](docs/MULTI_AI_WORKFLOW.md), aligned [AGENTS.md](AGENTS.md) and created [CLAUDE.md](CLAUDE.md) locally. Owner review/publication, new environments and the independent whole-Phase-9 audit remain pending; prepared files do not establish an active migration or completed audit.

Phase 0 completed on 2026-10-07 when the user accepted the preliminary AWS estimate. `PHASE_0.md` records requirements from the existing workflow, source documentation checks, the proposed Fargate/Aurora design and us-east-1 estimate with explicit assumptions. There is no EU-only region requirement: cost and reliability take priority over data location. The estimate excludes later LLM/search-provider choices and does not authorize paid deployment.

**Target strategy agreed 2026-11-17:** implement the existing LinkedIn-alert stream in Job Agent first, then grow a multi-channel vacancy and employer registry. Aggregator vacancies remain usable when an employer career page is empty or unavailable. Add employer-page monitoring where independently verified and permitted. Cover Germany, Austria, Remote Europe and Remote Worldwide as separate search directions; a remote label never establishes work-country eligibility. The [target system and AWS diagrams](docs/TARGET_ARCHITECTURE.md) describe planned changes, while the [retirement register](docs/SOURCE_ARCHITECTURE_RETIREMENT_REGISTER.md) tracks code to replace or remove only after its replacement works. Current AWS behavior and the historical source experiments below remain distinct from this target.

## 1. Product

Job Agent is an autonomous cloud job-search application. Scheduled runs discover vacancies from multiple sources, persist and deduplicate them, evaluate explicit criteria, present an explained shortlist and capture user decisions. Later features help draft applications and track outcomes. Applications and other actions requiring human judgment need explicit user approval.

Job Agent took over LinkedIn alerts from the legacy Gmail → Google Sheet pipeline on 2026-11-19. PostgreSQL holds the imported history. The unified AWS task processes new alerts first on weekdays at 19:00 Europe/Berlin, then the other enabled sources. The product must then extend beyond one alert provider through additional vacancy channels and independently verified employer career pages. Source coverage and useful candidate yield must be measured, not inferred from the number of scraped pages.

## 2. Component responsibilities

- **Java 21 / Spring Boot:** discovery, normalization, evaluation, recommendations, actions and APIs. The same application code runs locally during development and on AWS in operation.
- **PostgreSQL:** the new system's master after cutover, storing vacancies, employers, evaluations, decisions, applications and runs. JSONB stores raw source responses and versioned AI extraction.
- **S3:** private CVs/documents and generated CV versions. Database records hold object references and version relationships; files never enter Git.
- **EventBridge Scheduler:** the owner approved one collection task at 19:00 Europe/Berlin, Monday through Friday. It replaces the separate Gmail schedule and the Tuesday/Thursday batch cadence on rollout. The protected vacancy page is the result surface. Outgoing Job Agent email is retired by the same change. Implementation and ordinary-run AWS acceptance are separate. See the [weekday collection runbook](docs/PHASE_5_SQS_RUNBOOK.md#weekday-collection-and-email-retirement).
- **AWS compute:** ECS/Fargate already runs the Java batch; Lambda serves the protected page. Extend the existing deployment in bounded steps for Gmail intake, additional channels and due employer-page checks. Review resource limits and costs before enabling each addition.
- **CloudWatch, IAM, secret storage and backups:** observability, limited privileges, credentials and recovery.
- **Google Cloud OAuth registration:** grants the Java application Gmail access. It does not host the application/database. Existing ChatGPT Gmail access belongs to the old workflow; the AWS application needs its own authorization.

A future House Agent may reuse platform patterns but keeps its domain logic and schedule separate. Deliver a useful Job Agent before extracting a shared platform.

## 3. One agent run

1. Assign `run_id` and select enabled sources.
2. Ingest direct vacancy observations from LinkedIn alerts first and, after individual provider approval, other APIs/feeds. Separately poll due, verified employer career sources. An employer's empty page does not invalidate a vacancy observed through an aggregator. Do not assume arbitrary websites permit automated collection.
3. Persist source identity, raw payload or permitted excerpt, original vacancy URL, discovery time and adapter version. Resolve the employer through evidence and aliases; employer name alone is insufficient.
4. Normalize role, employer, location, working arrangement and requirements. Deduplicate with provider IDs and evidence-backed cross-source links while preserving every observation.
5. Apply a cheap role-family candidate screen before deeper analysis. Deterministic criteria separate exclusions from unknowns. Use bounded, approved AI extraction or evaluation only for changed, potentially relevant vacancies; retain evidence, model/prompt version, cost and retry state. A role can qualify even when its title omits Java if the description establishes backend relevance.
6. Present a shortlist with links, reasons for/against, unknowns and recommended next actions. Record interested/not interested feedback and reasons.
7. Update criteria/prompts in a controlled, versioned way and compare quality. A separate periodic analysis later measures comparable market cohorts and proposes cited career actions; an owner-selected vacancy may later trigger tailored CV and cover-letter drafts. Do not submit applications autonomously.
8. For Gmail messages, finish processing and commit PostgreSQL state before labeling, marking read or archiving. Persist failed Gmail actions for safe retry.

### Selection criteria and useful results

Phase 4 should use a versioned, privately stored search profile. The initial role families are senior Java/Spring backend, backend/integration engineering, application modernization and senior software engineering; application management or technical operations is a reserve category when experience fits. These are configurable search preferences, not permanent source-code constants. A future owner-facing control may edit roles, location and salary after the first useful shortlist is proven; it does not add a new phase now.

Search Germany, Austria, Remote Europe and Remote Worldwide as distinct directions; rank only after the vacancy is linked to an applicable profile and the evidence is evaluated. Remote Europe/Worldwide describes where a role is advertised, not permission to work permanently from the user's country. Keep the employer's marketing `remote` label separate from verified work-country eligibility. Mark missing or contradictory eligibility as unknown and surface it for review rather than inventing permission. Keep the owner's target salary in private configuration as a soft preference, not an automatic rejection threshold; lower-paid roles can remain visible when they offer a credible employment option. Do not commit an individual's salary target, residence, applications or employment decisions to this public repository.

Measure usefulness after filtering: suitable vacancies, applications sent, interview invitations, rejections with known reasons, and application-to-interview conversion. Found-vacancy count is a diagnostic, not the main success measure. Start real applications when the useful shortlist and human review are ready; later phases can improve the agent while applications continue.

Greenhouse and Lever import verified employer boards today; the bounded Tavily pilot produced URL leads but no new activated source in its controlled run. They remain useful adapters, not the entire discovery strategy. The next delivery starts with the working LinkedIn alerts through Gmail. Assess additional channels individually against access terms, measurable DE/AT and remote yield, deduplication, reliability and cost before integration. Adzuna's limited trial key and other candidate channels are research inputs, not approved recurring production services. A direct vacancy can be displayed with its own provenance even when no official employer page is verified.

## 4. Code and repository architecture

Start with one `job-agent` repository containing a modular application and infrastructure as code. Extract a platform repository when a second agent actually uses shared components.

Domain modules/packages:

- `source`: provider adapters, Gmail intake, verified career-page polling, raw observations and provenance.
- `vacancy`: canonical employers with domains/aliases, vacancies, normalization and evidence-backed cross-channel deduplication.
- `evaluation`: criteria, LLM gateway, prompt versions and evaluations.
- `review`: shortlist, user decisions and feedback.
- `career`: structured career profile and private-document references.
- `application`: drafts, explicit approval and submission history.
- `outcome`: responses, interviews, offers and results.
- `run`: scheduling, idempotency, errors and pending external work.
- `infra`: migrations, AWS configuration and deployment.

When user review is introduced, minimal APIs retrieve the shortlist, show a vacancy with evaluation/source URL, save feedback and show run history. Later APIs create/approve/reject application drafts and record outcomes. Scheduled batch execution does not require HTTP controllers. A protected report can precede a UI; agree delivery and access controls before personal data is connected.

Event processing follows [ADR 0001](docs/adr/0001-event-driven-processing.md). Phase 2B locally implements a durable outbox and synthetic-handler delivery/retry tests; Phases 3–4 connect real discovery/evaluation work. The user selected SQS as the cloud transport. Diagnostic SQS, rules evaluation, controlled two-profile batches and one scheduled DE/AT publication were observed in AWS. This closes the agreed Phase 5 AWS delivery scope, not the complete operating-cost, populated-data recovery or long-term reliability questions. See the [public-safe Phase 5 architecture](docs/PHASE_5_AWS_ARCHITECTURE.md) and [ADR 0009](docs/adr/0009-sqs-outbox-delivery.md).

Layers and naming follow [ADR 0002](docs/adr/0002-layers-and-naming.md): Controller → Service → Repository/Mapper, `Entity`/`DTO` suffixes and separate `exception`, `exceptionhandler` and `config` packages. Start with domain packages and internal layers in one Maven project. Separate Maven modules require a concrete justification. Introduce automatic forbidden-dependency checks as layers appear.

## 5. Incremental data model

Phase 1 delivered `agent_runs`. Foundation migrations in subsequent tasks introduce `source_items`, `processed_messages`, `employers`, `vacancies`, `vacancy_sources` and `external_actions`, as required by scope. Use unique source identities and action idempotency keys; employer name alone is not an identity.

The revised target adds a canonical employer registry with aliases, verified domains and optional career sources; provider-specific vacancy identities; observation-to-vacancy links; source polling state; and separate coverage/quality measures. Preserve direct aggregator vacancies even if no employer career source is available. Existing tables and migrations remain historical facts; design additive migrations only when implementing each new contract.

Then introduce `evaluation_criteria`, `vacancy_evaluations`, `review_feedback`, `searches` and `shortlists`. When needed, add `career_profiles`, `skills`, `experience`, `projects`, `certifications`, `education`, `languages`, `documents`, `cv_versions`, `applications` and `outcomes`. Embeddings/pgvector come later. Preserve raw payload and extraction versions for reprocessing.

## 6. Phases and acceptance criteria

| Phase | Scope | Done when |
| --- | --- | --- |
| 0. Requirements and architecture | Inspect old Sheet/workflow; define roles, geography, criteria and discovery sources; establish regional cost assumptions. | Requirements, inputs/outputs, source choices, suitable/unsuitable examples and preliminary AWS design/estimate are documented. Completed 2026-10-07; provider costs and deployment budget remain follow-up decisions. |
| 1. Foundation | Java/Spring Boot, Docker PostgreSQL, migrations, secret-free configuration and CI. | Clean documented startup and passing checks. Completed in PR #2 on 2026-10-11. |
| 2. Persistent state and safe processing | Runs, source inputs, vacancies, stable IDs, transactions and pending events/actions. | Repeated inputs create no duplicates; failed DB writes trigger no external action; failed processing can retry safely. |
| 3. Independent discovery | First agreed non-Gmail sources, source URLs/raw data, normalization and deduplication. | Real new vacancies are discovered without LinkedIn alerts and repeat runs do not duplicate them. |
| 4. Evaluation and shortlist | Versioned private selection criteria, initial filters, cloud LLM and explained shortlist with provenance and explicit eligibility unknowns. | A reviewable shortlist and evaluation cases demonstrate which vacancies pass and why, including role families, actual remote eligibility and salary preference. First useful MVP. |
| 5. AWS | Application, PostgreSQL, S3, secrets, schedule, logs, alarms, backups and restore test. | Runs work without a MacBook; costs/errors are visible; budget notification and recovery are verified. |
| 6. Feedback | Diagnostic yield, recorded vacancy decisions/reasons and versioned shortlist-quality comparisons. | Source and profile yields are reproducible; owner feedback persists without overwriting history; comparisons use stored evidence. |
| 7A. LinkedIn alert intake | Give the Java application its own Gmail OAuth authorization; ingest existing LinkedIn vacancy alerts into durable source observations, normalize and deduplicate them, and evaluate DE/AT plus Remote Europe/Worldwide with explicit eligibility unknowns. | Controlled runs show real linked vacancies, source provenance, stable replays, useful candidate yield and bounded mailbox/API usage without altering the old pipeline's master. |
| 7B. Old pipeline reconciliation and cutover | Import a full Sheet snapshot and final delta, map legacy statuses and actions, reconcile duplicates, then switch the master and retire the old writer. | Cloud rehearsal and reconciliation of counts, statuses and actions pass; failed Gmail actions safely retry; the Sheet remains the old pipeline master until confirmed cutover. |
| 8. Semantic matching | Conditional embeddings/pgvector after measuring baseline matching quality. | A measured matching deficiency and improvement over ordinary rules justify this optional phase; it does not block analytics. |
| 9A. Multi-channel coverage and opportunity report | 9A.1 adds individually approved vacancy channels, builds the evidence-backed employer registry, and polls verified employer career pages when useful; 9A.2 adds a separate protected opportunity report with navigation from the vacancy page. Retain and repurpose the existing role-candidate screen and Greenhouse/Lever adapters where useful. | Real runs show multiple useful source streams, imported vacancies and stable deduplication; distinguish direct aggregator observations, career-page observations, role candidates and recommendations. Show provenance, overlap and sample limits. The earlier Tavily-only expansion experiment does not meet this acceptance criterion. |
| 9B. Monthly vacancy observations | The [Market Analysis view](docs/PHASE_9A_SOURCE_COVERAGE.md#phase-9b-market-analysis) compares observed vacancy counts for two completed Berlin calendar months. | The owner accepted and closed the first release on 2026-11-25 after AWS verification. The report shows time windows, source mix, confirmed overlap and unknown coverage. Market, employer and skill trends remain unavailable until comparable evidence supports them. Application outcomes enter after Phase 10.4. |
| 9C. LinkedIn review readiness and shared vacancy browsing | Apply dates, freshness, filters and sorting to all current and future source channels. Make the dominant LinkedIn-alert stream useful before mobile review: preserve and explain advertised geography separately from evidence of permission to work from DE/AT; correct supported old cards through a reviewed bounded repair; show original posting links, known posting date or age, alert receipt and first-stored time without conflating them; show freshness and uncertainty so returning after several days does not lose unseen vacancies. Review the owner session behavior and page usability needed for Telegram handoff. | Real LinkedIn cards can be reviewed with source, role, location, date provenance and an honest next action. A missing posting date or work-country permission stays unknown. The owner can distinguish newly seen, previously seen and availability-unverified vacancies; no arbitrary fixed three-day cutoff silently hides them. |
| 10.1. Telegram vacancy review and web filters | Review vacancies on demand in a private Telegram chat with enough evidence and the original posting link to make a decision. Save Interested, Not a fit, or Needs clarification with the applicable reason for reviewable stored vacancies, including LinkedIn observations with unknown country eligibility. Use the same per-profile decision history on the web. Show undecided, interested and needs-clarification vacancies by default; provide a separate filter for rejected vacancies and allow revisions. Keep reports on the protected website. | A decision made in either interface appears in the other for the same vacancy and profile. Repeated delivery creates no duplicate feedback. Rejected vacancies are hidden by default and remain reviewable. Unknown geography or missing evidence is shown, not promoted to a recommendation. |
| 10.2. Website redesign and retained data/link corrections | Implementation/releases and website UI acceptance are complete. BUG-001/003 remain open, deployed and awaiting suitable new production observations; owner disposition 2026-12-10 permits pure offline 10.3 A without waiting. | Check both bugs at each checkpoint close/after a real deployment; retain PASS/FAIL/NO_SUITABLE_DATA evidence. No synthetic closure, historical backfill or manufactured collection. README and BUG-005/006 retain their deferred positions. |
| 10.3. Skill demand, owner proficiency and explainable matching | **CLOSED** — [Advisory Extraction V5.1](docs/PRODUCTION_LLM_HANDOFF.md) runs in the weekday batch. | Evidence-backed skill discovery, inventory comparison and budget controls are active. Skills v2 retains ranking and exclusion. |
| 10.4. Evidence-grounded application preparation and outcomes | Follow the [10.4 plan](docs/PHASE_10_4_GROUNDED_APPLICATIONS_PLAN.md): proposed manual owner-scoped DB facts, exact-bullet selection, approval and streamed non-persisted export first; no CV upload/S3 file. | Guard all model owner prose, not only rewriting; scope/canonicalize invariants with no initial translation. Model must beat baseline or drafting is deferred; accepted live 10.3 extraction still demonstrates application-level LLM. Review later document storage before real CV uploads; manual applications need not wait. |
| Between 10.4 and 10.5. Deferred accounting, notices and README | Establish verified provider-period/accounting evidence for BUG-005, deliver deduplicated Telegram warnings for BUG-006, and publish an evidence-based portfolio README with architecture/CI/CD/data-flow diagrams and approved screenshots. | Keep spending safeguards, unresolved-work accounting and truthful delivery state; no assumed monthly refill or paid continuation. README distinguishes deployed behaviour from plans and contains no private inputs. These tasks do not block 10.3/10.4. |
| 10.5. Evidence-linked AI career analysis | After owner decisions, skill evidence and application outcomes are available, analyze the Market Analysis report and stored evidence to propose cited career directions and next actions. Select paid LLM/search providers and costs before integration. | AI output distinguishes observed facts from inference; the owner reviews every proposed action. No automatic criteria changes, skill claims or applications. |
| 11. Optional ML | Consider a separate model only with sufficient data and measurable benefit. | Comparison supports the decision; this phase may be omitted. |
| 12. Invitation-only accounts and configurable search profiles | Invite selected users to the website and Telegram bot. Give each account its own profiles, shortlists, decisions, skills inventory, CVs and application history. Reuse a shared corpus of public vacancies where appropriate. Support additional countries, professions and specializations through profile configuration. Pilot a non-Java profession, such as marketing or UI/UX design, and a country beyond Germany and Austria once source coverage and eligibility rules are verified. No billing or subscriptions are in scope. | Complete a security review before inviting others. Verify invitation, revocation, web/Telegram account linking and isolation of private data. Show useful results for the pilot profiles and explain source or eligibility gaps. Phase 11 is optional and does not block this phase. |

Phase 6 has four bounded increments. **6A** produces a reproducible diagnostic view of unique stored vacancies and useful shortlist entries by source and DE/AT profile. It separates exclusion reasons from unknown conditions, explains cross-source overlap and sample limits, and never adds per-profile counts as though they were distinct vacancies. It can locate losses in discovery or evaluation, but cannot infer why the owner did not apply before feedback exists. **6B** stores the owner's vacancy decisions and reasons against vacancy identity, profile and evaluation version without overwriting earlier decisions. **6C** compares shortlist quality and relevant criteria/extraction versions using stored evidence and feedback. **6D** is the final Phase 6 verification and targeted-refactoring increment: preserve startup failure causes, assess the deployed image and Cognito MFA prompt, and prepare a reviewed security fix. Selection-criteria changes remain explicit and versioned; one decision does not automatically establish a new preference.

Phase 6A also requires country-specific work-eligibility evidence: a Berlin vacancy without evidence of permanent work from Austria must not be an AT recommendation. The historical Phase 6A combined result email separated newly stored vacancies from previously stored vacancies that first became relevant for a profile. The full current shortlist stays on the protected page. Phase 6D locally addresses the startup-cause and image-finding follow-ups; cloud verification is separate. These follow-ups do not reopen Phase 5.

Phase 6A.1 deployed the [protected read-only vacancy page](docs/PHASE_6A_PAGE.md). On 2026-11-15, the protected page loaded one Germany vacancy and no Austria recommendations after an initial read failed and a manual retry succeeded; the failure cause is unknown. The controlled scheduled batch exited 0, logged one PUBLISHED combined result with all four new-opportunity counters at zero, delivered one combined email, and was followed by two 0-ACU Aurora metric periods. This verifies that controlled 6A.2/6A.3 path, not the normal Tuesday/Thursday scheduled run or every yield diagnostic. V19 retains historical country-email records and tracks stable per-profile vacancy notification identity with revision/profile/policy provenance. Error alerts remain separate. Phase 6B is deployed: on 2026-11-15, an unauthenticated feedback POST returned 401, and the owner reported that a Germany decision with a fixed reason remained visible on the page. An Austria write was not exercised because no Austria vacancy was available. Owner judgments remain separate from evaluation facts and do not automatically establish global preferences. The Phase 6A observations do not change the Phase 5 closure record.

### Phase 9 closure and multi-AI transition — owner agreement, 2026-12-01

Use completion of the planned Phase 9 implementation as the transition point, before official closure of the whole phase. Do not reorganize an active implementation increment or delete old Work sessions while context is still being transferred. This record authorizes planning/documentation, not automatic creation of new chats or installation of another tool.

| Role | Environment | Responsibility |
| --- | --- | --- |
| Architect — Job Agent AI | ChatGPT | Architecture, technical direction, planning and consolidated review; inherit Job Agent-specific responsibilities of the present Supervisor. |
| Implementation — Job Agent AI | Codex | Agreed implementation, focused tests and DevOps under the existing execution/approval rules; no self-approval of its own work. |
| Reviewer — Job Agent AI | Claude Code, as used from the owner's Claude desktop environment | Independent technical audit and follow-up review, with no unsolicited implementation or production changes. |
| Master Project Coordinator | Existing cross-project environment | Retain cross-project coordination; do not merge it into the Job Agent architect. |

Transition sequence:
1. Finish the current Phase 9C implementation/acceptance increment and reconcile actual Phase 9A/9B/9C status against the repository. Do not infer completion of older acceptance gaps from a newer merged PR.
2. Extract current decisions, requirements, boundaries, roadmap, deployed identities, verification evidence and open items from the existing sessions and repository into one concise Project Handover Summary, linking authoritative documents instead of duplicating them.
3. Prepare the [Multi-AI Development Workflow](docs/MULTI_AI_WORKFLOW.md); reconcile [AGENTS.md](AGENTS.md) and prepare [CLAUDE.md](CLAUDE.md) without conflicting authorities or exposing secrets. These files are locally prepared as of 2026-12-01; publication and role activation are separate.
4. After the owner explicitly requests session creation, establish the new Architect, Implementation and Reviewer environments and transfer the handover. Preserve old sessions until the owner confirms the transfer is sufficient.
5. Publish the agreed role/workflow documents through the normal owner-published GitHub process. GitHub becomes the durable project knowledge source; preserve local agreed edits until publication.
6. Claude performs one independent, comprehensive audit of **all Phase 9: 9A, 9B and 9C**, including architecture, test quality, security, regressions and evidence gaps, not just the latest PR or 9C. Initial inspection is read-only and uses actual source access, not an implementation summary alone.
7. The Architect and owner assess the consolidated findings. Discuss architectural findings before assigning fixes. Codex implements confirmed fixes in scoped increments; Claude re-reviews affected corrections. The owner-deferred bugs in docs/BUGS.md remain Phase 10.2 work unless a materially different critical finding requires a new owner decision.
8. Officially close Phase 9 only after this review/decision cycle, then begin Telegram under the agreed new workflow. Do not restart the entire implementation phase merely to establish the new roles.

The earlier assistant-provided Claude prompt scoped to Phase 9C is superseded as the final closure audit prompt; it is insufficient for whole-Phase-9 sign-off. The current master plan still records a separate unverified 9A employer-board discovery/activation/subsequent-import acceptance chain. Carry it into the handover/audit as an existing evidence gap; do not silently declare it passed, add new implementation work, or move it to another phase without an owner decision. Phase 9B's recorded owner acceptance remains distinct from this full-phase audit.

### Owner page-usability decisions — 2026-12-01

Implement these requirements with the agreed Phase 10.2 redesign; this record does not authorize an extra implementation or deployment during Phase 9C.

- Open the website vacancy list with source ALL and list scope ALL (All current observations), covering the active/unarchived daily inventory without restrictive browse filters on a fresh visit. Show supported active observations regardless of current assessment or candidate classification; selecting a profile must not silently restrict advertised geography. Filters are optional refinements. Reset filters returns to this broad scope. Normal bounded pagination still applies: “all” describes the eligible result set, not one response containing every vacancy.
- This owner decision supersedes the earlier candidate-only website landing scope and the Phase 10.1 proposal to hide rejected vacancies by default on the website. Retain owner-decision filters and per-profile history; the separate Telegram default can be decided in its own implementation plan.
- Provide clear page navigation, a visible result count/page position and a bounded number of cards per page. Retain server-side filtering and bounded requests; do not fetch or render the entire result set automatically. Existing code already requests 20 vacancies at a time and appends the next chunk via More; improve this into explicit, discoverable pagination rather than claiming the current system downloads every vacancy at once. Filter/profile changes return to the first page without mixing old and new results or losing pending decisions.
- Make https://jobs.alexsablin.dev canonical after the approved cutover. Retain execute-api for transition and recovery pending a separate retirement decision. Serve the protected page over HTTPS and update OAuth callback/logout URLs and session-origin configuration together, preserving host-only Secure HttpOnly cookies and private-route protection. Verify login, refresh, saved decisions and logout on the new address.
- Replace the unstructured inline filter controls with a readable responsive layout, concise labels and optional explanations. Shorten card summaries, use human-readable dates and remove duplicate publication-unknown text; keep provenance and detailed uncertainty available on demand.

Owner clarification, 2026-12-01: retain the old inventory in storage/history and hide it from the ordinary daily view through an explicit archive/cohort design. Opening a card alone does not mark it reviewed or create an owner decision. This supersedes an interpretation of “all” that would force archived history into every daily visit. No archive mutation is implemented or authorized by this planning record.

The owner classified salary handling, page usability/defaults and unsupported alert links as bugs deferred to Phase 10.2. The shared [bug register](docs/BUGS.md) also records historical visibility, verified automatic monthly renewal of the 5,000 free-credit allowance and delivered exhaustion warnings. Current manual checkpoints and page-only notices do not satisfy those latter automation/delivery requirements. Do not expand Phase 9C silently or call these bugs fixed when transitioning to Telegram.

Owner acceptance evidence: on 2026-12-01 the owner confirmed that All current observations displays vacancies and that a saved Needs clarification / salary unknown decision is retained. The before/after screenshots support this specific persistence observation. They do not establish all decision types, cross-profile behavior, refresh/logout, measured two-hour expiry or complete Phase 9C acceptance.

Feedback follow-ups after enough owner decisions have accumulated: assess whether one decision should accept multiple fixed reasons (for example, both unclear role details and unknown salary), review how often `OTHER` is selected before expanding the reason list, and consider an optional free-text explanation only if the fixed reasons prove insufficient. Storing such text would not require LLM analysis; do not introduce LLM processing by default. These are proposals, not Phase 6C prerequisites. The owner moved the broad frontend redesign to Phase 10.2, immediately after Telegram, together with the portfolio README; smaller functional fixes remain earlier work.

Phase 6C is deployed on the [protected page](docs/PHASE_6A_PAGE.md): the owner applied a reviewed plan with one route added, two Lambda functions updated and no resources destroyed. Unauthenticated `GET /quality` returned 401. Signed-in Germany and Austria views showed separate source diagnostics: Germany had 22 distinct stored vacancies, one role-relevant and one shortlisted; Austria had 22, one and zero. The Germany view retained the owner's need-more-info/salary-unknown decision. This verifies those observed reads, not non-owner access, every example link or the ordinary Tuesday/Thursday scheduled run. The underlying version comparison remains evidence-bounded and does not infer causal improvement.

Phase 6D's replacement digest `sha256:e78665a21823149a68851ccac61ac7e7fd4adaa902d1506c4910563116ead3fe` received a completed ECR basic scan with no findings. Terraform apply registered app:11, batch-pipeline:7, migrate:11, SQS consumer:9, evaluation:8 and producer:9 (6 added, 2 changed, 6 destroyed); the schedule was retained. A controlled `batch-pipeline:7` task exited 0, connected to Aurora and validated V1–V20. Its scheduled slot for 2026-11-15 had already completed, so it correctly skipped processing and report replay; no new email was expected or received. Aurora showed 0 ACU at 20:57–20:59 Europe/Berlin. The runner's missing-publication-marker report is a follow-up limitation: it does not recognize a completed same-day slot. The [security and operations record](docs/PHASE_5_TASK.md#phase-6d-image-and-startup-review-local-2026-11-15) preserves prior scan history. The numeric Cognito MFA prompt remains unresolved without a safe identified correction. Full publication and an ordinary scheduled invocation on this replacement image remain unobserved. Deferred feedback-reason changes and broad page redesign remain later work.

Phase 9A.1 [bounded source discovery](docs/PHASE_9A_SOURCE_COVERAGE.md) ran once in AWS on 2026-11-17: four Tavily requests yielded 35 distinct URL leads, but the first five ID-ordered checks confirmed and activated no source and imported no listings. A local V23 follow-up prioritizes direct ATS and plausible employer leads, retains known aggregator-only leads for review without crawling them, and records safe HTTP/stage diagnostics. The four recurring queries and the 12-request invocation and 120-request UTC-month caps remain unchanged. Conflict-free employer-controlled evidence is still required before activation. Versioned Java/backend candidate decisions remain separate from observed listings and country-confirmed recommendations.

The [Phase 9A.2 Source Report](docs/PHASE_9A_SOURCE_COVERAGE.md#phase-9a2-protected-source-report) was deployed and checked in an owner session on 2026-11-25. It uses first-stored channel observations, confirmed vacancy links, stored candidate decisions and current DE/AT shortlists.

Phase 7 closed operationally on 2026-11-19. The owner-approved transfer copied 166 historical rows to PostgreSQL and retained one unresolved posting link. The legacy writer was retired at cutover; deletion of the old Google resources was not independently verified in this session. The historical standalone Gmail Scheduler resource still exists in AWS as DISABLED and needs a separate reviewed Terraform removal; the weekday 19:00 unified schedule is the active collector. The manual AWS cutover processed four new alerts and confirmed all four Gmail actions. After the Gmail credential was switched to Google's Personal mode, the first hourly AWS Scheduler invocation exited successfully with no new messages or pending actions. The [Phase 7 closure record](docs/PHASE_7_LINKEDIN_INTAKE.md#operational-closure-2026-11-19) documents the evidence and acceptance limits.

The Tavily-only rollout above records the historical 9A.1 experiment. Use the [retirement register](docs/SOURCE_ARCHITECTURE_RETIREMENT_REGISTER.md) to remove the Tavily-to-Greenhouse/Lever resolution loop if its replacement makes it unused. Phase 8 remains optional and does not block analytics.

The first [9A.1 direct-channel increment](docs/PHASE_9A_SOURCE_COVERAGE.md#aws-intake-and-replay-2026-11-21) verified manual Himalayas intake in AWS on 2026-11-21. Three requests produced 52 distinct vacancies and 17 Java/backend role candidates. A replay left all 52 unchanged and added no vacancy or outbox event. The recurring integration ran in the first unified weekday batch on 2026-11-23 and created five Himalayas vacancies. The [employer-monitoring follow-up](docs/PHASE_9A_SOURCE_COVERAGE.md#employer-monitoring-from-stored-vacancies) connects named direct-channel postings to the existing verifier and source importer.

### Phase 9 follow-ups

- The owner expects a career-consultation list of roughly 100 or more career boards and vacancy sites in early December 2026. Review the supplied list when available; select candidates by access terms, relevant incremental vacancies, identity/provenance quality, DE/AT and remote coverage, reliability and cost. Do not connect the entire list or treat its estimated size as a verified source count. Retain the separate 9A acceptance check for automatic discovery, activation and later import from a previously unknown employer board.
- Record the 2026-11-28 owner acceptance gaps before further page work: reopening the protected page shows Sign In even while the Cognito browser session still permits immediate re-entry. Provide a bounded owner session (target roughly one to two hours, subject to security review) that survives ordinary navigation/reload without another click and expires or signs out predictably. Do not persist access indefinitely or weaken the owner-only API boundary.
- Make the LinkedIn review path useful: the deployed page stores 161 LinkedIn vacancy identities, while the current country-evidence policy confirms only supported Greenhouse/Lever location fields, leaving the LinkedIn DE/AT shortlist at zero despite 52 LinkedIn Java/backend candidates first stored in the preceding seven days. Explain source claims, role relevance, country evidence and work authorization separately; determine how the owner can record interest, rejection with a reason, or a request for clarification on a reviewable LinkedIn vacancy without presenting unknown facts as confirmed. Keep the owner's decision distinct from the agent assessment.
- Show vacancy freshness on cards. For LinkedIn, distinguish a verified posting date or age, when available, from the alert email timestamp and first-stored time; do not label an email receipt as the posting date. Show when a posting's current availability is unverified or its link has expired, and make sorting/filtering by known dates possible after the evidence contract is defined.
- Review ordinary weekday runs before closing Phase 9A. Verify one previously unknown employer board from a stored vacancy lead through automatic verification and activation to a subsequent imported vacancy with that board's provenance. A board already in the registry does not satisfy this check. If no chain is complete, record which step is pending while LinkedIn review readiness proceeds; do not claim the 9A board-discovery scenario is accepted.
- Improve protected page loading before the visual redesign. Keep an accessible loading indicator visible while the page automatically retries read requests interrupted by Aurora resuming, with a finite wait and a manual retry if it expires. Use the existing Aurora auto-pause and validate the first signed-in load from idle without a second click. Cover the vacancy page and Source Report.
- PR #76 corrected the LinkedIn evaluation lookup, which had compared an evaluation revision with the vacancy content digest. The deployed query now uses the persisted evaluation-input fingerprint. Preserve the distinction between absent, stale and current evaluations; complete the remaining release acceptance checks recorded below.
- Recognize supported advertised-location formats such as `Deutschland (Remote)` and `Österreich (Remote)`. Keep advertised country and remote scope separate from confirmed work-country eligibility. Check how corrected parsing reaches already stored cards.
- Give the owner a coherent vacancy list with source and status filters. Explain the denominator of every displayed count and the criteria for inclusion. Account explicitly for LinkedIn and Himalayas alongside verified career boards. Show relevance, missing evidence and source attribution without filling cards with repeated placeholder fields.
- Replace standalone `Needs review`, `Pending evaluation`, `Unknown` and empty reason labels with actionable explanations. State what the system established, the exact unresolved fact, who can resolve it and the next action. For example, missing salary means the owner can inspect the posting or ask the employer; pending automated evaluation identifies work still assigned to Job Agent. Distinguish an owner decision from an employer clarification and an application processing failure. Explain role-match reasons in ordinary language. Never imply that a pending check is actively queued without evidence. Accept this increment only when representative cards make the reason and responsible actor clear.
- Deliver the visual redesign and portfolio README in Phase 10.2 immediately after Telegram. Include vacancy and report views, shared navigation, spacing, typography, responsiveness, and loading, empty and error states. The README is a public project showcase with clickable architecture, AWS, CI/CD and data-flow diagrams; operational details remain available through links.

For Phase 10.1, associate the owner's Telegram account with an internal Job Agent identity. This provides the identity boundary for Phase 12 while keeping the first bot release scoped to the owner. Keep advertised geography, countries the user can work from, and profession or specialization as separate profile criteria.

### Phase 9C browsing rules agreed 2026-11-28

- Apply the same browsing contract to LinkedIn, Himalayas, company career boards and future sources. Keep a source-supported posting date or age, alert receipt time when applicable, and first-stored time distinct. Unknown publication dates remain explicitly unknown. Repeated observations do not reset first discovery.
- A vacancy is reviewed only after the owner successfully saves Interested, Not a fit, or Needs clarification. No separate Viewed button exists; rendering a card, opening a posting link or delivering a Telegram message does not mark it reviewed. With no saved decision it remains unreviewed. Website and future Telegram review use the same saved decision state for the applicable owner/profile.
- Provide independent filters for publication date, reviewed/unreviewed state, current availability, advertised geography and working arrangement, alongside source and decision filters. Advertised geography uses an extensible dropdown separate from the existing Germany/Austria evaluation-profile buttons, which remain in place; additional countries can be introduced later. Europe/Worldwide are geographic scopes, not countries. Working arrangement is a separate field (remote, hybrid, on-site or unknown). None of these source claims establishes legal permission to work from a country.
- Separate filtering from sorting. The owner requested publication-date sorting, newest or oldest first; do not impose an unreviewed-first or first-discovered-first grouping. Vacancies with an unknown publication date always appear last for either sorting direction and display "Publication date unknown". Within this final group, always sort by first-discovered time newest first, independently of the selected publication-date direction. Show first-discovered time separately and never label it as publication time. Preserve unreviewed records when the owner returns after several days; age alone does not silently hide them.
- Keep the existing Germany/Austria evaluation-profile buttons and assessment behavior. Add an independent advertised-geography filter that combines with working arrangement: for example, the Austria profile may display Austrian postings or German remote postings without changing the evaluation profile or feedback identity. Changes to profile management, including multiple saved profiles, belong to the later configurable-profile work in Phase 12, not Phase 9C.
- Availability distinguishes source-reported open, source-reported closed and unverified, with the last relevant check time. A transient fetch failure does not establish closure. Retain closed vacancies in history.

### Phase 8 decision checkpoint

Review semantic matching after Phase 10.1 using decisions recorded on the web and in Telegram. The Phase 10.3 skill evidence can improve the sample, but does not by itself require embeddings.

1. Assemble a small owner-reviewed sample of eligible roles that the current rules returned or missed. Include examples of irrelevant roles surfaced by the rules and keep unresolved eligibility separate from role relevance.
2. Compare the current rules and a bounded semantic matching trial on the same sample. Record additional relevant vacancies found, irrelevant results added, and estimated operating cost.
3. Record the owner's decision to implement or skip Phase 8. If the sample is too small to decide, record the gap and revisit after Phase 10.4. This checkpoint does not block the skills or application phases.

### Bright Data budget decision — 2026-11-28

Owner clarification — 2026-11-29: repair and re-evaluate historical vacancies using stored evidence only. Do not automatically enqueue or bulk enrich historical vacancies through Bright Data during repair, migration or release. Acquisition for an older vacancy requires an explicit owner request for that specific vacancy within the confirmed budget; general Phase 9C or release approval does not authorize historical acquisition. Paid usage still requires its separate bounded approval.

The owner superseded the proposed 1,000-record application ceiling: use the account's verified 5,000 monthly free-record allowance as the initial operating budget and reconcile actual provider consumption, remaining credits and other account use. Unique posting IDs, submitted inputs, retries, returned records and HTTP requests are separate counters, not interchangeable billing units. Verify provider accounting capabilities and reset timing before implementing the revised budget. Preserve conservative in-flight reservations to prevent concurrent overspending; do not silently continue with unknown entitlement or consumption. When the free allowance is exhausted, record a durable owner-visible notification, keep pending enrichment work, and request the owner's decision on additional paid allowance. Pause only new potentially paid provider submissions pending that decision; Gmail ingestion, other sources and existing results continue. Do not enable retired email delivery to notify the owner. An approval must specify the additional spend/record allowance and period; 5,000 is the initial free allowance, not an irrevocable lifetime ceiling. Remove the arbitrary one-ten-URL-batch-per-weekday throughput restriction as a proposed implementation correction, retaining reviewed invocation deadlines and explicit request bounds. These budget/throughput changes are agreed requirements. The revised local draft now uses an owner-confirmed accounting checkpoint (no Admin/Finance key in runtime), conservative outstanding reservations, durable protected-page notices and separately explicit paid caps/expiry. The owner approved at most five ten-URL batches, 48 HTTP calls and 150 seconds per shared invocation; ordinary runs need no new confirmation while the checkpoint remains valid. Current-revision focused Java, page/SQL/grant, Node and infrastructure checks passed on 2026-11-29; independent review and release/cloud verification remain pending.

### Security gate at phase closure

Every phase ends with a review of code security findings, affected dependencies and the exact release image including operating-system packages. Fix applicable findings and verify the final artifact before closure. Record findings, remediation, scan date and artifact identity; unresolved or non-applicable findings require evidence and an explicit owner decision. Plan these checks with the phase release, rather than adding daily manual scans. Existing CI checks continue.

## 7. Small PRs

The original sequence covered contract/source/cost design, application foundation, safe persistence, the first source, the second source/deduplication, LLM/shortlist and AWS monitoring/restore. Phase 1 has now landed in PR #2. Insert the separate JaCoCo/Sonar quality increment before Phase 2 business logic; PR numbering is assigned by GitHub, not fixed by this illustrative sequence.

Use separate subsequent PRs for feedback, Gmail OAuth, import/reconciliation, cutover and each product increment. After each merged PR, update existing Career Board status from facts and preserve verified CV/LinkedIn/interview material in the private AI Career repository. No automatic publication.

## 8. Critical rules

- Keep one master for the old pipeline until cutover. Isolated test copies must not trigger real actions.
- Keep secrets/private documents out of Git. Request CVs and employment references only after private S3 storage is ready and verified.
- Persist state before external actions; application submissions require separate explicit approval.
- Do not present plans as delivered features. Public career claims require code/tests/results; exclude confidential commercial details.
- The low monthly AWS estimate is assumption-based, not a measured bill. Validate regional deployment rates, compute, storage, networking, logs and backups before deployment. Avoid unnecessary NAT Gateway standing costs.

## 9. Next development steps and chat responsibilities

Phase 0 is complete; repeat research only for a concrete reason. Phase 1 delivered the runnable foundation. Quality configuration is merged in PR #4. Phase 2A merged synthetic persistence, identity handling and rollback in PR #5. Phase 2B merged durable outbox delivery in PR #6. PR #7 merged pre-merge Sonar analysis and cleanup. Phase 3A merged in PR #8: it implements the first explicit Greenhouse board adapter with board-scoped identity and versioned updates. Phase 3B merged configured Lever site retrieval with observation ordering in PR #9. Phase 3C.1 merged a bounded, explicit Tavily Basic search pilot for unverified URL candidates in PR #10; see [ADR 0003](docs/adr/0003-tavily-search-pilot.md). A bounded live pilot made 4 requests and returned 34 unique URL candidates without errors; 96 of 100 persistent attempt slots remained at that observation. Those candidates are not verified sources or vacancies. Phase 3C.2 merged source verification and a controlled registry in PR #12; a 2026-10-27 isolated exercise verified one Mashgin association, explicit activation and idempotent Lever import. This does not establish broad employer discovery or fit evaluation. The broader first technical increment described in Phase 0 spans Phases 1–2 and need not be one PR.

Phase 4A introduces an explicit, versioned private profile, conservative deterministic rules and an explained local shortlist. It uses V9 evaluation history and merged in PR #14. Role title matches do not establish applicant qualification; live `remote` labels do not establish work-country eligibility. Phase 4B.1 prepares separately reviewable Anthropic extraction with V10 pilot accounting, without changing rules or making paid calls. Event-driven evaluation and trusted eligibility remain later work. See [Phase 4 task](docs/PHASE_4_TASK.md), [ADR 0005](docs/adr/0005-rule-evaluation-baseline.md) and [ADR 0006](docs/adr/0006-anthropic-extraction-pilot.md).

The original Work chat plans work, prepares implementation prompts, reviews results, may commit locally after successful review and prepares PR titles/descriptions. The implementation chat makes all source-code, configuration, documentation and translation changes, runs local checks and hands off uncommitted work with a concise file/check/limitation report. The user pushes, creates PRs, merges and deletes remote branches.

## 10. Repository setup and permanent instructions

The public repository exists. Its initial commit included root `AGENTS.md` and project plans. Maintain these setup requirements:

1. Keep AGENTS aligned with this plan and PHASE_0, including agreed technical/organizational rules, quality and resource policies.
2. Keep README links to permanent instructions and the master plan.
3. Check that published files contain no personal inputs/secrets.
4. Deliver subsequent changes through separate branches/PRs with concrete results and relevant checks.
5. Configure and verify Job Agent integration with the existing merged-PR Career Board/Narrative mechanism as a separate task; do not claim it works before verification.

Do not create a separate Work session solely for AGENTS. GitHub is the technical state source; the existing AI Career Board remains the shared career-program tracker. All repository content is English; user conversations may be Russian.

## 11. Quality checks and current boundary

PR #4 merged JaCoCo HTML/XML coverage, child-JVM instrumentation and main-push Sonar CI preparation. PR #7 merged a distinct Sonar job for trusted PRs targeting `main` and retained main-push analysis. PRs #7 and #8 passed real pre-merge `Build and test` and `Sonar Quality Gate` checks, but their separate merge-commit main-push gates failed at the time. For main commit `b90c3c49ca55df6e54660a102a9e49c8183306e1`, both jobs passed in [workflow run 40479903174, attempt 2](https://github.com/AlexS968/job-agent/actions/runs/40479903174). This does not establish closure of every open Sonar issue.

- JaCoCo: HTML/XML application coverage from unit/integration tests, including instrumented ProcessBuilder child JVMs.
- Sonar: CI-based SonarQube Cloud analysis imports JaCoCo XML after verify when repository configuration is present; the named main jobs passed on the revision and run linked above. Review later remote analyses and their actual gate results independently.
- Quality Gate: bugs, vulnerabilities, maintainability, duplication and new-code coverage; security hotspots require review. Agree actual service capabilities and thresholds during setup; no arbitrary percentage is already approved.
- CI: tests/JaCoCo work independently of Sonar access. The trusted-PR Sonar job waits for the gate; fork and bot PRs do not receive a token and skip it. PRs #7, #8 and #9 passed pre-merge analysis; the named jobs also passed on main commit `b90c3c4` in run 40479903174, attempt 2. Required GitHub-check settings remain unverified, and PR #10's separate post-merge gate status was not independently checked here.
- Secrets: user configures Sonar credentials through GitHub Secrets; never publish tokens or expose them to untrusted PRs. AI does not push or create PRs.
- Acceptance: clean verify produces a nonempty report covering JobAgentApplication; Sonar displays imported coverage and actual gate results. Record commands, evidence, limitations and justified exclusions.

References: [JaCoCo agent](https://www.jacoco.org/jacoco/trunk/doc/agent.html), [Sonar Java coverage](https://docs.sonarsource.com/sonarqube-cloud/analyzing-source-code/test-coverage/java-test-coverage/).

## 12. Mapping and boilerplate

The user selected MapStruct as the mapping standard. Introduce it with the first actual DTO/domain mapping in Phase 2; use shared Spring/constructor-injection configuration and compile errors for unmapped target properties. Keep field conversion separate from evaluation/normalization business rules.

Limited Lombok use is recommended: DI constructors, logging and selected getters/builders. Adoption and the precise annotation set remain to be agreed. Immutable DTOs/events may use Java records; do not apply @Data automatically to entities. Keep toString safe. MapStruct is already configured and verified in clean builds; Lombok is not configured.

References: [MapStruct](https://mapstruct.org/documentation/stable/reference/html/), [Lombok constructors](https://projectlombok.org/features/constructor), [Lombok Data](https://projectlombok.org/features/Data).

Phase 4C local review increment connects current compatible validated extraction to versioned evaluation and an explained shortlist without a provider call. V13 records selected work identity; `rules-v1` remains historical. See [ADR 0007](docs/adr/0007-extraction-aware-evaluation.md). One event-driven rules evaluation later passed a bounded AWS smoke with a synthetic profile; broad evaluation quality, independent country eligibility and personal fit remain unverified.

Phase 5A merged a Java 21 `linux/amd64` batch container and Terraform for a private Aurora Serverless v2 writer, one-off Fargate tasks, ECR, private S3, logs and minimal IAM. The owner reports network/storage/ECS/IAM and the Aurora cluster/writer deployed after changing to the Paid Plan. Phase 5B's controlled sequence created separate DB roles/secrets, applied V1–V13, verified app-role DDL denial, ran two validate-only app tasks with exit 0, removed temporary bootstrap access and observed a return to 0 ACU after activity. The first migration startup failure and Free Plan creation failures remain historical. This proves one controlled database-only cycle, not a scheduled business workflow, measured long-term cost or recovery. The activity alert has confirmed subscription and ALARM/OK email delivery, but no real one-hour trigger test. Preserve remote state. No schedule or pilot-spending migration exists. The later diagnostic SQS smoke is recorded below. See [Phase 5 task](docs/PHASE_5_TASK.md), [Phase 5B runbook](docs/PHASE_5B_RUNBOOK.md) and [ADR 0008](docs/adr/0008-terraform-cloud-foundation.md).

The bounded Aurora backup drill was prepared in PR #31 and then executed by the owner. Automated-backup PITR restored a separate temporary cluster to 2026-11-01T14:52:00Z. A restricted verifier task exited 0 after checking Flyway V1–V13, representative schema/permissions and `agent_runs=0`; a reviewed cleanup removed eight Terraform drill resources while retaining the source cluster and normal tasks. See the [restore drill record](docs/PHASE_5_RESTORE_DRILL.md). This is one largely empty database restore, not populated-data recovery, measured RTO/RPO or a complete Phase 5. The [SQS runbook](docs/PHASE_5_SQS_RUNBOOK.md) records the earlier diagnostic smoke and the 2026-11-06 rules evaluation smoke: V15, one Solaris event, a persisted `NEEDS_REVIEW` result under a synthetic profile, duplicate delivery without another evaluation, stopped tasks and two post-task 0-ACU periods. The first V15 migration task timed out before SQL; its cause remains unconfirmed, and a retry succeeded. A bounded one-task batch pipeline and Tuesday/Thursday 19:00 Europe/Berlin schedule with SNS reports and failure alerts were prepared. The owner reports the recurring gate is now enabled; one controlled 2026-11-08 task exited 0, logged both `PUBLISHED` report markers, delivered both country emails and was followed by two observed 0-ACU periods. The Germany report exposed a quality defect, so delivery is not content acceptance. Revised report formatting and the security-updated image are deployed, but the revised DE/AT email content and a successful recurring run remain unverified. The first launch failed at Scheduler IAM; after that fix was deployed, a controlled task reached Spring/Flyway but failed on a database connection timeout before business processing. Neither prior smoke verified all imported vacancies, queue drainage or personal suitability. The replacement image is deployed and its ECR basic scan reported zero findings. A controlled invalid-argument ECS task exited 1, delivered the failure email, left no running task, and was followed by Aurora at 0 ACU; this does not verify the first recurring run or revised report content.

The [automatic read recovery follow-up](docs/PHASE_6A_PAGE.md#automatic-read-recovery) is deployed for all protected read views. It uses bounded retries and explicit database-resume diagnostics. The owner observed an improvement; a measured cold-load AWS acceptance record remains pending.

The [vacancy presentation/evaluation correction](docs/PHASE_6A_PAGE.md#vacancy-presentation-and-evaluation-identity-correction) merged in PR #76 and was deployed on 2026-11-28. It unifies LinkedIn, Himalayas and board observations under explicit source/status counts; V29 persists Java's exact evaluation-input fingerprint and invalidates changed inputs instead of treating source digests or stale assessments as current. One image was built and pushed; a migrator-only task-definition registration preceded a migration task with exit 0, narrow reader/writer grant probes passed, and one final Terraform runtime/page rollout applied. Two bounded input-refresh runs examined and refreshed 100 and 169 vacancies respectively, both with zero unavailable rows; the second reported no more work. An authenticated page session showed LinkedIn/Himalayas/board cards, original links, retained owner feedback and separate DE/AT views. Unauthenticated denial and post-release Aurora return to 0 ACU were not independently checked in this session. LinkedIn geography repair remains unrun and requires separate owner approval. ECR basic scans on 2026-11-28 reported the same 36 HIGH, 42 MEDIUM and 2 LOW findings for the prior runtime image and the new image; the prior image's 2026-11-22 scan had reported none. The scan change is not evidence of a PR #76 image regression, but the findings require separate security triage. This release did not change country criteria, owner decisions, weekday scheduling or retired outgoing email. Broad visual redesign remains deferred.

### Phase 9C first local implementation: LinkedIn posting content

The [bounded Bright Data enrichment package](docs/PHASE_9C_LINKEDIN_ENRICHMENT.md) merged in [PR #78](https://github.com/AlexS968/job-agent/pull/78) on 2026-11-29, merge commit `528a843`. Independent local review completed. The final focused Java run passed 34 unit + 26 integration tests; previously executed page/infrastructure evidence remains recorded in the guide. The [PR-head CI run](https://github.com/AlexS968/job-agent/actions/runs/46251618596) succeeded, and the [PR Sonar Quality Gate](https://sonarcloud.io/dashboard?id=AlexS968_job-agent&pullRequest=78) passed with 87.2% new-code coverage, zero new security hotspots and one remaining new issue. This does not establish a clean dependency/container scan or post-merge main analysis. Acquisition remains disabled by default and is not deployed: V30, narrow reader grants, owner-confirmed accounting initialization and controlled provider/cloud acceptance remain pending release actions. At the PR #78 milestone, country-v1 was unchanged; the subsequent PR #79 country-evidence implementation is recorded below. LinkedIn feedback and shared browsing requirements remain mandatory Phase 9C work before Telegram. Phase 9C is not closed.

### Phase 9C Step 1: merged LinkedIn work-country evidence

[PR #79](https://github.com/AlexS968/job-agent/pull/79) merged on 2026-11-29 as `d947d11`. Dedicated LinkedIn role locations and narrow explicit restrictions now have source-scoped assessment versions, selected-card provenance/fingerprints and V31 invalidation. Historical evaluations and non-LinkedIn policy selection remain preserved. Advertised geography is separate from personal work authorization. The [PR-head CI run](https://github.com/AlexS968/job-agent/actions/runs/46273042799) succeeded; [Sonar](https://sonarcloud.io/dashboard?id=AlexS968_job-agent&pullRequest=79) passed with 94.3% new-code coverage, zero security hotspots and one remaining new issue. Failed fixture/environment runs and focused follow-up results are recorded in the [diagnosis guide](docs/PHASE_9C_LINKEDIN_DIAGNOSIS.md). No new production deployment, migration or evaluation sweep is established. At the Step 1 milestone LinkedIn feedback remained disabled; Step 2 below supersedes that code limitation. Common dates, filters, session behavior, selected historical repair and shared release/security/cloud acceptance remain open. This closes the local implementation/PR portion of Step 1, not Phase 9C or its cloud acceptance.

### Phase 9C Step 2: merged independent owner decisions

[PR #80](https://github.com/AlexS968/job-agent/pull/80) merged on 2026-11-29 as `3dc8f76`. Supported stored vacancies can receive owner/profile-scoped decisions independently of source, automatic recommendation or assessment readiness. V32 preserves historical feedback and permits source-context decisions; bounded review contexts, same-tab exact retries and explicit conflict recovery preserve history and distinguish human preference from suitability. Legacy attribution requires an explicit owner binding. The [PR-head CI run](https://github.com/AlexS968/job-agent/actions/runs/46284210490) and [Sonar Quality Gate](https://sonarcloud.io/dashboard?id=AlexS968_job-agent&pullRequest=80) passed; Sonar reported zero new issues/security hotspots. Local Python/PostgreSQL, final 19-case Node and isolated Terraform evidence and earlier failures are recorded in the [page guide](docs/PHASE_6A_PAGE.md). This is merged code, not deployed behavior: V32/narrow grants, shared runtime/page release and authenticated AWS acceptance remain pending. Next is Step 3, common publication/discovery/receipt dates and availability; filters/sorting remain Step 4. Phase 9C is not complete.

### Phase 9C Step 3: merged shared dates and availability

[PR #81](https://github.com/AlexS968/job-agent/pull/81) merged on 2026-11-29 as `05557d46f6930a6d04acc795396222348163b121`. V33 adds shared publication evidence, first storage, alert receipt and source-supported availability, with narrow reader/writer view grants and date-aware review contexts. Duplicate/weaker observations do not erase stronger publication evidence; compatible LinkedIn date/relative pairs remain approximate and genuine conflicts stay unresolved. The final [PR-head CI run](https://github.com/AlexS968/job-agent/actions/runs/46298497518) succeeded for `70b593d`. Local verification and earlier failures are recorded in the implementation handoff; this entry does not independently verify Sonar metrics or post-merge main CI. Production migration/grants, security and shared cloud acceptance remain pending. Next is Step 4: shared filters and publication-date sorting, followed by session behavior, stored-evidence-only historical repair and the shared release. Historical Bright Data acquisition remains limited to specific owner requests. Phase 9C is not closed.

### Retained local implementation evidence for Steps 3 and 4

The following preparation snapshots retain earlier check history; merged milestone entries supersede their pending implementation/review status. Shared release acceptance remains pending.

### Phase 9C Step 3: shared vacancy dates (locally prepared)

The [shared date/availability contract](docs/PHASE_6A_PAGE.md#phase-9c-step-3-shared-dates-and-availability-locally-prepared)
adds V33 observation metadata, deterministic evidence/conflict selection and common
card labels for LinkedIn, Himalayas and supported boards. Publication kind and
certainty remain separate; first storage uses retained source-row insertion time,
not alert/retrieval/publication time. Failed checks do not prove closure. Existing
owner decisions and exact retries remain independent. This task makes no provider
calls or historical production repair. Focused checks passed: 11 Java unit + 107
integration tests, 70 selected Python cases successful across the initial run and
one fixture-only affected rerun, and 21 Node tests. Independent review, required PR
CI, shared image/migration/grant/page release, security gates and AWS acceptance
remain required. Filters/sorting stay Step 4; Phase 9C is not complete.

Step 3 consolidated review corrections passed affected local verification: staged legacy reader/writer upgrades no longer depend on missing
future grants; equivalent publication observations are collapsed before comparison
limits; paired LinkedIn date/relative fields distinguish compatibility from actual
contradiction or uninterpreted wording. Follow-up evidence: 8 Java unit + 5
integration tests, all 24 selected Python cases successful across the initial run
and affected upgrade-module rerun, and 22 Node tests. The failed run exposed shared
mutable privilege baselines; immutable constants and sequential-call regression
correct that defect without widening grants. Earlier results remain initial-run
evidence. Independent review, required PR CI/Sonar and shared cloud/security release
remain pending. No release/cloud acceptance or Phase 9C completion is claimed.

### Phase 9C Step 4: shared vacancy browsing (locally prepared)

The [protected page browsing increment](docs/PHASE_6A_PAGE.md#phase-9c-step-4-vacancy-browsing-locally-prepared)
adds independent AND filters and deterministic publication-date ordering before
counts/pagination, while preserving DE/AT profiles, owner decisions, uncertainty and
exact-request recovery outside the filtered list. No new age cutoff, country policy,
provider call, migration, grants, Java image or recurring job. Local evidence:
all 44 selected Python API/SQL cases successful across the initial run and affected
fixture-cleanup pair reruns, plus 29 Node tests. The guide preserves both fixture
failures and exact run results; no clean full-suite rerun is claimed. Independent
review, required CI/Sonar and the existing shared Phase 9C release/cloud acceptance
remain separate gates. Phase 9C is not complete.

### Phase 9C Step 4: merged vacancy filters and sorting

[PR #82](https://github.com/AlexS968/job-agent/pull/82) merged as `f476cbc`. The final [PR-head CI run](https://github.com/AlexS968/job-agent/actions/runs/46315971708) succeeded for `fd56ac4`. Consolidated review closed the single list-invalidation finding; the final Node run passed 30 tests, and all 44 selected Python cases have successful evidence across approved runs with two fixture-isolation failures retained. No new migration or grant is required for Step 4. Sonar metrics and post-merge main CI were not independently inspected in this update. Shared security/deployment/cloud acceptance remains pending.

### Phase 9C Step 5: owner-approved browser session behavior

The owner selected a Secure HttpOnly-cookie session with an absolute two-hour lifetime from sign-in, surviving reloads and reopening the page within that lifetime. Cognito access refresh runs server-side inside this boundary and never extends the absolute deadline. Explicit sign-out immediately invalidates the application session; unresolved vacancy-decision records remain available for safe owner-scoped recovery after sign-in. Do not put access/refresh tokens in browser JavaScript storage or return them to page JavaScript. Preserve owner-only authorization, add appropriate CSRF protection for cookie-authenticated writes, and review the API Gateway/Lambda boundary explicitly. The exact session store, routes, permissions and implementation remain subject to the implementation plan review. This is an agreed requirement, not implemented/deployed behavior; use the shared Phase 9C release rather than a separate rollout.

### Retained Step 5 preparation evidence

The following snapshot records local preparation; the merged milestone below supersedes its review/CI status.

### Phase 9C Step 5: bounded browser session (locally prepared)

The [accepted session boundary](docs/adr/0011-bounded-browser-sessions.md) replaces
browser-held Cognito tokens with a two-hour absolute Secure/HttpOnly opaque session,
one session Lambda and an on-demand DynamoDB table. Uncached owner authorization,
server refresh, transactional callback/logout fencing, CSRF and existing exact
pending-decision recovery are prepared locally. SQL privileges, evaluation rules,
schedules and application image are unchanged. Local focused checks passed: 46 Python
tests (including real DynamoDB conditions), the reused 7 browser-session tests and
29 presentation tests after a fixture-only correction; scoped Terraform format and
isolated validation passed. The corrected Linux ZIP imported and its four pinned
runtime dependencies had no known pip-audit findings on 2026-11-30. Prior failed
attempts remain recorded. Independent review and CI remain pending. The
[shared rollout/rollback and acceptance procedure](docs/PHASE_6A_PAGE.md#phase-9c-step-5-bounded-browser-sessions)
keeps cloud acceptance and Phase 9C closure separate; neither is claimed.

Step 5 consolidated review follow-up corrects Cognito rotation auth-flow
configuration, browser authority replacement and terminal/busy refresh recovery.
The preceding check results describe the earlier revision. The affected follow-up
passed 47 Node tests (including actual client/app integration), three offline
contracts and scoped Terraform format/isolated validation. No additional session Lambda build or
dependency audit is needed for unchanged server source/pins. Cloud acceptance and
Phase 9C closure remain open.

### Phase 9C Step 5: merged bounded browser sessions

[PR #83](https://github.com/AlexS968/job-agent/pull/83) merged on 2026-11-30 as `5319dfb77bd3fc7b69a04e73fc2538460d28032d`. The final [PR-head CI run 46432961269](https://github.com/AlexS968/job-agent/actions/runs/46432961269) succeeded for `ae3dcec`. The reviewed implementation adds server-side two-hour HttpOnly sessions, an uncached owner authorizer, DynamoDB conditional fencing, CSRF and safe browser authority recovery. Follow-up fixes cover real-SDK bootstrap fixtures and wheel-only hash-locked CI installation, including the corrected YAML syntax. Local check histories remain in the page/session documentation and handoffs; this update does not independently verify Sonar metrics or post-merge main CI. Production session rollout and authenticated Cognito/browser acceptance remain pending. Next: prepare a bounded stored-evidence-only repair/reassessment manifest and the shared release; do not call Gmail repair or enqueue historical provider work under that preparation scope. Phase 9C is not closed.


### Phase 9C Step 6: stored-evidence/shared-release preparation

The [bounded stored-only operation manifest and coordinated release procedure](docs/PHASE_6A_PAGE.md#phase-9c-step-6-stored-evidence-repair-and-shared-release)
is prepared from verified main `5319dfb77bd3fc7b69a04e73fc2538460d28032d` (PR #83).
Input projection refresh (default 100, hard maximum 500 rows) is distinct from
content correction and a current per-profile rules sweep. V31 invalidation and
V33 date/availability projections do not recover missing source facts. Historical
vacancies must not be automatically enrolled/acquired; Gmail-backed repair and the
unified business batch are excluded. Existing commands enumerate an unfenced global
ID suffix without a frozen-cohort selector. The scoped follow-up now adds explicit
DE/AT JSON-profile selection, command/process/transaction deadlines, a resumable
one-task operator launcher and restricted manual ECS definition. No stored-only
content normalizer or source/date selector is added. Approved focused checks passed:
9 Java unit + 24 PostgreSQL integration tests, 14 offline operator/IAM tests and
scoped Terraform formatting/isolated validation, with no failures or repeats. The guide records the actual
counters/limitations, V30–V33/narrow-grant dependencies, one shared image/session
rollout, conditional extra migrator registration, separately counted maintenance
operations, pending security gates and recovery preserving history/decisions.
This is local implementation/preparation: no production inventory, repair,
accounting initialization, provider acceptance, deployment or Phase 9C closure.

### Phase 9C Step 6: merged stored reassessment

[PR #84](https://github.com/AlexS968/job-agent/pull/84) merged on 2026-11-30 as `387ed82`. The final [PR-head CI run 46462849488](https://github.com/AlexS968/job-agent/actions/runs/46462849488) succeeded for `4d6cee8`. Consolidated review found no actionable issues. Configured DE/AT selection, bounded evaluation, a resumable one-task operator launcher and a restricted manual ECS definition are merged; local focused evidence is 9 unit + 24 PostgreSQL integration tests, 14 launcher/IAM tests and scoped Terraform validation. This supersedes the local-only preparation status above, not production acceptance. Sonar metrics and post-merge main CI were not independently inspected here. Next is the agreed shared release: security/artifact gates, migration/grant dependencies, final runtime/page/session/manual-task rollout, separately authorized stored-only reassessment and authenticated acceptance. No further feature implementation is planned before that release unless a required check exposes a concrete defect. Historical Bright Data acquisition remains excluded. Phase 9C is not closed.

### Phase 9C release-image security correction: merged

[PR #85](https://github.com/AlexS968/job-agent/pull/85) merged on 2026-11-30 as `81b33f8`. The final [PR-head CI run 46484436755](https://github.com/AlexS968/job-agent/actions/runs/46484436755) succeeded for `e6cc8cf`. Targeted krb5/Expat upgrades removed 25 fixable OS CVE entries from the reviewed local image. Exact local image ID `sha256:31fc61d7190224ce6a5de7bf5834b61ed7db1f83ced010118139be021721fc04` retains 29 MEDIUM and 8 LOW entries with no scanner fix, zero CRITICAL/HIGH entries; none is accepted or suppressed. Non-root Java startup and JAR/CA readability passed. Local IDs are not ECR manifest digests. Owner residual-risk decision, artifact publication/published-digest verification, migrations/grants, shared rollout and authenticated acceptance remain pending. Merge/CI do not constitute owner acceptance of the residual findings or phase closure.

### Owner acceptance of residual release-image risk — 2026-11-30

The owner explicitly accepted the residual risk temporarily for the reviewed Phase 9C image `sha256:31fc61d7190224ce6a5de7bf5834b61ed7db1f83ced010118139be021721fc04`: 29 MEDIUM and 8 LOW Docker Scout entries, with zero CRITICAL/HIGH entries and no scanner-provided fixes at the recorded scan. Applicability limitations remain documented; no entry is suppressed or declared universally inapplicable. This local image ID must be mapped to the exact published ECR manifest digest during release; it is not itself a registry digest.

Reassessment is due at the end of Phase 10. Review the then-current code, dependencies and exact release image; fix applicable findings for which remediation is available, and obtain an explicit owner decision for any remaining no-fix/non-applicable findings. This acceptance does not waive required CI/security checks, accept new findings automatically or extend to a changed artifact without review. The owner decision permits continuing the agreed Phase 9C release preparation/publication sequence; migrations, grants, Terraform application and production runs retain their separately reviewed execution approvals. No publication or deployment is established by this decision.

### Phase 9C cloud release checkpoint — 2026-11-30

The reviewed image was published as ECR manifest digest `sha256:1c1a06ca1a32a7dff2a06be34eb2c45c2d6140eb95e67e4eadc5f5a8b657f925`, matching corrected local config ID `sha256:31fc61d7190224ce6a5de7bf5834b61ed7db1f83ced010118139be021721fc04`. ECR completed with four libssh entries for two distinct CVEs; installed `0.9.6-2ubuntu0.22.04.8` is the Ubuntu fixed version for [CVE-2026-59846](https://ubuntu.com/security/CVE-2026-59846) and [CVE-2026-59848](https://ubuntu.com/security/CVE-2026-59848). These discrepancies remain documented. The separately accepted Scout residuals retain the Phase 10 review deadline.

One migration ECS task stopped with exit 0, applied V30–V33 and validated all 33 migrations. Four missing narrow existing-role upgrades passed; existing input grants were reused. The subsequent final Terraform apply partially completed but stopped at Cognito: `FeatureUnavailableInTierException`, because refresh-token rotation is unavailable in the deployed LITE tier. No tier upgrade or blind apply retry occurred. Runtime revisions/schedule targets and the restricted manual task/session table were registered; cookie-context feedback Lambda updated. Read-only inspection confirmed all seven private routes still require the existing JWT authorizer. Cookie rollout is incomplete and feedback writes currently fail closed until the matching boundary is restored. No reassessment, provider acquisition or authenticated acceptance occurred. The existing weekday time/enabled state and disabled old Gmail schedule are preserved.

Recovery requires a reviewed Lite-compatible rotation configuration, unchanged two-hour server-side session safeguards and a fresh plan from the partial state. Do not reuse the previous saved final plan, rebuild/push the unchanged image, repeat migrations/grants or reopen bearer access as a cookie-session bypass. Private complete checkpoint and evidence: `/private/tmp/job-agent-9c-release-387ed82/RELEASE_CHECKPOINT.md`. Phase 9C remains open.


### Phase 9C session rollout recovery — 2026-11-30

PR #86 retained Cognito Lite with rotation disabled; its first recovery apply reached AWS but failed on the provider's null-versus-zero grace-period result. [PR #87](https://github.com/AlexS968/job-agent/pull/87), merged into main `1091a611c7ab8d96c2efcad01719d284cdd60b35`, explicitly sets zero. PR-head [CI run 46520908865](https://github.com/AlexS968/job-agent/actions/runs/46520908865) passed. This update records a completed deployment, not authenticated owner acceptance.

A fresh recovery plan from current state applied successfully: **14 added, 9 changed, 0 destroyed**. The previously published image and verified session ZIP were reused; no migration, grant, image publication, tier upgrade or acquisition was repeated. AWS route inspection confirms all seven private read/write routes use the cookie REQUEST authorizer. Anonymous HTTP checks denied all seven private routes; the page and exact source-matching browser-session asset returned 200, and anonymous `/session` returned `ENDED`. AWS omitted the authorizer TTL field in its read response; the configuration specifies zero, but independent live cache behavior has not been established.

Two diagnostic-script failures remain recorded: a missing optional AWS response field stopped the first before HTTP requests; an incorrect local asset path stopped the next after seven successful denial checks. Only the remaining asset/session checks were repeated successfully. Production reassessment, authenticated login/refresh/decision saving/logout and owner acceptance remain pending. Phase 9C remains open; current write functionality must be confirmed after sign-in. Evidence: `/private/tmp/job-agent-9c-release-387ed82/recovery-plan-2.json`, `recovery-apply-2.log`, `recovery-routes-2.json`, `recovery-authorizers-2.json`, `recovery-http-2.json`.


### Completed stored-only production reassessment — 2026-12-01

The owner explicitly authorized reassessment of stored vacancies for Germany and Austria. After an expired AWS login stopped the first attempt before launch intent/task creation, the owner renewed the login. The reviewed restricted launcher then ran one ECS task per profile sequentially, with limit 500, application deadline 300 seconds and private resumable progress. Both tasks reached STOPPED with exit 0 and matching validated summaries: **317 examined, 317 current evaluations created, 0 already current, cursor 1067, moreAvailable false** for each profile. The 317 rows comprise 316 supported-source vacancies (194 LinkedIn, 98 Himalayas, 24 Solarisbank) and one synthetic record. No additional chunk was needed. No Gmail, Bright Data, historical enrichment, image publication, migration or grant operation ran. Owner feedback was not changed by this operation.

A subsequent reader-role aggregate query matched the current profile/criteria, source observation, input fingerprint and policy identities. Results for unexpired supported observations: 213 role candidates/unclear roles for each profile; Germany shortlist **29** (27 LinkedIn, 2 Solarisbank); Austria shortlist **2** (both LinkedIn). Current evaluations cover all 317 rows per profile. Three Himalayas observations are expired at verification time and remain stored outside the current browse set. These are rule/evidence results, not proof of personal work authorization or verified current availability of every posting. Historical evaluations are retained. The owner should reload the page to observe the new assessments; authenticated post-reassessment rendering has not been independently observed.

Evidence: private `reassessment/de.json`, `reassessment/at.json`, `reassessment-confirmed-summary.json`, `reassessment-de.log` (expired-login attempt), `reassessment-de-2.log`, `reassessment-at.log`, and `reassessment-results-counts.json` under `/private/tmp/job-agent-9c-release-387ed82`. The tasks are confirmed stopped; Aurora return to zero ACU was not checked in this operation. This completes the stored-reassessment item; do not repeat it solely because other acceptance items remain. Phase 9C remains open for its existing provider/session acceptance items, without adding scope.


### Single-new-posting Bright Data acceptance — 2026-12-01

The owner confirmed 5,000/5,000 free credits and zero usage, then saved the provider key in AWS Secrets Manager through the owner-operated hidden-input tool. The initial local AWS CLI stdin JSON failure and its offline SDK correction remain recorded privately. The key was not printed, committed or written as plaintext to a local file. Existing published image/session ZIP and schema/grants were reused. A reviewed fresh Terraform plan connected the one named secret to the batch execution role and registered a new existing pipeline revision; apply succeeded (1 added, 3 changed, 1 old revision destroyed). Schedule time/enabled state were unchanged. Current applied private overrides are `enrichment-trial-overrides.tfvars.json`; do not inadvertently use the earlier enrichment-disabled overrides for a future plan without reviewing that change.

The DB-only budget import succeeded: owner-confirmed 5,000 included/left, zero used, 4,997 reserved outside this acceptance plus the existing two-credit safety buffer, leaving capacity for exactly one input, with no paid approval. Validity/next manual review were conservatively capped at 2026-12-01T19:22:01Z; this is not an asserted provider renewal/reset time. The manual fresh-email intake persisted 7 new vacancies but exited 1 with `review_required=1` due to unsupported links in the message. Recognized cards remained durable; no replay/replacement intake was attempted.

During operator preparation/approval delays, the unchanged weekday 19:00 Europe/Berlin schedule ran with the reviewed configuration and one-record budget. It performed the provider acquisition; no additional manual enrichment task was launched. Task `764d835b9824465b8dc351d57dcfaf89` reached STOPPED, exit 0. Its summary reports 5 HTTP requests, 1 submitted input, 1 acquired result, 0 unavailable, 0 failures, COMPLETE. Database checks confirm exactly one input, one APPLIED batch and one returned record with zero record errors; the sole reservation is 1 free record, 0 paid records/0 paid micro-USD, still HELD pending actual accounting confirmation. This is not a live provider billing reading or a confirmed remaining balance of 4,999.

Selected new vacancy: LinkedIn job 4494520788, internal vacancy 1090, Senior Software Engineer, advertised employer Ladders, alert dated 2026-12-01. The provider-supplied formatted plain description is saved in full (1,903 characters, matching untruncated excerpt). Location is United States. It contains a stated annual USD 210,000–300,000 range; this is source content, not a normalized salary assessment. Relative wording `1 day ago` and the provider-derived timestamp remain RELATIVE_DERIVED rather than a verified publication instant. Availability remains UNVERIFIED. The source changed to linkedin-posting-content-v1 with retained provenance.

DE and AT evaluations both match the acquired source and current input fingerprint under rules-linkedin-location-v1 / country-linkedin-v1. Both are NEEDS_REVIEW, role UNMATCHED and country UNKNOWN: the text does not establish Java relevance or work from DE/AT. The current evaluator still reports SALARY_UNKNOWN despite the salary in the acquired text. This is an extraction/presentation limitation, not missing stored content; do not claim correct salary extraction, verified publication/availability or recommendation suitability. No evaluator/renderer change was silently added to this acceptance scope.

The protected page budget notice BUDGET_EXHAUSTED refers to the allocated one-record trial, not exhaustion of the account's 5,000-credit allowance. Ten fresh work items remain pending; new submissions stay blocked by the exhausted allocation and later its explicit expiry. Do not lift the cap or release the hold based on delivered-row counts alone. Owner dashboard/accounting confirmation and attributable settlement remain pending, as do authenticated post-acquisition card observation and the existing session acceptance items. Phase 9C remains open; acquisition/persistence/current-evaluation integration has real one-posting evidence. No historical vacancy was enrolled or acquired.

Private evidence under `/private/tmp/job-agent-9c-release-387ed82`: enrichment-trial-plan.json, enrichment-trial-apply.log, acceptance-budget.json/logs, acceptance-intake.json/logs (preserved nonzero exit), acceptance-new-work.json, acceptance-acquired-description.json, acceptance-scheduled-enrichment-events.json, acceptance-scheduled-task-status.json, acceptance-result-verification.json. Read diagnostics also retained these limitations: first queue read hit Aurora DatabaseResumingException and affected read was repeated; direct app-secret Data API read failed InvalidSecretException (password-only secret), so narrow SELECT-only verification used the existing migrator secret without changing any grant. No additional build, scan or broad suite was run.


### Confirmed one-record accounting settlement — 2026-12-01

The owner reported 4,999 free credits remaining after the one-record trial, confirming a one-credit reduction from the previously confirmed 5,000. The normal DB-only checkpoint import settled the exact completed batch/snapshot as 1 total record, 0 paid records and 0 paid micro-USD. The task reached STOPPED, exit 0 with its unique checkpoint summary. A separately reauthorized reader-role SELECT confirmed exactly two values: provider-confirmed remaining 4,999; temporarily reserved records 0. No balance was zeroed, no credit refunded or provider request issued by settlement or verification. The interrupted earlier status-read request is not claimed as executed; the two-number verification is the retained successful evidence.

The conservative remaining-allocation setting is unchanged: 4,997 credits reserved outside the trial plus the two-credit safety buffer leaves no authorization for additional submissions. This is a closed one-record trial, not account exhaustion or approval of ongoing acquisition. Actual provider usage, durable content persistence, current DE/AT evaluation identity and local accounting settlement now have evidence for this single posting. Remaining authentication/display limitations and the salary-extraction limitation retain their recorded scope; Phase 9C is not declared closed. Evidence: private `enrichment-trial-settlement.json`, `acceptance-settle-budget.json`, `acceptance-settle-budget-operator.log`, `acceptance-settle-budget-task.log`, `acceptance-settled-two-counts.json` under `/private/tmp/job-agent-9c-release-387ed82`.


### Owner closeout scope, bug register and working allocation — 2026-12-01

The owner explicitly moved the salary-extraction defect, page/default/pagination defects and unsupported LinkedIn alert links to Phase 10.2 as bugs. The shared register is docs/BUGS.md (BUG-001..BUG-006). It also records historical archive/default visibility, verified automatic monthly renewal of the provider's 5,000-credit allowance and delivered exhaustion warnings. Current manual accounting and page-only notices do not satisfy the automatic-renewal/push requirements. No archive or reviewed-state mutation was performed; opening alone still does not create an owner decision. Historical acquisition remains prohibited.

The owner requested ordinary new-posting operation against the verified remaining free allowance. One DB-only working-checkpoint task stopped exit 0. Reader verification confirmed provider-confirmed left 4,999, outside allocation 0, held records 0 and no open BUDGET_EXHAUSTED notice. With the existing two-credit safety margin, 4,997 new inputs are currently reservable. There is no paid approval. This manual working checkpoint expires 2026-12-30T23:59:00Z, a conservative manual-review cutoff preceding the next month, not an asserted provider-reset timestamp. Since 2026-12-01 enrollment and the existing weekday schedule are unchanged. Existing old vacancies are not enrolled; fresh pending work can proceed at subsequent scheduled runs. Do not claim automatic monthly renewal or exact exhaustion at 5,000; BUG-005 covers these gaps.

A live in-app browser check observed successful hosted sign-in, reload retaining login and the same absolute deadline, explicit logout followed by /session ENDED and private /vacancies Unauthorized, then successful hosted re-login with a new session deadline. No token, cookie, CSRF value or private owner identity was exported. New MFA was not independently exercised (hosted SSO was reused). Reload is not proof of an OAuth refresh: a live forced refresh remains pending; existing synthetic/real-DynamoDB local refresh and deadline checks are retained without repeating them or claiming a two-hour physical wait.

The requested independent Claude Code audit is not executed: no claude executable was found on the active PATH or the common local install locations. A read-only audit prompt is prepared privately; the owner's IDE/terminal setup is being clarified. Phase 9C remains in closeout pending the final live refresh check and requested independent audit. These are the fixed closeout items; do not silently add functionality or run broad suites/scans/builds. Evidence: acceptance-working-budget.json/logs, working-budget-verified.json, session-ui-closeout-observation.json and claude-code-audit-prompt.txt under the retained private release directory.


### Final live session-refresh check — passed, 2026-12-01

The owner executed the reviewed same-origin GET /session, POST /auth/refresh and GET /session sequence in Chrome. The supplied console screenshot reports **refreshHTTP 200, session ACTIVE, expiryUnchanged true**. This verifies a real server-side refresh while preserving the original absolute session deadline; it supersedes the earlier pending-live-refresh status. No cookie, CSRF token, OAuth token or owner identity was exported. No vacancy/provider request, paid action or production configuration change was made by this check. A physical two-hour wait was not performed; existing automated expiry-enforcement checks remain the evidence for that boundary.

Together with the prior live reload, logout/Unauthorized and re-login observations, the fixed session-closeout checks are now complete. Their success does not resolve the repeated authenticated /vacancies HTTP 502 failures visible in the preceding screenshot; those are registered as BUG-007 with unknown cause and explicit audit triage, not silently described as fixed or preaccepted for a later phase.

No new source implementation is added to this closeout. Next follow the owner's agreed transition: Project Handover Summary, role/workflow and instruction-file alignment, then Claude's independent comprehensive audit of **Phase 9A/9B/9C**, consolidated finding decisions, scoped fixes/re-review if needed and official whole-Phase-9 closure before Telegram. Phase 9 is not declared closed by this session result. Evidence: owner screenshots at 19:58:01 (list 502) and 19:59:53 (refresh result), plus the private session-ui-closeout-observation.json in the retained release directory. No audit or new test suite was executed in this update.
