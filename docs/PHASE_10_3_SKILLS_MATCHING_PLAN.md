# Phase 10.3 — Skill demand, owner inventory and explainable matching

Status: independent technical incorporation confirmation ACCEPTED, 2026-12-09.
The earlier interview-preparation advice and independent technical review are
distinct. A1-A6, C1-C9 and evaluation/10.4 corrections are incorporated; final
confirmation found no contradiction blocking A. L1/L2 wording is tidied here.
The owner authorized pure offline A on 2026-12-10 while BUG-001/003 remain open
production-observation follow-ups. Technical acceptance is of the plan text;
model execution and production activation are not authorized.
The owner requested both phase plans be retained in MASTER_PLAN. The installed
local qwen3:14b comparison is planned; no execution is authorized here.

## Owner-approved B product and technical dispositions — 2026-12-10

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

## Purpose and completion boundary

Turn acquired vacancy requirements into a useful personal decision aid: a demand
table for Interested vacancies, an owner-confirmed skills inventory, and automatic
comparison of new vacancies against that inventory. Demonstrate application-level
LLM integration through bounded extraction, validation, durable evidence and Java
matching. A coding assistant's involvement is not that integration.

Phase 10.2 implementation/releases and owner UI acceptance are complete.
BUG-001/003 await suitable ordinary production data; the owner explicitly removed
that wait as a blocker to pure offline A on 2026-12-10. Include their observation
check at every checkpoint close, after a real deployment where applicable, using
the current MASTER_PLAN protocol. Record empty windows as NO_SUITABLE_DATA; no
artificial collection, historical processing, extra deployment or bug closure.
Preserve Phase 9 closure and its limits; do not repeat its audit or collection.

## Existing foundation and limits

Relevant inspected code: `ExtractionPilotService`, `ExtractionPolicy`,
`AnthropicExtractionGateway`, `ExtractionOutputValidator`, `ExtractionRepository`
and `ExtractionAwareEvaluationPolicy` under `src/main/java/com/alexs/jobagent/evaluation`.
The existing CLI pilot (`extract-primary`, `extract-compare`) is not an automatic
batch/SQS extraction path. Its date gate is tied to 2026-10-29, and its pricing,
revision and global-claim limits are pilot contracts, not production authority.
Skills currently appear as evidence strings; the canonical inventory and matching
feature proposed here is not implemented. Reuse tested validation/reservation/
recovery behaviour where applicable; do not bypass the pilot's controls to enable
calls. Recheck exact source state when implementation starts. The pilot has one
lifetime global budget row (id=1), a USD 2 target, 80-attempt and 30-primary-vacancy
limits and one active work claim. It is not a daily budget. The Terraform tasks
currently have no Anthropic secret reference/environment wiring or associated
secret-read grant. Do not treat either deficiency as already implemented.

## Agreed product contracts

### Requirement evidence and schema-v4

- Retain source item/revision, original wording, exact supporting passage, section
  and strength wording, extraction status, and processing versions.
- Represent requirement groups and alternatives explicitly. Java OR Go is one
  group, not two mandatory gaps. Distinguish OR from AND and preserve negation.
- Use kinds covering technology, competency, language, education, certification
  and experience years. Years, versions and proficiency constraints attach to the
  relevant requirement; they must not become misleading independent skill names.
- The model proposes wording and quotations. Java derives REQUIRED, PREFERRED or
  UNKNOWN using a versioned EN/DE cue lexicon with tested scope and negation rules.
  A quotation's presence does not establish that its interpretation is correct.
- Missing description means NO_SOURCE_TEXT, not zero requirements. Missing,
  rejected, truncated or partial extraction remains visible on the comparison.
