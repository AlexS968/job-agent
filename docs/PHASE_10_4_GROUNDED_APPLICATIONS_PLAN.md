# Phase 10.4 — Evidence-grounded application preparation and outcomes

Status: technical corrections incorporated, 2026-12-09. Independent confirmation
ACCEPTED the incorporation; it read the security passage and checked other 10.4
changes by keyword, not a full implementation audit. The interview-preparation
advice remains distinct. This phase's A still needs the recorded owner privacy/
export choices; no model execution or implementation approval is implied.
Read with `PHASE_10_3_SKILLS_MATCHING_PLAN.md` and `MASTER_PLAN.md`.
No provider call, private CV upload, application sending or activation is authorized.

## Purpose and dependency

Use the Phase 10.3 requirements and owner inventory to explain fit, identify gaps
and employer questions, select supported career facts, and prepare useful
application materials. The product should help the owner apply with less manual
work; the portfolio should demonstrate a traceable Java/LLM system rather than a
generic CV chatbot. Cover letters come last, only if they add value.
Phase 10.4 does not block the owner from starting applications: existing manual
application preparation and sending may continue while this feature is designed.

Depend on accepted requirement evidence, explicit inventory uncertainty and matching
versions. Do not require embeddings, a vector database, an autonomous agent or a
new service. Small structured retrieval from PostgreSQL is sufficient unless
measured evidence justifies another mechanism. Phase 10.5 career analysis and its
future retrieval design remain separate.

## Verified foundation versus missing work

The repository has extraction gateway, validation, versioned pilot work and source
provenance as described in the 10.3 plan. It does not follow that approved career
facts, a production drafting workflow or secure CV delivery already exist. Confirm
actual schema and code at implementation start; reuse existing source, identity,
feedback and application primitives where verified, without claiming plans shipped.
Do not enable the old manual pilot's dated authority as a shortcut.

## Product workflow

1. The owner creates/reviews career facts: employment roles and dates, projects,
   responsibilities, technologies, outcomes, education, languages and
   certifications. Each fact has an opaque ID, version, provenance, scope and
   approval state. Inference and unverified imports are not approved facts.
2. For a selected vacancy, retrieve the accepted requirement revision, current
   inventory/comparison and a bounded set of relevant approved career facts.
   The user sees the selected evidence and may correct it before drafting.
3. Produce an evidence-linked fit/gap explanation. Distinguish direct coverage,
   transferable experience, missing evidence and real gaps. Suggest questions
   for unresolved employer terms. A suggestion must not become an owner fact.
4. Begin with deterministic selection and ordering of exact approved CV bullets,
   without rewriting. Establish this useful baseline first. LLM-assisted selection
   or rewriting is enabled only after it beats that baseline on the agreed
   evaluation set without violating grounding invariants. Keep dates, employer
   roles, skill levels and numerical outcomes unchanged unless the owner explicitly
   corrects the underlying fact.
5. Optionally propose a tailored cover letter after CV selection is useful.
   Every substantive career assertion refers to approved fact IDs/versions;
   employer assertions refer to vacancy evidence. Generic prose is not proof
   of factual correctness.
6. The owner reviews a visible diff, corrects/rejects/approves the draft and
   exports the exact approved document version. An edit creates a new version
   requiring fresh approval; approval never follows later generated changes.
7. Record application status and outcome against vacancy, requirement revision,
   fact versions and approved document IDs. The initial workflow records an
   owner-confirmed submission; it does not send an application automatically.

## Java/LLM responsibility boundary

LLM: propose supported selection, explanatory prose and wording within an explicit
schema and evidence envelope. It cannot grant approval, write verified facts,
change search criteria or perform employer actions.

Java: authenticate account/profile, retrieve only approved scoped facts, validate
schemas and IDs/versions, verify evidence references, enforce immutable input and
output identity, reserve usage budget, persist workflow state, and render/export
approved documents. Inventory levels alone do not prove specific career stories,
duration, numerical achievements or certification. Apply fact-ID/version and
number/date/technology/ownership checks from the first LLM-generated owner fit/gap
explanation, not only to later CV rewriting. Private explanations are not a
loophole for unsupported claims.

ID validation and exact quote checks are necessary but do not prove semantic
entailment. Test for supported-fact distortion: a source saying 'contributed' must
not become 'led'; experience with IBM MQ must not become Kafka experience; one
project outcome must not become an employer-wide achievement. Unsupported
inferences are rejected or shown as questions, never saved as approved claims.

