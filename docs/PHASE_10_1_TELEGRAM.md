# Phase 10.1 — Telegram bot design

Status: design layout approved by the owner on 2026-12-01. English repository
reference prepared locally; not implemented or deployed. The phase release plan
and bounded implementation briefs remain to be agreed. Product authority remains
[MASTER_PLAN.md](../MASTER_PLAN.md).

The [connection/accounts technical proposal](PHASE_10_1_CONNECTION_PLAN.md) defines
the next reviewable architecture, compatibility, incremental checks and shared
release/cost/recovery plan. It is proposed, not implementation authorization.

## Approved visual reference

![Approved Telegram bot layout with fictional vacancy data](design/telegram-bot-en.png)

The owner approved the three-screen layout with a single search-profile selector.
This English rendering preserves that layout for the repository. The written
contract below takes precedence over incidental image text or rendering artifacts.
The salary, skill extraction and other fictional sample facts do not establish
implemented capabilities or waive BUG-001. Show actual stored evidence only.

This is an ordinary bot: native chat messages and inline buttons, not a Mini App.
Telegram controls the font, wallpaper, button appearance and client chrome.
Implement text hierarchy, information order and keyboard arrangement, not a
pixel-identical imitation of the image.

## Phase plan and current checkpoint

The following is the proposed delivery sequence, not completed implementation.
The three-screen visual design is approved; it is preparation for step 2, not
completion of step 1 or implementation of step 2.

| Step | Outcome | Current state |
| --- | --- | --- |
| 1. Connection and account identity | Secure Telegram ingress, bot credentials, owner binding and explicitly invited beta-test accounts with separate decisions; reject unauthorized users/chats. | Architecture/release planning next; no implementation. |
| 2. Vacancy browsing | Approved compact/expanded cards, profile selection, navigation and bounded empty/error handling. | Visual layout approved; implementation not started. |
| 3. Decisions and reasons | Durable shared per-profile decisions, confirmation, revisions and safe duplicate/stale-button handling. | Planned. |
| 4. Filters and web consistency | Decision-filtered browsing and verified shared history across Telegram and web; preserve agreed broad website defaults. | Planned. |
| 5. Review and shared release | Independent review, scoped fixes, required final security/verification gates, controlled deployment and owner acceptance. | Planned. |

Initial release intent: four bounded implementation PRs for steps 1–4 followed
by one coordinated release, subject to the technical dependency review. Target
one application image build/push if Java changes require it, one fresh final
Terraform plan/apply and one bounded cloud acceptance sequence. No intermediate
deployment is assumed. The first technical plan must establish actual resources,
cost assumptions, migration ordering, checks and rollback before costly execution.

### First task — connection and identity design

Include the owner-approved beta extension below in this proposal. It supersedes
earlier owner-only wording, while preserving the existing private web boundary.

Use GPT-6.1 Sol / Medium for the initial bounded planning task. Inspect relevant
local source and existing identity, feedback, database and AWS contracts read-only.
Do not repeat the Phase 9 audit. Produce a short technical proposal that resolves:

1. How Telegram commands reach the existing AWS application, including webhook
   authentication, bounded requests, durable acknowledgment and retry handling.
2. How the owner's numeric Telegram user/private-chat identity is explicitly linked
   to the existing internal owner identity without trusting a username or display name.
3. How the bot token and ingress secret are provisioned, stored and scoped; provide
   an owner-operated path that never puts tokens in chat, Git, command arguments
   or logs. Bot creation/account binding are execution steps after plan agreement.
4. Which existing services, feedback contracts and infrastructure can be reused;
   identify any necessary additive schema change and least-privilege permissions.
5. How access revocation, unauthorized users, group chats, duplicate events, database
   resume delays and partial failures behave. Do not weaken web cookie authorization.
6. Exact first-increment boundaries, focused/final checks, release operation counts,
   incremental cost estimate with assumptions, recovery and any real intermediate
   deployment dependency. Preserve the existing daily collector and provider budget.

This task authorizes local source inspection and planning documentation only.
Return the proposal and STOP for owner/Architect agreement before implementation.
No tests, builds, dependency installation, Telegram/AWS/provider calls, secret reads,
bot registration, deployment, commit, push or PR creation are authorized by it.
External documentation lookup, if needed, must be identified separately from local
inspection. The owner performs all push and PR actions.

## Start menu

- Brief introduction and current evaluation profile.
- Show vacancies.
- One full-width `Search profile: Germany` button with a selection indicator.
  It opens a separate bot selection menu, not an HTML dropdown. List configured
  profiles; do not hardcode a permanent two-country row in the start keyboard.
- My decisions.
- Help.
- Website link for reports and advanced browsing.

Phase 10.1 initially uses the existing Germany/Austria profiles. The layout can
accommodate more configured profiles later; the Netherlands and Denmark are
possible future directions, not newly approved source or evaluation integrations.
Keep evaluation profile, advertised geography and work-country evidence separate.

## Compact vacancy