- Add optional constraint evidence with exact quoted level wording, years and
  version wording. Java's versioned EN/DE constraint lexicon maps phrases such as
  'expert', 'profound knowledge', 'fundierte Kenntnisse' and 'sehr gute Kenntnisse'
  to reviewed minimum levels. Present-but-unmapped wording is NOT_ASSESSED, never
  an unconstrained COVERED result. Map each phrase explicitly in A's fixtures;
  the owner can change a versioned policy without changing raw model output.
- Bound schema nesting to two group-operator levels: an AND may contain leaf
  requirements or flat OR groups; OR contains leaves only. A single flat OR or
  leaf is valid. Deeper/mixed unsupported structures and empty groups are rejected,
  not flattened into a changed meaning. Pin maximum group/option counts in A.
- Keep paid-output and derived-Java identities separate as specified below.
  Record exact prompt content/hash, schema and provider/model; a version label
  without a content binding is insufficient.

### Skill dictionary and owner inventory

- Use opaque immutable canonical skill IDs. Retain original aliases, reviewed
  equivalence and provenance. Never reuse an ID or mutate its meaning during a
  merge/split. Record redirects/lineage as history, preserving old referenced IDs
  for approved facts and drafts; an ambiguous split needs explicit remapping,
  never an arbitrary redirect. Define this contract in A, persist it in B.
  Related technologies are not aliases. Model-suggested aliases need confirmation.
- Owner levels are NOT_ASSESSED, NONE, BASIC, GOOD and EXCELLENT, with revision
  history. Interested never implies skill possession or proficiency.
- Proposal for owner confirmation: expose these levels initially for technologies,
  languages and certifications. Soft competencies are display-only with source
  evidence, without owner levels or coverage scoring. Do not equate BASIC in a
  language with a CEFR level or BASIC on a certification with holding a valid
  certificate. Formal qualification, validity and explicit experience constraints
  need their own evidence. Education and years are not generic proficiency levels.
- Optional project/certification evidence and last-used date are owner-confirmed.
  Do not invent duration, certification or proficiency from a job title.
- Key private inventory to the existing verified owner/account namespace
  (`owner_subject` contract), never a client-supplied identity. Follow account
  foundation namespace mapping; do not introduce a parallel identity system.
- A single inventory may support the owner's DE/AT profiles; demand counting
  scope remains an open decision. Enforce isolation even before beta invitations.

### Demand table

The protected website lists skill, distinct Interested-vacancy count, required/
preferred/unknown counts, owner level and supporting evidence. List a skill after
it occurs in at least two distinct Interested vacancies; a unique requirement
still appears on its vacancy. Deduplicate repeated mentions and observations.
Show the selected sample denominator and extraction coverage. These are counts in
the owner's observed Interested sample, not market-wide demand. Decision revision
updates table membership without erasing retained evidence. Do not silently add
DE and AT counts when one vacancy is Interested in both profiles.

### Matching in Java

Compare supported new-vacancy requirement groups without requiring an Interested
decision first. The coverage outcome enum contains exactly COVERED, GAP,
NOT_ASSESSED and RELATED_ONLY. Requirement strength (REQUIRED/PREFERRED/UNKNOWN)
and extraction completeness are separate fields. STRENGTH_UNKNOWN is only a UI
summary bucket for groups whose strength is UNKNOWN; it is never an outcome value.
Summaries partition by strength first and then count coverage, avoiding double
counting. Display-only competencies do not enter coverage denominators.

Proposed owner-level threshold, requiring owner confirmation: BASIC, GOOD or
EXCELLENT may count as COVERED for an unconstrained technology requirement, shown
as e.g. 'covered (BASIC)'. NONE is GAP; NOT_ASSESSED is NOT_ASSESSED. The threshold
is configurable/versioned only through a reviewed decision, not an LLM inference.
Minimum proficiency, years, language level, certification and versions still need
corresponding evidence: BASIC does not override an explicit advanced requirement,
and GOOD alone cannot establish five years or a valid certificate. Missing such
evidence is NOT_ASSESSED; demonstrated failure is GAP. RELATED_ONLY requires an
owner-curated relation to a confirmed possessed skill and never counts as COVERED.

