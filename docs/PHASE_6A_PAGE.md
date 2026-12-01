# Phase 6A: protected vacancy page and source yield

Phase 6 closed on 2026-11-15 under the owner-agreed acceptance criterion. The replacement image passed a controlled Aurora startup and safe already-completed-slot check; the earlier combined publication was verified separately. This check did not publish a new email or verify an ordinary scheduled invocation on the replacement image. The [operations record](PHASE_5_TASK.md#phase-6d-image-and-startup-review-local-2026-11-15) has the digest, task and scanner evidence. The numeric Cognito MFA prompt described below remains unresolved.

Phase 6A.1 is deployed: the owner signed in, loaded the protected DE/AT page and opened an original posting link. The first vacancy request failed and a later request succeeded; its cause is unknown. This is observed behavior, not evidence that Aurora wake-up caused the failure. The shell and OAuth configuration are public assets; vacancy data requires an API Gateway JWT access token and membership in the `job-agent-owner` Cognito group. Cognito Lite uses its classic hosted UI, a password and required TOTP. The browser uses authorization code with PKCE, keeps its access token only in memory and does not log or store profile JSON. The API also checks owner-group claims. No signup route is provided.

**MFA prompt limitation (Phase 6D review):** the deployed Lite pool requires TOTP, and [Cognito's classic hosted UI manages its MFA prompt](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-mfa-totp.html). The owner reported “Please enter the code from 592970.” [Cognito's verification API](https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_VerifySoftwareToken.html) accepts a friendly device name, but read-only pool metadata cannot establish whether that number is a saved name or text supplied by the hosted UI. Device tracking is disabled, so `AdminListDevices` returns a configuration error rather than TOTP-label metadata. No safe Terraform or page-text correction is established. The owner can compare the prompt with the authenticator entry and contact AWS support for clarification while keeping the working TOTP factor; do not reset or delete it without a separately reviewed recovery path.

The page switches between `alex-de` and `alex-at` and reads current `rules-v1` evaluations. It shows suitable and needs-review preferred/reserve roles, an employer name, original HTTPS posting link, explicit reason codes and unknown conditions. It excludes synthetic source namespaces, stale source snapshots and unmatched roles, matching the existing report shortlist's trusted-source boundary. Only the newest registered version per profile is shown; if its sweep is incomplete, older-version rows are not mixed in. A profile without evaluated vacancies shows an empty list. This is a stored-evidence view, **not** a fresh evaluation, a country-permission confirmation, a new source of truth or a claim of personal suitability. Pages are capped at 20 rows, offset at 1,000 and JSON at 64 KB. Larger result sets require a later reviewed pagination design.

The existing Aurora PostgreSQL 17.11 Serverless v2 writer in us-east-1 supports the deployed Data API. [A Data API read can resume a paused writer](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html), so browsing can incur Aurora compute and the page does not promise a zero-cost read. The Lambda has no VPC attachment, NAT or database socket and has `ExecuteStatement` on this cluster plus `GetSecretValue` on one dedicated reader secret. The reader role has column-level SELECT grants, no writes or raw payload access. The existing app/migration roles and batch schedule remain; the result email is combined.

## Historical Phase 6A.1 deployment sequence

1. **Observed partial state, not a fresh deployment:** Data API is enabled. The first local attempt failed before mutation because older boto3 could not resolve `aws login`. The second attempt created `job_agent_page_reader` and granted CONNECT/schema USAGE, then stopped at its first table grant because the migrator secret contained only `password`; Data API requires `username` too. Metadata-only checks found no reader-secret resource and no `source_items` SELECT grant. Do **not** run the previous script again. The reviewed recovery script first checks account, cluster, reader-secret absence, migrator-secret shape, table ownership and the reader's effective privileges. It accepts an absent role or a role with only a subset of its exact planned grants. Unexpected roles, privileges, account/cluster or secret state stop before mutation.
2. On the published, reviewed revision, establish the `job-agent` AWS CLI login session and privately set `PAGE_EXPECTED_ACCOUNT_ID` to the approved 12-digit account ID. Set `PAGE_CLUSTER_ARN`, `PAGE_ADMIN_SECRET_ARN` and `PAGE_MIGRATOR_SECRET_ARN` from the corresponding `database_cluster_arn`, `managed_master_secret_arn` and `migration_role_secret_arn` Terraform outputs (ARNs only). Then run exactly `python3 infra/page/prepare_reader.py` from the repository root. Its [AWS CLI `export-credentials` process bridge](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) captures temporary credentials in memory for older boto3; never run or paste that export command directly in a terminal or log. It rejects credentials with under five minutes remaining. The script creates no credential file and writes no database password to a file, shell argument, Terraform state or output; the AWS CLI can maintain its own normal login cache.
3. **Review these exact mutations before step 2:** one new `AWSCURRENT` version of the existing migrator secret adds `username: job_agent_migrator`, preserving its existing `password` and all other fields. The ECS `password` reference remains valid. The script verifies that Data API then authenticates as the table-owning migrator. In the observed partial state it generates a new password in memory and rotates `job_agent_page_reader` because the earlier password was never saved; a fresh state would create that role instead. The administrator grants CONNECT/schema USAGE and the migrator grants only the page query's required SELECT columns. After a metadata-only privilege check, the script creates the separate reader secret. The role and secret operations are not atomic across services. Review permissions for STS caller identity, RDS cluster metadata, Data API `ExecuteStatement` on this cluster, `GetSecretValue`/`PutSecretValue` on the migrator secret, `GetSecretValue` on the managed-admin secret and `DescribeSecret`/`CreateSecret` for the reader secret; there is no broad secret or cluster access in the page Lambda.
4. After the script reports success, verify **metadata only**: compare `aws --profile job-agent --region us-east-1 sts get-caller-identity --query Account --output text` with the approved account; inspect `aws --profile job-agent --region us-east-1 secretsmanager describe-secret --secret-id "$PAGE_MIGRATOR_SECRET_ARN" --query VersionIdsToStages` for the new `AWSCURRENT` and retained prior version; and inspect `aws --profile job-agent --region us-east-1 secretsmanager describe-secret --secret-id job-agent-p5a-page-reader --query '{ARN:ARN,VersionIdsToStages:VersionIdsToStages,DeletedDate:DeletedDate}'`. Use an admin-secret Data API **read-only privilege query** such as `SELECT has_column_privilege('job_agent_page_reader','public.source_items','id','SELECT'), has_column_privilege('job_agent_page_reader','public.source_items','raw_payload','SELECT'), has_table_privilege('job_agent_page_reader','public.vacancies','DELETE')` and require true/false/false. Do not call `GetSecretValue` to display either secret, print SQL results containing vacancy data, or paste credentials into reports.
5. A failed or interrupted run requires metadata review before retry. If only the migrator version changed, the repaired script recognizes its correct `username` and does not create another version. If the reader secret is absent and role privileges are an exact subset of planned grants, a reviewed rerun rotates the unsaved reader password again and resumes grants. If the reader secret exists or privileges are unexpected, the script refuses a rerun; investigate manually rather than deleting, overwriting or rotating it. A lost secret-creation acknowledgement is ambiguous. If the migrator secret version update itself is uncertain, compare version stages and stop on any other secret change. Do not roll back the migrator secret by blindly restoring `AWSPREVIOUS`: preserve its password and verify both ECS and Data API consumers before any reviewed reversal.
6. In ignored local tfvars, set `enable_vacancy_page=true`, keep `enable_data_api=true`, add a unique `page_auth_domain_prefix` and the new reader secret **ARN** as `page_reader_secret_arn`; never put secret values or private profiles in Terraform. Review a fresh plan for Cognito Lite/TOTP, owner group, API Gateway JWT route, Lambda, its scoped IAM/logging and the existing cluster. Confirm no unrelated batch or DB changes. Apply only after review.
7. Privately create one Cognito user, enroll required TOTP and assign the user to `job-agent-owner`. Open `terraform -chdir=infra/terraform output -raw vacancy_page_url`; verify unauthenticated `/vacancies` is denied, a signed-in non-owner is denied, and the owner sees separate DE/AT pages, pagination, an empty state and only HTTPS links. The owner verified sign-in and a successful protected vacancy read; the first failed read remains undiagnosed. Other checks in this historical procedure must not be inferred from that observation.

To stop data access without deleting the protected user pool, set `page_access_enabled=false` and review/apply a fresh plan that removes only the protected API route. This does not stop an in-flight read, delete the reader role/secret or disable Data API. Full cleanup requires a separate reviewed plan and explicit handling of Cognito deletion protection, the reader credential and the HTTP endpoint; never use broad destroy against the foundation. Lambda/API Gateway/Data API calls, Cognito active users, logs, Secrets Manager and Aurora wake time are potential cost drivers, not a measured bill or hard cap.

## Phase 6A.2 deployed country view and yield diagnostics

V18 adds a `country-v1` interpretation to each stored evaluation. Only a dedicated Greenhouse or Lever posting-location field matching the normalized current source snapshot can confirm DE or AT: explicit country names, Berlin for DE and Vienna/Wien for AT are recognized. Generic remote/EU wording and a 12-week work-abroad allowance remain unknown. This is evidence of a posting location, **not** independently verified legal work authorization. Historical rows default to UNKNOWN; the next normal evaluation sweep refreshes them in its existing per-vacancy transaction. Page and report shortlists both require `CONFIRMED`; unknown and excluded rows remain in stored evaluations and diagnostics. No historical result is deleted. A source snapshot change makes an older evaluation ineligible for the current view. The current page query cannot independently recompute a normalized-content revision if that content changes without a new source snapshot; a full sweep is required after such a change.

The protected `/yield` route shows each active verified source for both current DE/AT profile versions. Observed is distinct listing IDs across all stored source observations; stored is distinct linked vacancy IDs, including cross-source links. Evaluated, shortlisted, excluded and unknown-condition counts are attributed only to the current evaluation's actual source-item namespace, not every source linked to that vacancy. Shortlisted means role-relevant SUITABLE/NEEDS_REVIEW with confirmed country location. Excluded, unmatched-role, country-unknown and unevaluated counts are shown separately, with exclusion reason and unknown-condition counts. Loss categories may overlap and must not be added. Stored-vacancy counts can overlap between sources; one vacancy can also be evaluated for both profiles. The cross-source overlap count identifies linked vacancies shared by active sources. The window is all stored history as of each read, not the complete platform or a country-wide job market. These counts cannot explain why the owner did not apply before feedback exists. Both `/vacancies` and `/yield` require JWT authorization and the owner group; responses are capped and paginated. The selected country is visually marked. A failed vacancy read offers a manual bounded retry; its message does not infer a cause.

**Historical deployment procedure:** apply V18 with the reviewed migrator task. With the existing `job-agent` login, set `PAGE_EXPECTED_ACCOUNT_ID`, `PAGE_CLUSTER_ARN` and `PAGE_MIGRATOR_SECRET_ARN` from the approved account and Terraform outputs as in the historical sequence. Run `python3 infra/page/upgrade_reader.py` once: it checks account, cluster, existing reader secret and exact old/partial grants, then adds only source identity, V18 interpretation and active-registry SELECT columns. It changes no password or secret version; on interruption, inspect metadata and rerun only after confirming the state is still an allowed subset. Verify column privileges with metadata-only Data API queries; `source_items.raw_payload` and write privileges must remain denied. Review a fresh Terraform plan for the protected JWT `/yield` route and updated page Lambda code. On 2026-11-15, the protected page loaded one Germany vacancy and no Austria recommendations; the first read failed and a manual retry succeeded, with no established cause. This observation does not independently verify every yield count, eligible example, authorization denial or pagination path.

## Phase 6A.3 deployed combined result email

V19 retains V17's historical DE/AT rows and SNS identities. It adds one result-publication slot per Berlin date and per-profile item identities for that publication. A scheduled run still imports and consumes the queue once, then sweeps the stored vacancies independently for DE and AT under `rules-v1`. Only current, trusted-source, role-relevant evaluations with confirmed country evidence enter notification selection. The protected page continues showing the full current shortlist. The combined email has one short subject with the Berlin date and distinct new-vacancy count, separate DE/AT counts for new and newly relevant vacancies, and the reviewed protected HTTPS page URL; it sends even when all counts are zero. Error and launch-failure alerts remain separate.

For each profile, the stable notification identity is `(profile_id, vacancy_id)` in a **successfully published** combined result. Once reported, a routine source revision, profile-version change or country-policy change does not make that vacancy new again. V19 still stores the current revision, profile version/hash and evaluation/country policy as provenance. On the first result for a profile without V17 history, current eligible vacancies form its initial new set. On later runs, a vacancy first eligible for that profile is **new** only when its earliest stored source observation was created after the last successfully published combined result; if it was already stored, it is labeled **newly relevant**, including after an eligibility, profile or policy change. This distinguishes discovery from a later match but cannot establish when a job first appeared on the external platform. A vacancy newly stored and eligible for both profiles counts once in the subject and once in each country section. Unpublished PREPARED/PUBLISHING/UNCERTAIN rows do not establish a delivered notification. V17 emails lack complete per-item identities: on the first combined publication, current candidates for any profile with a historical PUBLISHED email become a conservative baseline rather than being called new. This can omit genuinely new items that arose since the old email; the email says so and points to the full page. V17 rows are never replayed or deleted.

Preparation of the body and item identities commits together before SNS. PUBLISHING commits before the single SNS call outside the transaction; a confirmed message ID moves the combined row to PUBLISHED. An ambiguous SNS outcome becomes UNCERTAIN; a crash or failed database acknowledgement can leave PUBLISHING. All unresolved states block automatic publication on later dates until reviewed recovery, and a completed Berlin-date slot never republishes. Even PREPARED is blocked for review because automatic recovery is intentionally absent. SNS acceptance is not inbox delivery. The 24-minute cooperative deadline remains inside the 25-minute watchdog; a blocking operation may outlast the cooperative deadline. No automatic resend is provided for uncertain publication.

**Historical deployment and acceptance procedure:** publish one immutable Java image containing both 6A.2 and 6A.3, scan it and retain its digest. Apply V18 then V19 using the dedicated migrator task; require a zero exit and restricted app validation. Complete the reviewed 6A.2 reader-grant upgrade and protected page route, then review a fresh Terraform plan that passes the existing page's HTTPS URL into the scheduled task. Keep the enabled schedule under explicit owner control during rollout; check the next slot and any unresolved V17 state before authorizing execution. Run one separately reviewed controlled task with `python3 infra/batch/run_pipeline.py --scheduled-report`. The runner requires exit 0 and one `Scheduled result: date=..., status=PUBLISHED, ...` log marker; it does not accept historical per-profile markers. Inspect one V19 PUBLISHED row and matching per-profile item rows, confirm the **single** received result email with DE/AT counts and links, and verify alert separation, stopped tasks and return to 0 ACU. A later zero-new run must still publish one email. A missing marker or email requires review, not an automatic resend.

**Observed 2026-11-15 controlled run:** the scheduled batch task exited 0 and logged one PUBLISHED combined result with all four new-opportunity counters at zero. One combined email arrived, and Aurora showed two post-task 0-ACU metric periods. This does not verify the normal Tuesday/Thursday scheduled invocation or Phase 6B feedback.

**Rollback limit:** before a V19 publication, the reviewed prior image can be restored only after checking the V17/V19 state and task definition. Once the combined email has published, an old two-email image cannot be safely restarted without duplicate-notification review; pause the schedule and investigate instead. V19 history and historical SNS identities must not be rolled back or erased. Local startup and non-scheduled batch modes do not require a deployed page URL; scheduled mode rejects a missing or unsafe URL before reserving a date slot. Phase 6B feedback is described below. The old Google Sheet remains the old pipeline master until verified cutover.

## Phase 6B deployed owner feedback

On 2026-11-15, an unauthenticated feedback POST returned 401 and the owner reported that one Germany decision with a fixed reason remained visible. No Austria write was exercised because no Austria vacancy was available. This is bounded AWS evidence, not verification of every feedback path.

V20 adds append-only `review_feedback`. Each row stores a unique request UUID, stable vacancy ID, displayed evaluation ID, DE/AT profile ID and version, source revision, owner decision/reason and recording time. An owner can choose `INTERESTED` without a reason; `NOT_INTERESTED` requires one of `ROLE_MISMATCH`, `SENIORITY`, `LOCATION_OR_WORK_COUNTRY`, `REMOTE_POLICY`, `SALARY`, `TECH_STACK`, `COMPANY_OR_BUSINESS_MODEL`, `OTHER`; `NEED_MORE_INFO` requires one of `WORK_COUNTRY_UNCONFIRMED`, `SALARY_UNKNOWN`, `REMOTE_POLICY_UNKNOWN`, `ROLE_DETAILS_UNKNOWN`, `OTHER`. No comments are stored. A reason is the owner's judgment, not confirmed source evidence, and does not change criteria or the agent's evaluation. Later choices append rows; the latest choice for a vacancy/profile appears beside the current evaluation, marked when it refers to an earlier evaluation. The original HTTPS source link and evaluation evidence remain visible.

The existing JWT plus owner-group check guards both routes. A separate `POST /feedback` Lambda has a dedicated secret and database role: narrowly scoped current-evaluation SELECT, feedback INSERT/SELECT and identity-sequence USAGE; no table UPDATE/DELETE or raw source-payload SELECT. The page Lambda retains its read-only secret and receives only feedback projection columns. The server checks exact JSON fields, decision/reason combinations, UUID, profile, IDs, version and revision. Its parameterized `INSERT ... SELECT` accepts only a currently displayed, trusted-source, country-confirmed evaluation for that profile/version; a stale or forged combination inserts nothing. A repeated UUID with identical fields returns the existing row, while reuse for a different decision fails. After an uncertain HTTP result, retry the same selection/request UUID; the browser keeps it only in memory, never local storage. A reload with no confirmed response requires checking the latest card state before a new decision. No database secret, access token or private vacancy text is logged.

**Historical staged deployment procedure:** first apply V20 with the dedicated migrator and verify its successful Flyway history. With the existing reviewed AWS login, set `PAGE_EXPECTED_ACCOUNT_ID`, `PAGE_CLUSTER_ARN`, `PAGE_ADMIN_SECRET_ARN` and `PAGE_MIGRATOR_SECRET_ARN` privately as in the page bootstrap procedure. Run `python3 infra/page/prepare_feedback.py` once. It checks account, cluster, Data API, V20 table ownership, existing reader grants, and absence of the writer role/secret before mutation; then grants the reader's feedback projection, creates the separate SCRAM writer role with scoped grants, and creates its generated credential in Secrets Manager. It does not print credentials or put them in Terraform state. A partial role, existing secret or uncertain secret creation stops automatic reruns: inspect role grants and secret metadata before a separately reviewed recovery. Confirm the reader has only feedback SELECT columns and no writes, the writer has no UPDATE/DELETE or raw-payload SELECT, and the secret exists using metadata-only checks; never print secret values.

Set `enable_vacancy_feedback=true` and `page_feedback_secret_arn` (ARN only) in ignored local tfvars. Review a fresh Terraform plan for one scoped writer Lambda/role/log group and JWT-protected `POST /feedback`, plus the page Lambda code/configuration update; reject unintended database, schedule or email changes. After apply, verify unauthenticated/non-owner POST denial, invalid reason and forged evaluation rejection, one DE and one AT decision, idempotent retry, retained history, latest-card display after reload and safe failure on an unavailable database. These are AWS acceptance checks, not local verification claims. Roll back access by reviewing a fresh plan with `enable_vacancy_feedback=false`, which removes the write route/function but preserves V20 history, the writer secret/role and reader feedback SELECT grant for separate reviewed cleanup. Do not use a broad destroy or erase decisions. The old Google Sheet remains the old pipeline master until verified cutover.

## Phase 6C deployed shortlist-quality explanation

On 2026-11-15, the owner applied the reviewed Terraform plan: one `/quality` route was added, two Lambda functions were updated and nothing was destroyed. Unauthenticated `GET /quality` returned 401. After sign-in, Germany showed 22 distinct stored vacancies, one role-relevant and one shortlisted; Austria showed 22, one and zero. The Germany view retained the owner's need-more-info/salary-unknown decision. Each view showed only its selected country's source diagnostics. These are observed results for the stored sample, not counts of an entire job platform or country. Non-owner access, every example link and the ordinary Tuesday/Thursday scheduled run were not verified by these checks.

The owner-protected `/quality` read uses the selected DE or AT profile, current `rules-v1`/`country-v1` evaluations, active verified sources and the latest decision per vacancy/profile. It counts distinct stored vacancy IDs once across sources. Its mutually exclusive stages are unevaluated, unmatched role, excluded, country unconfirmed, shortlisted and other; role-relevant and shortlist totals are shown separately. Explicit exclusion reasons are counted across every current `EXCLUDED` evaluation, including those in the unmatched-role stage. Unknown conditions are separate. These evidence counts may overlap and are never added to the funnel. At most three HTTPS posting examples per stage are shown from current evaluations. All stored observations from currently active verified sources form the window, as of the database read. This is not a platform-wide vacancy count; one vacancy can appear under multiple sources or both profiles.

Latest owner choices and fixed reasons are counted over distinct stored vacancies for the selected profile, independently of agent decisions. Missing feedback is not an application outcome; applications are not tracked. The page displays the feedback denominator and warns when fewer than ten vacancies have decisions. The version check inspects the two latest registered profile versions and their criteria hashes, current source `input_version` counts, and evaluations on the same vacancy, source item, revision, `rules-v1` and `country-v1` policy. Multiple evaluation variants for either version are excluded as ambiguous. It reports both version-cohort sizes, matched vacancies and those with a latest owner decision tied to each evaluation. If there is no prior version, unchanged criteria, fewer than ten matched vacancies, fewer than ten paired decisions, or more than 1,000 stored vacancies in the bounded comparison sample, it reports that specific limit rather than a trend. Otherwise it reports only descriptive counts of `INTERESTED` decisions on the paired cohort, never a causal improvement. Different source-processing versions are shown as sample composition, not compared as equivalent cohorts; extraction-version effects are not isolated. Historical evaluations and feedback are preserved. The page reader uses its existing column-level SELECT grants; no additional grants are needed. The API remains JWT- and owner-group-protected, with a 64 KB response bound. Source-level `/yield` is filtered to the selected profile. No batch, email or feedback-write behavior changes.

**Historical deployment and acceptance procedure:** review a fresh Terraform plan for only the protected JWT `GET /quality` route and page Lambda assets; no reader grant, migration, schedule or email change was expected. Apply the reviewed plan, then sign in as the owner and compare DE and AT explanations with read-only stored counts. Check the source overlap, latest feedback denominator/reasons, HTTPS examples, missing-feedback wording, pagination of source rows, and unauthorized/non-owner denial. Confirm the two country views do not leak into each other and that feedback writes and the scheduled batch remain unchanged. The observations above cover only some of these checks. Roll back page access through a reviewed route/Lambda plan if needed; no database history was changed by this increment.

## Automatic read recovery

**F1 local correction (pending review and deployment):** `/vacancies` keeps the
64,000-byte limit on its actual serialized JSON body. If a requested page would
exceed it, the handler may first shorten description excerpts to 600 characters,
then remove trailing cards until the body fits. Other card fields remain intact;
`nextOffset` advances by exactly the returned count. The existing 1–20 request
limit and 0–1,000 offset limit remain. A single card or response metadata that
cannot fit returns HTTP 413 with `VACANCY_CARD_TOO_LARGE` or
`VACANCY_METADATA_TOO_LARGE`; the browser stops automatic recovery for this
deterministic error. Other transient reads retain their bounded retry behavior.
An oversized single card can prevent paging beyond its position; owner disposition
of this limitation is pending, not accepted.
The confirmed defect does not establish the cause of the earlier production 502;
authenticated acceptance after a separately approved release is still required.

Prepared locally. All six protected read views share a 60-second loading budget per read, including time queued behind another section. Each request has a 25-second limit covering response consumption. Only one read attempt runs at a time across sections. Transient HTTP and transport failures retry with a two-second pause. Authentication, authorization, invalid filter responses and explicit permanent database errors stop recovery. Feedback writes retain their existing manual confirmation and retry behavior.

Only a Data API `DatabaseResumingException` produces `DATABASE_RESUMING` and the text “The database is waking up…”. Other transient failures use general loading text. Logs contain safe error categories. A visible live status and reduced-motion-aware spinner remain during loading. Exhaustion exposes the view's error and Retry button. Navigation, profile/filter changes and sign-out abort obsolete reads and waits. Results carry a generation check before JSON reaches a view.

After focused checks and CI, review one fresh Terraform plan/apply for the page package and static read-recovery asset route. Keep Aurora auto-pause enabled. In one authenticated AWS smoke session, first confirm the writer is paused using the established capacity observation procedure. Open the signed-in vacancy view and observe data appearing without a second click. Exercise navigation to LinkedIn, diagnostics, quality, Source Report and Market Analysis. Record elapsed time and whether the API actually reported database resume. Confirm filter changes and sign-out cancel loading. A general transient error alone cannot establish an Aurora-resume cause. Roll back by restoring the previous page package and removing the new static route through a fresh reviewed plan. No Docker build or schema migration is required.

## Vacancy presentation and evaluation identity correction

Prepared locally for review; focused tests and AWS acceptance are pending. This does not reopen the historical Phase 6 closure. The page now has one source/status-filtered list for LinkedIn alerts, Himalayas and verified company boards. The default lists refreshed Java/backend candidates and unclear candidate roles, not country recommendations. Other scopes are country-confirmed shortlist, all current observations, excluded, and without a current assessment. Count and pagination use the same filtered distinct vacancy identities. Expired Himalayas projections are omitted; unrefreshed observations are accessible under All/Without a current assessment, without implying active recommendations. Existing board diagnostics retain their explicitly labeled board sample; Source Report supplies all-channel coverage.

The old LinkedIn query compared `vacancy_revision` with `content_digest`. Those are different contracts. V29 adds a narrow `vacancy_evaluation_inputs` read projection. Java's unchanged `RuleEvaluationPolicy.revision()` is its only fingerprint producer. The hash includes source item ID, title, location, description, content digest (or raw input when absent), and original URL. Evaluation or an explicit refresh writes the projection while holding the existing vacancy lock. Trigger invalidation on changed vacancy inputs, changed source payload/URL/digest, and source-link mutations prevents a stale fingerprint from remaining current across ingestion, retries or concurrent work. Normal replays do not enqueue refresh work. Historical evaluations are preserved.

Every current-result query now requires the exact persisted fingerprint/source item plus the registered profile version/hash, `rules-v2` and `country-v1`. Historical version comparisons still require like-for-like stored inputs; they do not become evidence of improvement. No Python hash reconstruction or latest-historical assessment fallback is used. A missing projection means **input refresh required**; a nonmatching historical result means **stale**; no result for the selected profile means **not evaluated**. Missing per-vacancy failure history is unavailable evidence, not proof of failure or a queued task. Until refresh, the default candidate list conservatively omits unrefreshed records; the All/Unassessed scopes explain them. A missing refreshed URL is shown explicitly rather than invented.

Cards distinguish the application's assessment from the owner's recorded judgment. They show attribution, supported role relevance, unresolved facts with the responsible actor (Job Agent, owner or employer), and a next action. Advertised employer and geography remain source claims. Existing feedback history remains visible even if its assessment is stale; the existing write boundary still requires a current country-confirmed shortlist identity. Source links and safe Himalayas application links remain distinct. The page never converts an alert's Remote Europe label into country permission.

LinkedIn parsing additionally recognizes `Deutschland (Remote)`, `Österreich (Remote)` and explicit European remote wording. Conflicting country strings, limited work-abroad statements and Belgium hybrid wording stay unknown. Existing cards need an explicitly selected geography repair; routine replay skips completed messages. Geography repair changes only the advertised location/direction projection, retains original source evidence and vacancy/evaluation history, and never queues or applies Gmail actions.

### Reviewed release and bounded refresh

Historical V29/Gmail-access procedure. For the current shared V30–V33/session
release and **stored-only** operations, use [Step 6](#phase-9c-step-6-stored-evidence-repair-and-shared-release).
The Gmail-backed geography repair below is not permitted under that boundary.

1. After focused verification, review and PR CI, build/publish **one immutable Java image**, scan that exact digest and review findings. No image build, publication, AWS call, refresh or repair has occurred in this local task.
2. Apply V29 using the dedicated migration role **before** switching runtime tasks or the page package. The current Terraform digest controls both migration and runtime definitions; to preserve this order, use a reviewed intermediate plan restricted to registration of the new migrator task definition if no reviewed new-image migrator definition already exists. It must not switch the scheduled runtime. Run that migrator once, stop on nonzero exit and validate history through V29. Never repeat bootstrap or reset history. Refresh the final plan afterward because state changed. This registration-only dependency is the sole possible extra Terraform apply, not an extra image build.
3. Review the column-only permission update below against the existing reader. It adds SELECT only on `vacancy_evaluation_inputs(vacancy_id, source_item_id, input_fingerprint, original_url, application_url, expires_at)`. It does not grant raw source payloads, descriptions, private profiles, feedback writes or other tables. Existing feedback SELECT columns are preserved. The upgrade probes both profiles using the existing reader before page rollout.

   ```sh
   python3 infra/page/upgrade_reader.py --evaluation-inputs
   ```

   Supply the already documented private `PAGE_EXPECTED_ACCOUNT_ID`, `PAGE_CLUSTER_ARN`, `PAGE_MIGRATOR_SECRET_ARN` and `PAGE_READER_SECRET_ARN` environment configuration; never pass secret values. This is an owner-reviewed database permission mutation, not a local verification step.

   Before switching the page/feedback Lambda, also upgrade the **existing** feedback writer. Its parameterized `INSERT ... SELECT` in `INSERT_FEEDBACK_SQL` checks the current profile/source and fingerprint, including expiry. It needs exactly the following additional permission, with no URLs, `refreshed_at`, table-wide SELECT or projection writes:

   ```sql
   GRANT SELECT (vacancy_id, source_item_id, input_fingerprint, expires_at)
   ON public.vacancy_evaluation_inputs TO job_agent_feedback_writer;
   ```

   Privately set `PAGE_FEEDBACK_WRITER_SECRET_ARN` to the existing dedicated writer secret ARN, keeping the reviewed account/cluster/migrator configuration above, and run the explicit metadata-checked upgrade:

   ```sh
   python3 infra/page/prepare_feedback.py --evaluation-inputs
   ```

   The upgrade requires V29 (or a later schema) and migrator ownership, verifies the exact existing role privileges, adds only these four SELECT columns, then verifies the complete grant set and performs a zero-row projection read authenticated as the writer. It rejects unexpected SELECT, table-wide access, role memberships, extra INSERT/UPDATE/DELETE privileges or sequence permissions. It neither reads secret values nor creates/rotates roles, passwords or secrets; a completed upgrade can be replayed without another grant. Grant/probe failure stops rollout for inspection; after review the same command can finish an incomplete upgrade. Fresh installations use the existing no-argument bootstrap only when the writer role and secret are absent; that path now requires V29 and includes/verifies the same four-column grant before creating the secret. Never rerun fresh bootstrap for the deployed writer. No production grant or probe was executed locally.
4. Separately approve one database-only refresh using the reviewed image and existing bounded task runner. Start with these application arguments, retaining the cloud-app profile, private network/TLS settings and watchdog:

   ```text
   --mode=evaluation-input-refresh --after-id=0 --limit=100
   ```

   Each invocation examines at most 100 vacancies here (hard maximum 500), commits each locked row independently, and prints `examined`, `refreshed`, `unavailable`, `last_vacancy_id`, `more_available`. Continue only with reviewed cursor/counts if more remain. It performs no import, evaluation, Gmail, outbox or notification work. Missing provenance is counted unavailable. Interrupted refresh can safely restart from the last reviewed cursor or repeat a chunk: it changes only derived projection rows. This is a bounded number of ECS starts/Aurora wakes, **not** an unbounded full-database refresh. Actual counts are unknown until owner execution.
5. If selected old LinkedIn cards need geography correction, obtain separate approval for a private sample in `JOBAGENT_LINKEDIN_REPAIR_IDS` (1–5 message IDs, at most 100 cards total) and run:

   ```text
   --mode=linkedin-geography-repair
   ```

   The existing Gmail credential/read scope is required, with HTTP outside transactions. Original email timestamp and identical job-ID set are checked under the message lock. Evidence mismatch remains review-required; no new cards are imported. Counts are `selected`, `completed`, `reviewRequired`, `skipped`, `repairedCards`; in this mode completed describes projection repair, **not** a changed mailbox/message outcome. Repeating the same approved sample has no event or notification effect. Original message status/review evidence is retained. No production sample is selected here.
6. Publish the reviewed final Terraform plan/apply for the new runtime digest and page package; verify it preserves the weekday schedule, disabled outgoing email and existing database protections. No HCL change is needed for this package. The ordinary existing DE/AT sweeps evaluate current inputs; fingerprint refresh alone does not replace an absent or stale assessment. If an immediate reassessment is needed, separately approve bounded existing `evaluate-rules` passes for each privately configured profile (100 per pass, hard maximum 500), inspect their examined/created/already-current/cursor counts, and do not trigger the whole business batch merely to refresh the page.
7. In one authenticated acceptance session inspect representative LinkedIn, Himalayas and available board cards. Verify source/status counts match listed identities and pagination, current versus stale/unassessed wording, retained owner feedback, original/Apply links, useful role and uncertainty explanations, country separation, advertised geography and denied unauthenticated access. Inspect previously pending cards rather than assuming a label change proves evaluation. Confirm observed tasks stop and Aurora returns to 0 ACU. Record remaining missing descriptions, salary, work-country evidence and unavailable failure history. This is pending AWS evidence, not a deployment claim.

Expected cloud work is one image build/push and exact-digest scan, one migration ECS run, bounded refresh/optional repair task counts reviewed from the cursors, one final Terraform rollout and one authenticated session; the shared image variable may require the intermediate migrator-only registration above. Each database action/read may wake Aurora; no measured cost or guaranteed auto-pause is inferred. Do not execute refresh, repair or re-evaluation without separate owner approval.

Recovery: pause new collection only through the established reviewed procedure if required; do not re-enable email. On migration failure stop before runtime rollout and inspect logs/history. V29 is additive; retain it on rollback, preserve historical evaluations and original sources. Restore the previous runtime digest and page package through a fresh plan if needed; do not drop the projection/table or rewind Flyway. If the previous image refuses the forward schema, keep collection paused pending reviewed compatibility rather than bypassing startup validation. Retain the narrow read grant unless a separately reviewed revocation is needed. Derived rows may be safely invalidated/refreshed; source evidence and owner feedback are not repair targets.

### Phase 9C acquired LinkedIn content — local, disabled

The [bounded enrichment guide](PHASE_9C_LINKEDIN_ENRICHMENT.md) adds a protected plain-text excerpt and acquisition/date/availability limitations. V30 and `upgrade_reader.py --enrichment` must precede the new page package; only the explicitly listed metadata/excerpt columns are added, with no raw-payload or writer expansion. Current page/evaluation selection advances to rules-v3/candidate-v3, preserving old rows as history until the next normal sweep. Country-v1 and feedback eligibility are unchanged; this package alone does not resolve the zero LinkedIn country shortlist or unavailable feedback. No provider call, new page acceptance or historical backfill is claimed.

The reviewed local revision adds version-aware Source Report evidence (legacy v2 negatives remain unknown under changed rules), full-description/summary-fallback provenance, and durable enrichment budget notices/backlog age on the vacancy page. The only additional notification permission is column-level SELECT on a trusted migrator-owned aggregate status view; underlying budget tables stay inaccessible to the reader. Current-revision focused page/SQL/permission, Node and infrastructure checks passed locally; no account/provider or AWS acceptance is claimed. See the revised guide for exact results and pending independent review/release gates.

Phase 9C's locally prepared, source-scoped LinkedIn geography and work-location
interpretation, V31 invalidation, one-column reader upgrade and pending rollout
are documented in the [LinkedIn diagnosis](PHASE_9C_LINKEDIN_DIAGNOSIS.md#step-1-source-backed-linkedin-location-assessment-local-preparation).
It does not enable LinkedIn feedback or establish the owner's personal work authorization.

## Phase 9C Step 2 — independent owner decisions (local preparation)

Prepared on `codex/9c-vacancy-decisions`, not deployed or cloud accepted. The page
reuses Interested, Not a fit and Needs clarification with the existing fixed reasons.
A supported stored card can receive a decision regardless of LinkedIn/source,
country confirmation, automatic rejection or shortlist membership. Saving a human
preference does not change evaluation, country evidence, acquisition or processing.
Only a confirmed save marks the vacancy/profile reviewed; opening/rendering does not.
A later evaluation keeps the latest owner decision and labels an earlier context.
No feedback filter, date work, account redesign or Telegram behavior is added.

### Review identity and storage

The server supplies a `review-v1` hash for the authenticated owner, selected DE/AT
profile, vacancy, actual source observation and displayed identity. A shared SQL
projection builds it for both reads and writes. It includes available profile/hash,
Java input fingerprint, current evaluation/policy identities, assessment state and
a hash of the displayed title/location/compatible card identity. It never reconstructs
Java's revision. Original evidence is untouched. The persisted JSON contains only
these metadata fields/hashes and is bounded to 2,048 bytes; no full description,
raw payload, mail, token or private profile is stored in it. The hash is a concurrency
token, not authorization; JWT/owner-group checks and database validation still apply.

| Card state | Saved assessment context |
| --- | --- |
| CURRENT, including UNKNOWN country or EXCLUDED | Exact current evaluation, revision and available profile version |
| STALE | Source context and available profile version; no historical assessment presented as current |
| INPUT_REFRESH_REQUIRED | Source/display context without a fabricated revision or evaluation |
| NOT_EVALUATED | Source context; unavailable profile version/criteria stay null |

V32 keeps existing foreign keys, reason constraints, request uniqueness and old rows.
It permits genuinely missing assessment fields and adds coherent new-format owner,
source FK, version/hash and bounded context. Old feedback stays explicitly legacy,
with no owner/source assignment or history rewrite. Assessment-free rows do not join
evaluation-version comparisons. General latest-decision summaries remain distinct
from automatic assessment and use the same authenticated-owner scope.

Legacy feedback is visible/counts as reviewed only when the private Terraform
`legacy_feedback_owner_sub` explicitly binds it to the reviewed existing Cognito
owner subject. Empty/default means no legacy attribution. Do not bind it automatically
to the first login or a newly encountered subject. New rows always use the trusted
JWT subject; lookup, latest selection and reviewed state never return another
subject's decisions. This is not multi-user account provisioning.

### Saves and recovery

The atomic parameterized INSERT validates the submitted version/hash against the
current database statement snapshot and appends the server-derived context. Source,
profile or displayed-context changes require reload (409). Changes committed after
that statement do not rewrite the recorded decision. A request UUID binds the full
logical owner/profile/vacancy/context/decision/reason. Exact retries return the original
result even after context changes; conflicting UUID reuse returns 409. The global
unique constraint fences concurrent duplicates.

SNS/Gmail/outbox actions are not produced. On an uncertain response, the browser
retains the exact payload/UUID in same-tab session storage and locks selection changes.
Retry resends that request; after reload and sign-in the original request is restored
before a replacement can be selected. Records are namespaced by the token response's
issuer/subject for local isolation only; the existing endpoint still validates the
JWT and owner for every replay. No access token, description, mail or profile contents
are stored. Each record is at most 1,024 characters and the tab holds at most 20
pending records across owner/profile/vacancy keys. Storage failure, malformed state
or a full store blocks a new POST rather than losing or evicting an unresolved request.
Only a matching confirmed success or explicit retirement after 409/context refresh removes its own record. Sign-out removes in-memory
authentication and displayed cards, not other pending records. Other owners cannot
load/replay the record through this UI. Browser storage is not an authorization or
encrypted account boundary: do not use a shared/untrusted browser session.
A failed/unconfirmed save never changes the displayed reviewed flag. Pre-upgrade
pending requests use the old contract: reload and inspect legacy history before
starting a new-format decision; no automatic request conversion is performed.

### Exact additive permissions and staged release

The existing reader remains read-only. Additional reader SELECT on `review_feedback`:
`owner_subject, context_version, context_hash`.

Additional writer SELECT:

| Table | Additional columns |
| --- | --- |
| vacancies | title, location |
| source_items | listing_id, fetched_at |
| gmail_alert_cards | source_item_id, advertised_title, advertised_employer, advertised_location, direction_evidence, parsed_direction, advertised_direction |
| review_feedback | owner_subject, context_version, context_hash |

Additional writer INSERT on `review_feedback`: `owner_subject, source_item_id,
context_version, context_hash, review_context`. Existing INSERT/SELECT and sequence
USAGE are retained; no UPDATE/DELETE, table-wide SELECT, raw content access or reader
write grant is added. The reader cannot SELECT the stored context snapshot.

After review/CI, use the shared Phase 9C image publication and exact-image security
scan, then the reviewed migrator task to apply V30–V32 as required, before switching
the page/API. Do not rebuild/publish separately for each local increment. Never rerun
bootstrap, reset history or run a business batch to enable feedback.

First complete the previously reviewed enrichment and country-evidence reader
upgrades if absent; this step requires that exact preceding reader baseline.
With the existing reviewed account/cluster/migrator/writer ARN environment set,
upgrade the existing reader/writer grants using:

```sh
python3 infra/page/prepare_feedback.py --decisions
```

This owner-executed mutation requires V32 and table ownership, validates exact role
privileges before/after, supports interrupted additive upgrades and performs a zero-row
context read as the existing writer. It does not retrieve secret values, rotate
credentials or create a replacement role. Fresh installations use the existing
bootstrap only when role/secret absence is independently established; that path now
requires V32. Other reader upgrades accept both exact legacy and expanded projections.

Privately supply the reviewed legacy owner subject (a non-token identifier) through
ignored Terraform configuration if retaining legacy visibility is intended. Review
one fresh final plan for the existing page/feedback package and this one environment
binding; no new service, IAM action, schedule or secret is required. Apply only after
grants succeed. Do not put the subject value in Git or logs.

Authenticated acceptance: save/reload each decision on LinkedIn UNKNOWN country,
automatically excluded, stale and unassessed examples; verify DE/AT isolation,
unchanged automatic facts, retained history, duplicate/uncertain-response recovery,
legacy visibility only for the explicit owner, and unauthenticated denial. Check
stopped tasks/Aurora as appropriate for the shared release. No AWS acceptance is
claimed here. Database reads/writes may wake Aurora; no measured cost is claimed.

Rollback: disable feedback writes before reverting the page/API package. Retain V32,
all history and grants pending review; do not restore NOT NULL over valid assessment-free
rows or erase new contexts. Older APIs do not enforce the new subject/context contract
and must not serve feedback writes or owner history without reviewed compatibility.
Keep the new read API available or pause feedback access rather than exposing history
through an incompatible rollback. Collection/evaluation and the protected site remain
separate from owner-decision writes.

Local verification: the first approved Python/SQL/grant run executed 64 tests with
one failure: an existing fixture omitted the three new reader columns. Only that
fixture grant was corrected; the affected test then passed (1 test, 6.152 seconds).
The other 63 passing Python results were not repeated. Node presentation/save
behavior passed all 9 tests (no failures/skips). `git diff --check` passed. This is
focused evidence across runs, not one clean full-suite run. The later approved P2 Node run passed all 15 tests. Scoped Terraform formatting,
isolated backend-disabled initialization with cached providers, and validation also
passed for the existing configuration containing the two changed HCL files. Full application verification remains PR CI; AWS acceptance is pending.

### Pending-request review follow-up (locally prepared)

The P2 correction covers list/editor recreation, profile switching and same-tab page
reload. A retry uses the original UUID, payload and context even if the currently
rendered context changed. A 409 remains retained until an explicit recovery: refresh current context and the
latest saved decision, then deliberately retire only that exact rejected local
request before entering a new decision. Refresh uses one exact `vacancyId` lookup
on the existing owner-authorized `/vacancies` read projection for the selected
profile, independent of list position. It returns at most one supported observation
(including an expired observation, never reclassifying it as recommended); missing
context or read failure keeps the request retained for review. After explicit
retirement, the full refreshed card replaces the previous title, location, excerpt,
links, assessment and latest owner decision before the new editor is enabled. Reload restores exact replay; if it still
returns 409, recovery is offered again. Retirement does not cancel an earlier
in-flight request or erase server history. Transport errors, 503 and uncertain
responses never enable retirement. No silent reset or automatic expiry is provided. Closing the tab/browser session or
manually clearing storage loses the local recovery record; server feedback/history
is retained. Cross-tab/browser recovery is not promised by this increment. Returning
to the affected profile/vacancy restores its retry control; no new pending-work view
or endpoint is introduced. Earlier Node results describe the pre-P2 revision. The approved focused Node check passed all 15 tests (no failures/cancelled/skips;
206.502625 ms). Scoped HCL formatting and isolated `init -backend=false`/`validate`
passed using the existing local provider directory and a read-only lockfile. No
provider download, account/provider API, credentials, plan/apply or remote state was
used. Python, migration and grant code are unchanged by this correction; their
successful affected results were not repeated. `git diff --check` passed. Actual
Cognito/reload recovery and deployment acceptance remain pending AWS verification.

The stale-context recovery follow-up changes only browser behavior, its Node
regressions and this guide. Its affected Node verification is awaiting owner
approval; the preceding 15-test result describes the prior revision. Existing
Python and Terraform results are retained because their code/contracts are unchanged.

The exact-lookup/full-card correction changes the browser and existing read API/SQL
projection, with no new route, service, migration, infrastructure or reader grants.
The owner-approved affected checks passed once each: Node presentation/recovery,
18 tests (0 failures/cancelled/skipped; 200.7545 ms), and five Python API/isolated
PostgreSQL checks (3.969 s). Both exited 0. The SQL regression executed under the
existing page reader and recovered a vacancy beyond the first 100, with distinct
profile contexts and preserved read-only/raw-payload restrictions. Earlier results
refer to their preceding revisions. Java and Terraform are unchanged and were not
repeated. AWS acceptance remains pending.

## Phase 9C Step 3: shared dates and availability (locally prepared)

Prepared on `codex/9c-vacancy-dates` from merged PR #80 (`3dc8f76`). This is
implementation whose initial focused checks passed; the consolidated review
corrections below passed their affected checks and await independent review/cloud acceptance. No new filter, sorting, provider request, crawler, schedule or production repair.

V33 adds bounded, append-only `source_observation_facts` alongside existing source
transactions and a migrator-owned `vacancy_date_facts(vacancy_id, facts)` read view.
Java normalizes claims without changing country policies or evaluation revisions.
The shared card renderer distinguishes these facts for LinkedIn, Himalayas and
supported boards:

| Fact | Mapping and limits |
| --- | --- |
| Publication | `TIMESTAMP`, `DATE_ONLY`, `RELATIVE` or `UNKNOWN`, independently of certainty/derivation. `SOURCE_REPORTED` is not independently verified; `PROVIDER_APPROXIMATE` remains approximate even with a timestamp. |
| LinkedIn | Stored provider `postedDate` is parsed only with a supported explicit offset or ISO date. `postedRelative` retains wording plus provider timestamp, otherwise the fixed acquisition/observation time. No moving “today's age” or invented relative instant. Paired fields are compared only for whole-day `N day(s) ago` wording against the fixed reference. Compatible fields retain provider-approximate absolute evidence; contradictions withhold a resolved date; other wording remains explicitly uninterpreted without erasing a usable absolute claim. Malformed absolute data falls back to retained relative wording. Alerts alone do not establish publication. |
| Himalayas | Positive, usable Unix-second `pubDate` is source-reported publication. `expiryDate` is not publication or confirmed closure. |
| Greenhouse | Optional `first_published` is source-reported publication; `updated_at` never substitutes for publication. |
| Lever | Publication remains unknown when the stored adapter contract supplies none. Retrieval is not publication. |
| First stored | Minimum `source_items.created_at` across retained vacancy observations, with the originating observation ID. It is first supported storage in this pipeline, not an inferred legacy discovery date. Replay/enrichment do not reset it. |
| Alert receipt | Earliest/latest original LinkedIn email timestamps from retained alert observations. Displayed separately from publication and database storage. |
| Availability | A successful Greenhouse/Lever published-list observation supports source-listed OPEN as of its check time, not a live guarantee. No currently accepted mapping emits CLOSED. Himalayas and Bright Data remain UNVERIFIED; provider flags, missing results, expiry and HTTP/authentication/rate/timeout failures do not prove closure. |

Publication selection first collapses equivalent usable absolute claims, then compares
at most 50 distinct claims. Timestamp equality uses normalized UTC values; date-only
equality uses the date. Precision/derivation and an explicit paired contradiction
remain part of the claim identity. Equivalent repeats retain the earliest witness
(time, then observation ID), so 51 identical observations do not become a conflict
or churn publication provenance. Unusable/relative-only claims are deduplicated
separately and cannot displace a stronger usable absolute claim. At most three
examples are exposed, including at most two weaker diagnostic examples.

Compatible claims prefer source-reported absolute evidence over provider-derived
absolute evidence, then TIMESTAMP over DATE_ONLY within the same certainty. Ties
use observation time and observation ID descending. Different absolute dates,
different timestamp values, an explicit paired contradiction, or more than 50
**distinct usable absolute claims** withhold a resolved date. Unknown/uninterpreted
wording is retained as weaker diagnostic evidence, not invented disagreement or
agreement. Retained history remains intact; this bounds comparison/output, not the
number of stored source observations or a measured query-latency guarantee.

For paired LinkedIn fields, the deliberately narrow check accepts only whole-day
`N day(s) ago` (case-insensitive, up to four digits). A timestamp is compatible if
its elapsed age at the fixed reference is in `[N days, N+1 days)`; a date-only value
is compared as a date to the reference's UTC calendar date minus N days, without
inventing a midnight instant. Thus `2026-11-27T12:00:00Z`, `2 days ago`, reference
`2026-11-29T12:00:00Z` is compatible and still provider-approximate. Unsupported
phrasing is preserved as uninterpreted; a malformed absolute value does not discard
usable relative wording. Both originals/reference/provenance remain stored. There
is no general language parser, automatic republication/reset rule or independent
publication verification in this increment.

Availability uses the most recent successful supported status and its provenance,
not “strongest status wins.” A later supported status may supersede it; earlier
observations remain. Failed/unverified retrievals never advance the confirmed
check time. The common contract supports CLOSED for a future reviewed source
mapping; synthetic tests exercise chronological changes without enabling a live
closure inference.

Historical first-storage/alert times and already stored provider wording are read
without backfill or provider calls. Historical provider wording is explicitly
uninterpreted; unknown publication/availability stays unknown. Existing expiry
selection remains unchanged; age alone adds no new hiding rule. Owner decisions,
reviewed state and histories are untouched.

### Review context and exact permissions

The existing `review-v1` display hash now includes the stored date projection.
Its field set stays V32-compatible. No current wall clock or computed age enters
the hash, and UTC serialization is independent of database session timezone.
Changed displayed evidence may require the existing explicit 409 recovery; exact
replay of a committed request still returns its original saved result. No new
Java evaluation fingerprint/version or metadata-triggered reassessment is added.

Both existing page reader and feedback writer require only column-level SELECT
on `public.vacancy_date_facts(vacancy_id, facts)`. Neither receives access to
`source_observation_facts`, source raw payloads, descriptions or private profiles
through this step. Fresh setup includes the projection; upgrades retain strict
unexpected-grant/write checks. The page reader stays read-only; writer INSERT
remains confined to feedback history.

### Shared release, recovery and acceptance

1. Keep this package in the shared Phase 9C release. After review/required CI,
   publish and scan one immutable application image with the other approved
   pending Phase 9C changes; no build/push is performed by this task.
2. Apply V33 using the reviewed migration task before switching runtime/page code.
   If a migrator-only task-definition update is required by that image dependency,
   review it explicitly. Verify Flyway history and migrator ownership of the new
   table/view. Do not rewrite V32 or fabricate historical source dates.
3. Using the existing private environment/credentials handoff, upgrade the page
   reader, then the existing feedback writer before deploying the new page:

   ```bash
   python3 infra/page/upgrade_reader.py --dates
   python3 infra/page/prepare_feedback.py --decisions
   ```

   `--dates` accepts the reviewed source reader baseline with no feedback projection,
   the exact existing seven-column legacy feedback projection, or the complete
   ten-column decision projection. It verifies view ownership, grants exactly its
   two columns, checks privileges and reads through the actual reader. Earlier
   `--evaluation-inputs`/`--enrichment`/`--country-evidence` stages probe only columns
   available at their stage; they cannot require the date view or decision columns
   before those grants exist. Shared baseline constants are immutable; local staged
   set operations cannot alter later invocations' privilege expectations. Complete
   any needed earlier stages before `--dates`.
   `--decisions` requires V33, preserves the secret and adds the approved decision
   columns. If dates were not upgraded first, it can also establish the same narrow
   reader date projection before its final probes, after strict baseline/view-owner
   checks. The documented order remains reader `--dates`, then writer `--decisions`.
   Both orders and idempotent repeats retain the exact privilege boundary. Inspect metadata-only privileges for both roles before the
   shared final plan/apply; no raw-payload SELECT or new writes are acceptable.
4. Review the fresh final Terraform plan for the intended shared runtime/page
   package; this task changes no HCL, schedules or services. Reuse the established
   shared rollout; do not invent a separate dates deployment.
5. In one authorized acceptance session inspect representative LinkedIn,
   Himalayas and available company-board cards. Confirm distinct publication,
   storage and receipt labels, approximate/date-only/unknown handling, fixed
   relative reference time, availability provenance/check time and unchanged
   country/owner decisions. Verify refreshed context, exact replay/explicit 409
   recovery, pagination and denied unauthenticated access. Any production refresh
   or repair requires separate approval. No live historical repair is prepared.

Rollback restores the prior compatible runtime/page package through a fresh
reviewed plan. Retain V33 and all observation/feedback history; do not roll back
Flyway or drop facts to force a save. Pending old requests retain exact-replay
semantics. If compatibility is uncertain, pause through the established procedure
and inspect rather than silently retiring unresolved requests or changing source
history. Phase 9C remains open; cloud/security release gates remain separate.

### Step 3 local verification evidence

The owner-approved focused Maven command exited 0: **11 unit + 107 isolated
PostgreSQL integration tests**, no failures/errors/skips; Maven duration 21.585 s.
It covered the new normalizer/metadata transactions, existing source ingestion,
LinkedIn intake/enrichment and module boundaries. V33 applied in the isolated
PostgreSQL instances. Latest-schema expectations found across seven Java test
classes were updated from V32 to V33; deliberately historical targets were retained.

The approved Python page/SQL/bootstrap/grant run executed **70 tests** in 11.493 s:
69 passed and one new mocked API fixture errored. That fixture padded the existing
JSON status aggregate with SQL NULL, causing the handler's safe error response and
then a test `KeyError`. The test-only correction supplies the real projection's
JSON/total shape and asserts HTTP 200 before reading items. Its separately approved
single-test rerun exited 0 (1 passed, 0 failures/errors/skips; reported 0.000 s).
The other 69 successful cases were not repeated. All 70 selected cases therefore
have successful evidence across those runs, including real migrations, reader and
writer boundaries, UTC-stable context, source-date selection and retained decisions.

The approved Node run exited 0: **21 passed**, no failures/cancelled/skips;
220.726459 ms. Shared labels and the existing uncertain-save, owner isolation,
exact replay and repeated recovery behavior passed. Eight changed Python files
passed lightweight AST syntax inspection, 85 local documentation file-link targets
were checked, and `git diff --check` passed. The fixture correction changed no
production code; successful Java/SQL/permission checks remained valid.

Complete logs, the failed-run record and the consolidated uncommitted patch/manifest
are retained outside the repository for original-chat review. No broad Maven suite,
Terraform operation, image build/scan, live source/provider request, AWS mutation or
production backfill was run. PR CI/Sonar, shared release/security checks and
account-backed acceptance remain pending; Phase 9C is open.

### Step 3 consolidated review corrections (focused checks passed)

The locally prepared follow-up fixes all three reviewed gaps together: staged
legacy-role upgrades/probes, equivalent publication claim collapse before the
comparison limit, and paired provider-field compatibility. Synthetic regressions
cover legacy seven-column reader plus old writer through staged/repeated upgrades
without credentials, unexpected privilege rejection, more than 50 equivalent
publication observations, repeated weaker/unusable claims, stable first storage,
genuine conflicts/distinct-claim overflow and paired compatible/contradictory/
malformed/uninterpreted fields. Existing successful checks above describe the
initial implementation. The owner-approved follow-up Maven check passed **8 unit +
5 PostgreSQL integration tests** (0 failures/errors/skips; 9.838 s), covering the
paired field contract, more than 50 equivalent/weaker claims, real conflicts,
first storage and distinct-claim overflow. The affected Python run executed 24
cases in 10.243 s: 23 passed and one country-upgrade case errored. The complete
sequence exposed a production helper defect: `|=`/`-=` through mutable baseline
aliases could change the next invocation's expected privileges. The narrow fix
makes baseline constants `frozenset`; the regression now asserts their identity
sets remain unchanged after sequential upgrades/repeats. The approved offline
upgrade-module rerun passed **10/10** (0 failures/errors/skips; 0.047 s), without
repeating the successful SQL/writer checks. All 24 selected cases now have valid
successful evidence across these runs. Node passed **22/22** (0 failures/cancelled/
skips; 205.852417 ms). `git diff --check` passed. Both failed-run logs and all prior
results remain preserved outside Git. No live repair/provider/AWS call, unrelated
suite, Terraform, Maven repeat, commit, push or deployment was performed. Shared
release/security gates and required PR CI/Sonar remain pending.

## Phase 9C Step 4: vacancy browsing (locally prepared)

Prepared from merged PR #81 (`05557d4`) on `codex/9c-vacancy-filters`, in an
isolated worktree. This is a local uncommitted increment, not deployed behavior.
It changes page/API browsing and tests only: no Java, migration, grant expansion,
HCL, acquisition, authentication/session change, image build or live repair.

The Germany/Austria buttons still select the evaluation profile. Independent compact
controls filter the existing list; all predicates combine with AND in PostgreSQL
**before** the total, ordering and pagination. Existing source choices and list
scopes/default `CANDIDATES` remain. No default age cutoff is added; existing source
expiry behavior is preserved. Diagnostics retain their separately labeled samples.

| API query | Values/default and meaning |
| --- | --- |
| `source`, `status` | Existing source and list-scope contracts unchanged. |
| `publication` | `ALL` (default), `KNOWN`, `UNKNOWN`. Known requires usable, resolved TIMESTAMP/DATE_ONLY calendar evidence. Relative-only, unresolved, missing or unsupported-calendar evidence is unknown for browsing. |
| `publishedFrom`, `publishedTo` | Optional ISO `YYYY-MM-DD` dates (years 0001–9999). Both boundaries are inclusive; timestamp calendar dates are UTC, DATE_ONLY stays a date. An open end is allowed. A range selects known dates only. Reversed/invalid dates or UNKNOWN plus a range return 400 before DB access; the UI clears/disables the range for UNKNOWN. |
| `reviewed` | `ALL` (default), `REVIEWED`, `UNREVIEWED`: derived solely from the latest applicable successful owner/profile decision, including the explicit legacy-owner binding. Earlier context/reevaluation does not erase reviewed state. |
| `availability` | `ALL` (default), `OPEN`, `CLOSED`, `UNVERIFIED`, from Step 3 stored evidence. There is no new live check or closure inference; no current production source mapping emits CLOSED. |
| `geography` | `ALL` (default), `GERMANY`, `AUSTRIA`, `REMOTE_EUROPE`, `REMOTE_WORLDWIDE`, `UNKNOWN`, using the existing page projection. Countries and remote scopes are separate option groups. Other/unclassified or conflicting countries remain Unknown; e.g. France is recognized in the assessment location vocabulary but is not a new page-geography option in this step. No arbitrary text-country expansion or eligibility change. |
| `arrangement` | `ALL` (default), `REMOTE`, `HYBRID`, `ONSITE`, `UNKNOWN`. Prefer an existing positive normalized enrichment value; otherwise explicit, bounded dedicated-location labels using the established terms (`remote`/`fernarbeit`, `hybrid`, `on-site`/`onsite`/`vor ort`). Conflicting/negative/temporary labels or absent evidence remain Unknown, never implicitly on-site. Raw provider fields not available through the reader remain unavailable; no raw grants are added. |
| `ownerDecision` | `ALL` (default), `INTERESTED`, `NOT_INTERESTED`, `NEED_MORE_INFO`, `NONE`. Latest applicable owner/profile decision, distinct from the agent assessment. |
| `sort` | `NEWEST` (default) or `OLDEST`, publication date only. |

For either direction, known publication days come first. Within the same UTC day,
timestamp claims sort chronologically in the selected direction; date-only claims
follow them in both directions without inventing a midnight instant. Equal values
use vacancy ID descending. Unknown/unresolved publication always follows known
publication and is ordered by first storage descending (missing storage last), then
vacancy ID descending. Source/provider precision labels are retained; sorting does
not independently verify a publication claim or recalculate relative age.

Counts and list membership use the same filtered distinct identities. Filter/sort/
profile changes reset pagination and invalidate older responses, including a filter
change away and back. Reset filters keeps the selected profile and restores existing
list/source defaults plus unrestricted browsing/newest order. After a confirmed save,
active owner-decision/review-state selections reload so the list/count match the new
saved state. A failed/unconfirmed save does not change reviewed state. The existing
20-item page and offset-1000 bounds remain; reaching the bound removes More and
asks the owner to narrow filters instead of requesting an invalid next offset.

### Pending decisions outside the filtered list

A bounded Saved request recovery section lists only existing local pending records
for the signed-in owner and selected profile (at most the existing 20-record cap).
Opening one makes a single authorized exact-vacancy read, independent of active
filters or list position, with no automatic POST. The recovery card is explicitly
outside the filtered count. Retry sends the original UUID/payload; 409 recovery
still refreshes current evidence and requires deliberate exact-request retirement
before a new decision. Filter changes/reset/sign-out never delete pending records.
No token or new private card content is persisted; only the existing bounded pending
payload contract is used. Old/other-owner/profile responses cannot replace current
results. All existing uncertainty, explicit recovery and late-response protections
remain. Filter state never enters the vacancy review-context hash.

### Focused local checks passed; shared release pending

The approved Python API/real-migration PostgreSQL run executed 44 tests in 13.262 s:
43 passed and one existing permission fixture failed because the new browse fixture
left synthetic profile rows behind. A separately approved cleanup/pair rerun executed
two tests in 6.875 s: browse passed, but the existing fixture then found the reader
role already present. The test-only cleanup was completed to remove synthetic rows
and revoke/drop only reader/writer roles actually created by this new fixture,
including on failure; pre-existing roles are retained. The approved affected SQL
pair then passed **2/2**, no failures/errors/skips, in 12.576 s. No production code
or assertions were changed for these corrections. All 44 selected Python cases have
successful evidence across these runs; no clean full-module rerun is claimed.

The already-approved Node command subsequently passed **29/29**, no failures,
cancelled or skipped tests, in 245.475042 ms. Coverage includes every filter,
representative AND selections, owner/profile/legacy isolation, reviewed state after
reevaluation, UTC/date-range boundaries, timestamp/date-only/unknown ordering both
ways, equal-date pagination stability, authorization, filter reset/ABA races,
filtered-out exact recovery, exact uncertain retries and late-response protection.
Both failed-run logs and successful logs are retained outside Git for review.
Lightweight checks passed: three affected Python files' AST syntax, 13 HTML labels/
unique IDs, 35 local documentation file targets and `git diff --check`. An initial
syntax inspection caught a quoted SQL-expression f-string error, corrected before
behavioral verification. Maven, Node-unrelated suites, grant/bootstrap suites,
Terraform, image builds/scans and live calls were not repeated. Cloud behavior and
required PR CI/Sonar remain unverified.

Use the shared Phase 9C release after review/required CI/Sonar: satisfy the already
merged V30–V33/runtime and narrow-role dependencies first, then include this page/
Lambda package in the same fresh reviewed final Terraform plan/apply. This increment
requires no additional Java image, migration, grants, AWS resource, schedule or
intermediate deployment. It adds no always-on cost; actual Lambda/Aurora read cost
and latency still require account-backed observation, not a new monthly-cost claim.

In the shared authenticated acceptance session, verify all filters and AND counts,
AT profile plus German remote selection, date boundary/order/unknown handling,
owner review/decision state, pagination/reset/empty/retry states, and pending-card
exact replay/409 recovery outside filters. Confirm unauthenticated/unauthorized data
access is denied. Record source/arrangement vocabulary and sample limitations;
missing facts remain unknown. No acquisition or repair is authorized by these steps.
Rollback restores the previous page/Lambda package with a fresh reviewed plan,
retaining V33, all feedback/source history, grants and pending request records. Do
not clear unresolved requests to force a save. Phase 9C remains open.


Step 4 review follow-up (affected Node verification passed): first-page reads
invalidate the previous list synchronously before awaiting a replacement response.
Filter/profile changes therefore cannot leave old actionable cards under a new
heading after an error. Further-page reads of the same selection retain matching
loaded cards on failure. Pending request records and independently authorized
exact recovery remain available; existing generation/late-response fences remain.
The regression exercises populated results, delayed replacement failure, successful
retry and failed further-page loading for both filter and profile changes. The
preceding 29-case Node result describes the prior revision. The separately approved
Node run passed 30/30 tests (0 failures/cancelled/skips; 246.658625 ms), including
this regression. `git diff --check` passed. Python/API/SQL and Terraform boundaries
are unchanged and were not repeated. CI/Sonar and AWS acceptance remain pending.

### Phase 9C Step 5: bounded browser sessions

Locally prepared and focused-verified on 2026-11-30; independent review, CI and AWS
acceptance remain pending. [ADR 0011](adr/0011-bounded-browser-sessions.md) records the accepted
boundary. No live account/provider call, deployment or database change was performed.

The site restores an active server session on reload without keeping Cognito tokens
in JavaScript. An opaque Secure/HttpOnly `__Host-` cookie expires after an absolute
two hours. API Gateway uses an uncached REQUEST authorizer with authoritative
DynamoDB reads; all six protected reads and feedback use its versioned owner context.
No reader/writer SQL role or IAM DB role gains session-table privileges.

| Route | Boundary |
|---|---|
| GET `/vacancies`, `/linkedin`, `/yield`, `/quality`, `/source-report`, `/market-analysis` | Cookie authorizer; owner group and both deadlines |
| POST `/feedback` | Same authorizer plus exact Origin/session CSRF; one attempt |
| POST `/auth/login` | Exact Origin plus non-simple login intent; server PKCE/state |
| GET `/auth/callback` | Browser-flow cookie, state, single-use conditional claim |
| GET `/session` | Strong session read; no tokens; expired access can request refresh |
| POST `/auth/refresh`, `/logout` | Exact Origin and session/flow-bound CSRF |
| Assets and `/config` | Public; no private identity or token contents |

Absent, duplicate or malformed session cookies cannot authorize. Forged browser
identity headers are ignored. Private data is cleared on confirmed expiry/logout;
shared-cookie logout notifies other open tabs without exposing identity. The next
authoritative check also enforces revocation. Pending decision records remain in
sessionStorage under the existing validated issuer/subject namespace. They are never
cleared for another owner, silently replaced or automatically POSTed after refresh.
Logout cannot undo a feedback operation already admitted and committed.

Session/bootstrap storage failures return `SESSION_UNAVAILABLE` rather than claiming
expiry. A live but access-expired session reports `REFRESH_REQUIRED`. One conditional
refresh owner performs the OAuth request, outside the store transaction. Concurrent
browser recovery checks at most four times; an abandoned 25-second claim or ambiguous
provider result requires new sign-in, not refresh replay. Session HTTP attempts have
a 22-second browser timeout; server token/JWKS socket timeouts are 10/5 seconds and
Lambda's final bound is 30 seconds. Socket timeouts are not total download guarantees;
a killed invocation leaves an abandoned claim, which fails closed. No provider SDK
retry is enabled. Logout is acknowledged only after authoritative revocation; an
uncertain logout offers retry and does not pretend the browser cookie alone revoked
access. A fresh explicit login cancels its previous browser-bound flow/session. Application
logout does not claim to terminate Cognito's separate managed-login SSO cookie.

Dependency packaging is separate from the Java image. `session/requirements.txt`
pins PyJWT, cryptography and native transitive dependencies; `package.py` requires
Python 3.12 and downloads binary Linux x86_64 wheels only. It produces the ignored
`.session.zip` consumed by Terraform. The final Linux imports and pinned-dependency
audit passed as recorded below; this is not a managed Lambda runtime/OS scan or a
guarantee against future findings. CI prepares that same ZIP before Terraform validation and tests conditional
transitions against DynamoDB Local. No production secret belongs in the bundle.

Release order (one shared Phase 9C rollout, not executed):

1. Independently review the complete patch; execute approved focused checks, CI and
   dependency/artifact security checks. Build the session ZIP once and retain its
   SHA-256/dependency evidence. This does not require another Java image build.
2. Prepare one fresh reviewed Terraform plan including the session table, scoped
   role/Lambda, callback update, lifecycle routes, uncached authorizer and updated
   page/feedback packages. Apply is not atomic across API Gateway/Lambda updates:
   old JWT consumers reject new cookie context, and new consumers reject old JWT
   context. A mixed-version transition can deny access; it must not gain a bearer
   bypass. Review the paired context change and all invoke permissions in the plan.
3. Apply only after owner approval. There must be no leftover JWT-header protected
   route, function URL, cross-origin permission or unprotected data integration.
   Verify function invoke permissions, uncached authorizer and native dependency
   imports. If an interrupted rollout cannot converge safely, close data/feedback
   routes using the existing rollout flags through a separately approved recovery;
   do not silently expose mixed packages or add another deployment.
4. In one approved authenticated session verify TOTP sign-in, all views, reload,
   server refresh, hard expiry, logout/other-tab denial, duplicate/malformed cookies,
   unauthenticated/non-owner denial, CSRF rejection and pending-decision exact replay
   plus explicit 409 recovery. Inspect only safe error categories. Do not export
   tokens, cookies or private vacancy data as evidence.

Rollback closes data/feedback access first, then restores a reviewed matching
browser/handler/authorizer/callback package set. Do not switch back to a JWT authorizer
while cookie consumers are still live. Do not delete pending decisions, source data
or feedback. Revoke affected sessions before reopening; token-table deletion is not
a safe substitute for understanding in-flight operations. No table scans or routine
cleanup job is added. TTL removal is asynchronous and never authorizes access.

Illustrative cost driver, not a monthly estimate: `/session` and three initial data
reads use four strong session reads plus their Lambda/API invocations. A refresh
adds a session read and two conditional writes, plus one Cognito token request and
one bounded JWKS fetch. Transaction preparation/commit, item size, contention and
retries affect billed units. Measure account-backed usage in the agreed acceptance;
no zero-cost or free-tier guarantee is made. Session storage does not wake Aurora.

Step 5 dependency verification, 2026-11-30: the initial Linux x86_64/Python 3.12.16
ZIP imported successfully, but pip-audit 2.10.1 returned exit 1: 35 entries across
PyJWT 2.10.1 and cryptography 46.0.3 (24 distinct report IDs; duplicates/aliases are
not additional independently established vulnerabilities). The initial artifact,
JSON report and failure log remain local. Python/DynamoDB and Terraform did not run
past this failure. Official release notes subsequently confirmed PyJWT 2.15.1 and
cryptography 50.0.2 as released corrective targets; 51 is unreleased. Pins are now
updated, with explicit RSA minimum-key enforcement and a synthetic weak-key test.
Packaging permits x86_64 manylinux 2.28 and manylinux2014 binary wheels for the
Python 3.12 runtime; no source build is allowed. At that checkpoint, replacement imports/audit and Python/Terraform checks were
pending; the superseding results are recorded below.
The application accepts RS256 only and does not use HMAC verification, PyJWKClient
network fetching or PKCS7 decryption; that reduces applicability of some entries,
but does not justify retaining the superseded dependencies. PYSEC-2025-183's
supplier dispute is preserved in the initial report, not suppressed.
[PyJWT release notes](https://pyjwt.readthedocs.io/en/stable/changelog.html) and
[cryptography release notes](https://cryptography.io/en/latest/changelog/) were
reviewed in one separately approved read-only pass. No live provider call occurred.


Step 5 verification completion, 2026-11-30 (local only):

| Check | Observed result |
|---|---|
| Initial combined Node command | Exit 1; 36 tests, 28 passed/8 failed, 0 skipped. All 7 browser-session tests passed. Presentation fixture bootstrap overwrote its enabled-feedback config. |
| Affected presentation rerun after fixture-only correction | Exit 0; 29 passed, 0 failed/skipped, 247.146667 ms. The successful 7 browser-session cases were reused, not rerun. |
| Initial Linux packaging/import + audit | Imports passed; audit exit 1, 35 entries in two packages. Original artifact SHA-256 `da95f04e6be5635d640fff1d42f4c9629b41781665e6ed5423739f943ff8f24a` is superseded. |
| Corrected Linux packaging/import + audit | Exit 0; Python 3.12.16/Linux x86_64 imported the actual ZIP modules and native bindings. pip-audit 2.10.1 reported no known vulnerabilities in PyJWT 2.15.1, cryptography 50.0.2, cffi 2.0.0 and pycparser 2.23. |
| Python lifecycle/JWT, real DynamoDB Local, page authorization and route/IAM contracts | Exit 0; 46 tests, no failures/errors/skips, 0.589 s test runtime. Local containers/network cleaned up. |
| Scoped Terraform format/check; isolated init/validate | Exit 0; only the two changed HCL files formatted, backend disabled, configuration valid. No plan/state/AWS API. |

Final session ZIP SHA-256:
`4059116f2734c7ea8ed9d418707a43c383dae18995888f65188e13e6484a1b1e`.
The ignored ZIP contains the current session source plus the four pinned runtime
dependencies; boto3 is supplied by Lambda, with the existing bootstrap SDK pin used
only for local tests. Initial/successful logs and both audit JSON reports are retained
outside Git in the local review package. No source descriptions, mail, credentials
or usable session identifiers are included.

Real DynamoDB tests establish conditional claim exclusivity, atomic callback fencing
and rejection of late refresh completion after revocation. Lifecycle tests cover
callback replay/cancellation, refresh ownership and uncertainty, absolute expiry,
CSRF, RS256/issuer/client/token-use/owner checks and weak RSA rejection. They do not
establish AWS IAM enforcement, Cognito interoperability, billing or deployed browser
behavior. No Maven, full PostgreSQL/page suite, image build, Terraform plan/apply,
AWS/provider call or production acceptance was run. Java, schema, SQL and grants did
not change in this increment; required PR CI and the shared release remain gates.

Step 5 historical consolidated review corrections (R1–R3, locally verified): Cognito
refresh rotation initially explicitly set `ALLOW_USER_SRP_AUTH` and omits
`ALLOW_REFRESH_TOKEN_AUTH`; the hosted OAuth code flow remains enabled. The affected
contract checks this combination, but local Terraform validation cannot prove that
the account's Cognito UpdateUserPoolClient call will succeed.

Ordinary session reconciliation compares issuer/subject, the immutable absolute
expiry and the session-stable CSRF value in memory. That comparison is a replacement
fence, never authorization. A different owner or a fresh session for the same owner
invalidates old reads, response bodies and decision editors, clears private views,
restores the correct owner namespace and reloads from the first page. It does not
remove previous owners' pending records or retarget an existing POST. Integrated
browser tests use the actual session client and app identity state rather than the
presentation pass-through mock.

After refresh, one authoritative session read resolves terminal responses or a lost
response. Confirmed ENDED/REAUTHENTICATE clears private UI and offers Sign In; failed
storage/status checks remain temporary. REFRESH_IN_PROGRESS causes at most three
additional status polls (500 ms apart), with no repeated refresh POST, and reports
that another tab is busy rather than claiming permanent sign-in failure. A failed
or mismatched-authority feedback write is never automatically replayed.

No session Lambda source or dependency pin changed in this review package. The
previous Linux ZIP/import/audit evidence therefore remains applicable; only the
page assets/archive and the Cognito client configuration require updated rollout
review. Source/ZIP identity is checked locally; no duplicate bundle build or audit
is added. The separately approved affected verification passed:

| Command | Result / retained local log |
|---|---|
| `node --test infra/page/tests/browser-session.test.js infra/page/tests/session-app.test.js infra/page/tests/presentation.test.js` | Exit 0; 47 tests, 0 failed/cancelled/skipped, 257.057292 ms. `job-agent-9c-session-review-node-1.log` |
| `python3 -m unittest infra.page.test_session_contract` | Exit 0; 3 tests, 0 failures/errors/skips, 0.001 s. `job-agent-9c-session-review-contract-1.log` |
| `bash /private/tmp/job-agent-9c-session-verify-terraform.sh` | Exit 0; formatting/check limited to `vacancy_page.tf`, isolated backend-disabled init/validate passed. `job-agent-9c-session-review-terraform-1.log` |

All logs remain outside Git under `/private/tmp`; earlier failures and successful
results are preserved. No lifecycle/DynamoDB, SQL, Maven, dependency audit, Linux
bundle build or unrelated suite was repeated. Native ZIP/source identity remained
unchanged. Syntax, local documentation links and final `git diff --check` passed.
AWS/Cognito API compatibility and browser acceptance remain separate release checks;
independent original-chat review and CI are still required.

## Phase 9C Step 6: stored-evidence repair and shared release

Preparation only, traced against merged main `5319dfb77bd3fc7b69a04e73fc2538460d28032d`
(PR #83). No production inventory, migration, repair, profile selection, release or
acceptance was executed. The bounded command/launcher below is locally implemented and focused-verified;
independent review, required CI and account-backed acceptance remain pending. This section supersedes the earlier V29/V30-only release
examples for the shared V30–V33/session release. It does not reopen completed phases.
The owner's boundary is **stored evidence only for historical vacancies**: no Gmail
read, mailbox action, historical enrollment, Bright Data, search or LLM request.

### Existing capabilities and honest gaps

| Layer | What the merged code can do | What it does not establish |
|---|---|---|
| Stored role/location evidence | `SourceItemRepository.latestForVacancy` selects a linked observation matching the vacancy digest. An alert uses its own card; acquired content uses the same LinkedIn job identity and newest compatible card at/before acquisition, ordered by email time then source ID. New policy reads supported existing fields. | It cannot recover missing HTML, descriptions or reliable title/employer/location boundaries by refreshing an input. An unrelated later card is not substituted. |
| Invalidation | V29 invalidates changed vacancy/source/link inputs. V31 adds compatible LinkedIn card insertion/update/removal invalidation, with unchanged-replay guards. | Installing the trigger does not rewrite old cards or refresh every existing projection. Missing projection remains unknown. |
| Shared dates/availability | V33's `vacancy_date_facts` view derives first storage from minimum retained `source_items.created_at`; alert receipt uses alert `fetched_at`. Existing observation facts and historical acquired wording can be displayed without a backfill. Equivalent publication claims collapse before the 50-distinct-absolute-claim bound; contradictions remain unresolved. Availability follows the latest accepted check, with a published-board fallback. | Old provider date wording can remain `HISTORICAL_UNINTERPRETED`; no missing instant is invented. Neither discovery/receipt nor a failed retrieval establishes publication or closure. No stored-observation backfill CLI is exposed. |
| Input refresh | `--mode=evaluation-input-refresh` recomputes Java's actual revision and upserts `vacancy_evaluation_inputs`, original/application links and expiry from selected stored evidence. | This is projection maintenance, not content correction, candidate assessment or evaluation. A successful upsert includes an already matching input and advances `refreshed_at`. |
| Rules reassessment | `--mode=evaluate-rules` registers/validates one private profile, refreshes inputs, obtains missing current candidate assessments where applicable, and creates missing current evaluations plus country evidence. | A sweep recovers no absent source fact. It is neither collection nor a queue replay. It does not make an unknown salary/location/work authorization known. |
| Historical content correction | No existing operator CLI provides a bounded, stored-only rewrite of old LinkedIn cards or their normalized vacancy fields. | `--mode=linkedin-repair` and `--mode=linkedin-geography-repair` call `GmailReadClient`; both are forbidden for this stored-only operation, even though they were documented in historical release procedures. |

The rules CLI requests `rules-v3`; `RuleEvaluationPolicy.versionFor` selects
`rules-linkedin-location-v1` for LinkedIn. Country policy is `country-linkedin-v1`
for LinkedIn, `country-v1` for other sources. Candidate assessment uses the current
`java-backend-candidate-v3` contract. The legacy file-profile summary's base `policy=rules-v3` is not evidence
that every row used that version; configured reassessment uses the separately bound
profile/cursor summary and reviewed artifact identity. Record the actual source-scoped identity during
approved acceptance. Country CONFIRMED supports the role's work location, never the
owner's personal immigration/work authorization. Preserve all prior evaluation and
owner-decision identities; changing criteria requires a new private profile version.

### Bounded manifest, cursor and counts

The selection remains exactly `SELECT id FROM vacancies WHERE id > ? ORDER BY
id LIMIT ?` (`VacancyRepository.idsAfter`). There is no source/date/ID-list filter,
dry-run, upper-ID fence or frozen-cohort option. The launcher does not add one. Each invocation permits **1–500**
examined vacancies; legacy file-profile/refresh CLI defaults are **100**, while
configured-profile reassessment requires an explicit limit. Evaluation internally pages by at
most 100; that is not its invocation hard maximum. No command accepts a 100-row
assumption as a production inventory or guarantees that all selected rows are old.

Before any separately authorized execution, maintain a private reviewed manifest
using the existing operational evidence/progress practice, not a new runner:

| Manifest item | Required value/evidence |
|---|---|
| Authority/artifacts | Reviewed account/region, source commit, app image digest, exact task-definition ARN from current outputs and command overrides; session ZIP SHA-256 separately. No guessed revisions or public identifiers. |
| Selection | Explicit approval for the global stored-vacancy suffix or a follow-up that can enforce a narrower cohort. Initial cursor, chosen chunk limit ≤500, cumulative row/task budget and allowed invocation count. No production IDs/counts are supplied here. |
| Streams | Separate input-refresh, DE and AT cursors/counters; current private profile ID/version/criteria identity. Never sum profile evaluations as distinct vacancies. |
| Safety | Compatible schema/grants; restricted app role/cloud-app startup; provider/collection gates disabled; no secrets in overrides/logs; execution timeout and stop authority. |
| Progress | Launch intent, one identifiable task ARN, start/end, stopped state/exit code, complete summary or explicit absence of summary, last successfully reviewed cursor and `more_available`. Keep evidence locally with restrictive permissions. |
| Acceptance | Preserved source/feedback/date identities, residual unknowns, blocked rows and remaining-work decision. Account-backed observations only. |

Use an explicit small approved chunk, not an unbounded loop. Continue from the
reported `last_vacancy_id` only after exit 0 and count/cursor review, while the
cumulative budget permits. Stop at `more_available=false`, any failure/unavailable
row, interruption, identity/schema mismatch or budget exhaustion. New collection
can extend the suffix; `more_available` is a point-in-time check, not a frozen
historical inventory. Freezing a historical cohort requires a separately approved
collection pause or a narrowly scoped selection capability. Do not invent a
`--before-id`/`--ids` option or silently skip a bad row.

Keep the following counters in separate manifest fields; unavailable instrumentation
is **not reported**, not zero:

| Counter | Existing evidence and limitation |
|---|---|
| Examined | Both CLIs emit actual selected/examined count and cursor on successful completion. |
| Unchanged | Refresh has no comparison counter. Rewriting an equal projection is included in `refreshed`; do not call it a content change. Evaluation emits `already_current`, scoped to its profile/identity. |
| Corrected content | Not applicable to the existing stored-only CLI path. No normalization mutation is authorized or implied. |
| Inputs refreshed | Refresh emits `refreshed`; its `unavailable` means no matching provenance. Evaluation also records inputs, without a separate refresh counter. |
| Evaluations created/current | Evaluation emits `created` and `already_current`; candidate/country metadata work is not an additional unique vacancy count. |
| Still unknown | Neither command emits an unknown-fact total. Record supported bounded page evidence during acceptance, without inventing a population count or silently treating missing feedback as a decision. |
| Failed/unavailable | Refresh emits `unavailable`; exceptions abort either invocation. An aborted run can have earlier committed rows but no final summary, so exact partial counts/cursor can be unavailable. |

### Command and startup side-effect boundary

The stored rules command now accepts the existing protected profile configuration,
without materializing a private profile file:

```text
--mode=evaluate-rules --configured-profile=alex-de --after-id=0 --limit=100 --deadline-seconds=300
--mode=evaluate-rules --configured-profile=alex-at --after-id=0 --limit=100 --deadline-seconds=300
```

Configured selection requires explicit cursor (0–Long.MAX_VALUE), 1–500 rows and
60–600 seconds; use 300 seconds initially unless a different bounded value is
reviewed. Syntax/duplicates/bounds are checked before Spring startup. JSON comes
only from `JOBAGENT_SCHEDULED_DE_PROFILE_JSON` or
`JOBAGENT_SCHEDULED_AT_PROFILE_JSON`, through `ProfileFileService.loadJson`. Selected
ID and DE/AT work country must match, with no implicit profile/version creation.
Loaded profile validation precedes registration/evaluation mutations. Existing
`--profile-file` rules calls retain their defaults and summary; file/configured
selectors are mutually exclusive. Extraction mode is unchanged. Ordinary scheduled
evaluation still uses its existing defaults.

After a confirmed chunk the launcher pins `--expected-profile-version` and
`--expected-criteria-hash` on the next task. Both are required together, checked
before mutations and stored only as validated version/hash metadata. The successful
`Stored reassessment:` summary includes selected profile, validated version/criteria
hash, cursor/limit/deadline, examined/created/already-current, last vacancy ID and
remaining flag. It never includes private criteria or profile JSON.

The dedicated [operator launcher](../infra/batch/reassess_stored.py) prepares one
task, not the unified collection batch. Future owner command, **not executed here**:

```bash
python3 infra/batch/reassess_stored.py \
  --expected-account-id=<reviewed-account> --region=us-east-1 \
  --profile=alex-de --after-id=0 --limit=100 --deadline-seconds=300 \
  --max-invocations=1 --progress-file=<private-0700-directory>/de.json
```

Use a separate private progress file for AT. `--max-invocations` is explicitly
1–10 for the entire recorded operation, not a loop count. One invocation launches
at most one task. A repeated identical command resumes/reports the same attempt;
it does not launch a replacement. For another chunk, review the confirmed summary,
use `--next --after-id=<confirmed-cursor>`, keep the remaining plan arguments and
progress path unchanged, and remain within the cumulative budget. Repeating that
exact next-chunk command again resumes/reports that chunk, not a third task.

Progress binds expected account/region, operation, profile, exact task-definition/
image/role/network identities and row/deadline/task budgets. The launcher checks
STS identity before further AWS reads, resolves existing Terraform outputs and
validates the restricted definition. It uses 0600 atomic/fsynced JSON, an owned 0700
parent, no-follow/ownership/mode checks, and local file locks. A per-account/region
local lock and visible running-family check serialize use on one operator host;
this is **not a distributed lock**. Do not run competing operators from other hosts.
Provider/mail credentials are rejected; secrets/JSON are never copied to progress.

Launch intent and client token consume an invocation before RunTask. Lost launch
responses are reconciled against at most 100 running and 100 stopped family tasks;
zero/multiple matches or missing/expired metadata stop, never cause another RunTask.
Bounded CLI calls use no automatic pagination. Task identity/overridden command and
an exact task log stream bind the summary. Exit 0 alone is insufficient: exactly
one consistent summary must have the correct profile/start/limit/deadline, valid
counts/cursor and unchanged version/criteria. Summary logs poll at most three times,
20 filtered events per page and at most three pages per poll (nine log calls total). Only then is the confirmed cursor atomically advanced.
Nonzero exit, absent/malformed/conflicting summary and changed profile identity keep
the previous confirmed cursor. A failed chunk requires owner review; there is no
implicit retry/reset/new-manifest permission. Do not invent partial-row progress.

`executeMode` dispatches one mode. These paths do not invoke the unified batch,
Gmail intake/repair, enrichment/enrollment, source import/verification, outbox
publication/dispatch, SQS consumption/receipts or outgoing notifications. Creating
service/HTTP-client beans is not a call to their external methods; credentials are
lazy in the inspected Gmail/search/extraction paths. Other enabled bean configuration
can still fail startup, so use a restricted definition with collection/enrichment,
SQS and discovery disabled and no provider/mail credentials. Standard ECS execution
may obtain its DB secret and emit CloudWatch logs; "stored-only" excludes business
external calls, not required AWS execution plumbing or JDBC.

`cloud-app` runs `StartupConnectionRetry`, Flyway **validation**, and the existing
`agent_runs` count probe before dispatch. It does not apply missing migrations.
The no-cloud-app migrator uses normal Flyway migration and must never run a business
mode. Startup is not a zero-DB/read-only action. Configured reassessment starts its own watchdog before Spring startup; it requests
exit 124 at the supplied deadline and forces halt after at most 30 further seconds.
The bounded evaluation path checks deadline/interruption before registration and
between work, uses remaining-time transaction/query limits and rolls back an expired
in-flight row where possible. Pool waits and startup are ultimately bounded by the
process watchdog; this is not a whole-invocation transaction. Earlier committed rows
can survive timeout/interruption without a final summary. Ordinary scheduled/Gmail
25-minute watchdogs and unbounded legacy evaluation calls retain their prior defaults.

The external launcher requests StopTask at application deadline +180 seconds from
saved launch intent (including pull/startup allowance). It records stop intent
before the call, never blindly repeats an uncertain stop, and waits at most another
90 seconds for confirmation. It never claims termination without STOPPED. CLI
network calls have automatic SDK retries disabled, 5/10-second connect/read and a
20-second subprocess ceiling;
network failures stop the operator rather than retrying. These bounds do not prove
that AWS accepted a stop during an outage. Ctrl-C preserves the last confirmed
cursor/attempt and does not pretend to cancel the task: reconcile immediately with
the same command. The Java watchdog applies only once the Java process starts.

Both evaluation paths lock each vacancy and commit per vacancy; profile registration
is an initial transaction. Candidate rows may be inserted and matching country
metadata is updated only for that evaluation identity. Earlier revisions/decisions
and feedback remain intact. Logical chunk replay is idempotent, not exactly-once
process execution; derived input timestamps can advance. No outbox event or SQS
receipt is added, and evaluation itself refreshes inputs, so no preliminary refresh
is required for reassessment.

**Restricted manual task and IAM.** [stored_reassessment.tf](../infra/terraform/stored_reassessment.tf)
adds a manual task only when runtime and the existing two-profile scheduled setup
are enabled. It uses the shared reviewed image, cloud-app/app DB user, existing
network/logging, explicit disabled collection gates, 30-second ECS stop grace and
only DB password + existing DE/AT secrets. The no-arguments default fails preflight.
Its dedicated execution role can pull that ECR repository, write existing logs and
read exactly those three secrets. The existing permission-free runtime task role
gets no provider/mail/SQS/SNS permissions. No schedule is added or modified.

Operator permissions are separate, **not grants to the task**: existing reviewed
Terraform-output access; STS identity; DescribeTaskDefinition for the resolved
manual definition; RunTask for that definition/cluster; PassRole for its exact
execution/runtime role ARNs with `iam:PassedToService=ecs-tasks.amazonaws.com`;
bounded ListTasks/DescribeTasks and StopTask for the intended cluster/tasks; and
FilterLogEvents for its log group. ListTasks may need an action-level wildcard with
an appropriate cluster condition; review IAM support/account policy rather than
copying a broad execution-role policy to the operator. The launcher does not create
or update operator IAM. Outputs expose definition and role ARNs, not secret values.

**Remaining gaps (not implemented):** no historical card/date content normalizer,
no source/date/ID-list/frozen-cohort selector, no recovery of absent original evidence,
and no distributed multi-operator lease. Existing Gmail-backed repair remains
forbidden. Any different repair/cohort/coordination capability needs separate review.

### One coordinated shared-release procedure — not executed

1. **Review/security gate.** Publish only after owner review and required CI/Sonar.
   Review current code/dependency findings and the exact final Linux/amd64 Java
   image, including OS packages. Prior scans do not describe a new artifact. Record
   dated findings, applicability/fixes/residual owner decisions, source commit,
   immutable image tag/digest and app/migrator task-definition identities. Prefer
   one Java build/push, not a new image per Step 1–6. Record the exact session ZIP
   bytes/hash and pinned native dependency/import/audit evidence; reuse the earlier
   `4059116f2734c7ea8ed9d418707a43c383dae18995888f65188e13e6484a1b1e` artifact only if
   its source/dependency inputs and reviewed bytes still match. A CI test lock does
   not replace the runtime ZIP/image security gate. No scan was performed here.
2. **Migration dependency.** Inspect actual history through the established approved
   procedure; do not assume V30–V33 are applied. Use the reviewed new-image migrator
   once before app/page switch; validate all 33 versioned migrations without Flyway
   repair/checksum rewriting. V30 adds budget/evidence state (not historical queue
   enrollment); V31 invalidation, V32 owner context/history and V33 facts/view are
   additive. If no correct migrator definition exists, the shared digest variable
   requires one reviewed migrator-registration-only intermediate plan/apply, then
   the migration task, then a fresh final plan. This conditional extra apply is not
   another build and cannot be hidden as a single atomic deployment.
3. **Narrow grants and identity prerequisites.** Use existing-role upgrades, never
   fresh bootstrap or password rotation for existing roles. Complete only missing
   stages: reader `--evaluation-inputs`, `--enrichment`, `--country-evidence`, then
   `--dates`; writer `--evaluation-inputs`, then `--decisions`. Inspect each helper's
   strict baseline and probes before its separately approved DB mutation. The dates
   stage accepts the reviewed seven-column legacy feedback projection; decisions
   adds the approved three-column reader projection and new writer context grants.
   See the exact [Step 2 grants](#exact-additive-permissions-and-staged-release)
   and [Step 3 order](#shared-release-recovery-and-acceptance). Bind legacy feedback
   only to the explicitly reviewed existing owner subject; preserve issuer/subject
   namespace and unresolved decision UUIDs. Never grant raw payload/mail/profile
   access, table-wide SELECT or UPDATE/DELETE to the page roles.
4. **Accounting and disabled acquisition.** Keep `enable_linkedin_enrichment=false`
   and historical enrollment disabled. An enrollment boundary must never be moved
   backwards to admit old vacancies. Budget initialization, if selected for the
   later provider acceptance, is its own DB-only app task using
   `--mode=linkedin-enrichment-budget --confirm-budget-reviewed` and a private,
   current owner-confirmed checkpoint. It neither enrolls work nor submits HTTP.
   Unknown/expired accounting stays paused; no Admin/Finance key, paid allowance,
   automatic funding or assumed new month is authorized. Preserve existing holds.
5. **Fresh final rollout plan.** Review one final Terraform plan from current state
   for compatible runtime digest, DynamoDB table/session IAM/Lambda, OAuth callback
   and explicit Lite-compatible flows with rotation disabled, uncached authorizer and matching page/
   feedback packages/routes. The mixed-version boundary must deny rather than
   accept alternate identity. Page/DB roles get no session-store access. Preserve
   normal weekday 19:00 collection, mailbox cutover, database protections and retired
   outgoing email; any temporary schedule pause needs its own approval. Apply only
   after required migrations/grants and security gates; no Terraform ran here.
6. **Bounded stored-only work after compatibility.** Require successful focused/CI
   verification and the restricted task/outputs in the shared rollout. Authorize
   each bounded input-refresh task and each profile's evaluation tasks using the
   private manifest; log operation counts separately. Evaluation already refreshes
   inputs, so omit a standalone refresh if no independent projection acceptance is
   needed. If projection-only acceptance is requested first, do not mistake it for
   a completed reassessment. No separate count-only ECS run is necessary: use the
   successful operation summaries/remaining flag. A later private inventory read
   is separately approved where selection/unknown/bad-row evidence is missing.
7. **One coordinated authenticated acceptance window.** Inspect bounded actual cards
   from available channels, including former stale/unassessed LinkedIn cases;
   verify source identity, correct geography/profile policy, explicit restrictions,
   unknown work authorization, original/Apply links, first storage versus receipt/
   publication, approximate/date-only/conflicting dates, and unknown availability.
   Exercise filters/counts/pagination, legacy/current owner decisions, reviewed
   state after reassessment, exact pending retry and explicit stale-context recovery.
   Verify TOTP, reload/reopen, server refresh, hard two-hour expiry, logout/replacement
   across tabs, unauthenticated/non-owner and CSRF denial. Verify every task stopped
   and post-task Aurora 0-ACU observations. None of these cloud results is claimed.

A separately approved **NEW-posting provider acceptance** is not historical repair.
Current Terraform couples enrichment enablement to both worker settings and secret/
execution-permission injection. Do not pretend an env override on the disabled,
credential-free definition is sufficient, or enable ordinary acquisition implicitly.
If provider acceptance is requested, review its explicit activation, credential/IAM,
new-only boundary and accounting plan separately (and disclose any extra definition/
plan/run needed). This preparation authorizes no provider submission/retrieval or
budget/account API read. A historical posting requires its own specific owner request
and confirmed allowance, never a general migration/release approval.

### Planned heavy-operation counts and recovery

**Original documentation pass:** zero builds, pushes, suites, scans, Terraform
operations, DB/AWS/provider calls or production tasks. The subsequent implementation
has the separately approved focused results below; no cloud execution is claimed.

**Future, separately approved:** one final Java image build/push plus its exact
artifact scan and dependency/code gates; one session ZIP build only if a matching
reviewed artifact cannot be reused; one fresh final Terraform plan/apply; optionally
one necessary migrator-registration-only intermediate plan/apply; one migration ECS
run; only missing grant-upgrade invocations; optionally one DB-only checkpoint task.
For chosen chunk size L≤500 and a subsequently established approved global cohort
of N rows, the planned successful task budget is `I + E_DE + E_AT`, with
`I = ceil(N/L)` only when independent refresh is requested and each evaluation
stream `E = ceil(N/L)`. These are estimates conditional on stable selection and
available evidence, not production counts or a promise of completion. Failure,
unavailability, changing rows or configuration changes require stop/review, not
automatic extra runs. Even a small cohort can require three distinct tasks if an
independent refresh and both profiles are selected; do not call that one run.
One acceptance window may contain multiple explicitly listed tasks/reads/Aurora
wakes. New-posting provider acceptance and any historical content correction are
outside this count until separately designed/approved. No monthly bill or guaranteed
pause time is inferred; use [Phase 0](../PHASE_0.md) assumptions and measured evidence.

On migration/grant failure stop before runtime/page switch and preserve history,
failed-task/progress evidence, holds and notifications. Do not rerun fresh bootstrap,
refund uncertain work, replay old outbox/SQS messages or rewind Flyway. On a bounded
operation failure preserve the last reviewed cursor and replay only an approved
chunk after inspection; do not clear unknowns or change dates to pass acceptance.
Rollback closes data/feedback access where needed and restores a matching reviewed
runtime/page/session-authorizer/callback set; never mix cookie consumers with a
bearer fallback. Keep additive V30–V33, source facts, earliest storage, old evaluations,
owner decisions, legacy binding and pending requests. A prior image may reject the
forward schema: prefer a compatible forward correction and keep processing paused
under owner approval rather than bypass validation. Disabling enrollment cannot
cancel already submitted provider work. Restore collection only through reviewed
recovery, with retired email still disabled and no hidden historical acquisition.


Code trace references (inspection only): [CLI/startup](../src/main/java/com/alexs/jobagent/JobAgentApplication.java),
[cloud-app validation](../src/main/java/com/alexs/jobagent/config/CloudFlywayConfig.java),
[evaluation/refresh](../src/main/java/com/alexs/jobagent/evaluation/service/EvaluationService.java),
[selection](../src/main/java/com/alexs/jobagent/vacancy/repository/VacancyRepository.java),
[compatible source/card selection](../src/main/java/com/alexs/jobagent/source/repository/SourceItemRepository.java),
[projection/evaluation writes](../src/main/java/com/alexs/jobagent/evaluation/repository/EvaluationRepository.java),
[private profile loading](../src/main/java/com/alexs/jobagent/evaluation/service/ProfileFileService.java),
[V31](../src/main/resources/db/migration/V31__linkedin_card_evaluation_input.sql),
[V33](../src/main/resources/db/migration/V33__shared_vacancy_dates.sql),
[Gmail-backed repair](../src/main/java/com/alexs/jobagent/source/service/LinkedInRepairService.java),
[existing business runner](../infra/batch/run_pipeline.py) and
[collection task wiring](../infra/terraform/sqs.tf). The follow-up adds the bounded
Java command and manual launcher/task HCL, not a SQL migration or collection change.


### Step 6 focused local verification

All three approved commands ran once, sequentially, on the final Java/Python source:

| Command | Result |
|---|---|
| `./mvnw -B -Dtest=StoredReassessmentCommandTest,ScheduledDeadlineTest -Dit.test=RuleEvaluationIT verify` | Exit 0; 9 unit + 24 PostgreSQL integration tests, no failures/errors/skips; Maven total 13.123 s. |
| `python3 -m unittest infra.batch.tests.test_reassess_stored infra.terraform.tests.test_stored_reassessment` | Exit 0; 14 tests, no failures/errors/skips, 0.006 s. Mocked AWS only. |
| `bash /private/tmp/job-agent-9c-stored-repair-tf-check.sh` | Exit 0; formatting/check only `stored_reassessment.tf`, isolated backend-disabled init/validate. No plan/state/account API. |

Logs remain outside Git as `job-agent-9c-stored-repair-maven-1.log`,
`job-agent-9c-stored-repair-python-1.log` and
`job-agent-9c-stored-repair-terraform-1.log` under `/private/tmp`.
There were no failed attempts or reruns. Root dispatch/private DE/AT validation,
legacy file support, expected-criteria guards, watchdog, expired/interrupted work,
real PostgreSQL lock-timeout behavior, history/feedback preservation and replay have
focused evidence. Operator tests cover one-task progression, uncertain launch with
and without a match, interruption, confirmed/unconfirmed stop, nonzero exit, missing/
malformed/inconsistent summaries, changed identity/artifact/budget, private file
handling and restricted task/IAM contracts. This is not AWS execution evidence.

Python/YAML syntax, new local file links/anchors and `git diff --check` passed.
No Java/Python change followed the successful tests; HCL formatting was validated
by the subsequent Terraform run. No full Maven/CI, unrelated page/Node/SQL suites,
application/session image build, dependency/final-image scan, Terraform plan/apply,
AWS/provider call or production reassessment was performed. Unchanged session
source matches the reviewed validation ZIP; no redundant bundle build/audit was
needed. Required PR CI and shared release security/acceptance remain open.


### Cognito Lite partial-rollout recovery — 2026-11-30

The final rollout stopped at UpdateUserPoolClient with
`FeatureUnavailableInTierException`: refresh-token rotation is unavailable in the
configured LITE tier. The local correction explicitly disables rotation, preserves
LITE, hosted code+PKCE and the reviewed explicit auth flows. Server-side refresh
already retains its stored refresh token when Cognito returns only a new access
token; absolute two-hour expiry, CSRF, revocation and concurrency fences stay intact.
No runtime source or ZIP/dependency input changes are required.

The retained release checkpoint establishes that V30–V33 and four narrow role
upgrades succeeded. Runtime task revisions/schedule targets, the restricted manual
task, session table/IAM and cookie-context feedback Lambda partially applied.
All seven private routes still require the old JWT authorizer; feedback therefore
fails closed. Do not describe the cookie boundary or owner acceptance as deployed.

After review, merge and required CI:
1. Keep the published reviewed image and existing session ZIP. Do not rebuild,
   republish, rerun migrations/grants or bootstrap credentials for this correction.
2. The original chat prepares one **fresh** recovery plan from current partial state,
   explicitly using `AWS_PROFILE=job-agent` and the retained private
   `release-overrides.tfvars.json`. Never retry `final-release.tfplan`; its state
   assumptions are stale. Do not print private overrides or owner identity.
3. Review only remaining client/callback, session Lambda/lifecycle, authorizer,
   protected routes and page/context-consumer changes. Preserve Lite, schedules,
   reviewed image digest and the private-route boundary. Apply only with separate
   authorization. No Terraform plan/apply or AWS call ran for this local correction.
4. Verify hosted login/TOTP, cookie-only reads/writes with CSRF, server-side refresh
   without a replacement refresh token, unchanged two-hour deadline, logout and
   unauthenticated denial. Do not reopen bearer access to work around mixed versions.
5. Continue the separately approved bounded reassessment and authenticated release
   acceptance only after the coherent session boundary is restored. Phase 9C remains
   open. Pausing further rollout is safer than reapplying a stale plan; any rollback
   must restore matching authorizer and consumers together and remain fail closed.

Local verification: one approved cached Linux Python 3.12 pass exited 0: 16
lifecycle/contract tests, no failures/errors/skips (0.261 seconds). The access-only
response regression confirms retention of the existing server-side refresh token,
validation of the new access token, unchanged absolute deadline and denial at that
deadline. Existing CSRF, revocation and race regressions passed in the same pass.
One approved scoped `terraform fmt -check`, backend-disabled isolated init with
cached providers and `terraform validate` each passed. These checks do not prove
Cognito API acceptance. Runtime source/dependency inputs did not change; no ZIP
rebuild, dependency audit, image build, broad suite or AWS operation was repeated.
Logs: `/private/tmp/job-agent-9c-cognito-lite-tests.log` and
`/private/tmp/job-agent-9c-cognito-lite-terraform.log`. Saved failure/release evidence
is retained at `/private/tmp/job-agent-9c-release-387ed82/RELEASE_CHECKPOINT.md`.


#### Disabled-rotation provider consistency correction — 2026-11-30

The recovery apply after PR #86 failed because Terraform planned a null
`refresh_token_rotation.retry_grace_period_seconds`, while Cognito returned zero.
The retained read-only observation confirms DISABLED rotation, zero grace,
`ALLOW_USER_SRP_AUTH` and the new `/auth/callback` URL were accepted by Cognito.
This establishes the client update, not completion of dependent session/page
resources or authenticated acceptance. The earlier failed-apply evidence remains
at `/private/tmp/job-agent-9c-release-387ed82/recovery-apply.log` and the private
`RELEASE_CHECKPOINT.md` in that directory.

Configure `retry_grace_period_seconds = 0` explicitly beside `feature = "DISABLED"`
to match the returned value. Cognito LITE and all session protections are unchanged;
no runtime, dependency, ZIP/image, migration or grant input changes are involved.
One approved offline Linux Python 3.12 contract pass exited 0: 3 tests, no
failures/errors/skips. Scoped Terraform formatting, isolated backend-disabled init
with cached providers and validation each passed. Logs are retained separately at
`/private/tmp/job-agent-9c-cognito-grace-contract.log` and
`/private/tmp/job-agent-9c-cognito-grace-terraform.log`. These local results do not
establish recovery apply or AWS acceptance; previous checks remain historical.

After merge/CI, the original chat must prepare a **fresh** recovery plan using
`AWS_PROFILE=job-agent` and the retained release overrides. **Do not reuse
`recovery.tfplan` or `final-release.tfplan`: AWS state changed during the failed
apply.** Review the remaining changes from actual state, preserve fail-closed
private routes, and complete rollout/acceptance only with separate authorization.
No AWS call or apply ran for this local correction; do not repeat migrations,
grants, image publication or ZIP packaging. Phase 9C remains open.
