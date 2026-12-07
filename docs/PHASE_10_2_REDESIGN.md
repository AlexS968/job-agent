# Phase 10.2 — Website redesign proposal (final UX review)

Status: **reviewed design basis; increment 1 authorized on 2026-12-07**. Author:
independent Reviewer. Approval is bounded by the implementation brief; this document
is not evidence of deployment or owner acceptance. It refines the Phase 10.2 row in [MASTER_PLAN.md](../MASTER_PLAN.md)
and BUG-002 in [BUGS.md](BUGS.md); it does not replace them.

## 1. Inspection record

- Date: 2026-12-07. This replaces the earlier code-and-screenshot proposal.
- Live site: signed-out page, then the authenticated page after the owner signed in
  manually. In-app browser; read-only.
- Source consulted: `main` at `589050a` (`infra/page/lambda`). The deployed revision
  was **not** compared with that commit.
- Viewports: about 634×806 (pane size), 1280×800 (emulated), 375×812 (emulated).
- Inspected: Germany and Austria profiles; default scope; several filters and Reset;
  one **More** page; saved "need more info" decisions (single, multiple and OTHER);
  one decision history; Source Report; Market Analysis.
- No decision was saved, changed or cancelled. No retry or recovery action was used.

Not verified: saving or editing a decision, the clarification checkbox editor (code
only), "Not a fit" or "Interested" records, empty, error, 413 and pending-request
states, session expiry, report filters, expanded stored descriptions, keyboard-only
and screen-reader use, contrast measurement, physical devices, backend correctness
and authorization. A narrow viewport is not a device test.

## 2. Findings

### 2.1 Defects and unmet recorded requirements

| ID | Screen | Observed | Impact | Register |
|----|--------|----------|--------|----------|
| D1 | Vacancies | Fresh visit and Reset use "Role candidates and unclear roles", not "All current observations". The broad scope holds noticeably more rows. | Contradicts the owner decision of 2026-12-01; vacancies are hidden by default. | BUG-002 |
| D2 | Cards, diagnostics | Raw machine timestamps (availability, first alert, credit status, "as of" lines). | Hard to read. | BUG-002 |
| D3 | LinkedIn cards | An internal source number appears in the work-location line. | Noise; exposes internals. | BUG-002 |
| D4 | Decision editor | Options read "interested / not interested / need more info"; the filter reads "Interested / Not a fit / Needs clarification". | One concept, two vocabularies. | New, minor |
| D5 | Decision editor | A "Reason" list and "Cancel" show before any decision is chosen. | Looks like a required, empty step. | New, minor |
| D6 | Navigation, 375 px | "Vacancies" breaks in the middle of the word. | Broken appearance. | New, minor |
| D7 | Source Report | Long explanations sit inside a numeric cell; rows reach about 425 px when narrow and columns are cut off, with only horizontal scrolling. | Rows cannot be compared. | New |
| D8 | Several | Three time styles: formatted UTC, raw ISO and browser-local (history, report). | Times can be misread. | Extends BUG-002 |

### 2.2 Usability

| ID | Screen | Observed | Impact |
|----|--------|----------|--------|
| U1 | Vacancies | The first card starts about 1,300 px down at 1280 px width and 2,400 px at 375 px. The filter block is about 500 px and 1,100 px tall. | Several screens of scrolling before any vacancy. |
| U2 | Cards | A card is about 1,200–1,300 px (desktop) and 1,700–1,900 px (narrow). After one **More** the page exceeds 50,000 px. | Cards cannot be scanned or compared. |
| U3 | Saved decisions | The decision and reasons are lowercase text at the bottom of the card. | The owner's own judgment is the hardest thing to find. |
| U4 | Cards | Geography, arrangement, availability, authorization and "next action" caveats repeat on every card. | Important facts drown in identical sentences. |
| U5 | Cards | Excluded cards read "does not match this profile" followed by "matches the profile's role criteria"; the country restriction repeats. Labels such as "Germany (Germany)" and "Unknown (Europe)" occur. | Reads as contradictory. |
| U6 | Vacancies | "Verified board sample: why few recommendations?" sits above the list but covers only the career-board subset. | Easily read as explaining the whole list. |
| U7 | Vacancies | Description-credit and reservation accounting appears in the browsing view. | Operator information in the daily workflow. |
| U8 | Salary | Stated pay is a mid-card line without digit grouping. When absent there is no salary field; the gap appears only as a sentence far below. | Salary cannot be scanned. |
| U9 | Pagination | **More** appends. A page holds about 14–16 cards (response-size bound), not a fixed 20. The server caps the offset at 1,000. | No position, no way back. |
| U10 | Market Analysis | "coverage unknown" repeats in every cell. | Noise around few numbers. |
| U11 | Narrow filters | Native selects are about 19 px tall. | Small touch targets. |
| U12 | Signed out | Navigation, headings and explanatory text surround one Sign in button. A "Session ended" notice appeared on arrival; behavior on a first-ever visit is unverified. | Unclear entry point. |

