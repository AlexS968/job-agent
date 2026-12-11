# Phase 10.2: LinkedIn salary facts and alert-link evidence

## Owner UI acceptance and observation disposition — 2026-12-10

Release 24ce0895 completed successfully in GitHub run 48549659180 (prepare/deploy
SUCCESS). The owner accepted 4/4 website checks: icon, posting new tab, conditional
Apply new tab and normal operation after return. These checks are not a full
physical-phone/layout audit or real-data closure of the LinkedIn bugs.

The authorized bounded SELECT found 0 eligible post-V49 work items, 0 acquired v2
salary examples and 0 saved alerts received after the parser release. Private
window/limit/evidence record: /private/tmp/job-agent-phase10-2-acceptance-check/.
An expired AWS session initially prevented execution; after login, the fixed SELECT
succeeded, with a DatabaseResumingException and the permitted identical retry.
No write, mailbox read, acquisition, repair or replay was performed by this check.

The owner permits pure offline 10.3 A now. BUG-001/003 stay OPEN — deployed,
awaiting suitable production observations. Recheck at every checkpoint close,
after deployment where one exists, reusing existing evidence first. Record
PASS/FAIL/NO_SUITABLE_DATA; do not poll in the background or collect to manufacture
acceptance. Use the exact MASTER_PLAN protocol and retain any broader-read gates.
This supersedes old pending-review/release wording below for the deployed scope.

## Final website/incident-link increment — 2026-12-09

