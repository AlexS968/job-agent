# Phase 10.3 | Production LLM advisory skills and dynamic dictionary

## Phase 10.3 | V5.1 candidate after Development D

The gateway binds advisory-requirements-v5, the revised Haiku 5.5 prompt and
provider settings in its configuration digest. The V3 responses from stages A
and B are development data. Replay measures Java changes only. A fresh approved
evaluation, review and release checks are required before production admission.
Earlier pilot descriptions below are historical where they differ.

The model identifies the role of each occurrence before assigning importance.
Only directed QUALIFICATION groups are eligible for comparison in V5.
RESPONSIBILITY, TECH_STACK, EXAMPLE and UNKNOWN retain grounded discoveries.
Missing or malformed roles and directions and contradictory directions cause
partial recovery. Stored UNSPECIFIED projects as UNKNOWN. Java checks structure,
bounds, case-sensitive boundaries and unique unmasked evidence. It does not
infer headings, connectors, optionality or negation. A grounded assertion can
still be semantically wrong. The short evidence request omits importanceQuote.
The decoder still accepts valid optional provenance.

Ordinary multi-term SINGLE children are unresolved discoveries. With an explicit
open alternative the same structure becomes one open OR. Loss of a branch
prevents confirmation. Conflicting claims about one occurrence invalidate
directions before deduplication, retaining a choice over a standalone claim.
Decoder occurrence lookup assumes a quote mapped by the same masked source
index. Never pass stored spans to that lookup. Independently validate original
UTF-16 offsets, substring identity and bounds when reading.

Projection 3 uses MODEL for supported directions. A missing or unspecified
direction and a damaged group retain terms for discovery without comparison.
An explicitly open choice may be satisfied but cannot establish a gap.
A compatible unique deterministic overlap retains its own target and floor.
Otherwise ADVISORY_FALLBACK compares numeric and CEFR levels only at 0 and 4,
uses held and expiry for certificates and leaves education unknown. No default
target or floor is assigned. Suggestions, assessment, deterministic Skills v2,
ranking, exclusion and the V63 inventory boundary remain owner-controlled.

Read the configuration of the effective extraction, including on duplicate reuse.
Accept role-free V2–V4 documents and require consistent roles in V5. Null or
unsupported extraction configurations are isolated through `InvalidDocument`.
Later comparison drains can select those records again, adding database work
without paid re-extraction. No reliable legacy discriminator exists for a null
configuration. When refreshed under the V4/V5 eligibility policy, historical V2
terms without model importance remain discoverable but lose Java-derived labels
and comparisons. The reader checks original offsets without reapplying masking.
No historical deletion, migration or automatic paid re-extraction is required.

### Development D and the V5.1 correction

Development D used V5 at c6716554 on the 20 historical A+B descriptions.
All 20 requests completed. Java decoded 19 documents, including 17 partial
documents. Fourteen met the usability rule. Compared with the V4 M2 replay,
intact reference alternatives increased from 3/11 to 6/11 and supported
additional mandatory groups from 140/216 to 142/189. Correctly classified
anchors fell from 92/115 to 89/115. These are development observations on
reused cases. Source judgments and frozen reference labels are separate.

V5.1 keeps extraction version V5 and projection 3. The prompt asks the model
to preserve complete choices, including unnamed alternatives, check shared
quotes and copy inflected names verbatim. Java adds no semantic inference.
An extra scalar at the JSON root previously invalidated a whole response.
The decoder now discards unknown root strings, numbers, booleans and nulls.
Only for UNKNOWN_ROOT_FIELD, groupIndex is -1 and termCount counts discarded
root fields. This single bounded warning records no field names or values,
counts no rejected groups or lost skills and does not change completeness.
Unknown containers, extra nested fields, duplicate keys and trailing content
remain subject to the existing strict checks.

### Evaluation gates before activation

Replay saved D responses to isolate decoder recovery. Review recovered claims
against their sources before drawing conclusions about usefulness. Replay
cannot measure the revised prompt. The proposed seven-case smoke and independent
Stage C each require separate owner authorization. Confirm the latest hosted
checks, zero open new-code findings, frozen request identities, pricing and
financial limits before any authorized inference. Production disposition and
any limited release mode remain open for owner discussion after Stage C.
No such mode is implemented.

#### Independent Stage C — owner decision, 2026-12-27