Observed and worth keeping: the "database is waking up" indicator, the active-tab
and profile highlighting, "(source claim)" labelling, evidence disclosures, decision
history, no horizontal page scroll at 375 px, and a total count in the list status.

Not re-verified here: BUG-001 (salary inside descriptions). No vacancy-list 502 was
seen in this short session; that does not close BUG-007.

## 3. Navigation

- Header: mark and wordmark, then **Vacancies · Source report · Market analysis**
  (tabs never break inside a word; they wrap or scroll as whole items), Sign out.
  Remove the permanent "Signed in." line.
- Vacancies: one toolbar with the Germany/Austria switch, result range and total,
  then filters, then cards. Remove the two introductory paragraphs from the top.
- Filters: show **Decision**, **List scope**, **Source**, **Sort**. Put the rest under
  **More filters (n)**. At narrow width use one **Filters (n)** button. Show active
  filters as removable chips with one **Reset**.
- Filter help: one closed "How filters and counts work" disclosure.
- Move the board sample, the source/profile diagnostic and description-credit status
  to Source report (it will need the same Germany/Austria switch). A credit or
  acquisition warning that needs action stays visible as a short banner.
- Signed out: mark, one sentence, **Sign in**. Hide tabs and profile content. Show
  the session notice only when a session actually ended.

## 4. Vacancy card

Collapsed (default):

```text
Needs clarification: Salary · Remote terms            (only when saved)
Title (link)
Employer (claimed) · Source
Location · Arrangement · Pay · Date
[Assessment]  To check: salary · work permission · remote terms
Details    Decide    Apply
```

- Facts row always shows all four slots; unknown values are written, never omitted.
- Pay has three states: `60,000–85,000 EUR / year`; the same plus `not comparable`;
  `Pay: not established`. Do not write "not stated" while BUG-001 is open.
- Date keeps its meaning ("Published", "Updated" or "First stored") and marks
  approximate values.
- Availability: `Open per source · checked 07 Dec` or `Closed per source · …`;
  otherwise `Availability unverified`. Never show "Open" without source support.
- Excluded cards show `Outside criteria: <reasons>` and drop the sentence that
  appears to contradict it (the role match stays in Details).
- **Details** holds the excerpt, source facts and skills, full assessment sentences,
  dates and provenance, availability evidence, caveats and decision history.
- **Decide** opens the editor. Reasons and Cancel appear only after a choice; one
  checkbox per line.
- Caveats move to one line above the list, for example: "Facts are source claims and
  may be unverified. Advertised location is not permission to work."

Short "To check" and exclusion labels can be mapped from the `unknowns` and `reasons`
codes that the response already carries; keep the full server sentence in Details and
show an unmapped code as "other condition".

## 5. Saved decision wording

Display only; stored codes and meaning do not change.

| Stored decision / code | Short label |
|------------------------|-------------|
| NEED_MORE_INFO | `Needs clarification:` |
| WORK_COUNTRY_UNCONFIRMED | Work country |
| SALARY_UNKNOWN | Salary |
| REMOTE_POLICY_UNKNOWN | Remote terms |
| ROLE_DETAILS_UNKNOWN | Role details |
| OTHER | Other |
| NOT_INTERESTED | `Not a fit:` |
| ROLE_MISMATCH | Role mismatch |
| SENIORITY | Seniority |
| LOCATION_OR_WORK_COUNTRY | Location or work country |
| REMOTE_POLICY | Remote policy |
| SALARY | Salary |
| TECH_STACK | Tech stack |
| COMPANY_OR_BUSINESS_MODEL | Company or business model |
| INTERESTED | `Interested` (no reason) |

- Multiple reasons, in the stored canonical order: `Needs clarification: Salary ·
  Remote terms`. Show all of them; do not collapse into "+1".
- OTHER alone: `Needs clarification: other reason`. With others: `… Salary · Other`.
  No free text is stored, so none is implied.
- A decision from an earlier context keeps a visible marker: `Earlier version of this
  vacancy or profile`, with the current wording in Details.
- Use the same labels in the badge, editor, filter and history. Show the profile,
  because decisions are per profile.

## 6. Pagination and states

- Replace appending with **Previous / Next** and `21–35 of 300` (illustrative). The response already
  returns `total` and `nextOffset`; keep a client-side stack of visited offsets.