This section supersedes earlier publication/deployment and missing-local-evidence
statements below; those remain historical evidence. Verified starting point:
`main`, `0d022587d2a1cd165327a10025f9854d4ea74d98` (merged PR #118).
Working branch: `codex/phase10-2-links-brand`. The owner's modified MASTER_PLAN and
accepted Phase 10.3/10.4 planning documents are preserved byte-for-byte and included
in this working PR. No Phase 10.3 implementation is included.

### Deployment versus salary acceptance

The owner reports V49 deployed. This task did not inspect a deployment receipt or
production Flyway history; it does not claim independent deployment verification.
PR #118's merge and that deployment are distinct from BUG-001's still-pending
**genuinely new-content salary acceptance**. Synthetic checks or historical display
cannot close it. The existing BUG-001 reminder is unchanged.

### BUG-003: actual evidence recovered, narrow correction prepared

After explicit approval, one bounded Data API SELECT identified the incident by
2026-12-01 observation, nine recognized cards and the already documented incident
posting identity (LIMIT 2; exactly one match). The retained row has nine durable
cards, eight historical unsupported links and NEEDS_REVIEW. One Gmail full-message
read recovered the original message. No search of other mail, attachments, redirect
following, intake, repair, replay or production write occurred.

Only anonymized HTML anchor routes/order were retained in
`src/test/resources/linkedin-alert-incident-2026-12-01-anonymized.html`.
Posting/alert IDs, labels and every tracking value were replaced; no email text,
headers, recipients or private identifiers were committed or printed. MIME was
processed in memory, then discarded. Private metadata remains outside Git (0700
parent, 0600 file).

The retained HTML subset has 20 posting anchors for nine distinct, already supported
numeric posting IDs; two alert-management anchors; and eight already supported
search/alert-navigation anchors. The remaining management form is
`https://www.linkedin.com/comm/jobs/jam/manage/<10-decimal-digit-alert-id>`.
It is navigation, not a posting. The parser now ignores precisely this observed
management shape on an already allowed HTTPS host, without credentials/ports, and
only without jobId/currentJobId identity parameters. Unrecognized paths and numeric
identity conflicts remain unresolved. No speculative posting-link form was added.
The historical eight unsupported occurrences are not claimed to have all arisen
from this HTML subset; no full-MIME replay or historical-row rewrite was performed.

The regression imports the anonymized routes with two synthetic preexisting
postings: nine cards/seven new vacancies, COMPLETE, durable deduplication on replay.
Adding an unresolved posting link preserves all nine cards and NEEDS_REVIEW, also
on replay. BUG-003 is **implemented and locally verified, pending independent
review and release**, not yet a production closure. The old incident row remains
historical; this increment does not repair it.

### Website links and brand delivery

All existing outbound anchors (posting title, conditional Apply, stored report
examples) now share HTTPS/host/no-credentials/control-character/length validation
(previously duplicated for Apply and not shared by all anchors), and use `target="_blank" rel="noopener noreferrer"`. Invalid/missing
links remain absent, with plain title/report text. Internal navigation is unchanged.
409 refresh and Details use the same renderer; pending payloads, complete reason
sets, session recovery and decision handling are unchanged.

The approved PNG is reused byte-for-byte. `brand-icon.png.base64` is a deterministic
base64 representation of `docs/design/telegram-job-agent-ai-avatar.png`, necessary
for Terraform's text-content archive sources. A focused test enforces equality.
Both Terraform and release packager include it. GET `/?asset=brand-icon` uses the
existing public root route, served as image/png with isBase64Encoded=true. Only the
exact asset query dispatches the image; other root/session queries retain HTML.
The CSP adds only `img-src 'self'`; script/style/connect rules remain unchanged,
with no remote host or data: allowance. The decorative 40x40 img has empty alt next
to the visible brand. No API route resource, IAM change, plan_scope exception,
activation change, service or always-on resource is added. Cache-Control remains
no-store (N2). The evidence limits above remain unchanged (N3). Local Chrome at 320/375/1280px loaded it without CSP/JS errors
or document overflow; this is a local preview, not physical-phone acceptance.

### Executed checks and history

From `/private/tmp/job-agent-phase10-2-links-brand-work`:

- `node --test infra/page/tests/presentation.test.js`: 43/43 passed, including real
  renderer unsafe/missing links, report examples, Details and 409 refresh attributes.
- `node --test infra/page/tests/session-app.test.js infra/page/tests/read-recovery.test.js infra/page/tests/browser-session.test.js`:
  32/32 passed, covering pending requests, reason sets, focus/session and navigation.
- `PYTHONDONTWRITEBYTECODE=1 /private/tmp/job-agent-working-message-evidence/sdk-venv/bin/python -m unittest infra.page.test_handler.PageTest.test_brand_asset_is_exact_approved_png_in_both_archives_and_handler`:
  1/1 passed; the actual release zip was extracted and its handler executed. PNG
  bytes, MIME/base64, CSP, markup and Terraform/release file parity were checked.
- Same real-SDK Python, `-m unittest infra.release.tests.test_core infra.page.test_handler.PageTest.test_quality_is_owner_only_profile_scoped_and_bounds_examples infra.page.test_handler.PageTest.test_feedback_stale_or_failed_write_never_claims_success`:
  10/10 passed. boto3 1.43.123 imported; no SDK/cloud operation was simulated as live
  validation. Handler SDK calls were mocked/asserted absent where appropriate.
- Approved `docker image inspect postgres:17.11-alpine testcontainers/ryuk:0.14.0 --format '{{.RepoTags}} {{.Id}}'`:
  both local images available. Initial sandbox socket denial was corrected through
  technical escalation; no image was downloaded.
- Approved `TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 ./mvnw -o -B -Dtest=LinkedInAlertParserTest,LinkedInIntakeIT test`:
  clean first test run, 43/43 passed (19 parser + 24 intake), zero skipped/failed.
  The log confirms the actual LocalImagesOnlyPullPolicy and local PostgreSQL 17.11.
  No dependency download, image build/push or broad suite was run.
- Installed Chrome/CDP, loopback-only preview through the real static handler:
  320/375/1280px, exact PNG loaded at 40px, no document overflow or CSP/JS errors.
  Initial sandbox bind denial was corrected with technical escalation. Synthetic
  navigation visibility was used; no owner authentication/API acceptance is claimed.
- Final working-tree whitespace checks include untracked files. No migrations,
  salary/evaluation/Telegram suites or scan were repeated: these contracts did not
  change. Remote CI/Sonar and production acceptance were not run in this task.

Read history: two initial CLI attempts failed (sandbox and then external); the
wrapper had over-redacted stderr, so their precise AWS causes are not established.
An explicitly approved corrected diagnostic repeat succeeded: one incident match,
then one Gmail read. No successful query/message read was repeated. A memory-cleanup
helper initially rejected an unserializable value; it was corrected to null without
another external read or test rerun. No code/test failure occurred.

### Narrow brand deployment correction — 2026-12-09

The initially proposed `/brand-icon.png` route was incompatible with the existing
release scope and bootstrap API permissions. It has been removed; only the
preexisting root route is used. Neither IAM, plan_scope nor activation configuration
was broadened. PNG bytes, binary encoding, same-origin CSP and archive parity are
unchanged. Root requests with absent, unrelated or session queries still serve the
page; a mixed asset/session query also serves HTML. N1 now describes newly shared
validation accurately; N2 no-store and N3 evidence limits are retained.

Focused verification: packaged PNG/handler and root-query regressions, existing
session-context regression and release-core checks passed (11 tests). Tracked and
untracked whitespace checked. Parser/Maven/Docker and browser layout checks were
not repeated: this correction changes only dispatch, markup, route declaration
and their tests/docs. Earlier browser measurements apply to the unchanged layout,
not independent validation of the corrected query URL in a live deployment.

### Review, release and acceptance

Request **one narrow independent review** of the changed parser/navigation, real-case
anonymization, outbound links and asset packaging/CSP. Preserve all agreed documents.
Do not repeat the project audit or closed salary findings.

After owner publication, use the existing automated pipeline for one real coordinated
increment. The parser correction requires at most one immutable Java image build/push;
UI-only work alone would reuse the deployed image. No migration is added. Expect one
reviewed saved plan/apply and page archive update, with no new API route resource; preserve
all settings, privileges, intake boundary and historical data. No provider collection
or processing replay is needed for this UI acceptance. Verify outbound links after
Details/409 refresh and draft retention, plus icon/header on desktop/narrow screens.
BUG-001 new-content acceptance and its reminder remain independent and open.

## Scope and baseline

Implementation base `198db9e68c31f5aba552d0c0fd820f67ab8db4ec`, branch
`codex/linkedin-salary-alert-links`. Preserve the six uncommitted Phase 9 closeout
documents. Implementation is uncommitted in that branch; no publication or deployment.

## PR #118 Sonar correction — 2026-12-09

Base `e4477af5266dcf4d600da77215da4460cbf0882d` includes the committed Telegram
null-unknowns fix. This focused correction leaves that code/test, the closeout
documents, migrations, runtime contracts and pipeline/IAM untouched. It addresses
the 31 downloaded findings in `/private/tmp/job-agent-pr118-sonar/issues.json`;
per-issue mapping is retained privately in `correction/issue-disposition.json`.
The earlier READY FOR COMMIT disposition applies to the reviewed F1–F6 scope;
this subsequent Sonar correction requires its own narrow review. No new remote
analysis was run or inspected, and the Sonar Quality Gate is **not confirmed green**.
No rule suppression, Quality Gate change or coverage exclusion was added.

### Implementation and Unicode decision

- Constants remove the duplicated salary/status/evidence literals. Parser helpers
  preserve numeric conflict rejection, invalid-query tolerance and decoded paths.
- Extractor helpers separate line joining, numeric range parsing, source-word
  matching and accumulation; no loop-counter mutation, multiple continues or nested
  status ternaries. Numeric regex factors the common decimal suffix and has one k
  alternative; currency boundaries no longer repeat case-equivalent classes.
- Human matching uses an NFC comparison view, Unicode case semantics and code-point
  word boundaries, including combining marks. Diacritic-bearing German keywords
  are matched as normalized literal words rather than canonical-equivalence regexes.
  Original evidence keeps its source spelling, including decomposed characters.
  CANON_EQ is deliberately avoided: normalization precedes matching instead of
  expanding canonical alternatives inside regex on untrusted descriptions.
- Currency codes/digits remain explicit ASCII forms; no NFKC/confusable folding
  turns fullwidth USD or long-s variants into confirmed ISO currency evidence.
  The existing 100,000-character inspection bound, 64,000-byte facts limit, statuses,
  amounts/periods, OTE/base ambiguity, provenance and facts/policy-v2 contracts remain.
- Unicode tests cover NFC/NFD and uppercase German, multiline heading/period joins,
  supplementary-letter/mark boundaries, currency confusables, NBSP grouping and a
  bounded combining-text description. Range tests retain currency prefixes, compact
  `80to120` and extra-amount ambiguity. The exception-test lambda has only one call.

### Executed focused checks

Owner-approved sequence in `/private/tmp/job-agent-pr118-sonar-work`:

```sh
docker image inspect postgres:17.11-alpine testcontainers/ryuk:0.14.0 --format '{{.RepoTags}} {{.Id}}'
TESTCONTAINERS_PULL_POLICY=com.alexs.jobagent.LocalImagesOnlyPullPolicy TESTCONTAINERS_RYUK_CONTAINER_IMAGE=testcontainers/ryuk:0.14.0 ./mvnw -o -B -Dtest=LinkedInSalaryFactsExtractorTest,LinkedInAlertParserTest,RuleEvaluationPolicyTest,LinkedInEnrichmentIT test
```

Clean first Maven run: **69 passed, 0 failures/errors/skips**, 9.732 seconds:
extractor 14, parser 17, policy 9, LinkedInEnrichmentIT 29. Existing local PostgreSQL
17.11/Ryuk 0.14.0 only, real LocalImagesOnlyPullPolicy, Maven offline and container
cleanup. No image/dependency download, provider/AWS/Telegram call or deployment.
No behavioral tests failed. Final literal inspection found three newly repeated
words; constants were extracted and only the affected extractor suite repeated:
14/14 passed in 3.515 seconds. This does not add to the 69 distinct cases.
Migration-count suites
were not rerun because migrations are unchanged. Strict patch/working-tree
whitespace and final source/hash checks are recorded at transfer. Remote Sonar
closure remains pending the owner's publication and new analysis.

Exact logs, per-issue mapping and source hashes:
`/private/tmp/job-agent-pr118-sonar/correction/`. Request narrow review of these
refactorings, Unicode/provenance semantics and the supplied 31-finding disposition;
do not reopen the whole-project audit or claim BUG-001/003 accepted or closed.

## Final independent review disposition — 2026-12-09

Owner-supplied consolidated final review: **F1–F6 resolved; READY FOR COMMIT**.
N1–N4 and G1 are retained as non-blocking limitations under their existing review
identifiers; this disposition does not claim that they were implemented or removed.
No additional audit or test run was performed to record this decision.

**L1 — future facts repair/backfill:** a repair or backfill must introduce a new
facts/evaluation-policy version or change an evaluation revision input. Otherwise
the cached evaluation may remain unchanged even after facts are repaired. This is
a limitation to account for when separately scoping future repair; no historical
repair, backfill, reevaluation or recovery operation is authorized here.

BUG-001 remains open pending its existing genuine new-content acceptance; synthetic
fixtures and historical display do not close it. BUG-003 remains open pending the
actual incident hrefs/evidence and its existing acceptance requirements. READY FOR
COMMIT is a source-review disposition, not deployment approval or bug closure.
The earlier review requests below are retained as historical handoff evidence and
do not request another review. All unrelated changes and Phase 9 closeout documents
remain preserved for publication through the owner's normal workflow.

## Current review corrections F1–F6 — 2026-12-09

These corrections supersede conflicting details in the earlier implementation/test
history below. None has been deployed; V49 remains unapplied. BUG-001 is not closed
by synthetic checks or by displaying a historical record. New-content production
acceptance remains separate. BUG-003 still lacks actual incident hrefs.

| Finding | Disposition and focused proof |
| --- | --- |
| F1 | Restored decoded-path compatibility and ignore empty/non-numeric query values when a valid path ID exists. Conflicting numeric IDs and unsafe URLs remain rejected. Parser regressions passed. |
| F2 | Removed the Telegram boundary lookup from storage. Enrollment remains insert-only opt-in, existing rows false; no upgrade/reclassification. An integration case stores facts without a Telegram boundary. |
| F3 | Evaluation loads the same persisted `source_item_facts` as projections; no evaluation-time extractor. Missing/failed/wrong-version facts mean UNAVAILABLE / SALARY_FACTS_UNAVAILABLE, not absent pay. A fault-trigger test proves acquired content, evidence and work commit, then another invocation makes no new provider submit. |
| F4 | Specific non-comparable/unresolved/unavailable copy in EN/DE/RU; established amounts and BASE remain visible. Website salary copy uses the document language (English default); this does not add whole-site translation or a language picker. Telegram uses its existing locale. Backend English explanation no longer has the duplicate overriding key. |
| F5 | Amount-adjacent lower bounds; German decimals/thousands, k, hour/month, multiline, upper-bound and OTE/base cases. Unsupported OTE/upper bounds remain unresolved. A known BASE claim can remain visible with unresolved OTE and both evidence fragments. Context-free annual USD range is explicitly synthetic. |
| F6 | V49 checks exact prior token counts and all replacement postconditions for V43 selection and V45 card. Seven corrupted-definition scenarios abort atomically, retaining both function bodies; valid rewrite preserves ACLs/owner/security settings. |

Facts/evaluation semantics are now `linkedin-salary-facts-v2` /
`rules-linkedin-salary-v2`; the earlier unshipped v1 proposal is superseded.
Future extractor semantic changes require facts and evaluation version changes,
matching SQL consumers/projections and regression expectations. Content-v2 and
insert-time eligibility are unchanged; alert-v1/content-v1 keep their prior policy.
V3 integration checks prove distinct revisions and evaluation IDs for alert-v1 and
content-v2 while retaining the historical evaluation.

### Transaction and failure behaviour

HTTP submit/progress/download stay outside the apply transaction. The existing
snapshot binding is durable before download. Apply commits content/evidence,
ACQUIRED work and outbox together; facts INSERT runs behind a nested savepoint.
An extraction/store failure emits only LINKEDIN_SALARY_FACTS_STORE_FAILED and leaves
facts unavailable, without poisoning the outer transaction. The batch finishes
APPLIED; reserve excludes ACQUIRED work. No new paid submission, automatic facts
repair, historical re-extraction or backfill follows. A whole-apply rollback instead
leaves the existing RUNNING snapshot available for retrieval; it does not authorize
a new purchase. Missing facts remain explicit until separately reviewed correction
or genuinely new source work, not a claim that the source omitted salary.

### Current checks and execution history

- Presentation: website 41/41; Telegram browsing 21/21; handler explanations 2/2.
- Initial agreed Maven verify: 49 unit cases passed, 144 DB cases were blocked by
  V49's incorrect expected selection-IN count. This was a failed run, not acceptance.
  Corrected the expected count from actual prior definitions: selection [1,0,0,1,0],
  card [2,1,1,2,1]. Already passing unit classes were not repeated.
- Correcting Maven verify: 144 DB tests + 21 BatchStartupIT, zero failures/errors/skips.
  Includes all seven migration-count classes. Final evidence-preservation change
  repeated only the affected extractor class: 8/8 passed. Across these runs, 214
  distinct Java cases have successful results; there was no clean single 214-case run.
- PostgreSQL main 5/5 (3.819 s), reordered 5/5 (3.830 s). Actual production website
  SELECT runs as page_reader; existing worker entry-point/Back ACL checks run as the
  runtime role, without granting direct access to private helper functions/tables.
  These cover facts projection/context, V49 failure rollback, shared reasons and
  exact retry. Old/source policy distinction and review-v1 remain intact.
- Real Python/SDK environment reused; no SDK replacement or dependency installation.
  Local postgres 17.11, Ryuk 0.14.0 and ElasticMQ 1.7.1 only. Maven offline with actual
  LocalImagesOnlyPullPolicy; Python --pull=never and cleanup. No downloads.
- An early local source-generation placeholder error caused node --check to fail;
  it was corrected before the 41-test presentation pass. No production operation.
  Exact commands/logs are in `/private/tmp/job-agent-linkedin-review-evidence/`.

### V1 real description — evidence gap and proposed read only

The known historical trial is vacancy 1090 / LinkedIn job 4494520788, content-v1,
with 1,903 retained description characters. The referenced private
`acceptance-acquired-description.json` was not found in the retained local release
or private evidence locations. No private description was printed/exported or
silently reconstructed. The USD fixture is synthetic, not a real-description test.

If separately authorized, execute only the following protected Data API SELECT
using the existing profile/account/cluster/migrator configuration. The evidence
vacancy_id is a primary key, so zero or one matching record is read. Consume the
result privately for an offline extraction check; do not print/export its text or
evidence fragments. No collection/provider call, historical persistence or reevaluation.

```sql
SELECT si.raw_payload->>'description' AS description
FROM public.linkedin_enrichment_evidence e
JOIN public.source_items si ON si.id=e.source_item_id
WHERE e.vacancy_id=1090
  AND si.listing_namespace='linkedin'
  AND si.listing_id='4494520788'
  AND si.input_version='linkedin-posting-content-v1';
```

This read was not executed under the current task. A missing match does not
authorize a replacement acquisition. BUG-003 separately needs actual rejected
hrefs and minimal anonymized card context; neither synthetic parser tests nor the
salary description proves those forms.

### Narrow independent re-review

Inspect only F1–F6, V3 and the affected tests/SQL. Verify the persisted salary
contract/failure semantics, enrollment-only opt-in, parser compatibility and strict
migration rewrite guards; do not repeat a whole-project audit. Treat reported
checks as declared evidence. The final review disposition above supersedes this earlier request; new-content
release acceptance remains pending. Keep BUG-001/003 open at the appropriate evidence boundary. No production,
provider, deployment, commit/push/PR or historical operation is authorized here.

## Contracts prepared

- `LinkedInSalaryFactsExtractor`, `linkedin-salary-facts-v2`: deterministic extraction
  from acquired `description`, independently of Himalayas API fields. Store amounts,
  explicit currency/period and original bounded source fragments. No currency
  conversion, annualisation, paid LLM or profile changes.
- Status is ABSENT, AMBIGUOUS, CONFLICTING or STATED. Evaluation separately distinguishes
  stated but non-comparable pay (`SALARY_NOT_COMPARABLE`) from missing evidence
  (`SALARY_UNKNOWN`) and unresolved wording (`SALARY_EVIDENCE_UNRESOLVED`). A bare
  dollar sign does not prove USD; incomplete/conflicting claims are not compared.
- New intake work only: V49 adds `salary_facts_eligible DEFAULT false` on the existing
  work table. Corrected intake sets it only on a new insertion; replay never upgrades
  an existing row. Existing pending work retains content-v1 and its original policy.
  New work emits `linkedin-posting-content-v2`.
- Enrollment is authoritative: `LinkedInSalaryFactsService` is called only for
  opted-in new work; it does not query Telegram or reclassify eligibility. No backfill entry point;
  original cached facts are not overwritten on retry. Nested savepoint storage
  follows the existing supplementary facts pattern and emits a constant safe
  diagnostic on failure. No historical extraction or reevaluation is scheduled.
- Additive V49 expands the existing source-facts constraint while retaining 64,000
  bytes and existing ACLs. The bounded shared projection gains salaryStatus; salary
  evidence remains Details-only. Existing Telegram functions retain their bodies,
  ownership and grants except the explicit current LinkedIn policy identity update.
- Content-v2 uses `rules-linkedin-salary-v2` in Java, website queries and Telegram
  SQL; content-v1/alert-v1 retain `rules-linkedin-location-v1`. Country policy, private criteria, review-v1/hash construction,
  account namespaces and exact feedback retry are unchanged. Existing evaluation
  identities remain current under their original contract; no existing description
  is re-extracted by the new contract. D1 remains unchanged.
- Website/Telegram show USD annual amounts even with a EUR preference, and separate
  unavailable comparison from unresolved source wording. Details retains evidence.

## BUG-003 evidence boundary

The retained incident summary proves nine recognized cards, seven created vacancies,
nonzero intake exit and review_required=1. The original alert MIME/HTML and the
specific rejected href values are not present in the retained local evidence.
The old `/private/tmp/job-agent-9c-release-387ed82/` directory no longer contains
its referenced acceptance-intake/raw-message artifacts. Existing parser fixtures
are synthetic and cannot establish the actual failed forms. No email/provider
request or redirect was performed to reconstruct them.

No new accepted form is added or claimed to resolve that incident. The narrow
validation correction rejects conflicting path/query job IDs, conflicting duplicate
query IDs and unsafe/malformed identities. A valid decoded posting-path ID remains
accepted with empty/non-numeric identity query values; only conflicting valid numeric
IDs reject the card. Previously supported decoded paths are restored. These are
hardening/compatibility corrections, not evidence of fixing the actual incident. Existing allowlisted HTTPS hosts, no credentials/ports, valid-card
retention, deduplication and truthful unsupported accounting remain required.
BUG-003 stays open until anonymized actual rejected URLs (and minimal card context
where needed) can be supplied from retained evidence. Do not assume short links.

## Earlier implementation verification history — retained, superseded by F1–F6 results

Executed using an isolated copy of the exact source plus preserved working documents
at `/private/tmp/job-agent-linkedin-salary-work`:

- Real Python 3.12.16 / boto3 1.43.123 / botocore 1.43.127: SQL harness import passed.
- `node --test infra/page/tests/presentation.test.js`: 40 passed.
- `python -m unittest discover -s infra/telegram -p test_browsing.py`: 20 passed.
- Two affected handler checks (source excerpt/bounds and truthful explanations):
  2 passed. Python AST / `node --check` passed.
- Approved local images present: postgres:17.11-alpine / Ryuk 0.14.0. No downloads.
  Maven logs confirm actual LocalImagesOnlyPullPolicy. Python uses --pull=never.
- Initial Maven 92/92 and PostgreSQL main 3/3 passed, before future-only gating was
  strengthened. After that correction, affected Maven ran 93 cases with two failures
  in LinkedInEnrichmentIT: an old fixture version and a missed v2 application-URL
  path. Both corrected; only that class repeated, 27/27 passed. The other 66 had
  passed in the preceding run. These are 93 successful case results across runs,
  not a clean second full-suite pass. Seven migration-count consumers changed
  48 -> 49; those classes were not rerun and remain for normal CI.
- Strengthened PostgreSQL main used actual LinkedIn v1/v2 fixtures, not a Himalayas
  stand-in: 2/3 passed, exposing missing v2 allowlists in Telegram card/context SQL.
  Corrected V49/page consumers; only salary test repeated, 1/1 passed. Final reverse
  run: 3/3 passed in 3.560 seconds. It exercises the exact website SQL as page_reader,
  both legacy/new policy admission, stable context, shared reasons and exact retry.
- Canonical salary period labels localized in Telegram; affected browsing repeated,
  20/20 passed. No SDK stub substitutes for the real SQL harness environment.
  Handler/HTTP doubles are synthetic checks, not live service validation.
- Whitespace (including new files), local links and source-copy identity are checked
  before handoff. Full failure/correction history is retained privately.

Exact commands, results and failure/correction history are retained privately under
`/private/tmp/job-agent-linkedin-salary-evidence/`. The narrow Maven command includes
extractor/policy/parser/adapter/service tests and LinkedIn enrichment/intake IT;
PostgreSQL covers the actual website projection, Telegram card/context and existing
shared-reason/exact-retry paths, followed in reverse order. No unrelated full suite.

## Release and review

The final independent review disposition above supersedes the earlier request
for review of this scope and its explicit BUG-003 limitation. Do not mark the two-bug goal complete
while the incident forms remain unavailable. Publish only through owner workflow.
The existing automated pipeline requires at most one image build/push, pending V49
migration, one reviewed saved plan/apply and compatible page/worker archives. Keep
current ordering, credentials, ACL scope, schedules and the intake boundary. No
extra always-on resource, provider access, historical operation or deployment is
performed here. Acceptance must use genuinely new acquired content; old records
are not repaired to manufacture evidence.

Illustrative stored claim (synthetic reconstruction of the confirmed pay span):
`{"version":"linkedin-salary-facts-v2","sourceField":"description","salaryStatus":"STATED","salary":{"minSalary":210000,"maxSalary":300000,"currency":"USD","period":"year","evidence":"Salary: USD 210,000–300,000 annually"}}`.
With a EUR/year preference the result is SALARY_NOT_COMPARABLE, not SALARY_UNKNOWN.

## Historical narrow independent review request

Review the uncommitted implementation and affected tests, preserving closeout edits.
Verify future-only work eligibility, content-v1/v2 and policy selection, salary
provenance/ambiguity/comparison, complete website/Telegram projection paths and
bounds, narrow ACLs, source-context/exact retry and parser conflict rejection.
Treat execution results as declared unless independently verified. BUG-003 remains
open without actual incident URLs. Return one consolidated finding list; no new
whole-project audit, cloud operation or broad rerun is requested.
