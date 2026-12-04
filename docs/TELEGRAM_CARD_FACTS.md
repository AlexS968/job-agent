# Telegram card correction — shared source facts, first reviewable increment

Base: `7df8331c402ee5866dc6766696627642726df0aa`.
Branch: `codex/telegram-card-facts`. Implementation is uncommitted and not deployed.
The existing release runbook edit predates this increment and is preserved.

## Diagnosis used

The owner's live screenshots established missing employer/pay/workload/description,
raw timestamps and repetitive unknown-field placeholders. One combined production
SELECT inspected the current stored observations for micro1 / Senior Software
Engineer, ANGEHEUERT / Java Backend Entwickler (m/w/d), and Rockstardevelopers /
Senior Fullstack Developer Java oder Kotlin. Aurora initially returned
DatabaseResumingException; the identical read succeeded after resume. No provider,
Telegram, production mutation or broad inventory was performed. No separate local
card diagnostic report was found; the owner screenshots and stored rows are the
concrete diagnostic evidence used here.

All three `himalayas-search-v1` payloads already contain companyName, description,
employmentType and country/timezone restrictions. The first two also contain
salary bounds, currency and period. The previous projection discarded those
facts and the importer stored an employer verification placeholder as the name.
Missing data is not evidence that the source omitted it.

## Shared facts and provenance

V41 adds source_item_facts keyed by the exact source observation. The deterministic
Java extractor reads structured API fields and saved HTML through existing Jsoup;
it makes no network or model calls. Intake persists facts in its existing source
transaction. Both the page and Telegram join the exact current source_item_id;
a new source revision never inherits an older observation's facts.

Employer name is a source claim; employerVerification remains UNVERIFIED. Existing
employer identities are not reassigned or merged. Salary preserves API range,
currency and original period. An explicit German lower-bound sentence qualifies
the equal API bounds as AT_LEAST; that sentence remains evidence. Country and
timezone restrictions remain source restrictions, separate from evaluation and
personal work authorization. An empty country array alone never means worldwide:
WORLDWIDE requires explicit Remote (Globally) wording. Remote wording and customer
visit/workation/payment conditions remain evidence, rather than eligibility rules.

Skills have original spelling, a normalized dictionary key, a local supporting
fragment and REQUIRED/PREFERRED/MENTIONED section attribution. Alternatives such
as Java or Kotlin remain in the fragment; section attribution does not mean every
alternative is independently mandatory. This is a finite deterministic dictionary,
not comprehensive extraction. No LLM, criteria or evaluation-policy change exists.

Facts are additive display evidence. The review-v1 context calculation, immutable
source content digest, namespaces, feedback history and prepared request UUIDs are
unchanged. SQL regressions verify context-hash equality and existing exact retry.
The reader has column-only SELECT; the existing trusted batch role can maintain
the cache. The worker receives no direct table grants or new EXECUTE functions.

## Backfill and release boundary

Prepared operator mode, not executed in production:

```text
--mode=himalayas-facts-backfill --after-id=0 --limit=100
```

This mode uses stored source_items only, orders by source ID and returns the last
source ID for the next chunk. Each bounded chunk is transactional; identical reruns
leave identical facts. It does not update raw payloads, vacancy/evaluation identity,
feedback, accounts or source acquisition. No new expiry or approval condition is
introduced. V41 itself performs no historical backfill.

A minimal separately authorized release needs the reviewed Java artifact with V41,
one migration run, the current reader's exact column grants (V41 grants them if the
role already exists), worker/page archive updates, and the bounded stored-data
backfill. No credential rotation, bootstrap or relinking is needed. Deployment,
production backfill, image build/push, scans and Terraform operations have not run.
Until backfill, existing observations lack the cached source facts; the UI still
uses available legacy title/location/description without unavailable-field spam.

## Bounded follow-ups

This first increment changes data and card rendering only. Main-list filtering and
stable snapshot counters are not included or claimed fixed. They need a separate
small reviewable correction on this same branch: current profile assessment,
explicit exclusion/non-candidate/expiry/rejection rules; a named uncertain list;
then persisted ordered list membership for position/total/undecided counts. A
ceiling plus a changing count is not an acceptable snapshot.

