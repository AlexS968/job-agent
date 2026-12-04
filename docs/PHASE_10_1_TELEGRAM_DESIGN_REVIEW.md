# Phase 10.1 — Telegram bot design review

Status: **independent Reviewer input for Architect/owner disposition**. Not an
implementation authorization. The approved layout in
[PHASE_10_1_TELEGRAM.md](PHASE_10_1_TELEGRAM.md) is unchanged by this document;
every proposed layout change below needs explicit owner approval.

Scope and limits: reviewed the approved image `design/telegram-bot-en.png` and the
written contract in `PHASE_10_1_TELEGRAM.md`. Did **not** review the technical
[connection plan](PHASE_10_1_CONNECTION_PLAN.md), source code or any live Telegram
client. No test, build or network check was run. Findings are design-level; rendering
in real Telegram clients, message-length behavior and button wrapping are unverified.

Recommendation: **Ready with owner-recorded deferrals** for starting implementation
briefs, provided findings 1–3 are resolved or explicitly deferred before the
corresponding step is implemented.

## What is sound

- Information order: profile and decision state, linked title, employer, facts,
  "Why show", "To clarify", then source and availability.
- Unknown facts stay explicitly unknown; opening, expanding or advancing does not
  save a decision or mark a vacancy reviewed.
- Ordinary bot (no Mini App); the contract already says not to imitate the image
  pixel for pixel.
- Decision labels match the website (Interested, Not a fit, Needs clarification).

## Findings

### 1. Mockup contradicts the written contract (relative date, salary)
- Evidence: the compact card shows "Posted 2 days ago". The contract forbids
  presenting a relative date as a publication instant. The salary "€80–95k / year"
  carries no source or basis; BUG-001 remains open.
- Impact: an implementer following the image reproduces both.
- Fix direction: caption the image or add a contract line that relative wording is
  shown as source wording with its observation time, and salary only with its stored
  source basis. Closure blocked: no (contract already takes precedence) but resolve
  before step 2.
- Confidence: high (image text vs contract text).

### 2. Half of the interaction surface has no design
- Missing screens/contracts: reason selection (mandatory step of a decision),
  saved confirmation, save failure, stale or duplicate button, "My decisions",
  profile selection menu, Help, language selection, invitation and rejection for
  unauthorized users/groups, empty list and end of list.
- The contract acknowledges this in its last section. These are where defects are
  most likely (idempotency, stale callbacks, revocation).
- Fix direction: a short behavioral contract per screen in the step 2/3 briefs
  (text, buttons, state after action). Closure blocked: yes for steps 2–3.
- Confidence: high.

### 3. No position or backward navigation
- Evidence: only **Next**; no **Prev**, no position indicator.
- Impact: the owner cannot return to a card or know how many remain; inconsistent
  with the planned website pagination (see
  [PHASE_10_2_REDESIGN.md](PHASE_10_2_REDESIGN.md)).
- Fix direction: header line such as "Germany · 3 of 42" and a **← Prev** button.
  Needs owner approval (layout change). Closure blocked: no.
- Confidence: medium (depends on whether a total is available; see the pagination
  levels in the redesign proposal).

### 4. Title is a link and **Open posting** duplicates it
- Impact: Telegram generates a link preview that enlarges the message and may fetch
  the third-party page; two tap targets for one action.
- Fix direction: bold plain-text title, link only in the button, link previews
  disabled. Closure blocked: no.
- Confidence: medium (client behavior not verified).

### 5. Decision button adjacent to the most frequent navigation button
- Evidence: row 4 pairs **Clarify** with **Next**.
- Impact: accidental decision or accidental skip. Decisions still require a reason
  step, which limits harm.
- Fix direction: put navigation in its own row (**← Prev | Next →**). Owner-approved
  layout; change only with owner consent. Closure blocked: no.
- Confidence: medium.

### 6. Inconsistent terminology and heavy start copy
- Evidence: "Evaluation profile" (start text), "Search profile" (button), "Profile"
  (card). "Advertised location and permission to work from a country are assessed
  separately" is hard to read as a first message.
- Fix direction: one term everywhere (keep it aligned with the website). Suggested
  start copy: "We show what a posting says. Whether you may work there is checked
  separately." Closure blocked: no.
- Confidence: high.

### 7. Button label length across three languages
- Two buttons per row leave roughly 18–20 characters. German and Russian labels
  for Not a fit / Needs clarification are longer than English.
- Fix direction: define maximum label lengths and short canonical labels now;
  English-only first delivery remains an owner option. Closure blocked: no.
- Confidence: medium (unverified in clients).

## Lower-priority notes

- `callback_data` is limited to 64 bytes by the Telegram Bot API. Buttons must carry
  a short server-resolved token, not vacancy, profile and version text. State this
  in the step 3 brief (it also supports the stale-button requirement).
- Chat content is stored by Telegram. Acceptable for vacancy cards; do not request
  or echo CV text, private notes or free-text decision reasons in chat. Record this
  boundary in the contract.
- The emoji on the card (location, salary, date) render differently by client. Keep
  them decorative; meaning must be in the text.

## Brand: bot avatar

Decision (owner, 2026-12-02): replace the "JA" placeholder avatar with the
**lens-and-check emblem** chosen for the website, so Telegram and the site share one
identity (see section 3 of [PHASE_10_2_REDESIGN.md](PHASE_10_2_REDESIGN.md)).

Implementation notes:
- Telegram crops bot photos to a circle. Provide a full-bleed variant (square, no
  rounded corners, emblem centered with margin) rather than the rounded tile.
- Use the same blue `#153e75` and amber check; export PNG at least 512×512.
- Bot name stays "Job Agent"; use the same wordmark colors in any banner.
- Setting the photo is a BotFather operation by the owner; it is not part of this
  document and needs no token in chat or Git.

## References to existing records

- BUG-001 (salary) governs the salary line shown in the mockup.
- BUG-002 and the Phase 10.2 redesign cover website pagination and navigation;
  keep Telegram and website wording consistent.
- No new Phase 9 findings are claimed here.

## Decisions requested

1. Approve resolving findings 1 and 2 before step 2/3 briefs are issued.
2. Approve or reject layout changes in findings 3–5 (owner-approved layout).
3. Choose the single "profile" term (finding 6).
4. Confirm the avatar decision and the full-bleed export.