These release minimums and improvement targets apply only to Stage C. They
leave the historical A/B decisions and Development D unchanged. Each live
evaluation and production activation still require separate owner approval.

Use 10 new German and 10 new English vacancies
disjoint from A+B. Freeze occurrence annotations and scoring rules before
inference. Double-annotate four independently and report agreement on matched
occurrences plus unmatched spans. Separate confirmed, unsupported and ambiguous
evidence. Report counts and denominators overall and separately for DE and EN.

| Metric | Release minimum | Target |
|---|---:|---:|
| Usable documents | 16/20 | 18/20 |
| Additional REQUIRED precision | 80% | 90% |
| Conservative additional REQUIRED precision | 75% | 85% |
| REQUIRED recall | 75% | 85% |
| PREFERRED recall | Report only | 75% |
| Fully correct reference alternatives | Report only | 80% |
| Documents rated useful or partly useful by the owner | 16/20 | 18/20 |

Count source occurrences. Divide supported additional REQUIRED claims by all
supported and unsupported additional REQUIRED claims. For conservative precision,
also include ambiguous claims in the denominator. REQUIRED recall is the share
of annotated REQUIRED occurrences correctly retained and classified. Require
at least 40 unambiguous additional REQUIRED judgments for precision and 40
annotated REQUIRED occurrences for recall. A smaller denominator gives
insufficient evidence for the corresponding gate.

Require zero REQUIRED labels contradicting explicit optionality or negation,
zero confirmed mandatory branches detached from explicit alternatives, zero
confirmed comparisons for non-QUALIFICATION roles and zero confirmed arithmetic
errors in the target-independent fallback (C1).

### Operator preflight (separate authorization)

1. Verify main, deployed revision and image digest against the completed journal,
   CI, Sonar new issues and image security evidence. Confirm release idle, no
   recovery, unchanged V63 and application grants. Require owner acceptance of
   development and fresh results or an explicit bounded fallback decision.
2. Verify credential availability without printing it. Check provider service,
   billing, configuration failures and current official model pricing against
   the deployed cost formula. Confirm standard service and no cache creation.
   Record the price evidence, date and operator privately. Stop on mismatch,
   missing access, an unresolved pause or a request exceeding its reservation.
3. Save exact private before values using the following readback in one stable
   snapshot. Do not infer settings from migration defaults. Use an authorized
   role with queue function access. Store only aggregates outside the private
   operator record. Check the current Europe/Berlin day and month, including
   pending and uncertain reservations. The reserved balance includes reconciled
   estimates, so do not sum these two columns to calculate spending.

```sql
SELECT to_jsonb(s) AS before_settings FROM public.skill_llm_settings s WHERE singleton;
SELECT period,reserved_micro_usd,estimated_micro_usd FROM public.skill_llm_budget ORDER BY period;
SELECT outcome,count(*),sum(reserved_micro_usd),sum(estimated_micro_usd)
FROM public.skill_llm_attempts GROUP BY outcome;
SELECT count(*) AS unresolved FROM public.skill_llm_attempts a
CROSS JOIN public.skill_llm_settings s
WHERE a.outcome='CLAIMED' OR a.estimated_micro_usd>a.reserved_micro_usd
   OR (a.outcome='CONFIGURATION_FAILED' AND
       (s.provider_resume_at IS NULL OR a.started_at>=s.provider_resume_at));
WITH q AS MATERIALIZED (
 SELECT public.skill_llm_queue_state(id) AS state,retry_after FROM public.skill_llm_work
)
SELECT state,count(*) AS total,
 count(*) FILTER (WHERE state IN ('PENDING','VALIDATION_LIMIT')
 AND (retry_after IS NULL OR retry_after<=statement_timestamp())) AS due
FROM q GROUP BY state ORDER BY state;
```

Report due PENDING and newly released VALIDATION_LIMIT counts separately,
including explicit zeros for PRE_ACTIVATION and EXPIRED. Exclude retry waits,
duplicates and terminal work. List SCREENING separately. If DISABLED or
PRICE_REVIEW_REQUIRED hides the limit, assess the otherwise eligible PENDING
rows from the same queue function with due retry dates, separately from
validation-only releases, after confirming all other guards. Stop if exact
counts cannot be established. Queue eligibility precedes request size and
budget checks. Report the backlog before approval. Never reset intake or
trigger an unscheduled replay.

