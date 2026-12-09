# Phase 10.2 increment 1 — website and historical archive

Status update, 2026-12-09: independently reviewed, V48 deployed by automated release
run 48283052944 and owner-accepted; see the [release record](PRODUCTION_RELEASE_AUTOMATION.md#first-real-automated-release-completed-and-accepted--2026-12-09).
The implementation/test record below is historical local evidence, not a new run.
A separate physical-phone website check was not independently evidenced; the phone
screenshot showed Telegram. BUG-007 current authenticated browsing passed without
establishing the old 502 root cause. On 2026-12-09 the owner completed the specific
BUG-008 `/linkedin?profile=alex-de&limit=1&offset=0` check and reported
`{"status":200,"structureOK":true}`; this is bounded route acceptance, not
all-profile/full-volume coverage. See BUGS.md. This acceptance does not close every remaining Phase 10.2 item. Base: `589050a90937d5cba5ba2416295bb18fd1838181`.
Branch: `codex/phase10-2-website-archive`. Design basis:
[reviewed UX proposal](PHASE_10_2_REDESIGN.md), copied alone from the older worktree
with the owner-approved V42 archive disposition recorded.

## Behaviour and preserved contracts

The website has Current, Historical archive and My decisions collections. Fresh
visit and Reset use Current / All current observations / All sources. Collection
changes clear incompatible filters and reset pagination; profile/filter changes
reset pagination. Assessment scope remains independent of cohort and does not use
Telegram admission rules. Unassessed and excluded observations are not silently
converted into recommendations or hidden by a candidate-only default.

V48 adds only `public.website_vacancy_cohort(bigint)`, a STABLE SECURITY DEFINER
read helper with fixed search_path and qualified names. It delegates to
`telegram_new_arrival`: an ID above the existing ceiling and the first persisted
source observation strictly after started_at. It creates no boundary and performs
no updates. The historical complement includes old refetches; earlier publication
of a genuinely new arrival does not make it historical. Missing boundary returns
UNAVAILABLE. Current/archive reads then return explicit COHORT_UNAVAILABLE; the
browser does not retry it as an Aurora wake-up. My decisions and exact lookup remain
independent of cohort availability/admission.

The reader receives EXECUTE on that helper, through V48 if the role already exists,
the fresh-reader contract, and the existing automated-release ACL contract. No
private account/boundary table access, PUBLIC EXECUTE, worker grant, password/secret
rotation or bootstrap is added. Existing worker eight-EXECUTE contracts are unchanged.

My decisions uses the exact existing owner/profile and legacy-owner attribution;
it includes historical Interested and Needs clarification with complete reason sets.
Historical records never reenter Current because of a decision. All-observation/decisions collections
can show expired stored entries with a listed-expiry warning; freshness/availability is explained rather than
claimed current. D1 remains unchanged across every source: no historical evaluation,
acquisition, enrichment, backfill, repair or refreshed profile comparison.

Saved decisions and every saved reason appear above the title. Compact cards show
the original linked title, employer/source, location, arrangement/contract/workload,
pay basis and meaningful Published/Updated/First stored date. Unknowns stay explicit;
missing salary is not described as absent from the source. Full explanations,
source facts/skills, evidence, dates and history remain in Details. The existing conditional Apply link is retained on the collapsed card beside Details/Decide,
only for a safe advertised application URL. No application tracking is added. One common caveat stays above the list; Details
preserves its full meaning. Diagnostics/accounting move to Source report, with the
shared selected profile and a visible actionable budget/acquisition banner.

Secondary filters/help are collapsed. On narrow screens the whole filter panel is
one native Filters disclosure. Labels, UTC timestamps, focus styling, whole-word
navigation, report scroll regions and numeric alignment are consistent. Pending
recovery labels do not reveal internal vacancy IDs. Invalid posting links are
suppressed without dropping their vacancy from pagination.

Previous/Next replaces the visible page using actual returned offsets and a visited
offset stack. Range/total reflect that response; no frozen membership is promised.
Filters, profile, collection, session and request generation fence late responses.
Pending UUID/payload storage, exact retry/conflict, full reason sets, history,
DECIDE validation and Telegram behaviour are preserved. Ordinary navigation never
writes feedback. Native disclosures retain browser keyboard semantics.

## Response safety and limits

List SQL projects date summaries instead of repeated date-evidence arrays; exact
lookup retains full date/source evidence and unchanged review-v1 context hashes.
List display fields are bounded, with explicit truncation/detail markers; no source
record is changed. Existing 20-row request, 1,000 offset and 64,000-byte response
limits remain. Variable-sized pages advance by actual returned entries. Large title
or excerpt fixtures remain useful cards and no longer block later list entries.

`/linkedin` and `/yield` use bounded pages with actual offsets and honest cap notices.
A single oversized diagnostic entry returns a terminal 413 rather than being skipped.
`/quality` returns a distinct terminal size error instead of the deterministic 502;
aggregate counts are never silently trimmed. Source-report accounting is read from
the existing protected status view; the whole response is also byte checked.

Pathological full Details or global metadata may still return a terminal 413. The
original posting link and independent list navigation remain available; the error
does not substitute another vacancy. This is not a claim that the historical
production vacancy-list 502 cause is proven. BUG-007 requires authenticated owner
acceptance, and BUG-008 had no established production occurrence.

## Executed local verification

A real SDK environment was used: Python 3.12.16, boto3 1.43.123, botocore 1.43.127.
Handler/operator unit tests use explicit service fakes; they are not AWS integration
validation. SQL tests execute actual production SQL in PostgreSQL under the reader
and writer contracts, including existing decision/context tests.

- Handler: 42 passed, including cohort validation, missing boundary, broad default,
  exact recovery, bounded non-ASCII pages and affected diagnostic responses.
- JavaScript: 61 passed across presentation, real browser-session/app, read recovery
  and browser-session tests; final affected presentation/session rerun: 49 passed.
- Reader bootstrap: 11 passed; reader upgrade: 10 passed; release ACL contract: 1 passed.
- PostgreSQL approved main sequence: 9 passed after fixture corrections.
- Approved reordered sequence: 5 passed.
- Two affected cohort tests repeated after adding all-source/equality/history cases:
  2 passed. After concise SQL date projection: the same 2 passed.
- Offline Maven: 92 Surefire + 21 BatchStartupIT = 113 passed, zero failures/errors/
  skipped. Seven existing migration-count consumers now expect V48.
- Tracked/new-file whitespace and syntax checks passed before handoff.

Existing local images: postgres:17.11-alpine, testcontainers/ryuk:0.14.0 and
softwaremill/elasticmq-native:1.7.1. Python harness enforced `--pull=never`; Maven
used `-o` and `LocalImagesOnlyPullPolicy.shouldPull=false` (confirmed in its log).
No dependency/image download or application release image build occurred.

Execution/failure history, exact commands and logs are retained at
`/private/tmp/job-agent-phase10-2-evidence/HANDOFF.md`.

Corrections retained in that history:
- Initial offline expectations still described append-only cards/old wording and
  lacked the new cohort metadata. Updated fixtures retain retry/authorization checks.
- Initial PostgreSQL run exposed fixture ownership of the boundary, a refetch link
  pointing to the wrong source ID, and an invalid synthetic feedback context. Fixed
  fixtures to model actual migrator ownership and use the exact production feedback
  statement; no database constraint or runtime permission was relaxed.
- One local HTML-edit helper had an unpacking error before writing; corrected it.
- Initial headless mobile screenshot was clamped to 500 px; debug-pipe was unavailable.
  Used loopback CDP with explicit 375x812 emulation. A stale local debug-port file
  was avoided with isolated per-run profiles. These were local preview failures.

## Synthetic examples and acceptance limits

Examples live outside Git at `/private/tmp/job-agent-phase10-2-preview/`:
`desktop.png`, `mobile.png`, their metrics and an interactive synthetic `index.html`.
They contain fictional vacancies/account data and disabled writes; no production
session, provider call or real owner decision was used. Desktop viewport is
1280x800; mobile emulation is 375x812. Actual metrics are recorded alongside PNGs.
Browser Tab focus was observed; automated DOM tests do not establish screen-reader
or physical-phone acceptance. Final portfolio screenshots follow owner acceptance.

Owner acceptance after the real reviewed release:
1. Sign in, verify broad Current default and Reset; choose both profiles and sources.
2. Open archive and My decisions; confirm historical Interested/NMI reasons remain
   available without appearing in Current. Missing classification is explicit.
3. Inspect title/source/pay/date/unknowns and full Details; no repeated common caveats
   or internal numeric IDs in ordinary cards. Confirm Source report diagnostics.
4. Previous/Next and filters replace pages with truthful ranges and retain pending
   requests. Reload a pending request, verify exact retry/revision and complete
   reason sets across website/Telegram without duplicate feedback.
5. Check desktop/physical phone, keyboard/disclosures, tables, empty/error/loading
   and real ended-session states. Confirm affected protected routes under realistic
   data volume. Close BUG-007 only with authenticated deployment evidence.

## Coordinated release requirements

Do not trigger the pipeline from this implementation. After review and the owner's
merge, the enabled production workflow prepares the actual release and requests
production approval. This first suitable real release should validate the pipeline;
no synthetic deployment or collection is necessary.

Expected components: one immutable image containing V48 (pending migration and
existing application task images), the page ZIP used by vacancy and feedback
Lambdas, the existing reader helper EXECUTE contract, and one reviewed saved plan/
apply. Actual resource counts are established by that plan, not invented here.
V48 and ACL verification must complete before the new page/feedback archive is
served. Preserve existing intake boundary, flags, schedules, queue, throttle,
credentials and the worker's eight EXECUTEs. No worker upgrade, account bootstrap,
linking or webhook change is needed for this increment.

Use the existing pause/drain/restore and failure-journal procedure; no new gates or
snapshots. Forward recovery is preferred. Do not edit applied migrations or reset
cohorts. Migration-restore compatibility declarations remain disabled until their
separately recorded limitation is corrected. Production state, successful deployment
and owner acceptance are not claimed by local tests.

BUG-001/003 extraction/link handling, BUG-005/006 accounting/push delivery, domain,
skills inventory, localization and portfolio polish remain outside this increment.


## Narrow review corrections — B1, B2 and N1

Owner disposition: keep the existing "Apply on the advertised application site"
link. It is conditional on a safe HTTPS application URL, uses
`rel="noopener noreferrer"`, and is rebuilt from the refreshed card after 409
recovery. No application-tracking action is introduced.

A focus-only session check preserves the actual list/recovery DOM when authority
is unchanged, retaining the unsaved choice, checked reasons and open disclosures.
Ended or replaced authority still clears private views and fences old requests.
Sign-in restoration and explicit navigation/profile/collection/filter actions keep
their existing reload behaviour.

Protected read supersession separates list reads from individual vacancy reads
and decision history, keyed by profile and vacancy identity. A newer list still
supersedes an older list. The existing single active HTTP-attempt queue, retry
budget and cancel-all behaviour are unchanged.

Verification in an isolated copy of the exact uncommitted page files:
`node --test infra/page/tests/*.test.js`: 71 passed, zero failures/skips.
`node --check` passed for app.js and read-recovery.js.
The first targeted run passed 63/64; its sole failure was a missing existing
`infra/telegram/card_examples.json` fixture in the isolated copy. The unchanged
fixture was copied from the worktree before the successful full local page run.
No handler, SQL, migration, ACL or observations N2–N6 were changed by this correction.
No external, production or physical-device verification was performed.


## Owner scheduling disposition — 2026-12-09

Phase 9 closeout conditions are satisfied after the independent narrow review and
owner-operated `/linkedin` check. BUG-001/003 remain before Phase 10.3.
BUG-005/006, portfolio README and the custom domain are explicitly scheduled
between 10.4 and 10.5. Domain spelling, registrar and budget still need selection;
no purchase, DNS or origin change is authorized. The sign-in handoff remains last
in the entire project backlog. This is documentation only; do not create a
standalone PR or repeat deployment for these disposition records.
