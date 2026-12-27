# Production LLM advisory skills and dictionary

## Phase 10.3 — CLOSED

| Service | Status |
| --- | --- |
| Advisory Extraction V5.1 | IN PRODUCTION |
| Regular LLM processing | ACTIVE |
| Production deployment | SUCCESSFUL |

[PR #153](https://github.com/AlexS968/job-agent/pull/153) · [Production release](https://github.com/AlexS968/job-agent/actions/runs/52156388168) · 2026-12-27

## Operating settings

The existing weekday batch runs at 19:00 Europe/Berlin. It screens eligible
vacancies and processes the newest sources first within the time and cost
limits. The queue excludes pre-activation and expired sources, duplicates,
ineligible candidates and vacancies the owner rejected. Sources expire after
seven Berlin calendar days. PENDING means eligible for admission. READY and
PARTIAL identify stored results.

| Setting | Active value |
| --- | --- |
| Provider and model | Anthropic Claude Haiku 5.5 (`claude-haiku-5-5`) |
| Processing | Enabled, no cumulative attempt limit |
| Per request | $0.05 |
| Per Berlin calendar day | $0.10 |
| Per Berlin calendar month | $1.50 |
| Pricing reviewed through | 2027-03-31 |
| Extraction and comparison | `advisory-requirements-v5`, projection 3 |

The gateway uses the upper [Haiku rate](https://platform.claude.com/docs/en/models/haiku-5-5/overview)
for conservative admission. It reserves funds before each request and settles
the reservation against reported token usage. A lost response retains its
reservation. Day and month totals cover the same activity. Neither total
represents the provider account balance. After the review date, new paid
requests stop until the price review is renewed.

The activation transaction removed the four-attempt ceiling. Readback on
2026-12-27 confirmed 55 PENDING, one DEFERRED, 28 INELIGIBLE and four
historical PARTIAL records. No attempts were in flight. All existing
balances, attempts, activation time and dictionary revision were preserved.

## Release identity

- Prompt SHA-256 — `ab3b9c94b6781d4a0c77d0937902cca37eaff606092aeceab6f589ac607fed08`
- Gateway configuration — `advisory-requirements-v5:claude-haiku-5-5:8f63a60cbdb3c627b3b4b41943863565bc58d39a03473eba4ebb7ae15f7e3d03`
- [Deployment record and container digest](PRODUCTION_RELEASE_AUTOMATION.md)

## Extraction and comparison

The V5.1 prompt preserves named choices and open alternatives and requests
verbatim skill names. The decoder ignores additional scalar fields at the
JSON root. It records their count in `UNKNOWN_ROOT_FIELD` with group index
-1 and uses `termCount` only as the field count for this diagnostic. The
warning does not count as a rejected group or affect completeness. Unknown
root objects and arrays fail validation. Nested fields stay strictly checked.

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

## Data handling and accounting

- The paid path sends only the retained public description after masking
  contact lines, email addresses, phone numbers and URLs. The mask preserves
  UTF-16 indices. It is a bounded heuristic, so the owner reviews residual risk for personal use. No owner profile, CV,
  private assessments, decisions or account information enter the request.
- Claude Haiku 5.5 uses single-attempt Messages API, standard-only service,
  disabled thinking, medium effort, 8,192 output tokens, maximum 24,000 request
  bytes and 256,000 response bytes. A 25-second end-to-end request timeout
  cancels the HTTP attempt. Source, digest, version, effective configuration
  fingerprint, safe provider request identity, usage, latency and observed
  micro-USD are retained; raw provider output is not stored or logged.

The contact heuristics cover common phone, address and recruiting patterns, including inline contact clauses.
Unusual names, titles, phone formats and ambiguous technical numbers can still
cause missed or excess masking. Only standalone contact headings mask the remaining description. Inline
introductions are bounded. Google libphonenumber checks DE and AT national
formats and international numbers at VALID leniency. The owner accepts residual
contact risk for personal use of employer-published descriptions. Report residuals
without values.

A transaction lock serializes admission, settlement and dictionary changes.
Provider calls run outside database transactions. A stale claim becomes
UNCERTAIN and retains its reservation. An estimate above its reservation or
an unresolved provider configuration failure stops further paid admission.

## Advisory dictionary and owner actions

V63 seeded 96 active skill identities and 245 forms. New entries start unassessed. An unassessed skill differs from an explicit level of zero.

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

## Routine verification

Check the scheduled batch summary against settled attempts and the two
budget periods. For a current eligible source, confirm its extraction
configuration, READY or PARTIAL state, source quote, dictionary resolution
and comparison freshness in the owner view. Count provider attempts and
comparison refreshes separately. A queued vacancy has no inference result
until a provider attempt returns usable evidence.

## Operator procedures

These procedures apply to subsequent authorized changes. The active settings above are already in effect.

### Operator preflight (separate authorization)

1. Verify main, deployed revision and image digest against the completed journal,
   CI, applicable Sonar checks and image security evidence. Confirm release idle, no
   recovery, unchanged V63 and application grants. Confirm the approved scope and limits of the change.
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
A null validation limit removes only the cumulative attempt cap.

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

### Comparison refresh recovery

The 2026-12-25 deferral happened about eight seconds after the last
persisted comparison. The transaction timeout is eight seconds, but there
is no historical exception category. A final provider queue count can also
fail after all eligible comparisons have committed. Historical row counts
alone cannot distinguish these cases.

The worker keeps one locked transaction per comparison. A saved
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

For operational checks, use authorized aggregate SELECT access only.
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

## Reference

[Release configuration and archived implementation records](https://github.com/AlexS968/job-agent/blob/cd68863679a0aa4a314a5cfa892093e9e751a78e/docs/PRODUCTION_LLM_HANDOFF.md)
preserve the earlier prompts, evaluation protocol and pilot settings.
Use the active settings above for operations.