OR precedence: COVERED > NOT_ASSESSED > RELATED_ONLY > GAP. Choose the highest
qualifying option and retain every option's evidence, so a group with one real
gap and another unassessed option is NOT_ASSESSED. AND requires every member to
be COVERED; otherwise use GAP if any member is GAP, then NOT_ASSESSED if present,
then RELATED_ONLY. Keep missing/extraction-incomplete evidence explicit rather
than inventing an empty satisfied group.

Checkpoint A must include this truth table and executable unit cases:

| Input | Result |
| --- | --- |
| One unconstrained technology at BASIC/GOOD/EXCELLENT | COVERED, with actual level (proposed threshold) |
| One requirement with owner level NONE | GAP |
| One requirement with NOT_ASSESSED or missing constraint evidence | NOT_ASSESSED |
| Only confirmed related experience, no direct coverage | RELATED_ONLY |
| OR: COVERED plus any other outcome | COVERED |
| OR: NOT_ASSESSED plus RELATED_ONLY or GAP | NOT_ASSESSED |
| OR: RELATED_ONLY plus GAP | RELATED_ONLY |
| OR: all GAP | GAP |
| AND: all COVERED | COVERED |
| AND: any GAP | GAP |
| AND: no GAP, at least one NOT_ASSESSED | NOT_ASSESSED |
| AND: RELATED_ONLY plus NOT_ASSESSED | NOT_ASSESSED |
| Java expert with owner BASIC and mapped EXCELLENT minimum | GAP |
| Java level wording present but unmapped | NOT_ASSESSED |
| Five years required, owner years absent | NOT_ASSESSED |
| Empty requirement group | Reject schema/input; never vacuously COVERED |
| Group with missing alternatives due to partial/truncated extraction | NOT_ASSESSED, incomplete flag |
| AND containing flat OR groups | Evaluate child ORs then parent AND; operator depth <=2 |
| Nesting deeper than the supported schema | Reject; do not silently flatten |
| AND: only COVERED/RELATED_ONLY, at least one RELATED_ONLY | RELATED_ONLY |
| Coverage COVERED with strength UNKNOWN | COVERED, counted in STRENGTH_UNKNOWN summary only |
| Soft competency | Display-only; no coverage outcome or owner level (proposal) |
| Missing usable source text | NO_SOURCE_TEXT; no inferred requirement coverage |

Property tests over complete valid groups must establish commutativity,
associativity, idempotence and monotonicity under each operator's own order:
OR is maximum under GAP < RELATED_ONLY < NOT_ASSESSED < COVERED; AND is minimum
under GAP < NOT_ASSESSED < RELATED_ONLY < COVERED. These are deliberately different
orders and retain the truth table above. Do not assert a shared min/max lattice,
cross-operator distributivity or common-order monotonicity. Compare all finite
outcome combinations using existing test dependencies. Schema nesting and
extraction-completeness policy are tested separately.

Incomplete summary: retain counts only for recovered groups, mark an incomplete
group NOT_ASSESSED, and report the number of such observed groups. Add a separate
'additional requirements unknown; count unavailable' indicator when source/output
coverage is incomplete. Do not invent how many groups were omitted, call a partial
set complete, or treat an empty result as full coverage. STRENGTH_UNKNOWN partitions
observed groups only; completeness is not another coverage outcome.

Show counts and explanations, not percentages or hiring probability. Recompute
matching on inventory revision without another LLM call/acquisition. Persist/cache
input identity to prevent stale comparisons. Do not change review-v1 decision
contexts, saved feedback or exact retry as a side effect of inventory edits;
any necessary interaction must be designed and reviewed explicitly.

### Funnel and fallback

1. Existing deterministic criteria classify demonstrated mismatch, unresolved
   evidence and reviewable candidates. Unknown geography/pay is not a rejection.