Recovery banners and pending-decision transitions are unchanged. The approved card
keyboard remains posting; details/collapse; interested/not-fit; clarification/next.
Source descriptions remain in their original language. Dates retain their kind:
publication or explicit update field; relative wording stays relative, conflicts
never become an invented publication date. Times are readable and explicitly UTC.

## Execution history

Focused command results and public before/after examples are appended after checks;
private execution logs are retained outside Git under /private/tmp/job-agent-card-evidence.

### Executed focused checks

- Local image presence confirmed for postgres:17.11-alpine, Ryuk 0.14.0 and
  ElasticMQ 1.7.1. No images were pulled.
- Three PostgreSQL tests passed in the approved order, then all three passed in
  reverse order: shared facts/context, C1 navigation with committed preceding
  fixtures, and C2 exact retry/uncertain delivery. Each command used one isolated
  container with --pull=never and harness cleanup. The facts test was subsequently
  strengthened with actual website SQL execution; its one affected repeat passed.
- Offline Maven with LocalImagesOnlyPullPolicy passed 116 Surefire tests and 21
  BatchStartupIT Failsafe tests (137 total). This includes facts extraction,
  transactional/idempotent stored-data backfill and all seven updated migration
  count assertions. Both JVM stages logged the configured local-images-only policy.
- After refining evidence clipping around late skill matches and selecting the
  complete explicit weekly-workload phrase, only HimalayasFactsExtractorTest and
  HimalayasIntakeIT were repeated: 24 tests passed. The seven successful migration
  classes were not repeated.
- Telegram offline tests: 58 passed before the final additional non-ASCII facts
  regression; final affected browsing file: 12 passed. Page handler: 38 passed;
  reader preparation: 11 passed; reader upgrade: 10 passed. Website presentation:
  30 passed, including the added shared-facts case. git diff --check passed.

### Preserved failures and corrections

- An initial fixture-directory creation omitted parent directories; fixture setup
  was corrected before the Java checks.
- System Python 3.8 lacks zoneinfo: the first browsing import failed. The formatter
  now uses standard datetime/timezone with explicit UTC, without new dependencies.
- The next browsing run exposed omitted relative-date wording. The wording and
  human-readable observation time were restored; no publication instant is derived
  from a relative phrase. The affected file then passed.
- No PostgreSQL or Maven test failed. The successful broader affected checks were
  not rerun after final presentation-only edits. No production backfill, deployment,
  image build/push, scan, Terraform or Telegram API call occurred in this increment.

### Same public observations: before and after

| Observation | Before | After |
| --- | --- | --- |
| micro1 / Senior Software Engineer | Employer verification placeholder; salary and skills unavailable; raw timestamp | micro1 as a source claim; USD 80–120/hour; Contractor; about 15 hours/week; explicit worldwide remote wording; AI-training/software-workflow summary; skill fragments. The source's output-based/per-task pay condition remains prominent. |
| ANGEHEUERT / Java Backend Entwickler (m/w/d) | Employer placeholder; Austria; salary/skills unavailable | Named source employer; remote wording with Austria restriction; full-time, 38.5 hours/week; from EUR 3,600/month with gross/lower-bound sentence retained; Java/JVM/Spring/Hibernate/JPA and preferred Vaadin. |
| Rockstardevelopers / Senior Fullstack Developer Java oder Kotlin | Employer placeholder; salary/skills unavailable; generic warning | Named employer; Germany source restriction; predominantly remote wording, customer-visit conditions in Details; full-time; client-project summary; Java/Kotlin, Spring Boot, Angular/React, TypeScript, Docker/Kubernetes and explicit optional section evidence. No salary is invented. |

Dates are formatted as `03.12.2026 · 20:23 (UTC)`, with Published/Updated selected
from the actual field kind, not first storage time. The exact before/after and
expanded screens were generated locally from the same three stored public payloads
using the frozen deployed renderer and the corrected renderer. They remain outside
Git at `/private/tmp/job-agent-card-evidence/cards-before-after.html` and the adjacent
JSON. Public source payloads used by the extractor regression are in the test fixture;
no credentials, owner identity or private messages are included.