- No numbered pages: page length varies with response size.
- Keep a clear message at the server offset cap.
- Filter and profile changes return to the first page. Pending decisions must survive.
- Keep the existing loading, recovery and error behavior; add an empty state with
  **Reset filters**.
- Tables: one note instead of repeated cell text; explanations behind a per-row
  disclosure; right-aligned numbers; a visible cue when the table scrolls.

## 7. Priorities

Essential for 10.2:

1. Compact card with the saved decision at the top (U2–U5, sections 4–5).
2. List first: collapsed filters, diagnostics moved (U1, U6, U7).
3. Default and Reset to all current observations, delivered with the archive
   (D1, BUG-004; see section 11).
4. Previous/Next with range and total (U9).
5. Readable dates, one time style, no internal numbers, one decision vocabulary
   (D2–D5, D8).
6. Responsive shell, navigation and report tables (D6, D7, U10, U11).

Optional or later: brand mark and signed-out hero polish, dark mode, loading
skeletons, page-size selector.

Other recorded 10.2 work is outside this visual review and is **not** deferred by it:
BUG-001, BUG-003 to BUG-006, the custom domain and the portfolio README.

Implementation notes: change CSS and shell first, then card, filters, pagination.
Plain CSS and JavaScript, no new dependency. Existing page tests assert the current
default scope and wording; update them deliberately.

## 8. Acceptance criteria

At 1280×800 and 375×812, in Germany and Austria:

- The first card starts within the first screen at desktop width and within about one
  and a half screens at narrow width.
- A collapsed card fits about 320 px desktop and 480 px narrow with ordinary titles.
- A saved decision with two reasons including Other is readable without expanding.
- Unknown pay, arrangement and availability are visible on the collapsed card.
- Fresh visit and Reset show all sources and all current (unarchived) observations.
- No raw ISO timestamp or internal number appears in cards or reports.
- No horizontal page scroll; wide tables scroll inside a visibly scrollable area.
- All controls work by keyboard with visible focus; disclosures announce their state.
- Filter and profile changes return to page one without losing a pending decision.
- Loading, empty, error and ended-session states are each understandable.
- The owner accepts the representative screens, including on a physical phone.

## 9. Brand mark

Owner choice so far: lens with a check mark. No trademark search was done.

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="Job Agent">
  <rect width="64" height="64" rx="14" fill="#153e75"/>
  <circle cx="28" cy="28" r="12" fill="none" stroke="#fff" stroke-width="4"/>
  <line x1="37" y1="37" x2="49" y2="49" stroke="#fff" stroke-width="4.5" stroke-linecap="round"/>
  <path d="M22 28.5l4.2 4.2 7.3-8.4" fill="none" stroke="#f0a04b" stroke-width="3.5"
        stroke-linecap="round" stroke-linejoin="round"/>
</svg>
```

## 10. Custom address

Required by MASTER_PLAN; spelling, availability, registrar and budget are not agreed
and nothing was checked or purchased. Migrate certificate, API domain, DNS, Cognito
callback/logout URLs and session origin together; keep host-only Secure HttpOnly
cookies; verify login, refresh, saved decisions, logout and private-route denial.

## 11. Owner decisions

Accepted by the owner on 2026-12-07 (design direction only, not implementation or
deployment approval):

1. **Caveats:** one list-level line plus Details instead of repeating them per card;
   their meaning is preserved.
2. **Broad default and archive:** deliver the "All current observations" default
   together with the BUG-004 archive, using the existing V42 corrected-intake cohort.
3. **Diagnostics:** move them to Source report.

Still open:

- Archive cohort is decided: Current delegates to the existing V42 new-arrival
  predicate; Historical archive is its complement. Missing boundary means unavailable
  classification. Never activate/reset/move it here. Refetching old rows does not
  make them new. Historical decisions remain accessible independently. D1 prohibits
  historical evaluation, acquisition, enrichment, backfill or repair for all sources.
- **Domain:** name, registrar and annual budget. Availability was not checked.

## 12. Changes from the earlier proposal

- Withdrawn: summary count tiles; a new total-count API (the total already exists);
  numbered pages; a client-written one-line assessment summary.
- Revised: Retry was not visible when signed out in this inspection; labels can come
  from existing codes; diagnostics move off the list; pay and saved decisions get
  fixed positions.
- Retained: evidence meaning is relocated, not removed; plain CSS and JavaScript;
  collapsed filters; compact cards; responsive tables; brand mark; domain plan.

## 13. Increment 1 implementation authorization

Owner approved Current / Historical archive / My decisions, compact cards, bounded
paging and affected response safety on 2026-12-07. No new Apply action, localization,
source extraction/parser, accounting automation, warning delivery or domain change
is authorized. Preserve the existing original-posting link and Telegram contracts.