### Conditional change (only after separate owner authorization)

Use bound parameters in one transaction on a single connection. Acquire the
same lock as claim and settlement. Repeat the preflight under the lock and
stop on any changed snapshot, concurrent claim, unavailable tariff or provider
pause. Do not hold a transaction while obtaining approval or calling a provider.

```sql
BEGIN;
SELECT pg_advisory_xact_lock(61003001);
SELECT to_jsonb(s) FROM public.skill_llm_settings s WHERE singleton FOR UPDATE;
UPDATE public.skill_llm_settings s
SET enabled=true, daily_micro_usd=100000, monthly_micro_usd=1500000,
    request_micro_usd=50000, validation_attempt_limit=NULL,
    price_reviewed_through=DATE '2027-03-31'
WHERE singleton AND to_jsonb(s)=CAST(:before_settings AS jsonb)
  AND first_activated_at IS NOT NULL
  AND (statement_timestamp() AT TIME ZONE 'Europe/Berlin')::date<=DATE '2027-03-31'
RETURNING to_jsonb(s);
```

Require one returned row, exact intended values and unchanged first activation,
source ceiling, provider resume marker, dictionary revision, attempt history
and period balances. Otherwise ROLLBACK. Only then COMMIT, repeat readback and
save the exact after image. Renew official pricing review before expiry.
PRICE_REVIEW_REQUIRED stops new paid admissions after the reviewed date.
The proposed limits are USD 0.10/day, 1.50/month and 0.05/request.
The nullable pilot limit removes only the cumulative count fence.

### Pause, recovery and acceptance

For an immediate paid-admission pause use the same transaction, lock and row
readback, substituting this update with the current exact snapshot. Require
one affected row, commit and verify. Reconcile any already admitted requests.

```sql
UPDATE public.skill_llm_settings s SET enabled=false
WHERE singleton AND to_jsonb(s)=CAST(:current_settings AS jsonb) RETURNING to_jsonb(s);
```

For authorized settings recovery, check for intervening changes under the
same lock. Bind the private before row and exact expected current row. Stop on
any discrepancy. Restore enabled only with renewed approval and valid pricing,
otherwise keep the pause. Never edit attempts, balances or provider health.

```sql
UPDATE public.skill_llm_settings s
SET enabled=b.enabled AND :resume_authorized,
    daily_micro_usd=b.daily_micro_usd, monthly_micro_usd=b.monthly_micro_usd,
    request_micro_usd=b.request_micro_usd, validation_attempt_limit=b.validation_attempt_limit,
    price_reviewed_through=b.price_reviewed_through
FROM jsonb_populate_record(NULL::public.skill_llm_settings,CAST(:before_settings AS jsonb)) b
WHERE s.singleton AND to_jsonb(s)=CAST(:current_settings AS jsonb) RETURNING to_jsonb(s);
```

Before any incompatible downgrade, pause the entire batch and drain in-flight
work. Keep it paused until V5 is restored and verified. Disabling paid admission
alone leaves free refresh running. Preserve all evidence and newer projections.
Review the release controller's schedule restoration before rollback.

The contact heuristics cover
common phone, address and recruiting patterns, including inline contact clauses.
Unusual names, titles, phone formats and ambiguous technical numbers can still
cause missed or excess masking. Only standalone contact headings mask the remaining description. Inline
introductions are bounded. Google libphonenumber checks DE and AT national
formats and international numbers at VALID leniency. The owner accepts residual
contact risk for personal use of employer-published descriptions. Report residuals
without values. Further inference requires separate approval.



Observe the next ordinary eligible source in newest-first processing. Confirm
one expected attempt, V5 configuration, validated extraction, resolution,
discovery, owner comparison, UI, ledger reconciliation and duplicate prevention.
Check unchanged deterministic ranking and exclusion and unresolved failures,
including BUG-012 independently. Without an eligible vacancy report insufficient
live evidence and seek separate approval for a bounded observation. Deployment
alone does not demonstrate recurring operation.

## Phase 10.3 | Candidate 02 advisory vocabulary (V63, local implementation)

The owner approved a one-time bulk seed as an exception to source-backed admission.
The reviewed starting point is V62, with 14 active identities and 19 forms. The
proposed V63 contains 96 active identities and 245 forms, including the canonical
names. It preserves all existing identities and names, adds 82 identities and
226 forms, and leaves 160 slots under the existing 256-skill limit. All new entries
start unassessed. A missing assessment is distinct from an explicit level zero.
Normal discovery still requires an accepted source-backed term and an authorized
owner action. No bulk write API is added.