## Authoritative affected-review corrections B1–B5 — 2026-12-04

This section supersedes the first increment's transport and presentation statements
where they differ. Earlier execution/failure evidence above is retained.

| Item | Correction and concrete evidence |
| --- | --- |
| B1 | Java prioritizes explicit REQUIRED, then PREFERRED, then MENTIONED, deduplicating by normalized skill key before the storage cap. The renderer separates these groups and selects distinct supporting source lines in the same priority order. Paragraphs and fragments are word-bounded; the fragment window keeps the matched skill close enough to survive UTF-8/UTF-16 transport/render limits. Identical original lines are shown once in the evidence section. |
| B2 | Himalayas `pubDate` is displayed as **Updated**, including all three real saved fixtures, in Telegram and the website's main date presentation. It is not labeled Published. Readable times explicitly use UTC. Underlying historical date facts, review-v1 hashes and date-filter/order contracts are unchanged; raw date evidence remains available separately. |
| B3 | Worldwide is a source remote claim. UNKNOWN country eligibility always retains a separate short clarification line, including when a payment warning is shown. The short localized line uses the owner-specified Russian wording. It is not replaced by a compensation warning. |
| B4 | Qualified remote wording is shown as predominantly remote; customer visits remain explicit conditions. The broad `kundenprojekten` condition matcher is removed. Conditions get separate text budgets. Rockstardevelopers Details retain Frankfurt am Main and “alle paar Wochen für einzelne Tage”. |
| B5 | Shared SQL compact/detail projection prevents the stored full facts JSON from entering lists. Compact facts contain capped scalar claims, a short summary, grouped skill names and a short payment qualification; they omit skill evidence, long description and detailed conditions. Exact page lookup and Telegram Details provide the bounded detailed projection. Website Details lazily use the existing protected exact lookup and reject context mismatch; the compact Telegram receipt is projected again safely without losing its skill groups or payment qualification. |

V41 is still unapplied and was amended directly. It now includes private,
fixed-search-path helpers plus the existing review-screen replacement. PUBLIC,
app and writer get no helper EXECUTE. The existing page reader gets only EXECUTE
on the pure JSON projection in addition to its existing facts-column SELECT.
Reader bootstrap lists that exact EXECUTE; no worker grants or credentials change.
The original response cap remains 64,000 bytes; Telegram's existing receipt and
render limits remain 32,000 bytes and 3,500 UTF-16 units. No threshold was raised.
The existing F1 terminal/size handling remains available for unrelated oversized
legacy metadata; it is not used to satisfy the new-facts regression.

The cached description/skill evidence remains intact. Compact transport uses a
120-byte summary and bounded names (up to five required, two preferred and two
mentioned); Details can provide all stored skill records in priority order, with
bounded source fragments and description. These are transport excerpts, not a
claim that the source has no further requirements. No profile, filter, menu,
recovery deadline, vacancy counter, feedback namespace or retry contract changes.

### New execution and failure history

- Local existing image presence: PostgreSQL 17.11-alpine and Ryuk 0.14.0 confirmed.
- Approved offline Maven: 25 tests passed (22 intake/backfill, three extractor).
  After refining the multibyte evidence window, only the extractor was rerun:
  three tests passed. A final local paragraph-negation assertion repeated only the
  same three extractor tests successfully. No earlier seven-class migration suite was repeated.
- First four-test PostgreSQL run: three passed; the rich-page fixture failed 403
  because its synthetic cookie test environment omitted COGNITO_ISSUER. The fixture
  was corrected without weakening authorization.
- Rich-page affected repeats initially returned 19 cards; this was a **failed**
  acceptance check, not an accepted fallback. Field byte measurements identified
  the overrun; compact summary/name budgets were reduced without changing limits
  or discarding detailed evidence. Final test: **20 cards, 63,152 actual serialized
  response bytes**, with both compact and expanded Telegram screens remaining CARD.