For every model-generated statement about the owner (fit/gap explanation,
selection rationale, CV or letter), scope invariant checks to that statement's
cited approved facts/versions. Check numbers with units, dates/ranges, technology
names, seniority titles, responsibility verbs and intensity/ownership terms such
as extensive, expert, lead, owned, responsible and senior. Supported tokens from
another fact do not justify attaching them to this role/project. Generic connective
prose cannot introduce a new career assertion. Reject an invariant violation.

Define deterministic, reviewed canonicalization for numeric formatting (1.000 vs
1,000 only with known locale; 40% vs 40 %), German date formats and curated technology
aliases (e.g. Postgres/PostgreSQL). Ambiguous locale/date/alias stays unresolved;
never invent arithmetic, duration or title upgrades. Preserve original evidence.
The first rewriting scope has no translation: use the facts' approved language;
otherwise keep exact selection/manual translation. English/German verb equivalence
(e.g. led/leitete/verantwortete) needs a later reviewed bilingual lexicon and
separate evaluation, not a free paraphrase exemption. Surface-token invariants
still do not prove semantic entailment; retain distortion tests and owner approval.


Record exact prompt/hash, model, schema, policy, selected source/fact versions,
validation outcomes, owner edits and approval. Cache by the entire approved input
identity; changed facts or vacancy context require a new draft rather than
silently reusing a previous result. Preserve past approved versions for history.

## Security and privacy gate

Proposed first release, needing owner confirmation before 10.4 A: manually enter
approved structured career facts and exact bullets in the existing private database,
under the verified owner namespace with scoped grants. No CV upload, stored document
object or import of a personal file. Generate an export from immutable approved
text/version on demand and stream it to the authorized owner without persisting
an export object. Keep the approved structured content, renderer/template version
and export identity/hash for reproducibility. Prevent content/response-body logging,
public caching and temp-file persistence; test denial after authority loss. Choose
a bounded export format after verifying the page response limits; do not presume
large PDF export fits. No S3 bootstrap is required for this proposed initial path.

The service-data bucket's ListBucket acceptance still prohibits resumes/personal
files/person-named keys. Review separate storage/access/retention before any later
upload, stored export or real CV request. Database privacy/account-grant review is
still necessary for structured career data; 'no S3 object' does not waive it.

Enforce caller ownership on fact reads/writes, drafting, approval and streaming
export. Keep career data/model responses out of public Git, CI artifacts, Telegram
logs and release evidence. No new release-role document access is implied. Review
backup, retention and deletion of private DB facts in the initial privacy design.

Approve provider handling and exact private fields before a drafting call. Initially
send only needed approved facts and the relevant public vacancy excerpt, not an
entire CV. Public extraction remains the five-field-only 10.3 contract; private
10.4 drafting uses a separate approved data envelope and cache. Untrusted vacancy
text cannot select extra private facts, tools or system instructions. Rejection
reasons, including any free text, stay out of provider requests.

Owner approval is required for every outgoing application/message. Sending
integration and credentials are outside the first release. One-click approved
preparation/streamed export is useful without an employer-action channel.

## Delivery checkpoints

A. Approved-facts/private workflow design: confirm manual entry in the private
owner-scoped database and streamed non-persisted export, minimal fact schema,
immutable skill IDs, narrow grants, provenance, approvals, privacy/data envelope,
export format and same-language policy. Synthetic fixtures first; no real CV upload.
Stored-document features retain a separate future storage gate.

B. Selection-only end-to-end preparation first: owner-managed approved facts,
deterministic exact-bullet selection, requirement-linked fit/gap evidence and
versioned approval/export. No rewritten career claims. On the agreed evaluation
set, compare LLM-assisted proposals against this working deterministic baseline.

Enable LLM selection/explanation or constrained rewriting only when it demonstrates
better relevant-fact coverage and/or lower owner edit burden, with no invariant
violations or additional unsupported claims. Agree the exact metric, adjudication
and threshold before the comparison; record absolute case counts, including ties
and regressions. If it does not beat the baseline, retain selection-only behaviour
and report that LLM sub-scope incomplete/deferred rather than claiming success.
Use approved provider controls; a static mock is not live validation. If no model
advantage is shown, a usable deterministic 10.4 release can be accepted with its
LLM drafting sub-scope explicitly deferred. This is not failure of the portfolio
LLM objective: that objective is demonstrated by accepted 10.3 bounded extraction,
provided its live integration/evaluation actually completed; do not claim it if
only the offline pilot or dictionary release exists.

C. Outcomes and targeted refinement: owner-confirmed submission/status history,
optional cover-letter draft if worthwhile, and one bounded owner acceptance using
approved private inputs. Share verification with B rather than manufacture a
second production deployment.