The migration embeds a single public dataset. The original alias prefix binds the
pinned V50 snapshot to the two live dictionary representations. V63 takes the
V61 advisory lock, locks settings, verifies the baseline and history, checks
normalized keys and owner rejections, and inserts the immutable snapshot before
referencing its version. The snapshot links the immediately preceding revision.
The conditional settings update advances only the advisory revision. The initial
revision varies between installations. A supported ACCEPT or LINK would leave
dictionary history and fail the baseline check. An unrecorded revision-only edit
on an otherwise empty installation cannot be distinguished from its random initial
revision. No supported operation makes such an edit.

The vocabulary keeps REST APIs, design and development separate. Jakarta EE and
JMS use approved platform families. Original evidence and version constraints
remain in the stored extraction. A historical family name does not prove modern
platform experience. Generic cloud and container knowledge are distinct from
specific technologies. Spring, Spring Boot, Spring Batch and Spring AI retain
separate identities. The seed includes Insurance domain and German variants.
Ambiguous abbreviations and broad certification labels remain eligible for review
through the normal discovery path. A name match alone does not establish a
qualification. LINK checks kind equality. Exact resolution uses the name key.

The deterministic scanner uses the pinned dictionary-b-v1 resource. The seed
does not update skills_config, owner assessments or deterministic calculations.
A later assessment advances the account revision. Deterministic freshness is
scoped to the skills and overrides used by a calculation. The dynamic advisory
dictionary also affects recognition of nearby skills, so recomputation may
change the interpretation of a previously accepted sentence. The existing
comparison path uses stored evidence without new model calls. The validation
limit, attempt history and budget controls remain in force.

### Focused offline evidence

The focused Java run passed 40 unit tests and four integration methods. A
clean installation reached V63 and the V62 upgrade retained the stored
document and accounting. The previous migration set validated the upgraded
database. JUnit 5 became known with its original version evidence, while the
unassessed match remained UNKNOWN. An explicit rating for a newly seeded
skill left the unrelated C++ blocker and its calculation fresh. The 49
Python tests covered SQL, permissions, handler contracts and release policy,
including the inventory pages and a competing transaction's lock check.

One synthetic context changed interpretation. In “Java required with Kafka”,
the advisory strength for Java changed from REQUIRED to UNKNOWN when Kafka
became recognizable as another skill in the same clause. This is a conservative
side effect of the existing ambiguity rule. It warrants review separately from
the intended increase in resolved IDs. There is no measured production rate
for this effect.

### Descriptive vocabulary overlap

The following counts use the same preparation sample. They measure exact name
matches and exclude version fallback. They do not measure extraction accuracy
or production performance. Earlier candidate results are retained separately.

| Reference | Baseline | Candidate 01 | Candidate 02 | Final V63 |
| --- | ---: | ---: | ---: | ---: |
| Original | 72/494 | 377/494 | 295/494 | 290/494 |
| Expanded | 85/865 | 525/865 | 386/865 | 377/865 |
| Core | 78/733 | 435/733 | 328/733 | 321/733 |

After freezing the vocabulary, use newly collected vacancies for a holdout.
Deduplicate accepted terms by vacancy and skill ID, and use normalized name
keys for unresolved terms. Report known-ID coverage by REQUIRED and PREFERRED
strength and separately for ALTERNATIVE groups. Keep rejected groups and
ambiguous classifications visible as separate counts.

### Delivery and recovery

Before publication verify the exact migration checksum, compatibility with
the previous application and the release baseline. A conflicting identity,
alias, rejection or unexpected history aborts the transaction. Reconcile
actual entries with the owner before preparing a replacement. For an uncertain
apply, preserve the release lock and inspect Flyway, the journal, the version
snapshot and both alias stores. The previous application can use the additive
dictionary after a compatible release recovery. A code rollback retains the
installed data. Correct a confirmed data issue through a separately reviewed
forward migration that preserves history and owner decisions.

After delivery confirm the 96 identities, 245 forms, unchanged deterministic
configuration, historical attempt and budget state and advisory refresh.
The current limit is exhausted at four attempts. The seed grants no additional
paid admission. Production delivery and acceptance are pending.