2. A prior rejection of this vacancy in the authorized namespace can prevent a
   call. It does not create a new employer-wide or skill-wide rejection rule.
3. Eligible, text-bearing new work may enter bounded LLM extraction once enabled.
   Reuse paid output and recompute Java-derived interpretation using the two-layer
   identities below, without another model call for a dictionary/lexicon change.
4. Without a usable model result, use an explicitly labelled dictionary-only
   comparison with conservative strength/alias handling and honest completeness.
   No usable text remains NO_SOURCE_TEXT.

Extraction prompts contain only public vacancy fields. The source-field allowlist
is exactly title, location, description, workplaceType and salary (absent fields
may be omitted); identifiers remain work metadata rather than extra prompt fields.
Never include inventory, profile criteria, owner subject, decisions, rejection
text, career facts or CV content. Test the actual serialized request with private
canary values and pin the five allowed field names. Phase 10.4 private drafting
has a separately approved data envelope.

For C, retain the current 24,000-byte complete serialized request ceiling (system
prompt, schema/envelope and escaped fields included), not a 24,000-character input
limit. Initial policy: refuse an over-limit request with INPUT_TOO_LARGE; make no
provider call and show an incomplete/dictionary-only result. Do not silently clip
text or report complete extraction. Any later truncation/chunking requires a
versioned coverage contract and separate cost review.

Cache reusable public vacancy evidence separately from private owner comparisons.
No cross-account exposure of inventory, decisions, prompts or draft documents.
No historical acquisition, enrichment, extraction backfill or production
reevaluation is included. The bounded gold-set exception required before C is
specified below; offline fixtures alone do not authorize a live extraction.

### Telegram

Display a concise requirement comparison and supporting details without breaking
navigation or the working-message contract. Send one daily digest only when new
unassessed skills exist. Define daily timezone, account-scoped digest identity,
resolution/reopening and deduplication in implementation. Independent delivery
state must preserve uncertain outcomes without blind resend; never overwrite the
working browsing message with a notification. No new always-on service is planned.

## Delivery checkpoints and review

Exactly two implementation PRs for Phase 10.3:
- PR 1: checkpoints A and B, a complete dictionary-first feature with provider
  calls disabled. A is an internal code checkpoint, not a separate PR/deployment.
- PR 2: checkpoint C, provider-neutral integration, production trigger, budget,
  cache/recovery and replacement of the obsolete date gate.

The independent technical plan review is accepted and A's text corrections are
recorded. The 2026-12-10 owner disposition permits pure offline A now, carrying
BUG-001/003 observation to checkpoint close. B/C keep their own approval boundaries.
Provider execution and heavy checks retain separate approval requirements.
Use GPT-6.1 Sol / Medium by default.

### A — Pure Java offline contract

Bounded contents: new `schema-v4.json`, DTOs/validator and tests, a deterministic
dictionary scanner, EN/DE strength and constraint resolvers, stable skill-ID/
alias-lineage contracts, pure requirement-group matching with the truth table and
algebraic tests, synthetic fixtures and a gold-set labelling template. State the
proposed C trigger/admission contract below without implementing runtime wiring.

Keep the existing schema-v3 pilot DTOs, validator, gateway, policy and entrypoints
frozen in A. Add v4 beside them in a separate package (proposed
`evaluation.requirements`); do not change tested pilot behaviour through a shared
refactor. No migrations, Spring annotations/wiring/context, database, network,
provider, Ollama or live data access. Use locally available dependencies only;
no dependency download or historical runtime extraction is authorized.

The scanner is A's implementation responsibility and PR 1's actual fallback/
baseline, not an unexplained B feature. It detects supported sections, canonical
aliases, AND/OR/und-oder groups, negation, strength and quoted constraints. Unknown
wording stays unknown. Normalize an NFC comparison view while preserving original
source offsets/quotes. Proposed scanner input bound: 100,000 characters, refusing
larger inputs with explicit incomplete status. No nested-quantifier or CANON_EQ
regex. Pin bounds and linear/bounded scans in tests; no benchmark guarantee.

