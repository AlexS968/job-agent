# Job Agent bug register

This is the shared register for confirmed defects and owner-reported behavior gaps.
Keep one entry per problem, update its evidence and status, and add the fixing PR
and verification when resolved. Do not remove historical evidence or label an
unimplemented requirement as working.

Owner decision, 2026-12-01: fix the following bugs in **Phase 10.2**, after Telegram.
They are explicitly deferred rather than silently expanding Phase 9C. A separate
audit may identify release-blocking security or data-integrity findings; report
those to the owner rather than assuming this deferral accepts them.

## BUG-001 — Salary in acquired text is reported as unknown/not stated

- Status: open; target Phase 10.2.
- Evidence: the real Bright Data trial saved a description containing an annual
  USD 210,000–300,000 range, while current DE/AT evaluations retain SALARY_UNKNOWN.
  The page can consequently say that salary was not stated.
- Expected: extract stated amount/range, currency, period and provenance. Separate
  absent salary from an unsupported comparison with the owner's preference. Do not
  invent exchange rates or treat an uncomparable salary as an absent source fact.
- Verify: explicit/missing/ambiguous ranges, different currencies and periods,
  retained source wording and truthful card explanations.

## BUG-002 — Vacancy page is difficult to read and opens on a misleading scope

- Status: open; target Phase 10.2, with the agreed redesign and portfolio README.
- Evidence: inline filters wrap without a usable layout; cards repeat uncertainty
  and publication text, expose internal source IDs and display raw timestamps. The
  initial candidate scope previously displayed zero despite stored observations.
- Expected: default to all active/unarchived observations, then allow optional
  filters. Provide readable desktop/mobile filters and compact card summaries;
  keep detailed provenance available on demand. Add explicit page navigation,
  result counts and bounded visible cards. Existing requests already use 20-row
  offset/limit pages with More; never fetch the entire result set automatically.
- Related agreed delivery: a memorable HTTPS custom domain. Select its spelling,
  availability and purchase/renewal cost with the owner before purchase; migrate
  OAuth/session origins together without weakening the private boundary.
- Verify: fresh visit/reset defaults, empty/error/loading states, page transitions,
  filter/profile invalidation and pending-decision preservation on desktop/mobile.

## BUG-003 — Some LinkedIn alert links are not recognized

- Status: open; target Phase 10.2.
- Evidence: the 2026-12-01 intake read one fresh alert, recognized nine cards and
  created seven vacancies, but exited 1 with review_required=1 because the alert
  included unsupported links. Valid cards remained durable.
- Expected: identify which link forms are real postings and which are navigation
  or unsupported destinations. Support legitimate forms without loosening URL/job
  ID validation; explain genuinely unresolved cases. Do not silently drop postings,
  falsely mark a message complete or replay external actions.
- Verify using anonymized/synthetic examples; preserve original failure evidence.

## BUG-004 — Historical inventory returns in the normal daily list

- Status: open; target Phase 10.2; owner requirement recorded 2026-12-01.
- Current: stored historical vacancies remain browsable; no archive/default-hide
  mechanism has been implemented. Opening a page does not hide a vacancy.
- Expected: retain the historical cohort in storage and make it accessible through
  an explicit archive/history view or filter, while opening the normal daily view
  on the new active inventory. Define the cutover cohort explicitly during design;
  do not infer it from which cards happened to render or destructively delete it.
- Archive state is separate from Interested/Not a fit/Needs clarification. Opening
  a posting alone does not fabricate a saved decision or change reviewed state.
- Historical postings must not be automatically submitted to Bright Data. Acquired
  descriptions must not be fetched again simply because a card is reopened.

## BUG-005 — Monthly free-credit operation requires manual accounting renewal

- Status: open; target Phase 10.2.
- Current: durable reservations, owner-confirmed checkpoints, no automatic paid
  overage and exhaustion gating work. Renewal is manual; the runtime does not
  discover provider period resets or unreported external account use. The current
  allowance also retains a two-credit rounding safety margin.
- Owner target: enrich new daily postings within the account's verified 5,000
  monthly free credits, account for actual consumption and renew automatically
  after a verified provider reset. Avoid an unexplained premature stop or an
  assumed refill; do not double-count outstanding cross-period work. Historical
  postings remain excluded and paid continuation requires explicit approval.
- Until fixed: report the actual checkpoint/expiry/buffer honestly. A working
  allocation for the current confirmed period is not proof of monthly automation.
- Verify reset evidence/timezone, concurrent reservations, delayed accounting,
  other account use, prior-period pending jobs and exhausted/unknown budgets.

## BUG-006 — Exhaustion warning is visible on the page but not delivered

- Status: open; target Phase 10.2, reusing the Telegram identity/delivery boundary
  after Phase 10.1 exists.
- Current: unresolved budget conditions create durable deduplicated notices shown
  on the protected page. There is no delivered push warning.
- Expected: send the owner a deduplicated warning when the actual available free
  allowance is exhausted and request a decision about paid continuation. Identify
  missing/stale accounting or an operator trial allocation separately from account
  exhaustion. Retain pending work and keep intake and existing results available.
- Verify delivery/retry/idempotency and recovery without reviving retired email or
  automatically funding the provider account.

## BUG-007 — Authenticated vacancy-list requests return repeated HTTP 502

- Status: open; root cause and closure impact untriaged. Include in the independent
  Phase 9 audit; do not assume the previous owner deferral automatically accepts a
  new security/data-integrity finding or that the issue is only cosmetic.
- Evidence: the owner-provided 2026-12-01 19:58:01 Chrome screenshot shows Signed in
  and repeated GET /vacancies failures with HTTP 502, including read-recovery
  attempts. The in-app check also observed a vacancy-list loading timeout while
  the board diagnostics loaded. A subsequent same-origin authentication refresh
  succeeded (HTTP 200, ACTIVE, unchanged deadline).
- Expected: authenticated supported vacancy-list requests load bounded results or
  return an honest bounded recoverable error. A successful session refresh must
  not be represented as fixing this separate list-read failure.
- Root cause is unknown: no AWS log diagnosis or code correction was performed for
  this report. Preserve request/error evidence; investigate handler/integration,
  timeout/query behavior and recovery without guessing that Aurora resume caused it.
- Fixing scope/phase is for Architect/owner triage during the agreed audit cycle.

## Related accepted security follow-up

The owner temporarily accepted the recorded 29 Medium and 8 Low release-image
findings on 2026-11-30, with reassessment/remediation due at the end of Phase 10.
See MASTER_PLAN.md and PHASE_9C_LINKEDIN_ENRICHMENT.md for exact artifact identity,
evidence and limits. This is not a waiver for new audit findings.