- Approved reverse order: all four PostgreSQL tests passed. The subsequently
  strengthened rich test alone also passed, exercising the real three examples
  through Java-generated facts, SQL compact/detail projection and final EN/DE/RU
  rendering: **18 real card/detail render cases**. Fixtures and role/grant changes
  remain inside rollback transactions; committed preceding-fixture cleanup remains
  in the established failure-safe harness.
- Initial offline presentation checks exposed old assertions expecting a warning
  glyph for country uncertainty, raw date formatting, and eagerly loaded details.
  They were updated to assert the intended separate country line, readable dates
  and lazy exact lookup. A new date test initially checked raw evidence as though
  it were the main date label; its assertion now distinguishes preserved original
  evidence from the corrected main display. Final Telegram offline: **61 passed**;
  website presentation: **32 passed**; handler: **38 passed**; reader preparation:
  **11 passed**; reader upgrade: **10 passed**; git diff --check passed.
- New tests also cover explicit “not required” negation, lowercase ordinary “rest”
  versus uppercase REST API terminology, skill/evidence priority/deduplication,
  UNKNOWN country plus pay qualification, and exclusion warning priority over pay.

Exact commands, original failed logs, affected repeats and the final example HTML
are retained under `/private/tmp/job-agent-card-evidence/review-b1-b5/`. No original
first-part evidence has been erased. The new offline public renderer fixture is
`infra/telegram/card_examples.json`; it contains no private owner identity/secrets.

### Remaining limits and deliberately untouched work

- Skills remain a finite deterministic dictionary with explicit section-based
  attribution, not an ontology or inference of every possible technology or synonym.
  Alternative requirements remain supported by their original source clause.
- Condition extraction remains a narrow documented set of explicit phrases; a
  universal parser, source translation and unrelated optional review cleanups are
  not included. Other unspecified review observations are not claimed closed.
- Main-list selection, the separate uncertain list and stable vacancy counters
  remain the next bounded task; this review correction does not implement them.
- Production backfill, deployment and live acceptance have not run. Existing cache
  rows must be regenerated with the revised extractor as part of a separately
  authorized release. No production writes, cloud calls, image build/push, scan,
  commit, Git push or PR occurred during these affected-review corrections.

### Final strengthened boundary result

The rich fixture was finally strengthened with 20 distinct usable Himalayas URLs
and stored input fingerprints, rather than null-link observations. Its affected
repeat passed: **20 unique cards / 62,012 actual serialized bytes**, with **18**
real SQL-to-renderer examples. Both compact/detail screens remain CARD, not ERROR.
The earlier 63,152-byte result remains historical evidence for the preceding
fixture. The final short payment qualification is capped independently from the
full detailed condition. Limits, filtering, offset behavior and context checks
were not changed to force a pass. Updated EN/DE/RU before/after/Details examples:
`/private/tmp/job-agent-card-evidence/review-b1-b5/cards-en-de-ru.html`.

## Minimal unknown-skill accumulation — 2026-12-04

The known-skill dictionary remains unchanged. This section supersedes the earlier
statement that names outside it are never accumulated: source facts now also have
`skillCandidateVersion=explicit-source-labels-v1`, `skillCandidates` and
`unparsedRequirements`.

The narrow collector accepts explicit skills/technology/tool labels and headings,
comma/semicolon/bullet-separated short labels, and bare labels within an explicit
technology section. For example, `Required skills: Java, Temporal` preserves Java
in `skills` and Temporal separately in `skillCandidates`. An explicit inline
required/preferred prefix supplies the same attribution to both collections.
Ordinary prose is not treated as an unknown technology list. Complex or unsupported
phrasing inside a requirements/technology section is retained as requirement text,
including a truncation flag when the excerpt is shortened; the full raw source is
unchanged. This is intentionally not a universal requirements parser.

Each candidate contains the literal source name, a **provisional** key,
REQUIRED/PREFERRED/MENTIONED attribution, a supporting source fragment and status
UNRECOGNIZED. Punctuation is preserved in provisional keys: Node.js and NodeJS are
not merged. Deduplication is by the same literal label within one source snapshot;
when repeated with different attribution the strongest explicit context is kept.
A provisional key does not establish an alias, canonical skill ID or catalog entry.