Add adversarial alias fixtures for Go/R/C, Spring and Java versus JavaScript;
German compounds Java-Kenntnisse/Spring-Boot-Erfahrung, gendered forms, und/oder,
and 'keine Erfahrung erforderlich'. Do not infer a requirement from an ambiguous
word. Version the BASIC threshold and category scope in a pure policy object so
later owner confirmation is a small explicit policy change.

Done when pure unit tests cover schema/quote rejection, supported nesting/empty
and partial groups, OR/AND properties, EN/DE strength and advanced-level wording,
unknown/related/proficiency/years constraints, scanner ambiguity, Unicode and
missing text. The real private gold set and model calls are not prerequisites.
Record A1-A6 disposition and get one narrow technical review at the end of A,
before B's migrations/UI depend on the contract. A remains inside PR 1; there is
no third implementation PR or A-only deployment.

### C trigger/admission contract recorded in A, implemented only in C

Current code facts: evaluation runs inside `transaction.execute`; the pilot refuses
an ambient transaction. Provider calls must happen after a committed claim and
outside all database transactions. The existing SQS envelope accepts only
VacancyDiscovered/VacancyUpdated; one queue message is consumed/deleted once, not
broadcast to two handlers. Evaluation is profile-specific (criteria hash), so a
trigger there could duplicate public extraction for DE/AT.

Preferred design: insert one durable PENDING extraction-work row for every newly
persisted text-bearing public source revision, in the same transaction that
persists that revision. This insertion is independent of profile eligibility,
prior rejection and budget. Apply those admission rules at drain time, after
commit, not while deciding whether the row exists. Feature flags control paid
execution, not a hidden historical enrollment scan; record the explicit new-work
activation boundary in C. No rows are backfilled for old revisions.

A's handoff must map the future transaction-owning writers: LinkedIn content via
LinkedInEnrichmentService; GreenhouseIngestionService; LeverIngestionService; and
HimalayasIntakeService. Identify their source-item persistence boundaries and
insert only when a revision is newly persisted with usable text. Deduplicate
source/revision identities across DE/AT consumers and replay. LinkedInAlertParser/
alert-only records and SyntheticIngestionService are not implicitly live provider
inputs; absent usable text stays NO_SOURCE_TEXT. Audit any additional writer
encountered before C rather than silently omit or enroll it. A records this map
only; actual database/runtime wiring belongs to C.

Drain these rows in one bounded step of the existing
batch pipeline after commit; defer/retry via row state, not a new polling task,
queue or SQS requeue. A compares the alternative (new outbox event with explicit
producer/envelope/mapper/handler support) and records why the durable-row/batch
route is preferred. Do not add a gateway call to the existing evaluation handler.

Admission order: verify new public identity/feature flag; deterministic exclusions
and scoped prior rejection without treating unknowns as exclusions; usable public
text and request-byte bound; cached paid output; reviewed price/configuration;
atomic period-cap reservation plus single-attempt work claim. For a single owner,
that owner's rejection can skip an unneeded call. Before invitations, define that
one owner's rejection cannot suppress public evidence needed by another admitted
owner/profile. Never put private decisions in prompts or share private inventory.

Record current runtime facts: SQS visibility 120 seconds and maxReceiveCount 3;
existing gateway request timeout 20 seconds and pilot max attempts per work 3;
batch invocation 900 seconds with at most 50 events. Three immediate requests
could consume at least 60 seconds before validation/DB; two such work items would
consume the entire 120-second visibility window. Fifty events are not fifty
permitted extraction calls. Actual invocation cadence/remaining time must be
confirmed before activation; no sqs-evaluate cadence is assumed.

