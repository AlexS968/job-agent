# Job Agent: Complete delivery plan

Status: 2026-11-28. Phase 5 is closed for its agreed AWS delivery scope: a controlled two-profile batch exited 0 on 2026-11-11, and EventBridge Scheduler invoked RunTask at 19:00:49 Europe/Berlin on 2026-11-12. Both runs produced DE/AT `PUBLISHED` markers and delivered both emails; Aurora returned to 0 ACU. The 2026-11-12 stopped-task record was unavailable, so its exit code was not independently checked. The earlier Scheduler PassRole failure was corrected. Phase 6 closed on 2026-11-15 under the owner-agreed criterion: an earlier controlled combined publication was verified, and the replacement image passed a controlled startup/no-replay run and returned Aurora to 0 ACU. Full publication on that image and its ordinary scheduled invocation were not observed. Earlier Phase 5 database, restore, SQS and security milestones remain documented in the Phase 5 records. Phase 3 and Phase 4 are not declared complete. This is the authoritative development entry point. `PROJECT_PLAN.md` and `FIRST_INCREMENT.md` contain supporting detail; this plan takes precedence in a conflict.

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
| 10.2. Website redesign and portfolio README | Immediately after Telegram review, redesign the protected vacancy and report pages with clear navigation, readable cards/tables, consistent typography and spacing, responsive layouts, accessible controls and useful loading/empty/error states. Rewrite README as an interview-ready project showcase: purpose, user value, how it works, verified capabilities, stack and engineering decisions, clickable previews/links to current AWS infrastructure, CI/CD and data-flow diagrams, and a concise development overview. Move detailed operational commands and PR history to linked documentation while preserving useful evidence. | The owner accepts representative desktop/mobile screens. A reviewer can open README, understand the project and follow working diagram links without reading PR history. Diagrams distinguish deployed behavior from future design; public material contains no private inputs or credentials. |
| 10.3. Interested-vacancy skills and owner inventory | Extract evidence-backed required and preferred skills from vacancies the owner marks Interested, normalize aliases while retaining the source wording, and show a protected skills table. List a skill when it occurs in at least two distinct interested vacancies. Let the owner mark whether they have it, lack it or have not assessed it, and revise that answer. Show a per-vacancy skill comparison and explain missing evidence. | The table traces each skill to at least two distinct interested vacancies and their source evidence. Per-vacancy comparisons distinguish required from preferred and known from unknown owner skills. Example 70%/30% coverage is not a fixed suitability cutoff; any scoring or threshold needs owner review against real examples, and missing mandatory skills, experience and work-country eligibility remain separate. |
| 10.4. Applications and outcomes | Career profile, S3 CV versions, AI-proposed updates to the approved base CV as experience grows, a vacancy-tailored CV draft and a tailored Bewerbungsschreiben, approval and outcomes. | Use verified facts and require owner approval for document sending. Vacancy → application → approved CV version → outcome remains traceable. |
| 10.5. Evidence-linked AI career analysis | After owner decisions, skill evidence and application outcomes are available, analyze the Market Analysis report and stored evidence to propose cited career directions and next actions. Select paid LLM/search providers and costs before integration. | AI output distinguishes observed facts from inference; the owner reviews every proposed action. No automatic criteria changes, skill claims or applications. |
| 11. Optional ML | Consider a separate model only with sufficient data and measurable benefit. | Comparison supports the decision; this phase may be omitted. |
| 12. Invitation-only accounts and configurable search profiles | Invite selected users to the website and Telegram bot. Give each account its own profiles, shortlists, decisions, skills inventory, CVs and application history. Reuse a shared corpus of public vacancies where appropriate. Support additional countries, professions and specializations through profile configuration. Pilot a non-Java profession, such as marketing or UI/UX design, and a country beyond Germany and Austria once source coverage and eligibility rules are verified. No billing or subscriptions are in scope. | Complete a security review before inviting others. Verify invitation, revocation, web/Telegram account linking and isolation of private data. Show useful results for the pilot profiles and explain source or eligibility gaps. Phase 11 is optional and does not block this phase. |

Phase 6 has four bounded increments. **6A** produces a reproducible diagnostic view of unique stored vacancies and useful shortlist entries by source and DE/AT profile. It separates exclusion reasons from unknown conditions, explains cross-source overlap and sample limits, and never adds per-profile counts as though they were distinct vacancies. It can locate losses in discovery or evaluation, but cannot infer why the owner did not apply before feedback exists. **6B** stores the owner's vacancy decisions and reasons against vacancy identity, profile and evaluation version without overwriting earlier decisions. **6C** compares shortlist quality and relevant criteria/extraction versions using stored evidence and feedback. **6D** is the final Phase 6 verification and targeted-refactoring increment: preserve startup failure causes, assess the deployed image and Cognito MFA prompt, and prepare a reviewed security fix. Selection-criteria changes remain explicit and versioned; one decision does not automatically establish a new preference.