**December 21 consolidated correction:** D1–D3 and F1–F10 were implemented and focused checks passed. See [the correction handoff](PRODUCTION_LLM_CORRECTIONS.md) for the current queue, authoritative owner/alias decisions, stale evidence, provider failure and pricing contracts, focused evidence and pending gates. The implementation and evidence below record the earlier reviewed snapshot. In particular its activation cutoff, no-retry, high-tier-settlement and stale-comparison descriptions are superseded by the correction handoff.

Status: uncommitted implementation for independent review. Offline focused
results are recorded below. Paid extraction remains disabled. No deployment,
AWS action, provider inference, owner activation, or historical replay occurred.
The evaluation publication remains separate.

## Approved boundaries and implementation

- V61 adds a durable public source queue in the same capture transaction. Its
  initial source ceiling excludes existing source IDs. Only current, eligible
  sources in an activated authorized Skills scope can reserve a paid call;
  explicit NOT_CANDIDATE is never admitted. The legacy v3 pilot is unchanged.
- The paid path sends only the retained public description after masking
  contact lines, email addresses, phone numbers and URLs. The mask preserves
  UTF-16 indices. It is a bounded heuristic, so privacy review of the production
  public input contract remains part of activation. No owner profile, CV,
  private assessments, decisions or account information enter the request.
- Claude Haiku 5.5 uses single-attempt Messages API, standard-only service,
  disabled thinking, medium effort, 8,192 output tokens, maximum 24,000 request
  bytes and 256,000 response bytes. A 25-second end-to-end request timeout
  cancels the HTTP attempt. Source, digest, version, effective configuration
  fingerprint, safe provider request identity, usage, latency and observed
  micro-USD are retained; raw provider output is not stored or logged.
- Java validates independently supported groups, unique exact quotes, original
  full heading lines, constraints, original offsets and explicit OR branches.
  Unknown, negated, incomplete and unsupported evidence cannot produce a
  deterministic exclusion. A partial response retains only independently
  validated groups. The advisory comparison uses existing Skills v2 evaluation
  of numeric and qualification evidence and preserves AND/OR and unknown
  alternatives. It is isolated from ranking, stored v2 calculations, feedback
  and owner decisions.
- A transaction advisory lock serializes reservation, settlement and dictionary
  approval. Berlin day/month totals include outstanding reservations. Caps are
  $0.30/day, $3/month and $0.05/request; price review expiry and unknown usage
  fail closed. No paid retries or automatic historical re-extraction occur.
  A expired claim becomes UNCERTAIN with its reservation retained. A confirmed
  response settles to observed cost. A cost-bound discrepancy stops new paid
  admission. The worker has a 120-second sub-budget with a 30-second admission
  envelope and leaves at least 60 seconds of the primary batch deadline for
  existing Skills refresh/digest. There is no permanent item-count cap.
- Existing primary LinkedIn normalized description and content identity remain
  unchanged. Supplementary capture receives structural HTML or original plain
  text for future sources. Historical facts and deterministic calculation
  rows are not rewritten. This corrects the confirmed flattening location
  relevant to BUG-010. The 2,048-character evaluation scanner stop guard is
  separate from active `ScoringRequirements`; the existing deterministic
  dictionary version and formula are pinned. The new advisory contract has
  bounded evidence quotes, without a whole-flat-line skip rule.
- The advisory dictionary has its own revision. Approved new IDs and aliases
  appear in existing Skills inventory without deployment, and are reused by
  later advisory comparisons. Alias collisions and category mismatch fail
  closed. The immutable decision journal supports exact UUID/JSON retries.
  Rejections are scoped to namespace and normalized name; another account may
  approve a globally shared alias without removing the original rejection.
  The original owner sees REJECTED until explicit resolution. Assessments and
  owner decisions remain account-local. No automatic dictionary writes occur.
- The ordinary weekday batch recomputes stored authorized advisory comparisons
  from the existing accepted evidence following inventory or dictionary changes,
  without paid calls. Until that batch completes, the reader reports
  PENDING_COMPARISON. Expiring certificate evidence also invalidates freshness.
  This is asynchronous; an owner dictionary action does not call Claude.

## Phase 10.3 | Advisory extraction quality candidate

