# Phase 9C: LinkedIn evidence and review diagnosis

Date: 2026-11-28. **Code diagnosis with an approved bounded read-only production sample and an implementation proposal; not implementation or cloud acceptance.** Code reviewed at `93eb424` (main after PR #77, including PR #76). Existing owner planning edits in `MASTER_PLAN.md` and `docs/TARGET_ARCHITECTURE.md` are preserved. The [master plan](../MASTER_PLAN.md#phase-9c-browsing-rules-agreed-2026-11-28) governs the proposal; the [target architecture](TARGET_ARCHITECTURE.md) and [page guide](PHASE_6A_PAGE.md#vacancy-presentation-and-evaluation-identity-correction) supply the contracts.

## 1. Evidence and limits

Owner-supplied deployment evidence: PR #76 was deployed on November 28; reader/writer grant probes passed. Two refresh tasks exited 0, refreshing 100 and 169 records, with no unavailable records and no more work after the second. Authenticated browsing showed original LinkedIn links and current assessments. **Do not repeat these refreshes.**

Dated observations: the page showed 161 stored LinkedIn vacancies; the seven-day Source Report showed 106 first-stored LinkedIn vacancies, 52 Java/backend candidates and zero DE/AT shortlist entries. These are different scopes, not inconsistent totals or guaranteed current counts. The November 27 weekday collection logged four messages seen, none for review, four mailbox actions applied and none outstanding: these are message/action counts, not vacancy counts or evidence of complete posting content.

The approved read-only pass completed after two blockers: sandboxed identity checks failed without proving session expiry; a permitted identity check outside the sandbox subsequently verified the expected account/region. The first Data API request returned `DatabaseResumingException`. Only after a separate owner-approved retry did database reads continue. Cluster metadata was reused. No other failed read was retried.

Executed: one cluster metadata read; three successful SELECT statements (database identity, at most 40 stratified selection rows, eight detailed records) after the rejected resume request; five original Gmail message reads in one batch; eight public posting probes with at most two same-provider redirects each. Details covered 11 linked card observations and 16 current DE/AT assessments. No current platform-wide totals were queried. Gmail MIME was compared in memory; bodies and private IDs were not printed or committed. Minimal database details and anonymized comparison summaries remain in a directory outside Git with 0700 permissions and data files 0600. No secret values, production writes, intake tasks, grants, refresh or repair occurred. PR #76 geography repair remains unexecuted.

A current fingerprint establishes input identity, not content completeness or correct interpretation. This pass did not perform a new authenticated browser smoke, save feedback, inspect scheduled task execution or measure post-read Aurora idle capacity.

## 2. Confirmed local causes

| Symptom | Confirmed mechanism | Consequence |
| --- | --- | --- |
| Incomplete LinkedIn assessment content | [LinkedInIntakeService](../src/main/java/com/alexs/jobagent/source/service/LinkedInIntakeService.java#L193) creates raw input containing only job ID, title and canonical URL; vacancy location and description are null. It does not fetch the posting. | Full responsibilities, salary, requirements and remote restrictions cannot be reconstructed by refreshing the same inputs. Actual alert content beyond those extracted fields is not preserved as vacancy content. |
| Geography exists on a card but country remains unknown | [CountryEvidencePolicy](../src/main/java/com/alexs/jobagent/evaluation/service/CountryEvidencePolicy.java#L20), `country-v1`, accepts only supported Greenhouse/Lever location fields matching normalized vacancy location. Other source types return UNKNOWN. | LinkedIn and Himalayas cannot acquire CONFIRMED through this policy, regardless of their candidate count. This alone explains why their current observations cannot enter the present country-confirmed shortlist; it does not establish that they are unsuitable. |
| Owner cannot save a judgment | [Page feedback SQL](https://github.com/AlexS968/job-agent/blob/4d43ffa4e2c28c4c19b9abc78fecbec58fb78541/infra/page/lambda/handler.py#L242-L251) requires a current, matching, country-CONFIRMED preferred/reserve SUITABLE/NEEDS_REVIEW evaluation. [The editor](https://github.com/AlexS968/job-agent/blob/4d43ffa4e2c28c4c19b9abc78fecbec58fb78541/infra/page/lambda/app.js#L86) also requires `recommended` and enabled feedback. | UNKNOWN country blocks personal feedback as well as recommendations. This is a review-policy restriction, separate from missing content and authorization. A button-only fix would still fail the server's check and would not supply evidence. |
| Generic roles remain uncertain | [CandidateAssessmentPolicy](../src/main/java/com/alexs/jobagent/vacancy/service/CandidateAssessmentPolicy.java#L29) uses title plus description, but LinkedIn descriptions are absent. A generic Software/Backend Engineer therefore remains REVIEW without stack evidence. | REVIEW is not a rejection. Explicit Java/Spring engineering titles can be CANDIDATE; unrelated titles become NOT_CANDIDATE. No owner's missing skill is inferred. A generated `LinkedIn job <ID>` placeholder currently reaches OTHER_ROLE_TITLE/NOT_CANDIDATE, conflating missing title evidence with another profession; versioned correction is needed. |
| Display and assessment can differ | Cleaned title/employer/location live in `gmail_alert_cards`; [repair](../src/main/java/com/alexs/jobagent/source/service/LinkedInRepairService.java) preserves original source/vacancy inputs. Evaluation uses vacancy title/description and the selected source, not the cleaned presentation. | A repaired clean title can accompany an assessment of a legacy composite title. In the unified list, a later link-only card can hide earlier advertised employer/location, or fall back to the normalized title; sample evidence is needed to establish actual occurrences. |
| Wording overstates absence of information | [explain_vacancy](../infra/page/lambda/handler.py#L803) renders SALARY_UNKNOWN as “Salary is not stated”. [RuleEvaluationPolicy](../src/main/java/com/alexs/jobagent/evaluation/service/RuleEvaluationPolicy.java#L45) uses synthetic `evaluationEvidence` for salary/work assertions; ordinary LinkedIn input has none. | Unknown means insufficient usable stored evidence, not proof the employer omitted salary. Use that narrower wording until the relevant content has actually been obtained and interpreted. |

**Sample qualification:** all eight normalized titles matched the selected HTML title, and their advertised employer/location matched the same card's metadata. The sample therefore did not reproduce current title corruption or lost employer/location extraction. Display-versus-normalized-input drift remains a conditional code-path risk, not the measured explanation for these eight cards.

### Actual path and gates

`GoogleGmailReadClient.alert()` reads full MIME through Gmail, outside database transactions. The [parser](../src/main/java/com/alexs/jobagent/source/service/LinkedInAlertParser.java#L39) validates the exact alert sender, visits supported HTML/plain-text parts, deduplicates job IDs and extracts bounded title/employer/location fields, including the supported wrapped-table layout. Canonical URLs are validated syntactically; they are not requested.

Intake commits message outcome, observed snapshots, vacancy/source links, cards and appropriate outbox events in the existing transaction. Replay recognizes the Gmail ID; LinkedIn job ID supplies stable vacancy identity across messages. COMPLETE means recognized cards have durable outcomes, **not** that full descriptions or current availability were obtained. Missing known-title replacement on link-only repeats is already prevented by [VacancyPersistenceService](../src/main/java/com/alexs/jobagent/vacancy/service/VacancyPersistenceService.java#L114).

The weekday batch collects Gmail first and sweeps both profiles after shared collection/queue processing. [EvaluationService](../src/main/java/com/alexs/jobagent/evaluation/service/EvaluationService.java#L202) locks the vacancy, selects its matching source, records the Java fingerprint, uses `java-backend-candidate-v2` with `rules-v2`, and records country evidence. Candidate REVIEW gives uncertain role classification; explicit excluded title terms or NOT_CANDIDATE can produce EXCLUDED. Unknown salary or work eligibility alone does not produce rejection.

The page requires the latest registered profile version/hash, source identity, exact fingerprint, `rules-v2` and `country-v1`. Missing projection means input-refresh evidence is absent; an existing nonmatching assessment is stale; no assessment for the profile is not evaluated. Per-vacancy failure history is unavailable, so none of these proves failure or queued processing. Historical results must not be substituted. The shortlist additionally requires role PREFERRED/RESERVE, decision SUITABLE/NEEDS_REVIEW, country CONFIRMED and no known expiry. The default role-candidate list is broader than that shortlist.

Feedback additionally requires owner JWT/group authorization, the configured write path, valid decision/reason, current vacancy/profile/evaluation identity and safe request-ID reuse. Existing judgment history is separate from agent assessments and vacancy facts. No present pipeline mechanism makes a page view or link click an owner decision.

## 3. Field preservation matrix

The matrix describes code behavior and possible source fields. Section 4 records the completed bounded alert/posting checks; fields outside that sample remain unverified.

| Field | Acquisition/parser | Persistence and assessment | Current page / gap |
| --- | --- | --- | --- |
| Title | Recognized card selectors, simple links and narrowly scoped table fallback; otherwise placeholder. | Original normalized vacancy/source title plus separately repairable advertised title. Candidate/evaluation use normalized title. | Displays latest advertised title or vacancy title. May hide a prior cleaned title after a link-only observation; compare provenance before correcting. |
| Employer | Extracted only from supported fields/reliable metadata boundaries. | Card advertised employer; normalized employer intentionally remains job-scoped “Employer unknown”, not a name-based employer merge. | Source-claim label is displayed when available. Independent identity remains unverified. |
| Original posting URL | Supported job link becomes canonical LinkedIn job URL; tracking parameters are not needed. | Source/card/job identity and evaluation URL; V29 projection retains safe URL. | HTTPS source link displayed. Reachability/closure not checked. |
| Advertised location/geography | Supported location text; conservative direction parsing, including parenthesized DE/AT remote wording in PR #76. | Card location/direction, not normalized LinkedIn vacancy location or `country-v1` evidence. | Displayed as a source claim. Existing old cards may need the separately approved geography repair. |
| Working arrangement | Remote/hybrid wording may occur in location text; no distinct CardDTO arrangement field. | No LinkedIn `workplaceType` in normalized source; rules cannot consume that text as a structured arrangement. | May appear inside location wording, but no independent arrangement field/filter. Do not confuse Remote with a country or permission. |
| Description/responsibilities | MIME is decoded, but no description field is extracted; no posting retrieval occurs. | LinkedIn `vacancies.description` is null; normalized raw is a three-field summary, not an archived email/posting. | Query/rendering also omit descriptions already available for other adapters. Both an acquisition gap (LinkedIn) and a read-projection gap (richer channels) exist. |
| Requirements/skills/salary | No dedicated alert fields or posting acquisition. Any usable snippets outside selected card fields are discarded if present. | No supported LinkedIn requirement/skill evidence; extraction is not automatically run. | Generic unknown explanations cannot replace actual vacancy information. Do not infer skill absence, requirement strength or employer salary omission. |
| Publication date/age | Not extracted. Any age/date actually present in the email/posting would need evidence capture and interpretation. | No common publication-date/provenance field. Email time is not a substitute. | Not returned; list currently sorts vacancy IDs descending, not publication date. |
| Alert time | Gmail `internalDate` becomes parsed `observedAt`. | `gmail_alert_messages.observed_at`, snapshot `fetched_at`, vacancy observation ordering. For unsupported metadata, the review fallback can use processing time: it is not established email receipt. | Not displayed. Snapshot `fetched_at` here is alert time, not proof of a fresh posting fetch. |
| First discovery | Database first insertion, not job publication or oldest alert date. | Recoverable from earliest linked `source_items.created_at`, with channel/canonical-identity scope; replays do not insert duplicate observations. | Source Report uses first-stored channel observations; cards do not expose this date. Preserve the original first discovery during enrichment/repair. |
| Availability | No LinkedIn posting request or structured open/closed check. | No LinkedIn checked availability claim/time. Himalayas already has expiry handling; a collection/search miss is not closure. | A rendered link is only a link. Authentication wall, 403/429, timeout, redirect or failed read must not become source-reported closed. |

Relevant storage contracts: [V24](../src/main/resources/db/migration/V24__linkedin_alert_intake.sql), [V27](../src/main/resources/db/migration/V27__linkedin_card_repair.sql), [V29](../src/main/resources/db/migration/V29__evaluation_input_projection.sql), and [GmailAlertRepository](../src/main/java/com/alexs/jobagent/source/repository/GmailAlertRepository.java#L30). Original MIME is not retained in these tables. Acquisition time, source-reported time and database insertion time must remain distinct.

## 4. Anonymized representative findings — 2026-11-28

Selection was bounded to 40 rows stratified by stored advertised direction and candidate result, then eight distinct vacancy identities. This is a purposive diagnostic sample, not a random quality/market sample. It contained three CANDIDATE, three REVIEW and two NOT_CANDIDATE records. All eight had matching current DE and AT fingerprints: 16 current assessments, all country UNKNOWN. No stale/missing assessment was found in this sample. No placeholder title or explicitly classified Remote Europe/Worldwide record was selected; those cases remain sample gaps. One stored UNKNOWN location explicitly named Austria with Remote wording. A country/location claim is still not ongoing work permission.

| Alias | Stored candidate / current result in both profiles | Advertised evidence and preservation | Public-link probe; availability conclusion |
| --- | --- | --- | --- |
| L01 | CANDIDATE / NEEDS_REVIEW, preferred role | Germany direction; clean title/employer/location preserved. | HTTP 200 after one redirect; identity-matched JobPosting with description and posting date. Accessible advertisement; current acceptance of applications remains unverified. |
| L02 | CANDIDATE / NEEDS_REVIEW, preferred role | Germany and Remote text preserved, but stored direction UNKNOWN. | HTTP 429; throttled, not evidence of closure. |
| L03 | REVIEW / NEEDS_REVIEW, unmatched role | Generic engineering title with Remote text; no stored description/stack evidence. | HTTP 301; redirect outside the strict approved host allowlist was not followed. Destination/content unverified. |
| L04 | NOT_CANDIDATE / EXCLUDED, unmatched role | Austria and Remote text preserved, but stored direction UNKNOWN. Two linked card observations share one vacancy identity. | HTTP 429; no content-based assessment or closure conclusion possible. |
| L05 | NOT_CANDIDATE / EXCLUDED, unmatched role | Germany direction; title fails the configured candidate patterns. Two observations share one vacancy identity. | HTTP 429 after one redirect; relevance beyond the title and availability remain unverified. |
| L06 | REVIEW / NEEDS_REVIEW, unmatched role | Germany direction; generic role lacks stored description evidence. Two observations share one vacancy identity. | HTTP 429 after one redirect; availability unverified. |
| L07 | CANDIDATE / NEEDS_REVIEW, reserve role | Remote wording preserved with UNKNOWN advertised direction. | HTTP 429; availability unverified. |
| L08 | REVIEW / NEEDS_REVIEW, unmatched role | Germany and Remote text preserved, but stored direction UNKNOWN. | HTTP 404; no explicit job-specific closure statement was obtained, so availability remains unverified. |

**Intake comparison.** The eight selected card sections across five HTML/plain-text messages had clean title anchors and two-part employer/location metadata. Each selected job had three HTML link occurrences plus a plain-text link, all referring to its one stored vacancy identity. The inspected sections were short teasers (6–14 visible words), not full descriptions: no requirement/responsibility section, salary field or publication age was found in those sections. Alert timestamps matched stored email times in all eight cases. Existing repeated observations demonstrate retained provenance, but no production replay was executed today.

**Storage/use comparison.** Every selected normalized vacancy had null description and location; each selected normalized source contained exactly `jobId`, `originalUrl`, `title`. Advertised employer/location existed in the card table and matched the email, but are absent from the evaluation's normalized content. All eight had SALARY_UNKNOWN and WORK_ELIGIBILITY_UNCONFIRMED; the three REVIEW records also had ROLE_CANDIDATE_UNCERTAIN. For the three CANDIDATE records, role/currentness/decision gates pass and country UNKNOWN prevents shortlist inclusion. REVIEW and NOT_CANDIDATE records also fail the relevant role/decision gates. UNKNOWN country blocks feedback even for the otherwise eligible three; that is not an owner's rejection.

**Acquisition comparison.** L01's accessible public structured posting contained about 4,800 description characters, a posting-date field and Java/Spring/Kafka mentions; the database had no description. These are source-text mentions, not proof that every skill is mandatory or that the owner lacks it. A structured salary field was absent, which does not prove salary is absent everywhere in the posting. Retrieving a public advertisement alone is not proof that applications are currently accepted. The other seven probes yielded five throttling responses, one unfollowed redirect and one 404. No closure was established for any of them, and none was retried. Consequently this sample does **not** establish a reliable or permitted recurring LinkedIn scraping route, nor prove that the excluded/uncertain roles are wrongly classified after reading full descriptions.

**Consequence:** geography normalization repair can recover some advertised DE/AT labels, but cannot fill descriptions or independently satisfy `country-v1`. The sample supports preserving existing parsed teaser fields, acquiring permitted posting content where possible, and separating reviewability from strict recommendations. It does not support simply changing every UNKNOWN to CONFIRMED or automatically accepting all excluded titles.

## 5. Reuse before adding acquisition

| Existing component | Useful reuse and boundary |
| --- | --- |
| Gmail client, parser, repair services | Bounded full-message reads, sender/MIME checks, job-ID dedup, stable message outcomes and safe read-only sample repair. Extend evidence capture only after comparing actual formats. Existing repair changes card presentation; it cannot recover a description never obtained or safely overwrite equal-time source snapshots. |
| Greenhouse/Lever adapters | Already fetch supported full descriptions; [Greenhouse](../src/main/java/com/alexs/jobagent/source/service/GreenhouseSourceAdapter.java) requests content, [Lever](../src/main/java/com/alexs/jobagent/source/service/LeverSourceAdapter.java) reads description/workplace. Use only a genuinely verified board and an exact posting association, not employer/title similarity. A verified board need not contain the LinkedIn job. |
| Himalayas adapter | [HimalayasSearchAdapter](../src/main/java/com/alexs/jobagent/source/service/HimalayasSearchAdapter.java#L93) preserves supplied description and source JSON; intake already passes description/location to candidate assessment. Reuse shared presentation/metadata contracts, without assuming another channel is the same vacancy. |
| Employer monitoring / verifier / bounded transport | Reuse supported employer-controlled links, existing identity/conflict checks and network safety. Safe transport is not permission or a LinkedIn-content adapter. Do not activate an employer or merge postings merely to fill a card. |
| Extraction pilot | [ExtractionInputService](../src/main/java/com/alexs/jobagent/evaluation/service/ExtractionInputService.java#L38), exact-evidence validation and [ADR 0007](adr/0007-extraction-aware-evaluation.md) can interpret content already obtained. They do not retrieve descriptions. Keep required/preferred/unknown, alternatives and provenance. LLM country claims are not independent authorization. |

The measured five HTTP 429 responses are a concrete access constraint: do not promote this one successful public read into a recurring universal fetcher or automatically retry blocked pages. No alternative provider/access arrangement was selected or priced in this pass.

Acquisition order: retain sufficient permitted alert evidence first; use a supported public/official posting source only when access and exact identity are established; otherwise explicitly report content unavailable and retain the original link for manual review. Arbitrary LinkedIn scraping is neither assumed permitted nor reliable. Any additional access arrangement/provider is an unresolved owner decision, not a hidden dependency to enable now.

No paid extraction/search is proposed for this diagnostic. Existing extraction has 24,000-byte complete-request and 2,048-output-token limits, historical USD 2 target/USD 3 ceiling and durable counters. Its live date guard is pinned to October 29 and refuses another date. These are existing controls, not renewed spending approval; any future paid pilot needs current pricing/provider review, explicit budget and authorization without bypassing the guard.

## 6. Proposed Phase 9C implementation sequence

This is a proposal for the planning chat and owner to review, not approval to implement or deploy.

1. **Review the measured sample and agree the acquisition contract.** The eight teaser cards preserve title/employer/location, while full posting content requires another permitted acquisition path; only one public posting was readable in this pass. Decide how to obtain sufficient content for other identities without treating access failures as closure. Retain bounded job-specific content/evidence rather than entire private emails. Store source field/path, original job identity, source-claim time and processing version. Keep employer claims distinct from verified employer identity. If permitted content acquisition cannot supply enough detail, retain an explicit missing-content state and original link; do not manufacture a useful-looking assessment.
2. **Add versioned normalization and metadata, preserving history.** Propose an additive migration for the missing content/field provenance and source-neutral publication/availability metadata. Reuse existing description, source links, first-observation and feedback fields where sufficient. A new enrichment/processing observation needs its own durable identity and source linkage: existing Gmail card/source uniqueness and equal-time conflict rules prohibit changing old raw snapshots or pretending parser corrections arrived as newer emails. Use vacancy locks/current-input fencing, append-only evidence and idempotent correction transactions. Preserve alert time, first discovery, historical evaluations and original URLs. Change the candidate-policy version for placeholder handling and use REVIEW when evidence is missing, not OTHER_ROLE_TITLE. New content must participate in the existing Java revision contract.
3. **Align assessment and human-review contracts.** Define source-backed country evidence for each supported direct channel, including structured source fields and explicit ongoing-country restrictions. Local posting location, broad remote scope, limited work-abroad allowances and the owner's personal authorization are separate facts. Version country semantics and create a new evaluation identity/policy (or explicitly extend its identity contract), rather than updating historical `country-v1` classifications in place. Keep profile criteria explicit and Kafka/other unknown skills non-excluding. Make valid current observations reviewable with UNKNOWN country without calling them country-confirmed recommendations. Retain owner authorization, profile/evaluation/fingerprint binding, fixed reasons, append-only history and request idempotency. If no current assessment exists, explain it accurately; do not invent an evaluation identity or weaken forged-identity checks.
4. **Publish one shared, evidence-bearing read model.** Return bounded actual responsibilities/requirements/excerpts where available, otherwise state which evidence is missing and who can resolve it. Reader access must be column/projection-only, not raw MIME/source payloads. Keep DE/AT profile buttons; add independent extensible advertised-geography and Remote/Hybrid/On-site/Unknown filters. Match counts to the same canonical identities and filters. Support publication-date sorting newest/oldest; unknown dates always last, and that final group always first-discovered newest first, with a deterministic identity tie-breaker. Show publication/age, alert receipt and first discovery separately. Availability is source-reported open, source-reported closed or unverified with relevant time, never an age-based rejection. Preserve attribution and separate original/Apply links. Successful saved feedback alone marks reviewed for the applicable owner/profile; viewing, clicking or future Telegram delivery does not. Web and future Telegram reuse the same decision state; Telegram itself remains Phase 10.1, not this task.

This addresses content, interpretation and actions together. It does not introduce a new source provider, paid LLM, schedule, automatic application or broad visual redesign.

### Refresh, rollout and recovery proposal

After the sample is reviewed, define one bounded correction manifest: selected identities, maximum messages/rows/HTTP requests, expected unchanged/enriched/review/failure counts and restart cursor. Inventory richer stored adapter fields separately from fields requiring reacquisition. Old records with no date/content evidence remain unknown; do not backfill posting dates from receipt or discovery. Original-card repairs, new evidence acquisition, policy re-evaluation and fingerprint refresh are distinct operations with separate reported counts. Each production mutation requires explicit approval. The successful PR #76 refreshes are not an excuse to repeat a full sweep.

Target one reviewed implementation PR, focused synthetic checks plus PR CI, one immutable Java image publication and exact-artifact scan, one migration run before runtime/page switch, narrowly reviewed reader/writer grants only as required, one final Terraform rollout and one authenticated acceptance session. Register an intermediate migrator definition only if the shared digest dependency requires it; refresh the final plan afterward. Approve any changed sequence/cost before execution. Existing release-image security findings recorded in the master plan remain a separate mandatory triage/phase-closure gate; this diagnostic did not review or rescan them.

Recovery retains old snapshots, feedback and evaluations; stops newly authorized enrichment/repair on failure; resumes an approved bounded manifest idempotently. Roll back runtime/page only after checking forward-schema compatibility. Never reset Flyway, mutate old publications, replay mailbox actions or overwrite the saved first discovery. Keep new providers/costs unresolved until agreed.

## 7. Proposed verification and acceptance

- Synthetic parser fixtures: real-shape wrapped cards, supported/ambiguous metadata, repeated MIME links, link-only repeat after richer evidence, placeholder REVIEW, date/age reference time and conflicting geography/arrangement.
- Isolated PostgreSQL: immutable original observation plus idempotent enrichment/repair, equal-time correction, interruption/concurrent update fencing, new policy identities with old evaluations retained, current/stale/missing fingerprints and no duplicated events/mailbox actions.
- Protected API/reader/writer: counts and pagination match filters; richer stored content is displayed without raw payload access; independent geography/profile/arrangement; UNKNOWN-country feedback succeeds against a valid current identity; forged identities/non-owner access fail; a confirmed save alone changes shared reviewed state. Missing failure history remains unavailable evidence.
- Sorting/freshness: known publication dates both directions; unknown dates last with discovery descending; stable first discovery across replays; explicit closure versus 403/429/auth wall/timeout; no arbitrary age cutoff or closure from a bounded search miss.
- One controlled AWS sample: reconcile recognized cards, distinct vacancy IDs, candidate decisions, current evaluations, reviewable items and strict recommendations; compare alert/posting/stored/page evidence for approved aliases; verify save/reload and unchanged replay, all tasks stopped and established Aurora-idle observations. Zero recommendations must be explained by evidence gates, never reported as zero useful jobs in the market.

**Executed here:** local code/migration/document trace, identity/cluster checks, bounded database/Gmail/posting reads and documentation checks. One Data API resume rejection was retried only after separate approval; posting failures were not retried. **Pending:** an agreed implementation/access contract, future synthetic implementation tests and subsequent authenticated cloud acceptance. No tests, builds, image scans, paid provider calls, refresh/repair, grants or mailbox changes were executed. Prior PR #76 suites were not repeated. Implementation, merge, cloud verification and Phase 9C closure remain separate states.


## 8. Acquisition options researched by the planning chat — 2026-11-28

Documentation review only: no registration, provider API calls, payment, credentials or production mutations. Prices and free allowances are provider-published offers, not verified account entitlements or measured cost.

| Option | Exact-posting access and evidence | Published cost / limitation | Planning assessment |
| --- | --- | --- | --- |
| LinkedIn Job Posting API | Official API is for approved partners publishing jobs on customers' behalf, not a documented general reader for arbitrary alert job IDs. | Partner-restricted; not a self-service solution for this use case. | Do not base this increment on obtaining this access. |
| Bright Data LinkedIn Jobs Scraper API | Accepts target posting URLs and returns structured posting records. Product page advertises location, job summary, posting date and application details. The public example truncates job_summary; completeness of responsibilities/requirements must be tested, not assumed from that example. | Product/pricing pages advertise 5,000 free records/month without a card and PAYG USD 1.50/1,000 records, with monthly spending limits. Confirm the exact collector entitlement and billing in the account before any run. | Preferred first bounded trial candidate; not an approved production provider yet. |
| Scrapingdog Job Overview | GET /jobs accepts job_id; a successful detail request costs five credits. The reviewed reference did not provide an output schema sufficient to establish full-description/date completeness. | Pricing page advertises 100 free credits (20 detail requests by calculation); initial monthly Lite plan USD 40. | Small trial possible, but the monthly minimum is unattractive for the present volume. |
| Apify automation_craft/linkedin-job-details-scraper | Community-maintained Actor advertises URL/ID input, full text, posting-date provenance and explicit failure/closed states without LinkedIn login. These are maintainer claims. | Actor lists USD 0.20/1,000 jobs on Free plus USD 0.001/start per GB, with optional company charges. Apify advertises USD 5 Free credit. At review, the Actor showed 86 total users and no ratings. | Low-price reserve candidate; maintenance and actual results need evaluation. Do not equate the platform's reputation with this Actor's reliability. |
| Exact employer posting | Reuse an actual application/original URL or verified exact posting association where available. Employer/title similarity alone cannot link two postings. | Access terms and implementation vary by site; no universal coverage established. | Complementary source, not a prerequisite that blocks LinkedIn observations until an employer board is found. |

At the previously observed rate of 106 newly stored LinkedIn vacancies/week, a four-week scenario is 424 first acquisitions/month. At USD 1.50/1,000, that is approximately USD 0.64 for acquisitions before any free allowance, taxes, refreshes or other charges. This is arithmetic, not a monthly forecast: actual volume, returned records and retry/recheck policy change consumption. Do not pay to refetch every posting on every weekday run.

Recommended decision: authorize a small Bright Data trial only after confirming the account's free entitlement, spending controls and applicable storage/display terms. Reuse the eight diagnostic identities if approved and still available; send canonical public posting URLs only, without Gmail IDs, message bodies, owner criteria or feedback. Confirm exact returned job identity, complete requirement/responsibility text, publication-date origin, location/arrangement evidence, failure/closure distinction and actual billed records. No LinkedIn account password or cookies should be supplied. Accept only a trial-sized number of records, inspect outputs outside Git, and agree a production provider/budget after reviewing results. Provider delivery is not proof of legal work-country permission, and provider marketing is not independent permission to reuse all content. Review applicable terms before integration; this report makes no legal-compliance determination.

Sources reviewed:
- [LinkedIn Job Posting API overview](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/overview)
- [Bright Data LinkedIn Jobs product and URL request example](https://brightdata.com/products/web-scraper/linkedin/jobs)
- [Bright Data pricing](https://brightdata.com/pricing/web-scraper)
- [Bright Data agreement](https://brightdata.com/license)
- [Scrapingdog Job Overview reference](https://www.scrapingdog.com/documentation/scrape-job-overview/)
- [Scrapingdog pricing](https://www.scrapingdog.com/pricing/)
- [Apify Actor documentation and pricing](https://apify.com/automation_craft/linkedin-job-details-scraper)
- [Apify platform pricing](https://apify.com/pricing)


### Owner-approved Bright Data free-account trial — 2026-11-28

The owner registered the account and returned browser control. The account displayed 5,000/5,000 free credits, no payment method, a promotional balance of USD 2 and Pay as you go. No card, funds or recurring collection was added by the planning chat. The first eight-URL request failed before snapshot creation with `Customer is not active`. Billing subsequently displayed Active; one retry of the same eight public canonical URLs created one completed snapshot. No Gmail IDs, mail bodies, owner profile or feedback were submitted.

The provider log reported eight inputs, seven successful records, one `dead_page` error, 87.5% success and five seconds collection time. The downloaded JSON contains seven job records and one error record. All seven returned job IDs match the approved sample. Plain descriptions range from 3,720 to 6,978 characters, with formatted descriptions and source locations also returned. This establishes materially richer content than the stored alert teasers; it does not establish complete or independently correct extraction of every requirement. The error does not independently confirm vacancy closure. Returned records are not ordered like the input; match by job ID/input URL.

All seven jobs include relative posting text and a provider `job_posted_date`. The timestamps mirror collection time minus the reported day/week offset, consistent with derivation from relative text rather than independently sourced exact publication instants. Preserve the wording and retrieval reference time; label precision/derivation honestly rather than presenting the timestamp as an exact employer publication time. Check availability semantics against explicit source evidence before mapping the provider flag into open/closed status.

JSON was downloaded outside Git to the owner's Downloads directory. Browser download handling initially timed out; the completed snapshot was subsequently downloaded through its log menu without another collection. The displayed credit counter still showed 5,000/5,000 at the last observation; actual accounted consumption/billing was not independently reconciled after the run. No application code, AWS deployment or production vacancy rows were changed. Production integration, provider-use terms and budget remain decisions after reviewing this bounded trial.

### Local implementation follow-up — pending verification

The [enrichment implementation guide](PHASE_9C_LINKEDIN_ENRICHMENT.md) records the official async API contract, separate attempt/request/time limits, uncertain-submission reconciliation, V30 evidence/normalization, narrow reader grants and the disabled release sequence. Source changes and synthetic regressions are locally prepared; 26 unit and 67 integration Java tests passed across approved focused runs after the recorded test-only corrections. Page/infrastructure checks remain pending. The owner trial above remains the only provider evidence; no application/provider/AWS run is implied. Country-v1 and the outstanding LinkedIn shortlist/feedback limitations remain unchanged.

### Planning-review follow-up — revised local model, untested

The owner approved a manual provider-accounting checkpoint without a billing-privileged runtime key, durable protected-page decision requests, and upper invocation bounds of five ten-URL batches / 48 HTTP calls / 150 seconds. The local revision also retains mixed v2/v3 source evidence without treating absent/incompatible assessments as negatives, and prefers cleaned full descriptions over labeled summary fallback. Prior Java results do not verify these changes. The [implementation guide](PHASE_9C_LINKEDIN_ENRICHMENT.md) records accounting limitations, explicit paid approval, migration/grant dependencies and pending verification. No live billing read, provider collection, production refresh or deployment occurred.

### Current-revision local verification — 2026-11-29

Focused Java (24 unit/21 integration), Python/page/grants (57 selected cases across approved runs), Node (5), infrastructure contracts (8), scoped HCL formatting and isolated init/validate passed. The initial Python fixture failures and formatter failure were corrected only after the recorded approvals. Runtime app-role free/paid budget permission paths are covered. Exact commands/results and historical attempts remain in the [implementation guide](PHASE_9C_LINKEDIN_ENRICHMENT.md). Independent diff review and all cloud/security release gates remain pending; this does not close Phase 9C or resolve country/feedback behavior.

## Step 1: source-backed LinkedIn location assessment (local preparation)

Prepared on `codex/9c-linkedin-geography` from merged PR #78. This is a local,
review-pending change, not evidence of enrichment deployment or AWS acceptance.
No provider request or production refresh is part of this increment.

**Interpretation.** A dedicated, current role-location field has the same meaning
for LinkedIn as for Greenhouse/Lever: it supports the role's work location, never
the owner's personal immigration/work authorization. Country names in arbitrary
company text, headquarters, generic remote scopes and short stays abroad do not
establish ongoing work-country support. Working arrangement remains a separate
source claim. Deterministic English role-bound statements are recognized narrowly;
unrecognized/contradictory restrictions stay `UNKNOWN` with their source, field
and bounded excerpt. This is not multilingual legal or natural-language analysis.

| Synthetic evidence | Advertised geography / arrangement | DE | AT |
|---|---|---|---|
| Dedicated `Berlin, Germany` | Germany / unknown | CONFIRMED | UNKNOWN |
| Dedicated `Vienna, Austria` | Austria / unknown | UNKNOWN | CONFIRMED |
| Dedicated `Germany (Remote)` | Germany / remote | CONFIRMED | UNKNOWN |
| Dedicated `Austria (Hybrid)` | Austria / hybrid | UNKNOWN | CONFIRMED |
| `Remote Europe` or `Worldwide`, no country list | Europe or Worldwide / remote if stated | UNKNOWN | UNKNOWN |
| Role explicitly permits ongoing work from Germany and Austria | Preserve advertised geography | CONFIRMED | CONFIRMED |
| Remote work explicitly limited to France | Preserve advertised geography | UNKNOWN, restriction retained | UNKNOWN, restriction retained |
| Berlin role; Austria allowed only for 12 weeks/year | Germany / as stated | CONFIRMED | UNKNOWN |
| Acquired posting Germany; compatible card Austria | Conflicting claims retained | UNKNOWN | UNKNOWN |
| Headquarters mention, missing location or unsupported wording | Unknown unless a dedicated field supports it | UNKNOWN | UNKNOWN |

The decision table is encoded in synthetic tests. The five LinkedIn country-policy
unit tests passed in the approved focused run; the affected PostgreSQL regressions
passed after the two fixture-only corrections described below. A placeholder title and absent description still cannot establish
role relevance merely because location is known.

**Evidence selection and fingerprint.** Alert observations use their own card only,
matched by vacancy and LinkedIn job ID. Acquired observations may use the latest
card for that exact vacancy/job whose original email timestamp is no later than
acquisition (`fetched_at`, source ID tie-breaker). Later mail cannot silently amend
an earlier acquired observation. Card and acquired location conflicts are retained,
not silently resolved. Only selected card source ID/location extend Java's existing
LinkedIn revision; other sources retain their exact revision contract. Intake writes
the card before constructing its outbox snapshot, so both paths use the same input.

**Currentness audit.** Default rules evaluation selects `rules-linkedin-location-v1`
with `country-linkedin-v1` for LinkedIn; other sources retain `rules-v3/country-v1`.
Scheduled sweeps, manual rules evaluation, SQS evaluation/receipt identity, Java
shortlists, page cards, Source Report and diagnostic SQL select the applicable pair
by source. Explicit legacy/extraction modes retain their prior country behavior;
they do not acquire the new location interpretation in place. Historical evaluations
and receipts remain stored. Old LinkedIn results are stale until a later approved
bounded normal evaluation sweep; old SQS messages are not automatically replayed.
Feedback validation is audited for the correct pair, but LinkedIn feedback remains
disabled in both the page editor and server validation in this increment. Existing
non-LinkedIn feedback behavior, dates, filters and authorization are unchanged.

**V31 and grants.** V29 already covers vacancy content, source payload and link
changes. V31 only closes the separately stored card-location gap: insert/update/
removal of selected compatible card evidence invalidates the input projection under
the vacancy lock. Unchanged replay, title-only card edits and unselected card changes
do not invalidate it. A new/changed source link still follows V29's existing rules.
No historical rows or full-table fingerprints are rewritten by the migration.
The only new page-reader permission is `SELECT (country_evidence)` on
`public.vacancy_evaluations`; no raw mail/payload or writer grants are added.

**Later reviewed rollout (do not execute during implementation).** Use the shared
Phase 9C release window: one reviewed image with V30/V31, exact-image security scan,
migrations before runtime switching, and the existing page package deployment.
Using the existing reviewed account/cluster/migrator/reader environment variables,
the additive, metadata-checked upgrade is:

```sh
python3 infra/page/upgrade_reader.py --country-evidence
```

Run this column-only step before `--enrichment` if the PR #78 projection is not yet
granted. In that case it verifies just the new column under the reader; the already
reviewed `--enrichment` step then verifies both profiles' complete page queries.
When enrichment grants already exist, `--country-evidence` verifies both page
queries itself. Both paths reject unexpected SELECT/write privileges. Review/approve any normal bounded rules
sweep separately; it uses stored evidence and makes no historical acquisitions.
Before that sweep, the page may show `STALE` or `INPUT_REFRESH_REQUIRED`, not queued
or failed processing. Verify representative LinkedIn DE/AT locations, explicit
restrictions/conflicts, unchanged career-board results, Source Report counts and
continued LinkedIn feedback gating after deployment. Do not infer success from
these local plans. Roll back application/page packages together if necessary;
retain additive V31 and historical data, and refresh projections using the selected
application version before treating results as current. No production repair or
backfill is authorized here. Feedback availability and further 9C browsing changes
remain separate follow-ups before Telegram.

### Local verification, 2026-11-29

The first focused Maven run passed 23 unit tests and executed 84 integration tests
with one failure and three errors: a stale expected migration count (30 versus 31)
and retained Gmail message fixtures causing duplicate keys. Only those fixtures
were corrected. The approved affected rerun passed all 25 `RuleEvaluationIT` and
`LinkedInCountryEvidenceIT` tests. The other 59 integration tests and 23 unit tests
retain their passing results; they were not repeated. This is combined focused
evidence, not a full-suite or PR Quality Gate result.

The sequential page/SQL/permission suite passed 60 tests; Node presentation passed
6 tests. Python syntax, the added documentation link/anchor and `git diff --check`
passed. No AWS/Bright Data request, image build/scan, deployment, production refresh
or full Maven suite ran. PR CI, exact-release-image security checks and separately
approved cloud acceptance remain pending; Phase 9C is not complete.

P2 geography review follow-up: the shared SQL location projection now covers the
same supported single-country city/location forms (including Munich/München,
Hamburg and Graz) and uses the compatible card when an acquired posting omits
location. Vacancy cards and Source Report geographic filtering use that same
fallback; the shared Market Analysis projection follows it too. Europe/Worldwide
and ambiguous/multi-country labels remain distinct/unknown as appropriate, with
no profile-country or eligibility inference. The first affected SQL run executed eight tests with one failure because the new
fixture omitted the enrichment work parent rows; the existing helper truncated
PostgreSQL stderr behind cascade notices. Only the synthetic fixture was corrected.
The approved affected rerun passed all eight SQL tests in 7.792 seconds (exit 0),
including reader-role projections and report filters. Separate full PostgreSQL
error capture was enabled outside the repository; no further failure occurred.
`git diff --check` passed. Java, V31 and grants
are unchanged, so the successful Java and permission evidence is retained. The
previous 60-test Python result describes the pre-follow-up revision.

### PR #79 Sonar correction (locally verified; remote analysis pending)

The saved analysis reports one reliability BUG and twelve maintainability findings,
not thirteen vulnerabilities. The correction replaces the trimming regex with a
bounded linear scan, normalizes only location-matching inputs to NFC and maps the
existing German aliases without expensive canonical-equivalence regex matching.
The shared SQL geography helper also normalizes to NFC; original evidence and
fingerprints remain unchanged. Small named role-statement patterns retain the
original text order, extraction bounds and non-overlap semantics through cached
matchers. Cohesive helpers retain restriction/prohibition precedence, temporary
allowances and conflicts. Policy identities, history, grants and transactions are
unchanged. The approved focused verification passed 30 unit and 35 isolated
PostgreSQL integration tests (no failures/errors/skips; 13.659 seconds). The single
affected SQL Unicode/geography regression passed under the reader role (2.236
seconds), and `git diff --check` passed. No other suites ran for this correction.
Remote PR CI/Sonar must still confirm actual rule/complexity closure and the Gate;
local tests do not establish a green remote analysis.