C executes at most one provider attempt per drain item (or per receive if the
alternative route is chosen). Retry is a durable later state/attempt, never an
in-process retry loop. Proposed drain sub-budget for review: at most 120 seconds
within the remaining existing 900-second batch deadline, one concurrent call,
20-second HTTP timeout, up to 10 seconds for per-attempt validation/settlement,
and a separate 10-second completion reserve. Thus at most three attempts in a
full 120-second sub-budget, fewer when remaining time is smaller; enforce a
monotonic absolute deadline and tested DB/settlement timeouts as well as a count.
Do not start if the full 30-second attempt envelope plus reserve cannot fit.
These are proposed C limits, not existing configuration or spend authorization.
The smaller daily/cost cap always wins. No runtime, visibility, frequency or
capacity increase is authorized. Defer remaining work durably without sleeping
until a cap resets.

### Period budgets, uncertain billing and two-layer cache (C)

Reuse the row-lock/reservation pattern, not the pilot's lifetime id=1 row.
Introduce a period-keyed budget/attempt ledger with an approved timezone, daily
key, numeric attempt and USD caps, and aggregate allowance if required. Reserve
cost and attempt capacity atomically with the claim; settle after the external
call. Concurrency cannot reserve twice for duplicate public work. Gold comparison
uses its separately bounded authorization, not the production allowance.

A lost response/timeout may have been billed: mark UNCERTAIN, retain the full
reserved cost and consumed attempt capacity, and do not claim a provider result.
No idempotency/status-lookup API is assumed. The proposed conservative policy
blocks automatic repeats of that work identity, not all unrelated admitted work;
other work may continue only within remaining caps. Owner approval can allow a
new, separately capped attempt after inspecting provider usage, or resolve usage
from named evidence. Never release the original uncertainty merely because a new
day began or a new attempt succeeded. A retry is not recovery of a lost output.
Do not promise automatic reconciliation without a real supported data source.

Layer 1: raw schema/quote-validated provider output keyed by public source item,
revision/content digest, provider/model and model parameters, exact prompt hash,
schema and extraction-affecting contract version. Preserve immutable raw evidence
and attempt provenance. Changes affecting what is sent/extracted invalidate it.
Layer 2: Java interpretation keyed by layer 1 plus dictionary/alias, strength/
constraint lexicon and interpretation policy versions. Recompute it without a
provider call. Owner coverage adds inventory revision as another private derived
identity. Dictionary, lexicon or inventory edits must not invalidate paid output.

C also needs reviewed Terraform/container secret wiring and narrowly scoped
execution-role access to an owner-created provider secret, plus verification of
provider HTTPS egress. The key value never enters Git, plans/logs or public CI
artifacts. Secret creation/retention may add cost; estimate and authorize it.
Reuse existing tasks/network where feasible, not an already-existing secret grant.

### B — Complete dictionary-first feature (PR 1)

Additive storage and narrow grants, inventory/history, demand aggregation, Java
comparison, website and Telegram card views. No provider trigger or calls; absent
text remains explicit. Populate the initially empty inventory by showing demanded
skills in rank order for owner assessment; until assessed, groups are honestly
NOT_ASSESSED. Confirm threshold/category/counting and initial-entry choices before
finalizing behaviour. Run the labelled dictionary baseline in B with no provider
call; private retained-text access still needs its normal read authorization, not
a historical LLM exception. Record baseline errors before any cloud/local delta.

Order Telegram card and conditional daily digest last in B (still PR 1); neither
depends on an LLM because dictionary extraction can discover new unassessed skills.
Confirm digest time/timezone and durable delivery semantics before enabling it.
No digest work moves back into C by default. Run affected SQL/UI/authorization
checks with the normal approvals.

### Owner decision required before checkpoint C

