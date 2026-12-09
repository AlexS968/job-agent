# Phase 9A.1: bounded source discovery and Java/backend candidate screen

On 2026-11-17 the owner agreed to implement LinkedIn-alert intake first, then multiple vacancy channels and an employer registry with optional verified career-page monitoring. Direct aggregator vacancies remain usable while employer association is pending. See the [master plan](../MASTER_PLAN.md), [system and AWS architecture diagrams](TARGET_ARCHITECTURE.md) and [retirement register](SOURCE_ARCHITECTURE_RETIREMENT_REGISTER.md).

The historical Tavily experiment began with a controlled AWS `source-discovery-once` task on 2026-11-17. Four Tavily requests returned 35 distinct URL leads. Five were checked, with zero confirmed associations, activations or new listings. The revised multi-channel implementation still needs live acceptance. The [Phase 9A.2 Source Report](#phase-9a2-protected-source-report) is prepared locally.

## Phase 9 closeout reconciliation — 2026-12-09

This update supersedes the older live-acceptance/pending-release wording below;
those dated implementation and rollout records remain historical evidence.
The current task performed evidence reconciliation, not another implementation,
comprehensive audit, collection or release.

### Genuine production discovery-to-import chain

Owner-approved bounded Data API SELECTs read the following records on
2026-12-09 at 15:24:57 UTC, using existing protected migrator access:

| Link | Retained production evidence |
| --- | --- |
| Independent discovery | `source_discovery_candidates.id=757`, first search attempt `400`, first seen `2026-12-04 18:02:28.093111 UTC`; this is the search-discovery path, not a manually configured board. |
| Employer/careers association | Verification attempt `499`, origin `automated-official-page`, method `source-verifier-auto-v2`, outcome `VERIFIED`, observed `2026-12-07 18:05:33.852811 UTC`; official employer domain `www.bvnk.com`, careers page `https://www.bvnk.com/eu/careers`, board evidence `https://job-boards.eu.greenhouse.io/bvnk`. |
| Registry activation | Registry `34`, platform `GREENHOUSE`, region `global`, source `bvnk`, currently `VERIFIED` and active. `SourceVerificationService.persistVerified` activates a newly inserted conflict-free automatic association in the same transaction. The schema has no separate activation timestamp: verification time is not presented as an independently recorded activation time. |
| Later attributed import | `greenhouse:bvnk`, source item `1899` linked through `vacancy_sources` to vacancy `1549`, first stored `2026-12-07 18:05:35.997698 UTC`, fetched `18:05:35.979667 UTC`; items `1900/1901` link to vacancies `1550/1551` immediately afterward. These are subsequent imports, not a claim about a separate later invocation. |

Verification evidence hash:
`f353d98b47a054f11fa14c7c278ea9f46fa2ef3a67d32f38f5b636cea0cb7ee4`.
The production records, independent official-page evidence, automatic activation
contract and later linked observations establish the required chain. This does
not establish legal employer ownership, broad discovery coverage, candidate yield
or personal work authorization. The independently discovered board is sufficient;
no arbitrary source activation or forced validation run was needed.

The inspected discovery/verification/registry/Greenhouse-ingestion files match the
accepted deployed application revision `d72bc336dc0b2cb10914d12af5bcc98dfb2800b6`.
The existing `SourceDiscoveryIT.officialHomepageToCareersToAtsActivatesImportsAndReplaysWithoutDuplicates`
exercises activation, attributed import and replay with synthetic inputs. Its
retained test evidence supports the contract; it was not rerun and is not the
production acceptance proof above.

Private retained evidence: `/private/tmp/job-agent-phase9-closeout/production-chain-corrected.json`,
`production-chain-read.json`, `read_chain.py` and `execution-history.md`. Temporary
private files are not durable storage; the sanitized IDs/times/provenance above
preserve the necessary chain in this document without raw payloads or credentials.

### Whole-phase disposition

| Area | Implementation / checks reused | Production / owner acceptance | Disposition |
| --- | --- | --- | --- |
| 9A | Existing discovery/verifier/import and Source Report reviews, tests and PRs #68–73; unchanged code was not retested. | New bounded read establishes the BVNK chain; 2026-11-25 Source Report reader/navigation acceptance retained. | Previously missing chain now proved. Coverage remains sample/identity bounded. |
| 9B | PR #74 review and synthetic nonzero/overlap fixtures retained. | First release and completed-month empty-state/session navigation accepted by owner on 2026-11-25. | Accepted observed-counts release; comparable trends/skill coverage remain unavailable. |
| 9C | Existing enrichment/session/feedback reviews and recorded local checks retained; no new audit claimed. | One-record acquisition and settled accounting; login/reload/logout/re-login and real refresh with unchanged deadline completed. Later V48 website release and owner acceptance retained. | Planned acceptance complete within the retained bug deferrals; no automatic billing-renewal claim. |

The website/current/archive release for `d72bc336dc0b2cb10914d12af5bcc98dfb2800b6`
completed through [run 48283052944](https://github.com/AlexS968/job-agent/actions/runs/48283052944)
and was accepted by the owner; see the [release record](PRODUCTION_RELEASE_AUTOMATION.md#first-real-automated-release-completed-and-accepted--2026-12-09).
BUG-002/004 are complete for that accepted increment. Current authenticated browsing
passed (BUG-007); the historical 502 root cause remains unproved. The owner resolved
the last BUG-008 route-evidence gap with one authenticated `/linkedin` GET on
2026-12-09: `{"status":200,"structureOK":true}`; scope and limits are in
[BUGS.md](BUGS.md). A physical-phone
website check was not independently evidenced: the supplied phone image showed
Telegram. This does not reopen the owner-accepted website release.

Closure: **Phase 9 closed within the owner-requested evidence-bounded scope on
2026-12-09**, after the independent narrow review returned no blockers and the owner
completed its final D1 route check. The review was static and reused the retained
production JSON; it did not independently repeat the SQL reads. The owner check
reported HTTP 200 and a valid bounded structure, without exporting private data.
The chain has no separate activation timestamp or direct candidate-to-verification
foreign key, and its import namespace is also used by configured-board imports;
identity, matching official-page evidence and timing support the accepted linkage,
not an exclusive execution-path claim. No new audit, collection or cloud mutation
is authorized by closure. Documentation awaits the next working PR.
BUG-001/003 are the next retained Phase 10.2 increment before 10.3;
BUG-005/006, portfolio README and the custom domain are deferred until between
10.4 and 10.5. Domain name, registrar and annual budget remain unselected. Link/new-tab and existing-avatar UI
improvements belong to suitable later UI work; Telegram-to-website sign-in handoff
is last in the entire project backlog. Existing spending safeguards and D1 remain:
no historical acquisition, enrichment, backfill, reassessment or reevaluation.

## Domain-scoped vacancy search evidence (2026-11-19)

Domain-scoped web search found specific backend postings on `job-boards.greenhouse.io`, `jobs.lever.co` and `jobs.ashbyhq.com`. Broad role names such as Backend Engineer and Software Engineer can surface relevant postings when Java or Spring appears in the description. The posting URL identifies a candidate board to check directly. The checks below establish which postings were readable at the time of the sample.

| Platform and board | Posting evidence | Public feed result |
| --- | --- | --- |
| Greenhouse `kadmos3` | [Kadmos Senior Backend Engineer, Berlin](https://job-boards.greenhouse.io/kadmos3/jobs/4674099101), Java and Spring Boot in the requirements | HTTP 200, two listings, including the sampled posting. |
| Lever `qualysoft` | [Qualysoft Java Full Stack Developer, Vienna](https://jobs.lever.co/qualysoft/98a4f872-1e6d-4ad8-bf3f-77f982edbdf5), with a backend focus | HTTP 200, 86 listings, including the sampled posting. |
| Ashby `deepslate` | [Deepslate Backend Engineer, remote in Germany](https://jobs.ashbyhq.com/deepslate/9600570d-efb3-4929-a20c-e019eb721be4), with Java, Kotlin and Spring Boot in the requirements | The posting was readable. The feed request returned HTTP 403. |
| Ashby `mimica` | Senior/Lead Python Engineer, advertised Remote Anywhere | The [public feed](https://api.ashbyhq.com/posting-api/job-board/mimica) returned the sampled posting. This is board-access evidence. The Python role falls outside the Java target. |

Use the discovered posting as vacancy evidence and the board identity as an employer-registry lead. Confirm the association with the hiring employer before recurring monitoring, especially when the board belongs to an intermediary. Retain the original posting URL and evaluate the description and location separately. The board counts include all roles. Incremental Java/backend yield beyond LinkedIn, reliable feed access and acceptable search-provider terms and costs remain to be measured before recurring use.

[Realtime Jobs](https://t.me/RealtimeJobsBot) is a comparable example to investigate. A [public description](https://t.me/s/jobsearch_usa/2029) names Lever, Greenhouse and Ashby. The owner also identified LinkedIn and XING as claimed channels. Our checks confirmed specific postings on the hiring platforms. The bot's LinkedIn and XING inputs, acquisition methods and integration options remain unverified.

## Controlled channel comparison (2026-11-21)

The baseline comprises 31 LinkedIn alert emails received on 14–21 November. The emails contain 170 message-level job links after removing duplicate links within each message and 122 distinct LinkedIn job IDs across messages. All 122 describe the baseline's size across roles. Candidate overlap was checked against the sample's employer and role text, using the employer's listing to review role and geography where available. Absence from these emails only establishes incremental yield against this alert sample. Open ATS listings and recently returned aggregator listings have different publication windows, so their counts do not establish relative market coverage.

| Candidate channel | Bounded sample and observed incremental yield |
| --- | --- |
| Himalayas | Three first pages for `Java`: Germany excluding worldwide, Austria excluding worldwide, and worldwide. The filters reported 264, 130 and 34 matches. The 60 returned rows contained 52 distinct posting URLs. Two conservatively counted candidates were absent from the baseline and corroborated on employer hiring pages: [MYFLEXBOX, Senior Java Backend Developer, Salzburg](https://myflexbox.recruitee.com/o/senior-java-backend-developer-fmd-2?lang=de) and [Codeminders, Senior Full-Stack Engineer, EU-based, with a Java/Spring backend option](https://codeminders.breezy.hr/). The latter appeared under both country filters and counts once. Auralis was also in the LinkedIn emails. The worldwide page yielded zero corroborated Java/backend openings under this narrow review. Broad language lists and unrelated job functions do not count. |
| Greenhouse and Lever | `kadmos3` returned two live Berlin engineering postings with Java/Spring Boot, [backend](https://job-boards.greenhouse.io/kadmos3/jobs/4674099101) and [full-stack](https://job-boards.greenhouse.io/kadmos3/jobs/4700215101). `qualysoft` returned 81 listings, including two similar Vienna Java full-stack contract ads with a backend focus. Count the Vienna ads as one conservative candidate pending identity resolution. None of these three candidates appeared in the email baseline. These are open listings, with comparable recent publication dates unavailable. |
| Ashby | Requests for `deepslate`, `dash0` and `mimica` returned HTTP 403 from the measurement environment. The earlier independent Mimica read and the public Deepslate posting remain useful discovery evidence. The 21 November run established zero repeatably readable boards from this environment. |
| Arbeitnow | Two feed pages returned 600 rows before deduplication. The strict review confirmed zero incremental Java/backend roles in the target geographies. The [Intetics posting](https://intetics.com/careers/global-vacancies/offer/?offer_id=5856166F07) mentions Java certification while the backend responsibilities name other stacks. This is one unfiltered feed sample. |
| Adzuna | Reuse the earlier DE/AT result as feasibility evidence. This comparison used zero Adzuna trial requests. A matching row-level snapshot was unavailable for incremental counts. The [API terms](https://developer.adzuna.com/docs/terms_of_service) distinguish the evaluation tier and account-specific recurring access. |

The provisional first direct-channel candidate is Himalayas. Its [public search API](https://himalayas.app/docs/remote-jobs-api) supports targeted queries and requires visible source attribution when displaying listings. Retain the verified Greenhouse and Lever feeds for the employer-monitoring path. Treat the MYFLEXBOX and Codeminders boards as additional employer-registry leads. This comparison used read-only Gmail and public HTTP requests. It ran no AWS job, enabled no connector, and spent no Adzuna or Tavily quota.

## First direct-channel increment

The manual application mode `--mode=himalayas-intake` uses `/jobs/api/search?q=Java&sort=recent&page=1`. The three requests add `country=DE&exclude_worldwide=true`, `country=AT&exclude_worldwide=true`, and `worldwide=true` respectively. Each response may contain up to 20 rows, for at most 60 processed rows. The shared HTTP transport bounds connection time, request time, total response time and response size. It does not follow redirects. The mode neither retries a filter nor follows pagination. A failed filter is named in the summary with a safe outcome, and successful filters still import. The command exits nonzero for filter or row failures. A database failure stops the invocation and earlier committed work remains replayable.

Within `himalayas`, the canonical posting path from the public GUID identifies the vacancy. Filter overlap is collapsed before persistence, using the first valid row in the fixed filter order. Source snapshots retain the Himalayas posting URL and the original row, including advertised location, time-zone and employer fields. A posting-scoped unverified employer placeholder allows intake before employer association. The channel does not create an employer-board association or merge another channel's vacancy by title or employer name. An unchanged replay reuses the snapshot and adds no outbox event. Changed evidence updates the vacancy under the same identity. The first-stage assessment and any vacancy event commit in the existing ingestion transaction.

The summary reports requests, fetched rows (including repeated and invalid rows from accepted pages), distinct valid posting identities, persisted role candidates, created/updated/unchanged vacancies, failed rows and named failed filters. These are sample counts. The provider's advertised total is not used. The existing `--mode=evaluate-rules` and `--mode=shortlist` commands support review. Shortlist output identifies Himalayas and shows the original posting link plus the validated HTTPS `applicationLink` separately as the Apply link when available. A stored positive Unix-second `expiryDate` excludes the posting from active review and shortlist at or after that time, including on later reads without another import. Missing or invalid expiry stays unknown. The source history and evaluations are retained. Search filters, country lists and remote labels do not confirm DE/AT work eligibility. Himalayas remains a review source outside the protected country recommendations.

### AWS intake and replay (2026-11-21)

PR #68 was tested in AWS using the image from `main` at `8f00805`, pinned to `sha256:19497562a1143ca1b8405407734eee80941b29f098b61a7b28ba346a817a88a4`. ECR basic scanning completed with no findings. The manual ECS import and one replay both exited 0. Each made three requests, received 60 rows and found 52 distinct postings, including 17 Java/backend role candidates. The first run created 52 vacancies. The replay reported 52 unchanged, zero created and zero updated. Both runs reported zero failed rows and zero failed filters.

A read-only PostgreSQL check confirmed 52 Himalayas vacancies, 52 source snapshots, 52 original posting URLs, 52 Apply URLs, 17 role candidates and 52 outbox events. The role candidates passed the initial screen. Marketplace overlap, eligibility and profile suitability were not measured in this cloud run. The review and expiry behavior was verified locally. After the check the pilot task definition was deregistered. The import used the existing database schema and left the scheduled task definitions in place.

## Recurring Himalayas intake

The Tuesday/Thursday 19:00 Europe/Berlin batch runs Himalayas once after its existing source imports and before outbox publication. One-off full batch invocations use the same path. The shared search still makes at most three requests and reads at most 20 rows per response. Each request uses the remaining batch time if it is shorter than the normal timeout. The intake stops starting new posting transactions at the deadline. Successful writes and outbox events already committed remain available to later runs. The manual `--mode=himalayas-intake` remains available with its own fixed request and row bounds.

The `Batch Himalayas intake` log line records the channel's requests, row counts, candidate counts, changes, row failures and failed filters separately from the active-source summary. An unavailable or invalid page can leave partial results, while healthy sources, outbox/SQS processing and both profile sweeps continue within the normal batch limits. A filter skipped for lack of time is reported as `DEADLINE_REACHED`. Database errors and interruption propagate through the scheduled failure path. The country report retains its existing eligibility rules and the daily LinkedIn run remains at 18:00 Europe/Berlin.

The recurring path is prepared locally. After PR review and CI, build and push one immutable application image, confirm the digest and scan, then review one fresh Terraform plan for the shared `image_digest`. Check that the scheduled target resolves to the replacement task definition and both schedule expressions and time zones stay intact. The shared digest can also replace the LinkedIn task revision. Apply only the reviewed plan and keep the prior digest available for rollback through a fresh plan. On the first ordinary Tuesday/Thursday run, check for one Himalayas summary with at most three requests, expected partial-failure reporting if applicable, publication or bounded backlog of committed vacancy events, both profile sweeps and one combined result. Confirm the scheduled task exits cleanly. No schema migration or additional scheduled launch is required. Incremental cost comes from time spent in the existing ECS task and database activity.

## Historical Tavily discovery and trust boundary

The existing Tuesday/Thursday scheduled task calls `BatchPipelineService`, which runs discovery **before** its one bounded active-source import, outbox publication, queue consumption, DE/AT evaluation sweeps and combined report. The explicit `--mode=source-discovery-once` runs the same bounded discovery and import services without SQS or report publication; it fails if the discovery gate is disabled. The existing `--mode=batch-pipeline` also remains a bounded one-off full batch. Discovery is disabled by default. When enabled, four fixed `source-coverage-v1` Tavily Basic queries cover Germany and Austria, Java/Spring backend work, and generic Backend/Software Engineer titles. Each requests at most ten results. Direct ATS leads can trigger one extra `source-coverage-evidence-v1` Basic query for up to three possible employer pages per distinct board in that invocation. Primary queries, evidence lookups and retries share the **12-request invocation cap** and V22's **120-request UTC-month cap**. Links are leads, not verified employers or vacancies.

V21 preserves canonical result URLs, first/last search-attempt provenance, source-import rotation and versioned candidate assessments. V22 adds a UTC-calendar-month reservation ledger, token-fenced discovery claims and an automatic-v2 evidence-request count bound of 45; the earlier manual verifier remains capped at three requests per attempt. The historical 100-attempt pilot ledger and records are retained; recurring reservations use a separate 120-request monthly cap. Each attempt uses the UTC month at reservation time, including across midnight during a run. The guarded monthly increment and attempt row commit together before HTTP, including for a retry. Neither a timeout nor a crash refunds an attempt. Concurrent workers share the cap. A reached monthly cap sends no further Tavily request; already stored leads can still be processed. Provider-reported credits and actual billing remain separate from local reservations.

V23 classifies retained and new URL leads by exact host/subdomain and board path: Greenhouse/Lever URLs are first-priority `ATS` leads only when the parser extracts a valid board identity. An ATS-host homepage or malformed board path is retained as `MANUAL_REVIEW/NON_EMPLOYER_SITE` without using a fetch slot. Other categories are plausible employer hosts, known job aggregators (`linkedin.com`, `indeed.com`, `glassdoor.com`, `wellfound.com`, `remotefront.com`, `devjobs.de`, `devjobs.at`), and separate vendor/tool sites (`greenhouse.com`, `tavily.com`). ATS leads precede employer-hosted leads; each class remains ID-ordered under token-fenced `FOR UPDATE SKIP LOCKED` claims. Aggregator-only leads remain in the ledger as `MANUAL_REVIEW/AGGREGATOR_ONLY_LEAD`; vendor/tool leads also use `NON_EMPLOYER_SITE`. Neither consumes the five fetch slots. The exact-host/subdomain match does not block lookalike employer domains. This classification is only a scheduling hint: it neither verifies a source nor rejects an employer because its listing title lacks Java. Other unfamiliar hosts remain eligible for the normal independent-evidence check. The four recurring queries are unchanged: the first five checked IDs do not establish the mix of all 35 stored leads, so a query rewrite would be speculative.

Each invocation claims at most five due leads. For an employer-hosted result, including an individual vacancy URL on another path, the SSRF-safe verifier checks the host's homepage, follows at most three same-host careers links selected by path or label, and requires one unambiguous Greenhouse/Lever board identity. A same-host redirect or an employer careers-page redirect directly to a supported ATS board can supply association evidence; an unrelated cross-host redirect cannot. For a direct Greenhouse/Lever vacancy or board result, a bounded Basic evidence query proposes up to three independent employer hosts. Each host must pass the same homepage-to-careers-to-ATS check, and the identity must match the original ATS board exactly. Multiple claiming domains, multiple board identities, unsupported/mixed links or incomplete fetches do not activate a source. The ATS slug and search text are only lookup hints. A per-invocation cache avoids repeating the evidence query for the same board and homepage checks for the same host; it does not persist trust across runs. The homepage and at most three careers pages each have a five-second fetch budget, three same-host redirect requests, a 256 KiB response limit and 200-link inspection limit. Fetches and Tavily calls happen outside database transactions; short transactions fence and record the claim, verification evidence, registry decision and activation. A newly inserted, conflict-free verified association is activated immediately. An existing inactive association is **not** silently reactivated. Missing/unsafe evidence remains inactive with machine-readable reasons for exceptional manual review. Fetch failures and request-cap deferrals wait 30 minutes before retry, at most three claimed attempts; expired claims are fenced and exhausted work becomes `MANUAL_REVIEW`. A homepage/careers link chain supports a domain-to-board association, but cannot prove legal employer ownership or cover boards absent from search results.

`--mode=review-discovery` provides bounded diagnostic pages of stored leads and reasons. `verify-discovery`, `verify-source` and `activate-source` remain exceptional owner-reviewed recovery tools, not ordinary steps for every search result. Search snippets and employer names alone never activate a board. The existing source-identity, freshness and conflict watermarks still apply. Active-source import rotates through at most five sources per invocation and retains per-board fetch limits; it need not revisit every source on each scheduled run. An expired import claim can be reclaimed, while the database's stable identities prevent duplicate vacancy rows.

After import, at most 100 current, linked, previously unassessed non-synthetic snapshots receive a `java-backend-candidate-v2` decision. A generic engineering title proceeds to description evidence; clear Java/Spring backend evidence advances, unrelated professions do not, and unclear or other-stack evidence stays `REVIEW`. Kafka and other unconfirmed owner skills do not exclude a Java-first role. The stored assessment is linked to source snapshot and vacancy. Current trusted-source `rules-v2` evaluation reads that assessment; existing `rules-v1` evaluations, receipts and extraction evidence remain historical. DE/AT eligibility and salary uncertainty remain separate. The protected page requires current `rules-v2` evaluations after the profile sweep.

Per-run logs distinguish searches attempted, outbound requests, distinct returned lead URLs, confirmed/activated/review/retryable associations, imported listings, newly assessed candidates/review/other roles and DE/AT recommendation counts. Each attempted verification logs lead ID, stage, normalized host, HTTP status when available, redirect/request counts, elapsed milliseconds, retryability, outcome and reason; the link-limit reason includes actual and allowed link counts. URLs, query strings, bodies and credentials are omitted. HTTP 429/5xx remain bounded retries; HTTP 4xx such as 403/404 become review outcomes without automatic retries. These are **invocation counts**, not a claim about all currently stored vacancies or market coverage. A board's fetched listing count includes irrelevant roles; a URL lead is not a listing; one vacancy can have multiple source snapshots or appear for both profiles. The Phase 9A.2 report aggregates stored vacancy identities and provenance separately from these invocation logs.

The initial AWS run checked IDs 1–5 in ID order: `careers.telekom.com` and `remotefront.com` had generic `HTTP_STATUS` failures; `wellfound.com` exceeded the link limit; `in.linkedin.com` lacked independent employer evidence; and `en.devjobs.de` had a generic `HTTP_STATUS` failure. The old diagnostic did not retain the status codes, so those failures cannot be classified retrospectively. This local follow-up does not establish that any of the remaining leads is verifiable. A separately approved controlled AWS run must activate a new conflict-free source and import its vacancies before Phase 9A.1's live acceptance criterion is met.

## Billing and rollout gate

Live discovery remains disabled unless the owner verifies the Tavily account's Researcher allowance, remaining credits, PAYGO disabled, current Basic rate, and the right to retain result URLs; stores a key only in a private Secrets Manager secret; and supplies `enable_source_discovery=true`, that secret ARN, and a recent UTC `source_discovery_reviewed_on` date through ignored Terraform variables. The application rejects a missing or stale review date (over 30 days). This is an owner-attested operational gate, **not** programmatic evidence of account billing settings. Do not enable it if the settings or retention rights are unresolved. No paid call was made in this increment.

Official [Tavily credit documentation](https://docs.tavily.com/documentation/api-credits) lists Basic Search at one credit/request and PAYGO at USD 0.008/credit. At most 120 Basic requests therefore correspond to USD 0.96 at that rate; prefer the free 1,000-credit monthly Researcher allowance with PAYGO disabled. Application reservations do not impose a provider billing cap, and provider terms/prices may change. [Tavily platform terms](https://www.tavily.com/terms) require independently checking output; exact long-term URL-retention rights and the owner's account settings still require owner verification. Do not use Advanced Search, Extract, Crawl, Brave or an LLM here.

The existing Fargate task remains 1 vCPU/2 GiB with a 25-minute watchdog; no task-size or deadline increase is proposed. Four searches (up to 12 HTTP attempts), at most five short source verifications and the bounded five-source import add network and Aurora active time. At the existing approximately USD 0.049/hour Fargate planning rate, five extra minutes on each of nine monthly runs would add about USD 0.037/month in task CPU/memory; the full 25-minute task bound is about USD 0.020/run. These are scenarios, not measured durations or a total bill. Aurora wake/active time, public IPv4, SQS and logs add costs. Review the first controlled run's duration and cost before enabling recurring discovery. A fresh plan must show only the intended task-definition/secret-access changes; migrate V21/V22 before the new image and leave the scheduled gate disabled until the account check. Run `--mode=source-discovery-once` first with the reviewed gate and private key in a controlled environment; it can be tested against an isolated database without SQS. For an AWS trial, review the task definition's secret access and run it before the next scheduled slot; enabling the shared task definition also enables discovery on its next scheduled invocation, so do not apply that gate until the owner accepts this timing. V21 is unchanged. The clean suite verified fresh migrations and a V2-to-current upgrade; a database stopped exactly at V21 was not separately simulated. A controlled cloud run is a separate acceptance step and cannot prove broad search coverage.

## Employer monitoring from stored vacancies

PR #69 integrated Himalayas into the existing Tuesday/Thursday batch. V28 adds a local employer-resolution step after that batch's normal imports and queue delivery, once before the two profile sweeps. It picks up previously stored and newly imported Himalayas postings and named LinkedIn cards, including repaired cards. Each pass screens up to 60 posting/name pairs with the existing candidate policy. It has two verification slots. One goes to the oldest due board renewal when available, and the remaining slots go to new or retryable leads. A generic engineering title with unknown stack can proceed to verification. The lead retains the vacancy ID, source item, posting URL and advertised name. Replays share that posting's lead. Equal names on different vacancies do not establish a common employer. The direct vacancy, evaluation and eligibility evidence remain usable independently.

A company website or application URL is a hint. The verifier checks the employer homepage for an exact case-insensitive site name (page title or Open Graph site name), then checks its careers link and board identity. Supported evidence includes ordinary Lever posting links and Greenhouse board links or static iframe/script embeds, including European embed hosts with one valid board token. The verifier reads markup without executing scripts. A supplied ATS identity must agree with the official site. If there is no employer host, or the hinted site does not identify the named company, a targeted Basic search may propose up to three sites. Search requires the existing reviewed billing gate and shares the remaining 12 attempts per invocation and 120 per UTC month with the original discovery flow. A failed search-result host does not prevent checking the next host. One independently confirmed match can proceed. Conflicting board or employer evidence still requires review. Without a match, a transient fetch failure takes precedence over an unrelated negative result. A disabled or exhausted search gate leaves a waiting lead. It does not justify activation.

Only a conflict-free association enters the existing verified-source registry. Newly verified boards become eligible for the next bounded five-source rotation. Automatically activated boards become due for recheck after 21 days. The verifier fetches the stored official careers page within the batch deadline, without a search. Only the same board identity refreshes the 30-day freshness window. A failed fetch leaves the old verification timestamp intact and defers another check for at least a day. A changed board goes to review. An expired board stops polling and requires reviewed activation after fresh verification. An inactive board stays inactive. Stale or unreachable boards remain visible in import diagnostics while committed work from healthy sources can still be delivered. Transient failures wait 30 minutes between attempts, up to three claimed attempts. Conflicting domains, unsupported careers pages and exhausted retries remain inspectable. The resolver uses the existing SSRF-safe fetcher and the remaining batch deadline. Sites without recognizable ownership or static careers evidence can remain unresolved.

After review, apply V28 with the migration task before using the new application digest. For acceptance, compare lead states before and after a bounded batch, follow one verified lead to its registry row, then confirm a later import from that board created an attributed vacancy. Replay must retain one lead per posting/name and one source per platform/region/board. The original direct vacancy must still be available if verification fails. The following read-only query shows review and retry counts without listing private posting details.

```sql
SELECT status, reason, attempts, count(*) AS leads
FROM vacancy_employer_leads
GROUP BY status, reason, attempts
ORDER BY status, reason, attempts;
```

This path is prepared locally. Acquisition of a new employer board and a subsequent import in AWS remain pending. The prior Tavily discovery flow stays in place through that checkpoint.


## Phase 9A.2 protected source report

The protected vacancy site links to a separate Source Report view and back. Navigation shares the current in-memory Cognito access token. The report endpoint requires the existing API Gateway JWT and the Lambda owner-group check.

The 7- and 30-day windows end at the database statement timestamp and use the first stored observation time in each channel. Archived LinkedIn mail can enter the period when it is first stored. Replay and subsequent observations in the same channel do not reset that date. Each row counts distinct stored vacancy IDs. The overall total counts a shared vacancy ID once, and confirmed overlap counts IDs first observed in more than one selected channel during the window. A vacancy seen in multiple channels outside that window can still count as channel-only in the current view. Incomplete identity links make measured overlap a lower bound. Employer names and job titles never establish identity.

The employer breakdown uses the verified registry board identity. Separate boards remain separate if the registry cannot establish shared ownership. Inactive boards with verified status can contribute historical observations, while a board that has lost verification is omitted. Candidate counts use the stored current candidate policy on the latest in-window observation per source. Current DE and AT shortlist counts use the same evaluation criteria as the vacancy page and can overlap. Their time reference is the report read. The advertised geography filter uses the latest stored LinkedIn direction and narrowly recognized normalized posting locations from the owning Himalayas or board source. Missing evidence and conflicting known directions stay Unknown. A recognized advertised geography does not establish permission to work there.

The query caps recent observations at 5,000 and returns a capacity error instead of partial totals. The employer breakdown returns up to 50 rows and flags truncation. Historical matching can still require reading older linked observations. The report reads structured fields only and returns aggregate counts.

During rollout of PR #72, the merged query timed out on warm Aurora under the page reader role. A read-only probe that materialized the shortlist CTE completed in 0.57 s for 7 days and 0.78 s for 30 days. PR #73 incorporated that SQL change and aligned the reader preflight with the existing feedback grants. These timings measure the database probes.

On 2026-11-25, the production reader passed both report periods. The reviewed AWS rollout added the JWT-protected route and updated the two existing Lambda packages. The API returned HTTP 401 without authentication. In an owner session, the 30-day view showed 219 stored vacancy identities, the 7-day view showed 197, and the 7-day Germany filter showed 15. The 30-day view showed zero confirmed cross-channel matches and displayed the Solaris board when expanded. Navigation between Vacancies and Source Report kept the owner session. These counts describe the observed sample and identity links on that date.

### Release and acceptance

1. After PR CI, use the existing reviewed `job-agent` login. Set `PAGE_EXPECTED_ACCOUNT_ID`, `PAGE_CLUSTER_ARN` and `PAGE_MIGRATOR_SECRET_ARN` as in the [page reader runbook](PHASE_6A_PAGE.md). Set `PAGE_READER_SECRET_ARN` to the reviewed existing page reader secret ARN. Run the preflight from the repository root:

   ```bash
   python3 infra/page/upgrade_reader.py --source-report
   ```

   The report SELECT grants on `source_items.created_at`, `vacancies.location`, `verified_source_registry.employer_name`, and `vacancy_candidate_assessments(source_item_id, policy_version, decision)` are already applied and verified in AWS. With those grants present, the preflight checks metadata and runs both report periods under `job_agent_page_reader` without printing data. It accepts the exact seven Phase 6B `review_feedback` SELECT columns from `prepare_feedback.READ_COLUMNS`, leaves those grants intact, and rejects unexpected columns or write access. Stop before Terraform if the preflight fails.
2. Review one fresh Terraform plan and apply it. Expect the protected `GET /source-report` route and refreshed existing page package. The feedback Lambda may also pick up the shared package hash. Confirm there is no new service, schedule change, migration or Java image publication.
3. Run one AWS smoke session. Verify an unauthenticated data request returns 401, then sign in as the owner. Navigate from vacancies to Source Report and back without a second sign-in. Switch periods and advertised geography, expand company career boards, and check the unique, overlap and current DE/AT counts against the reader results. Confirm that empty and temporary read errors are distinguishable if observed.

To roll back, restore the prior page package and route configuration through a fresh reviewed Terraform plan. The additive reader grants can be reviewed for removal separately after rollback, once no deployed report query uses them. Existing page and vacancy data remain intact.


## Phase 9B market analysis

Market Analysis is deployed as a separate protected view linked from Source Report. It uses the two most recent completed calendar months in Europe/Berlin. Each month includes its local start and excludes the next month's local start, including across daylight-saving transitions. The measure is first storage in a tracked channel. Publication and original email dates do not set the month. Archived alerts can enter a later month when imported.

Vacancy totals count distinct stored IDs each month. Confirmed overlap counts IDs first stored in multiple channels in the same month. Incomplete identity links make this a lower bound. A vacancy can also count in two different months when a later channel first stores it. Channel counts can overlap. The board breakdown uses currently verified registry identities, including verified inactive boards. Separate boards with the same employer name stay separate. The report caps input at 5,000 in-period observations across both months and returns an explicit capacity error above that limit. It shows up to 50 boards per month and flags a truncated breakdown.

Advertised geography uses recorded LinkedIn direction or supported normalized location on a matching in-period revision from the owning Himalayas or board source. Missing or conflicting evidence maps to Unknown. These categories do not establish permission to work from a country.

All channel coverage is marked unknown. An empty group means there are no stored observations for that source and month. The existing database cannot establish whether collection yielded zero, failed, or was skipped. A channel appearing in one month does not establish its activation date or comparable coverage. The report withholds trend conclusions and labels skill trends unavailable. The legacy Sheet is outside the comparable collection cohort. Durable per-source collection records are a separate follow-up.

### Phase 9B release and rollback

On 2026-11-25, the AWS rollout of PR #74 added the protected route and updated the two existing Lambda packages. The production reader query completed in 0.38 seconds and returned no tracked observations for September or October 2026. The deployed route returned HTTP 401 without authentication. A signed-in browser displayed both completed months, the empty observation state and unknown collection coverage. Navigating to Source Report and back retained the session. This smoke verified the empty production state. Non-zero aggregations and overlap were verified with synthetic PostgreSQL fixtures.

The owner closed Phase 9B on 2026-11-25 with this observed-counts release. Durable per-source collection records and comparable skill evidence remain follow-up work for trend reporting.

After focused verification and PR CI, review one Terraform plan for JWT-protected \`GET /market-analysis\` and the existing shared page package. Apply the reviewed plan and run one smoke session. Verify an unauthenticated API request returns 401. Sign in as the owner and navigate from Source Report to Market Analysis without a second sign-in. Check the completed-month labels, source coverage, geography, totals and overlap against the stored sample, then return to Source Report. The rollout uses the existing read-only role, with no migration, Java image publication or scheduled work. Incremental cost comes from on-demand Lambda and database reads.

To roll back, use a fresh reviewed Terraform plan to restore the previous page package and remove the new route. The report has no persistent state to revert.