Both candidates and textual requirements belong to the existing
source_item_facts.source_item_id, linking them to the immutable observation and
its original raw payload. The comparison table can later read these cached arrays
across observations without interpreting description text as already-extracted
skills. No evaluation/profile policy consumes the candidate collection.

Backfill continues to recompute from stored raw payload and UPSERT the same cache
row. It has no dependency on a remote source request or a fresh observation. The
integration test seeds an old cache without candidates, runs backfill, checks
Temporal was added under the same source ID with unchanged raw payload, then checks
an identical rerun leaves identical JSON facts. It also verifies zero source HTTP
transport interactions and unchanged feedback count.

B5 is preserved: compact list and Telegram receipt projections contain neither
candidate arrays nor unparsed requirement text. Exact/Details projection includes
a bounded preview (up to 16 candidate records and four textual requirements), with
explicit overflow flags that survive repeated projection. The full candidate
collection remains in the source cache for future comparison; it is not truncated
to the UI preview. The existing 64,000-byte cache guard remains in force; an
exceptionally large fact row is still an explicit storage failure, not silently
reported as complete or admitted by raising response limits.

Details distinguish additional source names from the recognized-skill dictionary
with human-readable normalization-unverified wording. The technical UNRECOGNIZED
value and provisional key are not printed in product cards. Source evidence is
not repeated across the known/candidate/text sections; the UI retains its existing
3500-unit limit and preserves the main card/recovery/decision context.

### Focused checks and preserved execution history

- Approved local image inspection confirmed PostgreSQL 17.11-alpine and Ryuk 0.14.0.
- Offline Maven with LocalImagesOnlyPullPolicy: **31 passed** (nine extractor,
  22 intake tests). The extractor tests cover mixed Java/Temporal, explicit
  required/preferred/mentioned, duplicate candidate, ordinary prose, complex
  requirement text, stable repeat and distinct Node.js/NodeJS labels.
- Affected follow-up only: extractor plus the strengthened no-source-call backfill
  test, **10 passed**. One final ordinary-prose assertion under a technology
  heading repeated only that extractor test: **one passed**. No broad Maven suite
  or seven-class migration rerun occurred.
- PostgreSQL: **two passed**, then **two passed in reverse order**. Twenty dense
  cards remain **62,012 actual response bytes** with all 20 present; neither
  candidate collection nor textual requirements appears in compact output.
  Detailed projection includes bounded candidates and retains its overflow flags.
  Compact and expanded screens stay CARD, not ERROR. The same three real public
  fixtures still pass **18 EN/DE/RU card/Details render cases**.
- Final Telegram offline: **62 passed**; website presentation: **33 passed**;
  git diff --check passed. No test failed during this addition. Earlier first-part
  and B1–B5 failures/corrections remain in their original logs and sections.

Commands/results and one serialized example are retained privately under
`/private/tmp/job-agent-card-evidence/skill-candidates/`. No production write,
backfill, deployment, provider/Telegram call, image build/push, scan or Git
publication was performed. V41 remains unapplied; no applied migration was edited.

Remaining limits: known-skill recognition is still dictionary-based; unfamiliar
source labels need explicit list context and remain unreviewed candidates, not
automatic catalog additions. Unsupported complex syntax stays requirement text.
Aliases, catalog review, comparison-table UI, profile use, main-list selection and
vacancy counters are deliberately outside this small addition.

## Final affected corrections — two blockers only, 2026-12-04

This section supersedes the earlier candidate-validation and optional-cache-failure
statements. Closed B1–B5 projection, renderer, date, filtering and response limits
were not redesigned.

1. **Whole-line validation.** A skills/qualifications heading does not make arbitrary
   comma-separated sentence fragments technology names. All components of an
   eligible line must pass the simple-name grammar before any unknown candidate is
   emitted. Otherwise the entire line becomes unparsedRequirements. The partial
   extraction of a name before a colon in a prose line was removed. The actual
   micro1 sentences about algorithms/data structures and collaborative,
   cross-functional teams now remain whole requirements, with zero candidates.
   Independent known-skill recognition is preserved, as is explicit
   `Required skills: Java, Temporal`.