Target one coherent PR/review and release where feasible. The proposed initial
DB/manual-entry/streaming design needs no S3 document bootstrap. Any later stored
CV/upload feature needs a separately reviewed storage plan and owner authorization;
explain genuine dependencies/cost before adding it. Do not create intermediate
deployments merely because local checkpoints exist.
Use the default GPT-6.1 Sol / Medium for bounded implementation; do not assume a
more costly coding model is necessary.

## Acceptance and tests

- Every substantive proposed career claim has valid approved fact IDs/versions
  belonging to the caller, with no contradictory or invented content.
- Fit/gap explanations retain unknowns, required/preferred distinctions and
  alternatives. Suggestions and transferable experience remain labelled.
- The owner can inspect source evidence, edit, reject, approve and export;
  the exported document corresponds to the exact approved version.
- Changes to facts, vacancy or drafts invalidate reuse/approval where relevant
  without modifying historical approved documents or triggering a paid replay.
- Application/outcome history references the actual selected approved versions.
- Wrong-account/profile access, revoked sessions, expired downloads, duplicate
  requests, concurrent edits and malformed or adversarial model output fail safely.
- Budget exhaustion, timeouts, lost responses and invalid output retain honest
  status. No blind retry of an uncertain billed attempt; no automatic sending.

Use a small owner-approved evaluation set of synthetic careers and vacancies plus
later separately authorized private examples. Compare deterministic bullet
selection and LLM proposals on unsupported claims, relevant-fact coverage and
owner edit burden. Record token usage, latency and actual cost for live examples.
Do not call a model accurate merely because cited IDs exist. Include adversarial
distortion fixtures for invented numbers/dates, changed technology, seniority
inflation, unsupported duration, swapped project/employer attribution and valid-ID
but unsupported claims. Report each fixture category as absolute passed/failed
counts and retain failure examples privately/synthetically as appropriate. Do not
hide a distortion behind an average quality score. Approve an advantage criterion
over deterministic selection before enabling the model. State sample size and
limits; no statistical or employment-success guarantee.

Run focused Java unit/SQL integration, real private-route authorization and browser
workflow/export checks. Exercise reader/writer roles and isolated account fixtures.
Replay saved synthetic/provider responses offline. Obtain one exact grouped
approval for affected Docker/PostgreSQL/offline Maven checks; retain mandatory CI.
No repeated Phase 9/10.1 acceptance or whole-project audit is needed.

## Cost, deployment and recovery

Provider/model, per-draft attempt/token bounds, concurrent work, aggregate budget,
retention and any storage changes require owner selection before live execution.
Reuse 10.3 controls where compatible but account for private drafting separately;
a 10.3 extraction allowance does not automatically authorize CV calls.

Use existing runtime services by default. Identify any added resource and cost
before implementation. A real release targets at most one required image build/
push, one saved plan/apply, one migrator if needed and one bounded owner validation.
No extra source acquisition is needed to exercise a synthetic workflow. New paid
provider tests, document uploads and cloud configuration remain separate approvals.
Application caps do not cap all AWS consumption.

Keep drafts reviewable during provider outages; allow deterministic selection and
manual correction with truthful labels. Persist intent, attempts and uncertain
outcomes. Containment disables new drafting/provider calls and external actions;
never deletes approved documents, resets boundaries or rolls back schemas
automatically. Use forward correction. Document the minimal way to resume from
validated state without resubmitting an uncertain request.

## Owner decisions still open

- Approved career-fact schema and initial import/manual-entry scope.
- Confirm initial manual DB facts and streamed non-persisted export, private DB
  access/retention and provider privacy; stored files/uploads remain out of scope.
- Approve normalization/alias policy and first-release no-translation boundary.
- Provider/model, limits and live validation allowance.
- Export format, language(s), and whether a cover letter is useful in the first
  release. Do not expand to a general document editor.
- Application/outcome labels and the initial manual confirmation workflow.

These are phase-specific design decisions, not reasons to stall pure offline
10.3 A, authorized by the owner on 2026-12-10 with BUG-001/003 observation retained
at checkpoint close under MASTER_PLAN. Rule suggestions from rejection reasons
remain a deferred owner wish: revisit after enough distinct owner decisions reveal
repeatable patterns, with a sample threshold and each rule approved before use.
They are not dropped or part of the current 10.3/10.4 implementation core.
BUG-005/006, portfolio README and domain retain their position
between 10.4 and 10.5; the secure Telegram-to-website sign-in handoff stays last in
the whole project backlog.