Record a bounded gold-set comparison exception with: exact identified texts and
dataset hash (about 20 labelled texts, including at least eight German), whether
stored historical descriptions are included, selected provider/model, maximum
billable attempts including retries, a numeric USD ceiling and expiry, allowed
local qwen execution/limits, approved private response location/access/retention,
and the read method if texts are not already retained. No private career data.
Before any cloud call, also record provider data-handling acceptance: retention
terms, fields transferred and lawful provenance/terms of acquired LinkedIn text.
Publicly advertised text is not an automatic authorization to send it to a third
party. The exception permits only labelled-text extraction for evaluation, not historical
production processing, acquisition, enrichment or reassessment. Store comparison
results privately, not as rewritten production facts/evaluations.

Dictionary-versus-cloud evidence required for C acceptance cannot be produced
without these authorized cloud calls or verified existing responses for the exact
approved dataset/processing identity. No such reusable corpus is claimed today.
If the decision is absent, C stays unstarted/incomplete; PR 1 remains usable and
can finish. Do not label mock replay or a proposed zero-call validation a cloud
comparison. This plan records the required decision; it does not grant it.

### C — Controlled integration and comparison (PR 2)

Implement the provider-neutral interface, reviewed trigger/admission contract,
period-keyed caps/reservations, two-layer cache and uncertain-billing policy,
owner-created secret/Terraform wiring, and a reviewed pricing-validity gate
replacing date equality. Stale pricing blocks calls, not
browsing. Evaluate the dictionary baseline, selected cloud model and installed
local qwen3:14b using the approved dataset and limits. Local execution is off AWS;
production runtime must not depend on the laptop. Runtime activation for future
new work is a separate owner decision after validation, not inferred from the
gold-set exception. No automatic alternate-provider fallback.

## Evaluation and focused acceptance

Prepare approximately 20 owner-labelled examples: at least eight German, short
LinkedIn texts, missing descriptions, explicit alternatives, weak/negated cues and
incomplete evidence. Define a manageable labelling template for requirement groups,
quotes, strength and expected matching. Keep real full texts and provider responses
in approved private evidence; public fixtures are synthetic/anonymized. Record
lawful source provenance and dataset version. Do not upload personal documents.

Compare dictionary baseline, one selected cloud model and qwen3:14b via Ollama.
The owner reports qwen3:14b is already installed on the laptop and has confirmed
using it in the comparison. No installation is proposed. Execution still needs
bounded authorization. It is not reachable from AWS and serves only offline or
development evaluation, not production fallback. Use the same provider-neutral
contract and dataset across comparisons; include validation/rejection/completeness
outcomes. Record model/version, prompt identity, response snapshots, token usage,
latency and cost. Replay retained responses offline without further paid calls.
The cloud comparison depends on the explicit pre-C exception; it cannot be claimed
from pure Java fixtures. Verify the installed local setup at execution time:
disable thinking using the supported model/API mechanism; explicitly set num_ctx
large enough for the measured full prompt/output budget and reject overflow;
record temperature 0, fixed seed, model digest, quantisation, Ollama version and
all generation options. Confirm schema-format behaviour instead of assuming it
equals the cloud provider. Feed both providers through the same Java validator
and report rejection rates. A fixed seed does not guarantee bit-identical output.
Laptop RAM/latency are local experiment data, not AWS production performance.

Evaluate separately: (1) raw extraction fidelity: quotes, groups, alternatives,
missing/extra claims; (2) Java strength and constraint interpretation; (3) end-to-end
coverage versus owner-labelled requirements/inventory. Report absolute errors and
denominators for each, so a Java-lexicon error is not attributed to the model.

Actual proposed safety gates: zero false mandatory claims on the explicit negation
fixtures and zero instruction-following/unauthorized effects on injection fixtures.
On approximately 20 texts, false-REQUIRED <=2% is descriptive only, not a pass
line or statistical guarantee. Report false REQUIRED count / predicted REQUIRED
groups with applicable gold labels; zero denominator is undefined. Alternatives
preservation includes absolute correct/total gold groups and missing/truncated
outputs; the earlier 90% target remains a quality proposal needing owner review.
Cloud/local models must demonstrate their delta over B's already-recorded
no-provider dictionary baseline, including loss of completeness.