2. **Bounded optional facts and real failure isolation.** Candidate retention is
   limited to 32 records and requirement text to 16 records, preserving stronger
   explicit attribution first. Candidate names retain the existing 80-character
   bound; provisional keys are bounded to 320 UTF-8 bytes and supporting fragments
   to 512 bytes. Requirement excerpts retain the 800-character bound and are also
   bounded to 1024 UTF-8 bytes. Per-record and aggregate Truncated flags identify
   shortening/count overflow. Source raw payloads remain unchanged.

The final serializer accounts for actual UTF-8 output plus PostgreSQL jsonb comma/
colon spacing and expanded numeric representation. It enforces the existing
64,000-byte cache bound, not a larger limit. If needed, lower-priority tail records
in the additional arrays are omitted with flags; an oversized description is
shortened with factsTruncated/descriptionTruncated. Known skills, salary, employer,
country metadata and source conditions are not removed to make room. Irreducible
metadata produces a redacted optional-facts extraction failure rather than an
unsafe payload or a primary-ingestion rollback.

Facts writing uses a TransactionTemplate with PROPAGATION_NESTED. With the existing
JDBC transaction manager, a real savepoint shares the parent connection and sees
its newly inserted source row. SQL failure rolls back to that savepoint **before**
DataAccessException is caught. This is not a catch inside a still-aborted database
transaction, nor a REQUIRES_NEW transaction that cannot see an uncommitted FK row.
Ingestion attempts optional facts after its core vacancy/assessment/outbox writes.
Backfill isolates each facts write within its chunk, keeps successful writes and
any previous cache for the failed row, and reports a failed count alongside the
cursor. After correcting the underlying failure, rerun the original bounded range;
the operation remains idempotent and needs no source fetch.

Diagnostics are constant WARN events HIMALAYAS_FACTS_STORE_FAILED or
HIMALAYAS_FACTS_EXTRACTION_FAILED; they contain no raw payload, exception text,
source/private identifiers or throwable. Backfill CLI output includes failed=N.
Unrecoverable transaction-infrastructure errors are not disguised as successful
cache writes. No logging infrastructure, credential or production setting changed.

### Exact focused evidence and failures retained

- Extractor file: **12 tests passed**, including both real micro1 sentences, mixed
  Java/Temporal, capped large non-ASCII collections, and an oversized final UTF-8
  JSON description that must be reduced below the unchanged limit.
- Initial selected PostgreSQL run: two tests passed; the backfill test had a test
  query error because JDBC treated JSON `?` as an unbound parameter. The query was
  corrected to jsonb_exists; production isolation was not weakened.
- Only that failed test and the two affected size tests were repeated: **3 passed**.
- Both real PostgreSQL fault tests were then repeated in one Spring context:
  **2 passed**. A synthetic trigger raises SQLSTATE 23514, not a Java mock error.
  The tests prove primary vacancy persistence, processing of the next posting,
  real jsonb::text size <=64,000 for the large non-ASCII posting, successful
  backfill rows on both sides of a failed row, preservation of its previous cache,
  and a successful idempotent retry after removing the trigger.
- Trigger/function cleanup is registered with try/finally before mutation. The
  diagnostic ListAppender is detached with AutoCloseable, including assertion
  failures. Tests assert exactly the constant failure event and no throwable.
- Only the real-fixture renderer test was rerun after regenerating its corrected
  cached data: **1 passed** (all three fixtures in EN/DE/RU, compact/Details).
  micro1's fixture has no false unknown candidates. git diff --check passed.
- Existing local PostgreSQL/Ryuk images were used with LocalImagesOnlyPullPolicy;
  Maven remained offline. No full Maven, closed general suite, SQL-projection
  suite, cloud operation, production backfill, deployment, scan or Git publication
  was repeated. V34–V40 and V41 SQL were not edited by these two corrections.

Logs and focused patch are retained under
`/private/tmp/job-agent-card-evidence/final-two-blockers/`. The original failed
PostgreSQL log is preserved. These changes need only the requested narrow re-review.