Present profile and saved decision state, linked role title, employer, advertised
location/arrangement, known salary, publication evidence, key skills when evidenced,
a short explanation of why the vacancy is shown, concrete unresolved conditions,
source attribution and availability status. Missing facts stay explicitly unknown;
do not fabricate a publication instant from a relative date or email receipt.

Keep the summary concise. Use these four inline-keyboard rows:

| Row | Left/full-width action | Right action |
| --- | --- | --- |
| 1 | Open posting | Full width |
| 2 | Details | Full width |
| 3 | Interested | Not a fit |
| 4 | Clarify | Next |

`Clarify` represents the existing Needs clarification decision. Opening a posting,
expanding details, receiving a card or advancing does not save a decision or mark
a vacancy reviewed. Decisions require the applicable reason and successful durable
save. Preserve the existing per-owner/profile decision history shared with the web.

## Expanded vacancy

Details expands the same vacancy message with responsibilities, required/preferred
skills and conditions/unknowns when supported by the source. Keep title, employer,
profile, decision state, date provenance and availability visible. Replace Details
with Collapse in the same keyboard position; retain the other actions.

Actual descriptions can exceed Telegram message limits. The implementation brief
must define bounded excerpts/continuation with the original posting link available;
do not promise that arbitrary full descriptions fit in a single message. Preserve
vacancy/profile identity and decision context through expansion and navigation.

## Interface languages

Owner preference: English, German and Russian UI, with English the default and
fallback. The owner permits an English-only first delivery if the other languages
introduce material complexity; surface that trade-off before reducing the scope.

Use keyed message resources and stable internal action/reason identifiers. Localize
menus, buttons, help, status/error messages and fixed reason labels. Repository
documentation remains English; runtime locale resources contain the required
translations. Select language separately from the evaluation profile and retain
the preference. Language selection entry belongs in the bot command menu or Help;
it must not replace the approved card keyboard. Its exact interaction is pending
the implementation brief.

Owner-approved lean delivery, 2026-12-02: initial owner/tester linking, invitation
approval and revocation use a narrow protected operator tool. This supersedes the
website-panel flow described above for the first release. Keep internal accounts,
explicit approval, expiring single-use tokens and independent tester decisions.
The website management panel is deferred until needed; the three-screen bot design
is unchanged. See the selected variant in the connection/accounts plan.

Vacancy descriptions remain in the source language. Automatic translation,
LLM-generated summaries and paid language services are outside this approval.
Changing UI language must not change profile, decisions, provenance or facts.

## Approved account linking and invited beta testing

Owner agreement, 2026-12-01: use one bot with separate private chats and internal
accounts. Telegram user IDs and web login identities are external bindings, not
the permanent domain account identifier. Usernames/display names are not identity.
Store numeric Telegram IDs without 32-bit truncation; treat private-chat addressing
separately from user identity. The existing web/feedback Cognito-subject dependency
needs an explicit compatibility/migration design preserving all owner history.

Owner linking starts in the authenticated website with a short-lived single-use
link. The owner opens it in Telegram and confirms the candidate Telegram binding
on the website. Do not grant data access merely upon possession of the link.
Consume/confirm linking atomically, and define expiry, replay and revocation behavior.

For a beta tester, the owner creates an expiring single-use invitation. The tester
starts the bot through it and the owner approves the candidate identity and access.
An ordinary public bot link grants no access. Each tester has a separate account,
language preference, navigation state and decisions. Every request/action must
resolve the authenticated actor and permitted data scope server-side; queued work
and old buttons must not bypass revocation or cross-account checks.

The owner may explicitly share selected stored vacancy/profile evidence with a
tester. Shared browsing is not authority to change the owner's decisions or profile.
Record tester decisions under the tester, not under an impersonated owner identity;
do not mix them into owner reports or career evidence. No private documents,
provider/budget controls or invitation administration are granted to testers.
Do not enroll/acquire the same posting again merely because another user views it.

This is a bounded extension to 10.1, not delivery of Phase 12. Public registration,
arbitrary configurable profiles, general account administration and capacity for
thousands of users remain outside this release and require separate evidence.

The proposed ingress uses an HTTPS route on the existing API Gateway, a validating
ingress Lambda, a dedicated Telegram SQS queue with failure handling, and an
asynchronous processor replying through Telegram Bot API. Acknowledge accepted
events only after durable enqueue; confirm decisions only after database commit.
The full technical proposal must settle processor runtime, ordering/deduplication,
durable reply recovery, permissions, revocation checks and bounded costs.

## Delivery boundaries

Owner and explicitly invited testers in separate private chats, on-demand browsing,
the existing three decisions and website reports are the Phase 10.1 direction.
No automatic daily vacancy delivery,
new acquisition, public users, applications, CV upload or Mini App is added by
this design. Start/Help, profile/language selection, reason selection, saved/failed
decisions, empty/error states and stale buttons need explicit behavioral contracts
in the implementation brief. Do not equate approval of these three visual screens
with completed approval of all operational interactions.

Implementation must present its short plan and stop for agreement before editing.
Focused checks, independent review, resource approvals and the phase release/security
plan apply. Phase 9 remains open under the owner's sequencing decision.
