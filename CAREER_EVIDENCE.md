# Job Agent — career evidence log

## Verified milestone — Phase 10.3 B1/S0/F1, 2026-12-19

- Evidence: [backend B1 production](https://github.com/AlexS968/job-agent/actions/runs/50531483436), [automatic frontend F1 production](https://github.com/AlexS968/job-agent-frontend/actions/runs/50543193696),
  [immutable restore](https://github.com/AlexS968/job-agent-frontend/actions/runs/50545364613) and [return to F1](https://github.com/AlexS968/job-agent-frontend/actions/runs/50545934350). Protected main,
  scoped release roles and final bucket policy were verified at S0 cleanup. The
  React frontend's version and three asset hashes and the backend package identities
  were read back after each recovery transition.
- Contribution: replaced manual cross-repository promotion with independent CI/CD,
  compatibility against real synthetic API handlers, immutable versioned assets,
  conditional publication, and fail-closed backend release coordination.
- Result: automatic frontend deployment and two successful explicit recoveries
  with unchanged backend; no routine frontend post-merge approval. Embedded
  renderer and obsolete release signing/admission are retired.
- Limits: final automatic backend B2 release and live readback are pending;
  synthetic browser compatibility does not establish all production user journeys.
- Public-safe phrasing: Implemented independent frontend delivery with immutable
  assets, conditional version switching and verified recovery while preserving
  backend deployment and authorization controls.

This file records verifiable, public-safe material for future LinkedIn posts, CV bullets, and interview stories. Planned work is not an achievement. The AI Career Board remains the source of truth for overall program status.

## Current status (2026-10-27)

Phase 0 is complete. Phase 1 foundation, quality configuration, Phase 2A/B, Sonar cleanup, Greenhouse and Lever retrieval, bounded Tavily candidate discovery and the source-verification registry merged through PR #12. The separate main-push gates after PRs #7, #8 and #9 failed at the time; both `Build and test` and `Sonar Quality Gate` later passed for main commit `b90c3c49ca55df6e54660a102a9e49c8183306e1` in [workflow run 40479903174, attempt 2](https://github.com/AlexS968/job-agent/actions/runs/40479903174). This does not establish that all Sonar issues are closed. No broad vacancy discovery, fit evaluation, AWS deployment or legacy migration is implemented. The dated Phase 0 entries below are historical planning evidence.

Phase 0 design package saved in PHASE_0.md: requirements grounded in the existing workflow and Sheet structure; independent discovery via source adapters and a separate search gateway; scheduled Fargate/private Aurora design; assumption-based AWS cost model. Evidence is documentation and official-source research only. Region baseline us-east-1 reflects cost/reliability preference; it is not a proven globally cheapest region. No implementation/deployment claim is supported yet.

Regional comparison updated: live AWS Calculator verified Aurora V2 Standard OnDemand in Virginia versus Frankfurt: 0.12 vs 0.14 USD/ACU-hour and 0.10 vs 0.119 USD/GB-month. Under the documented workload the database difference is about 0.24 USD/month. Virginia is the working choice; complete regional comparison of other services remains unverified. The initial 54.08 USD screen assumed 730 hours/month and the non-V2 Serverless option. Technical design and preliminary estimate are ready for coding; no deployment or measured operational claim is supported.

## Candidate story themes to develop after evidence exists

- Designing a reusable AWS Agent Platform for scheduled Job and House agents without an always-on laptop.
- Replacing a fragile Sheet-backed workflow with PostgreSQL while preserving a single master source through cutover.
- Enforcing commit-before-external-action processing, idempotent retries, and recoverable Gmail finalization.
- Modeling structured career data separately from private CV artifacts, with S3 storage and version provenance.
- Choosing cloud services through a region-specific cost and reliability comparison, then validating actual spend.

## Record after each merged PR

| Field | What to capture |
| --- | --- |
| PR / date | Link and merge date |
| Problem and decision | What was needed and why this approach was selected |
| Contribution | Exact implementation owned by the project |
| Evidence | Code, tests, diagrams, deployment, measured behavior, or documentation |
| Result | User or system outcome, with numbers only when measured |
| Limits | What remains unimplemented or unverified |
| Public-safe phrasing | Draft CV bullet, LinkedIn angle, and interview STAR notes |

Do not include private documents, employer-confidential information, real mailbox content, secrets, or claims about uncompleted stages.

2026-10-07: Phase 0 design accepted after the user confirmed the preliminary AWS infrastructure estimate fits. Phase 0 complete; implementation has not started. LLM/search costs remain decisions before their integration. Evidence: PHASE_0.md and explicit user acceptance in this chat. No merged PR exists yet.

## Verified milestone — Phase 1, 2026-10-11

- PR: https://github.com/AlexS968/job-agent/pull/2; merged 2026-10-11T14:37:13Z; merge commit 15ddb4576812e12895d2f1ed9ae24aa303f15bbc.
- Delivered: Java 21/Spring Boot 4.1.1 batch foundation, Maven Wrapper, localhost PostgreSQL 17.11 Compose, Flyway V1 agent_runs and CI.
- Evidence: reviewer clean verify passed, 2 integration tests, no failures/errors/skips; GitHub run https://github.com/AlexS968/job-agent/actions/runs/38147433818 succeeded. Tests exercise first/repeat startup and unavailable DB with nonzero exit and no password in output.
- Review improvement: child-process output redirected to temporary file to prevent pipe blockage; PostgreSQL updated; publication workflow clarified.
- Limits at Phase 1 merge: no job discovery, LLM, event-driven implementation, AWS, Sheet cutover or automated Career Board sync. JaCoCo/Sonar were added later in PR #4.
- CV draft: Built and verified a Spring Boot batch foundation with PostgreSQL migrations, Testcontainers integration tests and CI.
- LinkedIn angle: testing real database startup and failure paths before adding AI features.
- Interview story: separate JVM testing, connection closure and safe failure diagnostics; explain changes from review.
- Existing Career Board and Narrative updated manually and verified after this merge; no parallel progress tracker created.

## Verified milestone — quality configuration, 2026-10-11

- PR: https://github.com/AlexS968/job-agent/pull/4; merged 2026-10-11T15:54:04Z; merge commit `3559cada66df54430696a37959ac4d6ab0a5e89a`.
- Delivered: JaCoCo HTML/XML coverage including batch child JVMs, pinned SonarScanner configuration, and CI preparation for trusted main-push analysis with a bounded Quality Gate wait.
- Evidence: local clean verify in the implementation work reported 2 PostgreSQL integration tests and 11/12 `JobAgentApplication` lines covered. The PR's GitHub `build` check completed successfully: https://github.com/AlexS968/job-agent/actions/runs/38153139380/job/114510549098. GitHub also displayed a successful `SonarCloud Code Analysis` check on PR #4.
- Limits: Sonar's imported coverage and actual Quality Gate details were not independently inspected; the main-push scanner is after merge and does not provide a pre-merge gate. No claim of verified required GitHub checks or automatic Career Board/Narrative synchronization.
- Public-safe CV draft: Added measurable coverage and prepared gated static analysis for a Java batch application while keeping secrets out of pull-request builds.

## Verified milestone — Phase 2A synthetic ingestion, 2026-10-11

- PR: https://github.com/AlexS968/job-agent/pull/5; merged 2026-10-11T16:24:24Z; merge commit `0371b06a53fd316d5749d4dd6374996d36310db6`.
- Delivered: explicit synthetic batch ingestion into PostgreSQL with source provenance, stable employer/listing identities, raw JSONB, MapStruct conversion, idempotent replay and rollback. Run status is tracked separately from the ingestion transaction; calls inside an ambient transaction are rejected before run creation.
- Checked CI evidence: GitHub `build` check completed successfully at https://github.com/AlexS968/job-agent/actions/runs/38155160096/job/114516516502. GitHub reported a successful `SonarCloud Code Analysis` check for PR #5 at https://sonarcloud.io/dashboard?id=AlexS968_job-agent&pullRequest=5. The actual imported coverage and Quality Gate details were not independently inspected.
- Limits: synthetic input only; no live discovery, local event delivery in the merged PR, cloud transport, evaluation, AWS deployment or old-pipeline cutover. PR checks do not verify the unpublished Phase 2B work. Career Board/Narrative synchronization for this milestone is not claimed.
- CV draft: Implemented transaction-safe synthetic vacancy ingestion with PostgreSQL identity constraints, provenance and Testcontainers replay/rollback checks.
- LinkedIn angle: showing how explicit source identities and transaction ownership prevent duplicate or partial vacancy records before connecting live sources.
- Interview story: explain the choice to reject ambient transactions, commit domain writes and success together, retain failure evidence separately, and use database constraints for concurrent replay.
- Handoff for the original chat: review this evidence against PR #5, then update the existing AI Career Board and Narrative through their established workflow; verify that synchronization rather than assuming it occurred.

## Verified milestone — Phase 2B local outbox, 2026-10-11

- PR: https://github.com/AlexS968/job-agent/pull/6; merged 2026-10-11T17:30:08Z; merge commit `6f1dd5cb0afd4a1523f31e4039fb793724c106a4`.
- Delivered: transactional pending `VacancyDiscovered` events, explicit local dispatch, claim-token fencing, bounded retries and lease exhaustion, controlled replay, consumer receipts and one synthetic observation effect per vacancy.
- Evidence: PR #6 [CI build check passed](https://github.com/AlexS968/job-agent/actions/runs/38159733262/job/114529948305); [SonarCloud Code Analysis check passed](https://sonarcloud.io/dashboard?id=AlexS968_job-agent&pullRequest=6). PostgreSQL integration tests cover atomic emission, concurrency, retries, lost acknowledgement and replay. These checks do not prove external delivery or a configured cloud queue.
- Limits: no AWS/SQS transport, real vacancy evaluation or external actions. Required branch checks, Sonar imported coverage and remote gate details were not independently verified for this PR. Career Board/Narrative synchronization is not claimed.
- Public-safe CV draft: Added transaction-safe local outbox processing with bounded PostgreSQL claim recovery and idempotent consumer effects.

## Verified milestone — Sonar cleanup and pre-merge gate, 2026-10-13

- PR: https://github.com/AlexS968/job-agent/pull/7; merged 2026-10-13T20:47:23Z; merge commit `a295ed0f360f846f8f40b1b74f180023d841fcec`.
- Delivered: distinct trusted-PR `Sonar Quality Gate` CI job with tested-revision JaCoCo artifact reuse, a bounded gate wait, and corrected PostgreSQL-versus-PL/SQL analysis configuration; a Java `java:S112` finding was addressed without suppression.
- Evidence: PR #7 [Build and test](https://github.com/AlexS968/job-agent/actions/runs/38464766792/job/115528710636), [Sonar Quality Gate](https://github.com/AlexS968/job-agent/actions/runs/38464766792/job/115529447864) and [SonarCloud Code Analysis](https://sonarcloud.io/dashboard?id=AlexS968_job-agent&pullRequest=7) checks all passed. The separate [main-push build passed, but Sonar Quality Gate failed](https://github.com/AlexS968/job-agent/actions/runs/38465595112) on that merge commit. This is historical; the newer passing main run is recorded in Current status. Neither result proves closure of every open issue.
- Limits: fork/bot PRs receive no token and skip Sonar; required GitHub ruleset/check settings were not verified. Career Board/Narrative synchronization is not claimed.
- Public-safe CV draft: Prepared trusted pre-merge static analysis with coverage reuse and an explicit failing Quality Gate signal, while keeping ordinary CI independent of Sonar credentials.

## Verified milestone — first public vacancy source, 2026-10-22

- Scope: [PR #8](https://github.com/AlexS968/job-agent/pull/8) merged Greenhouse configured-board retrieval with source provenance, version-aware updates and transactional outbox events. This is one public source adapter, not broad employer discovery or fit evaluation.
- Evidence: the [PR #8 build and Sonar Quality Gate checks](https://github.com/AlexS968/job-agent/actions/runs/39769735116) succeeded. The separate [merge-commit main build succeeded while its Sonar Quality Gate failed](https://github.com/AlexS968/job-agent/actions/runs/39771947523) on commit `954deddaeabceb2561a883cf88dd026dee0f60ed`; scanner output shows JaCoCo import and `QUALITY GATE STATUS: FAILED`. The exact failing main conditions still need owner-side Sonar inspection.
- Limits: no global vacancy search, evaluation, applications, AWS delivery, old-pipeline migration or verified Career Board/Narrative synchronization. Lever retrieval was merged separately in PR #9; no broad employer discovery was delivered by PR #8.
- Public-safe CV draft: Built a read-only Greenhouse vacancy adapter with bounded retries, source-version handling, PostgreSQL provenance and atomic event creation; verified its pre-merge CI and Sonar checks while tracking a separate failing post-merge gate.

## Verified milestone — Lever source ingestion, 2026-10-22

- Scope: [PR #9](https://github.com/AlexS968/job-agent/pull/9) merged configured Lever global/EU site retrieval, observation ordering at PostgreSQL microsecond precision, source provenance and atomic vacancy/outbox writes; merge commit `14d7e80af18745b807d2c373f0ff4b129218cba3`.
- Evidence: PR #9 [Build and test](https://github.com/AlexS968/job-agent/actions/runs/39778133173/job/119822205784) and [Sonar Quality Gate](https://github.com/AlexS968/job-agent/actions/runs/39778133173/job/119823618187) passed. The separate [main-push build passed](https://github.com/AlexS968/job-agent/actions/runs/39778774983/job/119824385891), but its [Sonar Quality Gate failed](https://github.com/AlexS968/job-agent/actions/runs/39778774983/job/119825784722). The exact main gate conditions were not inspected here.
- Limits: configured sites only; no independent employer search, fit evaluation, applications, AWS delivery, old-pipeline cutover or verified Career Board/Narrative synchronization.
- Public-safe CV draft: Added a read-only Lever ingestion adapter with bounded HTTP retrieval, conservative observation ordering and transactional PostgreSQL provenance/event persistence.

## Verified milestone — bounded search candidate pilot, 2026-10-24

- Scope: [PR #10](https://github.com/AlexS968/job-agent/pull/10) merged in commit `6f7fa32`: explicit Tavily Basic search pilot, four planned queries, a persistent 100-attempt local cap, reservation before HTTP and transient unverified URL output. It did not verify employers, store the candidate URLs or import vacancies.
- Dated live observation supplied by the owner: four requests returned 34 unique `UNVERIFIED` URLs with no reported failures; 96/100 attempt slots remained **at that run**. The current database balance was not independently queried here. The sample does not establish ownership, fit, source yield or a durable retention right.
- Limits: no Brave integration, PAYGO, automated activation, evaluation, applications, AWS deployment or verified Career Board/Narrative synchronization. PR #10's separate post-merge CI and Sonar gate were not independently checked for this entry.
- Public-safe CV draft: Implemented a bounded, explicit search-candidate pilot with PostgreSQL attempt accounting and a clear trust boundary before source activation.

## Local verification — one source-to-import workflow, 2026-10-27

- Scope: On merged Phase 3C.2 code from PR #12, independently reviewed the current [Mashgin careers page](https://www.mashgin.com/careers), verified its `LEVER/global/mashgin` link twice, explicitly activated only that source in an isolated PostgreSQL database, then imported the public Lever board twice. This local exercise is uncommitted and has not been reviewed or published as a new PR.
- Evidence: each verification used one GET and retained one inactive source and one identical-evidence row. The first import made one GET, created 10 vacancies with 10 source snapshots/provenance links, 10 pending `VacancyDiscovered` events and 10 successful `CREATED` runs. The immediate repeat made one GET, returned 10 unchanged listings, added no vacancy/snapshot/event, and recorded 10 successful `UNCHANGED` runs. No board change was observed between requests. The separate Compose database and volume were removed after aggregate counts were recorded. See the README and Phase 3 task for commands, configuration and limits.
- Limits: a dated one-employer technical workflow, not broad discovery, job suitability, Germany hiring eligibility, event delivery, applications, cloud deployment or Career Board/Narrative synchronization. Public ATS listings and page contents may change. No live payloads or private data are committed.
- Remote baseline: both `Build and test` and `Sonar Quality Gate` passed for the merged main commit `b90c3c49ca55df6e54660a102a9e49c8183306e1` in [workflow run 40479903174, attempt 2](https://github.com/AlexS968/job-agent/actions/runs/40479903174). This checks the committed baseline, not the uncommitted documentation update or closure of every open Sonar issue.

## Verified cloud milestone — controlled Phase 5B database run, 2026-11-01

- Scope: Owner-supplied AWS task logs and Terraform/CloudWatch observations confirm a reviewed bootstrap image, separate migration/application DB roles, successful Flyway V1–V13 migration after a corrected startup configuration, restricted application grants, two validate-only batch checks and removal of temporary bootstrap IAM/task access. The application image was reused without rebuilding.
- Evidence: bootstrap and corrected migration tasks exited 0; grant finalization reported Flyway history read-only to the app and table/schema DDL denied; both application tasks exited 0, validated 13 migrations and closed Hikari. The writer's capacity rose from 0 ACU for the controlled work and returned to 0 ACU afterward. The original migration startup failure remains recorded in the [Phase 5B runbook](docs/PHASE_5B_RUNBOOK.md).
- Limits: `agent_runs` was 0 in both app checks; this was a database-only startup path, not an independent audit of every table, scheduled vacancy processing, SQS delivery, paid model execution, restore test, measured long-term cost or old Sheet cutover. ECR basic scanning is not a comprehensive dependency audit. Career Board/Narrative synchronization for this documentation update is not claimed before review and merge.
- Public-safe CV draft: Prepared and verified a least-privilege AWS batch database startup sequence with separate migration/application roles, versioned migrations, DDL-denied application access and observed Aurora return to pause after two successful checks.

## Verified cloud milestone — isolated Aurora PITR drill, 2026-11-01

- Scope: After the restore preparation merged in PR #31, the owner restored an automated backup to 2026-11-01T14:52:00Z in a separate temporary cluster. The reviewed creation apply added eight drill resources without changing or deleting others.
- Evidence: The restored cluster reported available and encrypted with the intended parameter group and 0–2 ACU/300-second pause configuration. The verifier image digest `sha256:b14a93fb59e995fe2be8abbd898f8dffd5ee71ed352c498dfad0fa410973bd2e` had an ECR basic scan reported COMPLETE with no findings; verifier task `7754b7e5237a45cbaf9630f743870f94` exited 0 after checking V1–V13, schema, application permissions and an `agent_runs=0` reference. A reviewed cleanup apply removed only the eight drill resources. See the [restore record](docs/PHASE_5_RESTORE_DRILL.md).
- Limits: This is one largely empty database restore, not populated-data recovery, measured RTO/RPO, verified temporary auto-pause or final-cost evidence. Published images, logs and other retained artifacts were not separately audited for removal. Phase 5 and SQS processing remain incomplete. Career Board/Narrative updates follow the established post-merge process; synchronization is not claimed here.

## Verified cloud milestone — diagnostic SQS delivery, 2026-11-04

- Scope: PR #33 merged the gated SQS producer/consumer and diagnostic receipt; owner-supplied AWS evidence confirms V14 migration, restricted startup, one synthetic event's publication and processing, and duplicate delivery skipped by the consumer. A separate invalid message reached the DLQ after one application rejection and manual receives. See the [SQS smoke record](docs/PHASE_5_SQS_RUNBOOK.md#observed-aws-smoke-2026-11-04).
- Evidence: Producer and both consumer tasks exited 0 for the normal/duplicate path; the invalid-message consumer exited 1 as expected. ECS had no running tasks, and Aurora capacity returned to 0 ACU at two observed minutes. The queues and task definitions remain deployed.
- Limits: A separate `sqs-status` check was not run; the receipt/duplicate outcome is evidenced by task logs. Synthetic history remains. At that diagnostic milestone, three application failures, sustained delivery, real vacancy evaluation and scheduling had not been tested. ECR basic scanning reported 8 HIGH, 4 MEDIUM and 2 LOW PCRE2 package findings; consolidated assessment/remediation was then deferred by the owner until Phase 5 closure. Phase 5 was incomplete at that milestone, and Career Board/Narrative synchronization follows the post-merge process.
- Public-safe CV draft: Verified a bounded AWS SQS outbox path with duplicate-safe diagnostic consumption, DLQ redrive and observed Aurora return to idle after one synthetic run.

## Verified cloud milestone — one SQS rules evaluation, 2026-11-06

- Scope: Owner-supplied task output confirms V15, restricted startup and one Solaris vacancy event evaluated under the synthetic `fictional-demo/v1` profile. The first migration task timed out before SQL; the cause is unconfirmed and the retry applied V15. See the [evaluation smoke record](docs/PHASE_5_SQS_RUNBOOK.md#verified-rules-evaluation-smoke-2026-11-06).
- Evidence: Event `f2f80674-67d8-4ca8-8641-cbc715d54265` persisted evaluation ID 1 for vacancy 34 with `NEEDS_REVIEW` and explicit unknowns. An exact-envelope redelivery reported one duplicate and the same evaluation ID. The runner confirmed its four tasks stopped and observed two post-task 0-ACU writer periods.
- Limits: One vacancy and a synthetic profile do not establish personal suitability or evaluation of all 18 imports. No paid LLM call, schedule, complete batch pipeline or pending-work drainage was verified. At that milestone, the ECR report had 10 HIGH, 4 MEDIUM, 2 LOW and 1 UNDEFINED findings; the owner had deferred consolidated review until Phase 5 closure; the later review and residual finding are recorded in the closure entry below. Career Board/Narrative synchronization follows the post-merge process and is not claimed here.

## Verified cloud milestone — agreed Phase 5 AWS delivery closure, 2026-11-12

- Scope: Owner-supplied evidence records one controlled 2026-11-11 batch exiting 0 and one 2026-11-12 EventBridge Scheduler RunTask invocation at 19:00:49 Europe/Berlin. Both produced DE/AT `PUBLISHED` markers and two received emails; Aurora returned to 0 ACU. The launch DLQ was empty after the reviewed historical PassRole message was deleted and its alarm reset with an explicit reason. See the [Phase 5 runbook](docs/PHASE_5_SQS_RUNBOOK.md#phase-5-aws-delivery-closure-2026-11-12).
- Limits: The stopped-task record for 2026-11-12 was unavailable, so its exit code was not independently checked. The latest ECR basic scan reported one reviewed HIGH residual finding, CVE-2026-82560 (`perl-base` present; `Pod::Text` absent), rather than a clean scan or permanent waiver. Country-specific eligibility, novel-opportunity email selection, exception-cause preservation and next-image reassessment are Phase 6A follow-ups. This does not establish old-Sheet cutover, personal suitability, measured cost or sustained reliability. Career Board/Narrative synchronization follows the post-merge process and is not claimed here.

## Verified milestone — budgeted LinkedIn content enrichment, 2026-11-29

- Scope: [PR #78](https://github.com/AlexS968/job-agent/pull/78) merged as `528a843a8683f32cba7a9c41692422a178f3533b`: optional async Bright Data posting enrichment, durable reservations/reconciliation, owner-confirmed accounting and separately bounded paid approvals, description provenance, protected-page notices and immutable history preservation. Disabled by default.
- Evidence: final focused local Java run passed 34 unit + 26 PostgreSQL integration tests, including application-role budget permissions and recovery boundaries. [PR-head CI run 46251618596](https://github.com/AlexS968/job-agent/actions/runs/46251618596) succeeded. [Sonar PR analysis](https://sonarcloud.io/dashboard?id=AlexS968_job-agent&pullRequest=78) passed with 87.2% new-code coverage, zero new security hotspots and one remaining new issue. Earlier failed attempts and bounded page/infrastructure verification are recorded in the [implementation guide](docs/PHASE_9C_LINKEDIN_ENRICHMENT.md).
- Limits: merged code is not deployed or accepted against the live provider. Production migration/grants/accounting setup, exact release-image/dependency security checks and cloud acceptance remain pending. Country eligibility, LinkedIn feedback and other Phase 9C browsing requirements remain open. These checks do not establish zero vulnerabilities, a guaranteed invoice cap, live account-balance discovery or post-merge main CI status. Existing AI Career Board/Narrative synchronization remains unverified; this local evidence entry does not replace it.
- Public-safe interview material: Implemented bounded asynchronous vacancy-content acquisition with PostgreSQL work claims, conservative spending reservations, explicit uncertain-request recovery and provenance-preserving updates; validated the local integration paths and passed the PR's remote quality gate.

## Verified milestone — LinkedIn work-country evidence, 2026-11-29

- Scope: [PR #79](https://github.com/AlexS968/job-agent/pull/79), merged as `d947d119b0d553353af38c443dac07df5547d5bd`, adds dedicated role-location interpretation, explicit restriction/conflict explanations, source-specific evaluation identities, compatible card provenance and V31 input invalidation. Advertised geography remains separate from personal authorization; historical results and non-LinkedIn semantics are preserved.
- Evidence: [final PR-head CI run 46273042799](https://github.com/AlexS968/job-agent/actions/runs/46273042799) succeeded. [PR Sonar Quality Gate](https://sonarcloud.io/dashboard?id=AlexS968_job-agent&pullRequest=79) passed with 94.3% new-code coverage, zero new security hotspots and one remaining new issue. Focused Java, PostgreSQL, page and presentation evidence and earlier failed attempts are recorded in the [diagnosis guide](docs/PHASE_9C_LINKEDIN_DIAGNOSIS.md); subsequent Sonar correction passed 30 unit + 35 integration tests and the affected SQL regression.
- Limits: no production migration/deployment, evaluation sweep or live geographic acceptance established. LinkedIn feedback is still disabled. Full phase security/image and cloud acceptance remain pending; PR gate success is not a zero-vulnerability claim. Post-merge main CI and AI Career Board/Narrative synchronization are not verified here.
- Public-safe interview material: Added provenance-backed location assessment with source-scoped versioning and transactional input invalidation, preserving historical evaluations while distinguishing source-supported work location from personal authorization.

## Verified milestone — independent owner vacancy decisions, 2026-11-29

- Scope: [PR #80](https://github.com/AlexS968/job-agent/pull/80), merged as `3dc8f768d38b57e2b0f8d351f021f1ce7aa5ad09`, separates owner decisions from automatic suitability, supports source-context decisions without fabricated evaluations, preserves append-only history and explicitly binds new writes to authenticated owner/profile/context. V32 and narrow grants accompany same-tab uncertain-request replay and explicit conflict recovery.
- Evidence: [PR-head CI run 46284210490](https://github.com/AlexS968/job-agent/actions/runs/46284210490) succeeded. [Sonar PR Quality Gate](https://sonarcloud.io/dashboard?id=AlexS968_job-agent&pullRequest=80) passed with zero new issues and zero security hotspots; this is not a claim of measured Python/JavaScript coverage or zero vulnerabilities. Local focused Python/PostgreSQL/permission results, 19 final Node tests and isolated Terraform formatting/validation are recorded in the [page guide](docs/PHASE_6A_PAGE.md), with failed attempts distinguished from successful reruns.
- Limits: no production migration, grants, rollout or authenticated AWS acceptance established. Recovery is limited to the same browser tab/session, legacy ownership requires explicit configuration, and remaining Phase 9C dates/browsing/session/release work stays open. Exact release-image/dependency security, post-merge main CI and AI Career Board/Narrative synchronization are not verified here.
- Public-safe interview material: Implemented source-context optimistic concurrency and owner-scoped append-only decisions, including safe retry after a lost response and explicit stale-context recovery, while preserving least-privilege database access and independent automatic assessments.

## Verified milestone — shared vacancy dates and availability, 2026-11-29

- Scope: [PR #81](https://github.com/AlexS968/job-agent/pull/81) merged as `05557d46f6930a6d04acc795396222348163b121`. Shared date provenance distinguishes publication precision, first storage and alert receipt; V33 observation facts and scoped grants support consistent cards and review contexts across sources. Availability remains evidence-backed without treating expiry or provider flags as confirmed closure.
- Evidence: final [PR-head CI run 46298497518](https://github.com/AlexS968/job-agent/actions/runs/46298497518) succeeded for `70b593d`. Focused local Java/PostgreSQL, Python and Node verification, fixture/helper/import corrections and Sonar-finding corrections are recorded in the implementation handoffs. Sonar metrics and post-merge main CI were not independently inspected in this milestone update.
- Limits: merged code is not a production rollout. V33/grants, phase security and authenticated cloud acceptance remain pending; no live closure detection or historical provider backfill is established. AI Career Board/Narrative synchronization remains unverified.
- Public-safe interview material: Implemented provenance-preserving date normalization and observation aggregation across heterogeneous vacancy sources, with conservative conflict handling, stable discovery timestamps and least-privilege database views.

## Verified milestone — shared vacancy filters and sorting, 2026-11-29

- Scope: [PR #82](https://github.com/AlexS968/job-agent/pull/82) merged as `f476cbc`: independent filters before database pagination/counts, provenance-aware publication sorting, owner/profile separation and exact unresolved-request recovery outside the selected list.
- Evidence: final [PR-head CI run 46315971708](https://github.com/AlexS968/job-agent/actions/runs/46315971708) succeeded for `fd56ac4`; consolidated review closed the stale-list finding and the affected Node run passed 30 tests. All 44 selected Python cases have successful evidence across approved runs; two fixture-isolation failures remain recorded.
- Limits: no production rollout, new live acquisition or phase closure. Sonar metrics, post-merge main CI, shared release security/cloud acceptance and Career Board/Narrative synchronization were not verified in this update.
- Public-safe interview material: Built server-side combined filters and stable date ordering across heterogeneous vacancy sources, preserving uncertain-decision recovery and isolating profile-specific owner history.

## Verified milestone — bounded server-side browser sessions, 2026-11-30

- Scope: [PR #83](https://github.com/AlexS968/job-agent/pull/83), merged as `5319dfb77bd3fc7b69a04e73fc2538460d28032d`, replaces browser-memory bearer access with opaque HttpOnly sessions, a two-hour absolute deadline, server-side OAuth refresh, CSRF checks and revocation/concurrency fencing in DynamoDB.
- Evidence: final [PR-head CI run 46432961269](https://github.com/AlexS968/job-agent/actions/runs/46432961269) succeeded for `ae3dcec`. Consolidated review closed R1–R3; affected browser/app verification passed 47 tests. Subsequent real-SDK fixture correction passed 39 focused cases; wheel-only hash-locked installation/imports and 80 focused tests passed. Earlier failures remain separately recorded.
- Limits: no live Cognito, IAM or browser acceptance, deployment or phase closure. Sonar metrics, post-merge main CI and AI Career Board/Narrative synchronization were not independently verified in this update. Dependency audit findings concern the previously reviewed pins, not the complete managed AWS runtime.
- Public-safe interview material: Implemented bounded server-side browser sessions with conditional refresh/logout transitions, atomic OAuth callback fencing and owner-scoped recovery of uncertain decisions; secured CI dependency installation with verified wheel hashes.

## Verified milestone — bounded stored vacancy reassessment, 2026-11-30

- Scope: [PR #84](https://github.com/AlexS968/job-agent/pull/84), merged as `387ed82`, adds configured private DE/AT selection, bounded process/transaction evaluation, an operator launcher with counted launch intent and confirmed cursor advancement, and a restricted manual ECS task without acquisition credentials.
- Evidence: final [PR-head CI run 46462849488](https://github.com/AlexS968/job-agent/actions/runs/46462849488) succeeded for `4d6cee8`. Consolidated review found no actionable issues. Focused local checks passed 9 unit + 24 integration tests, 14 offline launcher/IAM cases and isolated Terraform validation.
- Limits: no deployment, production reassessment or cloud IAM/timeout acceptance established. Exact artifact security gates and shared release remain pending. Sonar metrics, post-merge main CI and AI Career Board/Narrative synchronization were not independently verified here.
- Public-safe interview material: Implemented bounded, resumable operational reassessment with private-profile validation, idempotent evaluation reuse, uncertain ECS launch reconciliation and conservative progress confirmation.

## Verified milestone — targeted release-image security remediation, 2026-11-30

- Scope: [PR #85](https://github.com/AlexS968/job-agent/pull/85), merged as `81b33f8`, upgrades existing Kerberos and Expat libraries in both Docker stages without changing pinned bases or application behavior.
- Evidence: [PR-head CI run 46484436755](https://github.com/AlexS968/job-agent/actions/runs/46484436755) succeeded. One corrected local image build/scan removed 25 fixable findings with no additions; offline runtime inspection confirmed fixed package versions and non-root Java startup.
- Limits: 29 MEDIUM and 8 LOW no-fix entries remain documented, unsuppressed and unaccepted. No publication/deployment or phase closure established. Local image identity is not a published registry digest; post-merge main CI and Career Board/Narrative synchronization were not verified here.
- Public-safe interview material: Remediated release-container OS vulnerabilities through targeted package updates, exact-artifact scanning and documented residual-risk assessment while preserving immutable base references and non-root execution.

Owner decision, 2026-11-30: temporarily accepted the documented 29 MEDIUM/8 LOW no-fix residuals for local image `sha256:31fc61d7190224ce6a5de7bf5834b61ed7db1f83ced010118139be021721fc04`, with reassessment/remediation due at the end of Phase 10. This supersedes the pending-acceptance status at the PR #85 milestone, not its deployment/registry-verification limits. No general or permanent security waiver.

Cloud evidence, 2026-11-30: exact corrected image publication verified; one migration task exited 0 and applied V30–V33, and four missing narrow-role upgrades passed. Final rollout partially applied and failed on Cognito LITE refresh-rotation availability. Cookie sessions, reassessment and phase closure are not accepted; feedback currently fails closed under the old JWT routes. Preserve this limitation in public claims. Detailed private release checkpoint retained separately.


## Verified milestone — Cognito Lite session deployment recovery, 2026-11-30

- Scope: merged PRs #86 and #87 correct Lite compatibility and the provider's returned zero grace period. PR #87 head CI run 46520908865 succeeded.
- Evidence: a fresh reviewed recovery plan applied with 14 additions, 9 changes and no deletions. Seven private routes use cookie authorization and deny anonymous access; deployed session JavaScript matches source, and anonymous session status is ENDED. Reviewed image/ZIP reused without repeated migrations or grants.
- Limits: authenticated login, refresh, decision saving, logout, cache behavior and production reassessment remain pending. Two diagnostic-script failures and affected successful follow-up are retained. Phase 9C is open; AI Career Board/Narrative synchronization is not verified.
- Public-safe interview material: Recovered a partially applied authentication deployment while retaining a protected access boundary and reusing verified immutable artifacts.


Owner browser observation, 2026-12-01: All current observations displayed stored vacancies, and the owner confirmed persistence of a Needs clarification / salary unknown decision, supported by before/after screenshots. This is a narrow owner-observed acceptance result, not verification of every decision/authentication path, two-hour expiry or Phase 9C closure. Page landing scope, explicit pagination and readability changes are recorded for Phase 10.2 in MASTER_PLAN.md. Board/Narrative synchronization remains unverified.


## Verified milestone — stored-only production reassessment, 2026-12-01

- Scope: executed the merged restricted reassessment launcher for both configured DE/AT profiles without acquisition credentials or external vacancy collection.
- Evidence: one task per profile reached STOPPED/exit 0; each validated summary reports 317 examined and 317 created current evaluations, with no remaining rows. Reader-role aggregates confirm 29 Germany shortlist vacancies (27 LinkedIn, 2 company-board) and 2 Austria shortlist vacancies (LinkedIn). Existing history/owner decisions were retained by the evaluation path.
- Limits: 317 rows include one synthetic record; current shortlist results do not prove personal work authorization or current vacancy availability. Provider/session acceptance and Phase 9C closure remain pending; post-run Aurora zero ACU and Career Board/Narrative synchronization were not verified.
- Public-safe interview material: Executed bounded, resumable reassessment against retained source evidence, reconciled task completion with current database identities and demonstrated country-specific LinkedIn recommendations without acquiring historical postings.


## Verified milestone — one real LinkedIn description acquisition, 2026-12-01

- Scope: connected the owner-supplied provider secret and exercised the existing enrichment path with exactly one free-only allocated input, without historical acquisition or a new image build.
- Evidence: the scheduled task stopped with exit 0; summary reports 1 submitted/1 acquired, 5 HTTP calls and no provider failures. Database evidence confirms one APPLIED batch/result, a complete stored 1,903-character provider description and matching current DE/AT evaluation fingerprints.
- Limits: actual provider billing/remaining allowance has not been reconciled; the one-record hold remains. Earlier intake exited 1 for unsupported links while persisting recognized cards. Salary present in text is not normalized by the current evaluator; relative dates and availability remain uncertain. Authenticated post-acquisition display and remaining session checks, Phase 9C closure, zero-ACU follow-up and Career Board/Narrative synchronization are unverified.
- Public-safe interview material: Verified a real asynchronous provider acquisition through durable budget reservation, provenance-preserving content storage and versioned assessment refresh, with a bounded free-only trial and honest accounting limits.


Accounting evidence update, 2026-12-01: the owner confirmed free credits decreased from 5,000 to 4,999 after the single acquired record. The DB-only import reconciled its exact completed snapshot, and a reader-role SELECT confirmed remaining 4,999 with temporary reservations zero. No additional provider request or paid allowance was installed. This closes the trial's accounting gap; other recorded acceptance limits and unverified Board/Narrative synchronization remain.


Closeout evidence update, 2026-12-01: an owner-authorized working free-only checkpoint replaced the one-record trial allocation; confirmed balance is 4,999, held records zero, with the existing two-credit margin and a December 30 manual-review cutoff. New-only weekday operation is configured; automatic monthly renewal and push notifications remain tracked bugs for Phase 10.2. Browser observations verified reload retention, unchanged absolute deadline on reload, logout/denial and successful re-login. Live forced OAuth refresh and the requested independent Claude Code audit remain pending, so Phase 9C closure is not claimed. No new code deployment, scan or broad suite was run; Board/Narrative synchronization remains unverified.


Live authentication evidence, 2026-12-01: the owner's Chrome console screenshot confirms real refresh HTTP 200, session ACTIVE and unchanged absolute expiry. This completes the previously pending live refresh item alongside observed reload retention, logout/denial and re-login. No two-hour elapsed wait was claimed. Separate authenticated vacancy-list HTTP 502 failures remain open as BUG-007 for the independent Phase 9 audit. This is not whole-Phase-9 closure or a claim that list loading is fixed; Board/Narrative synchronization remains unverified.


Documentation-only transfer preparation, 2026-12-01: prepared docs/PROJECT_HANDOVER.md as a single entry point for the agreed Architect/Implementation/Reviewer transition. It links authoritative requirements and records verified release facts, open bugs, current free-budget limits, the unverified 9A acceptance chain and the pending whole-Phase-9 audit. This is not a new software capability, completed role migration, published handover or official Phase 9 closure. No external Board/Narrative synchronization occurred.


Documentation-only workflow preparation, 2026-12-01: prepared docs/MULTI_AI_WORKFLOW.md, aligned shared AGENTS.md and added role-specific CLAUDE.md for the owner-agreed Architect/Implementation/Reviewer arrangement. Shared approvals, privacy, Git ownership and phase security gates remain in force. Files are local and uncommitted; no role environments, independent audit, Phase 9 closure, deployment or external career synchronization are established by this change. Preparation checks passed: 34 local link references (19 unique targets), English-only entry files, retained shared Git/privacy/quota/security guardrails and consistent review/activation boundaries; git diff --check passed. No test suite, build, scan or cloud/provider operation was run.