Local implementation for joint review. Deliver the frontend first. Confirm successful
frontend delivery before publishing the backend. No schema, dictionary, prompt, gateway or admission change. The 4/4
validation ceiling remains exhausted. No provider request is needed to
reinterpret accepted evidence.

- Optional string cue failures produce bounded warnings. Structural errors,
  ambiguous or masked quotes and unsupported boundaries still reject groups.
  Recovery preserves the source spelling and original offsets. Only consecutive
  otherwise valid split leaves with complete flat word alternatives are eligible
  for OR reconstruction. The existing OR checks still apply.
- The projection uses source-local cue binding and explicit headings. Unresolved
  scope, negation, conflicts and descriptive text remain UNKNOWN. Applicable
  wording without a stronger cue can produce PREFERRED with DEFAULT origin.
  The API preserves term strength and group importance with additive origin
  fields. The old client renders plain labels. The proposed client explains
  inferred preferences once in the advisory area.
- Projection version 1 refreshes eligible legacy rows within the existing
  batch and transaction lock. A legacy row can still appear CURRENT until that
  batch. Outside the eligible population it can remain unchanged. A higher
  version is protected even when the source context is stale.
- On backend rollback the old binary ignores the version. Existing projections
  can remain visible until its regular invalidation triggers fire. Those writes
  lack a version and become eligible again on re-upgrade. Use ordinary release
  recovery and verify the stored document and comparison read paths. Reverting
  the frontend alone restores plain labels.
- Pending gates include independent review, hosted CI and Sonar, exact image
  security review, frontend delivery, normal backend CD and separate live
  acceptance. The seven historical comparisons can only show reinterpretation
  of eligible evidence. No recovery rate for previously discarded groups can
  be established from stored diagnostics.

### Synthetic evidence for the quality candidate

The 128 frozen cases in `src/test/resources/skills/advisory-quality.json`
supply 148 input groups under each vocabulary. On V63, accepted inputs rose
from 88 to 109. Nine split inputs became four OR groups, yielding 104 output
groups and 121 terms. The 39 rejected inputs include deliberate negative
controls. Five invalid hints were dropped and seven names recovered. Matching
strength including negation rose from 62 to 121 of 121 expected terms.
False mandatory results fell from 21 to zero. All nine negations survived.
Importance differed between dictionaries on four cases before and zero after.
Exact dictionary resolution still failed for 17 of 121 V63 terms.

“Experience with Java” now projects as Preferred (inferred), while “Docker
preferred” projects as Preferred. The client uses server-provided provenance.
Both the previous and proposed clients passed isolated synthetic browser
checks. Production accuracy and deployed client identity require live evidence.

## Owner API and UI

Protected `GET /vacancies?view=skills&action=llm_card&profile=alex-de&vacancyId=...&sourceId=...&offset=0&limit=20`
uses the actual session owner, profile grant, current source context, separate
advisory dictionary revision, inventory revision and bounded evidence page.
States include NO_EVIDENCE, PENDING, CLAIMED, FAILED, UNCERTAIN, INELIGIBLE,
PENDING_COMPARISON and CURRENT. CURRENT includes `extractionState` READY/PARTIAL,
`extractionId` decimal string, source identity/revision, dictionary/inventory
revisions, group importance/operator/match state, alternatives, source quotes,
known skill ID, owner assessment and NEW/KNOWN/REJECTED suggestion state.
The separate read may be unavailable while existing vacancy browsing remains
operational. Stale source identity is denied and error responses are explicit.

Use the existing protected `/feedback` write and retained request slot:

```json
{"action":"skills_llm_dictionary","profile":"alex-de","requestId":"11111111-1111-4111-8111-111111111111","expectedRevision":"22222222-2222-4222-8222-222222222222","payload":{"vacancyId":8,"sourceId":99,"extractionId":"123","nameKey":"synthetic skill","decision":"LINK","targetSkillId":"33333333-3333-4333-8333-333333333333"}}
```

ACCEPT and REJECT require `targetSkillId:null`. The owner must use an existing
active same-kind skill for LINK. The complete request is fenced by dictionary
revision and accepted source evidence; retries return the stored request,
revision and `replayed`. React shows source quotes, required/preferred/unknown,
AND/OR, match state and partial/error states. Accept, link, reject, assessment
navigation via the existing Skills editor and exact retained replay are present.
The protected write feature flag remains required. A saved dictionary change
may need the next batch before advisory evidence displays its current comparison.