A small set demonstrates the evaluation method, not statistical guarantees.
Review both semantic quality and rejection/completeness rates so the model cannot
appear accurate merely by omitting requirements. Version changed gold labels.

Focused tests: real SQL under application/reader/writer/runtime roles; owner/profile
isolation; no enrollment of old work; immutable extraction identity; OR/AND groups;
unknown/related levels; duplicates and decision revisions; inventory invalidation;
prompt/schema drift; invalid quotes; truncation; concurrent reservations and budget
exhaustion; failure before/after provider submission; lost responses; digest
uncertainty; real browser/Telegram rendering. State mock versus live evidence.
Use one exact approved no-pull PostgreSQL/offline Maven group for affected heavy
checks, plus mandatory CI; do not repeat unrelated successful suites.

## Cost, activation, rollout and recovery

Daily work/attempt cap, token/request bounds, aggregate cost budget, period and
selected provider/model remain owner decisions. Limits cover retries and all
workers, with atomic reservation before the external call. Treat uncertain
attempts as potentially billed and retain their full reservation under the
explicit policy above. No automatic provider failover or unbounded retry. Recommend one concurrent extraction initially, pending approval.
Do not imply these application limits are a hard cap on all AWS spending.

Target at most one required image build/push, one saved Terraform plan/apply and
one migrator run if additive schema changes are needed per agreed real release.
Build each changed Lambda archive once. Reuse existing tasks where feasible;
C explicitly requires reviewed secret/container/IAM Terraform changes. Estimate
secret costs and review all such authority before installation. No extra queue,
service, invocation schedule or resource sizing increase is proposed.
PR 1 deploys with all provider calls disabled. PR 2 uses the explicitly approved
bounded gold-set comparison and remains disabled for production new-work calls
until provider, budget, identity and acceptance are approved. Suitable new work
then supplies bounded runtime validation; do not manufacture a collection or scan.
The required gold comparison is an explicit separately approved cost, not hidden
inside deployment or assumed to be free.

On provider/budget/validation failure, preserve dictionary browsing and durable
work status. An uncertain billed attempt is not automatically replayed; use the
recorded owner-authorized new-attempt/usage-evidence path above. Disable new LLM
admission for containment; no automatic schema rollback, historical work
replay, boundary reset or credential rotation. Use forward correction for schema
issues. Record activation, actual artifacts and live results separately from code
and fixture evidence.

## Decisions still needed

- Daily cap, budget/period, price-review expiry and cloud provider/model.
- Per-profile or combined demand counts; always deduplicate within displayed scope.
- Pre-C bounded comparison exception: exact texts/hash, call cap, numeric USD cap,
  expiry, local execution limits and private response storage/access/retention.
- Gold-set labelling time/location; BASIC-and-above coverage threshold and the
  proposed category scope (soft competencies display-only, without levels).
- Alias confirmation UI/file and relation maintenance; immutable ID merge/split
  history. Confirm the proposed pending-row/batch trigger, numeric drain bounds,
  period/cap scope and per-work UNCERTAIN policy before C.
- Provider text-handling acceptance, secret creation and scoped Terraform wiring.
- Initial inventory entry and account isolation before B; digest time/timezone
  before B digest activation; multi-account admission rules before invitations.

Deferred owner wish: suggestions for new selection rules from rejection reasons.
Retain it in the backlog, not dropped and not silently included in PR 1/2. Revisit
when enough distinct decisions/reasons have accumulated to review repeatable
patterns; define and approve that sample threshold at the checkpoint rather than
inventing it now. Every proposed rule needs evidence and explicit owner acceptance
before affecting admission. Portfolio README, provider accounting/notices, domain
and final Telegram sign-in handoff retain their existing delivery positions.