Phase 6A also requires country-specific work-eligibility evidence: a Berlin vacancy without evidence of permanent work from Austria must not be an AT recommendation. The historical Phase 6A combined result email separated newly stored vacancies from previously stored vacancies that first became relevant for a profile. The full current shortlist stays on the protected page. Phase 6D locally addresses the startup-cause and image-finding follow-ups; cloud verification is separate. These follow-ups do not reopen Phase 5.

Phase 6A.1 deployed the [protected read-only vacancy page](docs/PHASE_6A_PAGE.md). On 2026-11-15, the protected page loaded one Germany vacancy and no Austria recommendations after an initial read failed and a manual retry succeeded; the failure cause is unknown. The controlled scheduled batch exited 0, logged one PUBLISHED combined result with all four new-opportunity counters at zero, delivered one combined email, and was followed by two 0-ACU Aurora metric periods. This verifies that controlled 6A.2/6A.3 path, not the normal Tuesday/Thursday scheduled run or every yield diagnostic. V19 retains historical country-email records and tracks stable per-profile vacancy notification identity with revision/profile/policy provenance. Error alerts remain separate. Phase 6B is deployed: on 2026-11-15, an unauthenticated feedback POST returned 401, and the owner reported that a Germany decision with a fixed reason remained visible on the page. An Austria write was not exercised because no Austria vacancy was available. Owner judgments remain separate from evaluation facts and do not automatically establish global preferences. The Phase 6A observations do not change the Phase 5 closure record.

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

The owner superseded the proposed 1,000-record application ceiling: use the account's verified 5,000 monthly free-record allowance as the initial operating budget and reconcile actual provider consumption, remaining credits and other account use. Unique posting IDs, submitted inputs, retries, returned records and HTTP requests are separate counters, not interchangeable billing units. Verify provider accounting capabilities and reset timing before implementing the revised budget. Preserve conservative in-flight reservations to prevent concurrent overspending; do not silently continue with unknown entitlement or consumption. When the free allowance is exhausted, record a durable owner-visible notification, keep pending enrichment work, and request the owner's decision on additional paid allowance. Pause only new potentially paid provider submissions pending that decision; Gmail ingestion, other sources and existing results continue. Do not enable retired email delivery to notify the owner. An approval must specify the additional spend/record allowance and period; 5,000 is the initial free allowance, not an irrevocable lifetime ceiling. Remove the arbitrary one-ten-URL-batch-per-weekday throughput restriction as a proposed implementation correction, retaining reviewed invocation deadlines and explicit request bounds. These budget/throughput changes are agreed requirements. The revised local draft now uses an owner-confirmed accounting checkpoint (no Admin/Finance key in runtime), conservative outstanding reservations, durable protected-page notices and separately explicit paid caps/expiry. The owner approved at most five ten-URL batches, 48 HTTP calls and 150 seconds per shared invocation; ordinary runs need no new confirmation while the checkpoint remains valid. Current-revision focused Java, page/SQL/grant, Node and infrastructure checks passed on 2026-11-29; independent review and release/cloud verification remain pending.

### Security gate at phase closure

Every phase ends with a review of code security findings, affected dependencies and the exact release image including operating-system packages. Fix applicable findings and verify the final artifact before closure. Record findings, remediation, scan date and artifact identity; unresolved or non-applicable findings require evidence and an explicit owner decision. Plan these checks with the phase release, rather than adding daily manual scans. Existing CI checks continue.

## 7. Small PRs

The original sequence covered contract/source/cost design, application foundation, safe persistence, the first source, the second source/deduplication, LLM/shortlist and AWS monitoring/restore. Phase 1 has now landed in PR #2. Insert the separate JaCoCo/Sonar quality increment before Phase 2 business logic; PR numbering is assigned by GitHub, not fixed by this illustrative sequence.

Use separate subsequent PRs for feedback, Gmail OAuth, import/reconciliation, cutover and each product increment. After each merged PR, update existing Career Board status from facts and preserve verified CV/LinkedIn/interview material in `CAREER_EVIDENCE.md` and Narrative. No automatic publication.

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

The [bounded Bright Data enrichment package](docs/PHASE_9C_LINKEDIN_ENRICHMENT.md) remains uncommitted and disabled by default. Current-revision focused checks passed on 2026-11-29: 24 Java unit + 21 integration, 57 Python tests across the approved initial/rerun results, 5 Node presentation and 8 infrastructure-contract tests; scoped Terraform formatting and isolated init/validate passed. Earlier failed attempts and prior-draft tests remain separately recorded. Coordinator serialization allows immutable checkpoint/approval reads without UPDATE grants; an app-role free/paid confirmation/reservation/settlement regression passed. The superseding owner-confirmed budget, manual accounting limitations and release dependencies are documented in the guide. No account/provider request, deployment or backfill occurred. Independent planning-chat review, PR CI/security gates and cloud acceptance remain pending. Country-v1 is unchanged; LinkedIn shortlist/feedback correction remains mandatory next 9C work before Telegram.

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