## Focused evidence (offline synthetic)

- Java initial focused run: 34/34. Final affected run: 18/18, including the
  PostgreSQL 17.11 `AdvisoryPipelineIT` under the actual application role.
  It proves activation off, one mock call, dynamic accept/link/reject and exact
  replay, actual Skills v2 assessment, no additional provider call for free
  comparison refresh, next-source reuse, controlled first-attempt limit,
  two concurrent admissions competing for one remaining reservation, and
  retained reservation after interrupted claim. Earlier Java IT 1/1 also passed.
- SQL: first run discovered 21 existing exclusion tests, all passed; the two
  new tests rejected a fixture that duplicated the base C++ alias. The corrected
  fixture ran only the two new V61 tests, 2/2 PASS. It proves no historical
  enrollment, disabled default, role boundary, all three owner actions and
  replay with unchanged deterministic dictionary pin.
- Python: 7/7 handler/ACL unit tests and 3/3 handler/connected fixture tests.
  The prior local venv had missing wheel files, so the exact cached wheels were
  restored to a temporary directory, offline. Earlier failed logs are retained.
- Frontend: 138/139 initial focused tests passed; the remaining existing SSR
  test loader lacked the new TSX file. The corrected single test passed. The
  new dictionary operation replay regression passed among the 138. Final
  TypeScript and 12/12 browser journey unit checks passed, with JS syntax and
  whitespace checked. The connected Chromium journey now exercises advisory
  read and lost-response dictionary reject/replay through the actual handler
  and synthetic provider; browser execution itself remains a separate broad
  verification gate. No production acceptance is claimed.
- Terraform formatting passes. No Terraform initialization, plan, apply or
  actual IAM installation was performed. Full CI/Sonar/security scan remains
  required for the exact release artifacts.

## Release and D2 (authorization required separately)

1. Review both uncommitted branches and the source receipts. Run the approved
   broad command set once after review. Publish backend first, then frontend
   against the actual deployed V61 backend. The old frontend remains compatible
   with the additive backend. The frontend's new connected journey requires
   the new backend API, so frontend publication depends on backend success.
2. With the owner, identify an exact Secrets Manager secret ARN and region
   (existing or separately authorized creation) containing the Anthropic key.
   The proposed D2 authority change is only to the existing
   `aws_iam_role_policy.batch_pipeline[0]` task role policy: append
   `Effect:Allow, Action:[secretsmanager:GetSecretValue], Resource:<exact ARN>`
   to the existing SQS statement. Use an AWS-managed secret encryption key;
   a custom KMS grant is outside this proposal. Set private Terraform input
   `llm_secret_arn` to that exact ARN; never include the secret value in the
   environment, Git, logs or Terraform inputs. The task environment receives
   the ARN only, and the lazy credential reader catches unavailable credentials.
   Missing optional secret cannot block normal ECS startup.
3. Source-level D2 proposed fingerprint (relative to reviewed backend baseline):
   `f329bc3656709f1e3ec9120f5a89564859b22a034566bcf0b0d52430299fb62a`.
   Recompute from the exact published diff before setting the temporary
   `RELEASE_AUTHORITY_APPROVAL`. The unchanged saved-plan guard rejects changes
   to the batch task policy during an ordinary release. Therefore the exact
   approved D2 policy must be installed separately, read back and reconciled
   with the private Terraform input before the ordinary plan. Require the
   installed policy to be a no-op in the plan. Preserve all existing SQS
   permissions. If a changed policy remains in the plan, stop; no allowlist
   widening or guard bypass. Remove the D2 approval variable after completion.
4. Install V61 before the new page/Java consumers through the normal guarded
   release. The declaration is `compatible` and pinned to the file hash. Verify
   disabled settings, source ceiling, ACLs, schema, old browsing and delivery.
   One Java image build/push and one ordinary Terraform plan/apply are targeted;
   frontend publication is separate and uses the existing mechanism.
5. After separate activation approval and a current official pricing review,
   use the migrator/authorized operator to acquire the admission lock and set
   `enabled=true`, `price_reviewed_through` to the explicitly reviewed validity
   date, and `validation_attempt_limit=3` from an empty attempts ledger. Keep
   daily/monthly/request ceilings at or below approved values. First controlled
   execution must not exceed three reservations, including uncertain calls.
   Observe a genuine new eligible source through an ordinary weekday batch.
   Verify the source revision, exact validated groups, usage/cost and advisory
   UI. Exercise accept/link/reject, actual assessment and the free comparison
   refresh. Verify the provider attempts count does not change during the
   dictionary or profile update. If no eligible vacancy arrives, live
   acceptance remains pending. Clear the controlled attempt limit only with
   the owner's explicit regular-operation acceptance.

Estimated provider spend ceiling: $0.30/day and $3/month. Controlled initial
validation is at most $0.15 in reservations. Actual spend is measured by the
ledger. Secret storage/API and ordinary release running costs require the
separate D2/live proposal. No additional inference was performed locally.

### Disable and recover

Acquire `pg_advisory_xact_lock(61003001)` in a transaction and update the
singleton `enabled=false`. A request already reserved before disable may
finish; no further admission occurs. An expired or ambiguous attempt remains
UNCERTAIN, charged against its reservation, and is never replayed automatically.
Resolve provider billing separately using request identity and safe usage data;
no manual deletion of work, dictionary events or owner decisions. The compatible
migration can remain after a rollback of the runtime packages and previous
frontend immutable artifact. Pause paid admission before any fallback. Existing
collection, deterministic Skills refresh and stored advisory comparisons remain
independent of paid activation or secret accessibility.

## Independent review and next verification

Review exact SQL authorization and grants, advisory dictionary/global alias
scope, rejection isolation, source and expiry freshness, partial OR protection,
privacy masking, price/token bounds, concurrent budget and uncertain outcomes,
owner retained replay and stale context, and unchanged deterministic exclusion.
Only after review and owner approval: one offline Maven `clean verify`, full
page/SQL and release-controller discovery, frontend typecheck/tests/build and
artifact verification, offline Terraform static validation and isolated Linux
connected browser check using exact reviewed sources and the existing Chromium
sandbox. Confirm real CI and Sonar on both PRs and scan the final Java image.
A separate staged D2 and controlled live acceptance still gate completion.

### Comparison refresh recovery

The 2026-12-25 deferral happened about eight seconds after the last
persisted comparison. The transaction timeout is eight seconds, but there
is no historical exception category. A final provider queue count can also
fail after all eligible comparisons have committed. Historical row counts
alone cannot distinguish these cases.

The local correction keeps one locked transaction per comparison. A saved
READY or PARTIAL extraction with the same digest is necessary for both
direct selection and duplicate reuse. Resolve effective work before profile
expansion and check population only for stale candidates. The invocation
cursor follows the existing order of effective work, namespace and profile.
After rollback of a malformed document or unsupported anchor, continue
strictly after its key. A new invocation starts from the beginning. Keys
that become stale behind the cursor also wait for that invocation. Empty
PARTIAL projections retain the rejection count and no items.

For ADVISORY_REFRESH_DEFERRED inspect stage, category, SQLSTATE, completed
commits, rejected comparisons and deadline/cancellation flags. The failed
count covers isolated rejections only. A transaction error may leave the
last outcome unknown. Check stored rows before drawing conclusions. A
drained scan describes its last observation, not a guarantee against
concurrent changes. Provider pending counts concern inference only. A null
count means it was not obtained. SQLSTATE 57014 alone does not distinguish
a timeout from other database cancellation.

DRAIN denotes the interval between comparison transactions. COMMIT is
retained for an exception during commit. DOCUMENT and PROJECT identify
the last rejected document or unsupported anchor, respectively. Parser
exceptions are discarded to avoid retaining sensitive input. Cancellation
propagates out of the advisory step and prevents the remaining Skills
refresh and digest work in that batch. The primary work is already durable.

After ordinary delivery, use authorized aggregate SELECT access only.
Compare projection and dictionary upgrades separately from observable
inventory, stored context and validity drift. Check empty partial results,
attempts and active claims. Where available, compare dictionary event
counts and the difference between reserved and estimated amounts for
each budget scope separately. Never sum daily and monthly accounting.

These aggregates cannot establish grants, latest effective extraction or
population membership. Remaining stale rows do not prove ineligibility.
Correlate with the batch summary and sanitized deferrals. A completed
drain describes only the eligible queue observed at that time. Keep
BUG-012 open pending live evidence. Do not reset work, change limits or
repeat inference to repair projections. Ordinary rollback requires no
migration and restores the previous queue behavior.
