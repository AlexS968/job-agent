# Job Agent AI documentation

[Project overview](../README.md) · [Architecture decisions](adr/README.md) · [Operator guide](PRODUCTION_LLM_HANDOFF.md)

## Why did a posting get this score?

Start with the [shortlist example](../README.md#reviewing-a-shortlist).
Skills v2 calculates the score and applies exclusion rules. Claude’s
suggestions appear alongside the score and cannot change which postings
make the shortlist.

- [Skills matching specification](SKILL_MATCH_SPEC.md) defines how skill
  levels, mandatory requirements and alternatives affect eligibility and points.
  The [test cases](SKILL_MATCH_SPEC.md#8-test-vectors-mandatory) give worked examples.
- [Implementation addendum](SKILL_MATCH_ADDENDUM.md) explains when an
  assessment change invalidates a comparison and why the UI may show it as pending.
- [Production extraction and comparison](PRODUCTION_LLM_HANDOFF.md#extraction-and-comparison)
  explains how Java checks quotes and which qualifications can be compared
  with the skills inventory.

## How did the model comparison affect the design?

The [experiment](MODEL_COMPARISON_REPORT.md) used a stricter contract than
the deployed extractor. The [offline validation check](MODEL_COMPARISON_REPORT.md#6-strict-validation-failures-and-recoverable-signal)
shows what could be recovered from rejected responses by checking complete
groups of requirements separately.

[ADR 0013](adr/0013-model-comparison-outcome.md) records the recommendation
that followed the experiment. The [production follow-up](MODEL_COMPARISON_REPORT.md#production-follow-up--2026-12-25)
links the changes approved separately for deployment. For current request
limits and spending controls, see [operating settings](PRODUCTION_LLM_HANDOFF.md#operating-settings).

## How postings move through the system

- [Application architecture](../README.md#architecture) traces the scheduled
  Java batch and the API that serves the web app. The [target architecture](TARGET_ARCHITECTURE.md)
  also covers planned work and the sequence originally proposed for delivery.
- [Outbox and SQS](adr/0009-sqs-outbox-delivery.md) explains what happens
  when a message arrives more than once.
- [Saving a decision in the browser](https://github.com/AlexS968/job-agent-frontend#what-happens-if-a-save-times-out)
  explains why the client keeps the original request when a response is lost.

## Releases and operations

- [Independent releases](adr/0012-independent-automatic-delivery.md) explains
  how the two repositories check compatibility. For routine releases, merging
  a pull request into protected `main` after the required checks pass
  authorizes deployment. The [frontend release diagram](https://github.com/AlexS968/job-agent-frontend/blob/main/docs/DELIVERY.md)
  shows when a backend revision change triggers another check.
- [Frontend delivery and recovery](FRONTEND_DELIVERY.md#normal-release-and-emergency-frontend-recovery)
  covers routine publication and emergency recovery.
- [Operator procedures](PRODUCTION_LLM_HANDOFF.md#operator-procedures)
  cover checks before changing extraction settings, pausing processing
  and recovering comparisons.

## Working notes and history

The [development workflow](MULTI_AI_WORKFLOW.md#2-roles-and-boundaries)
describes who prepares changes, who reviews them and who merges them.
The [bug register](BUGS.md) tracks known issues and their investigation.

[Historical records](history/README.md) preserve earlier contracts and
verification results. Phase plans and handoff notes elsewhere in this
directory describe the state of work when they were written.

The [Telegram selection notes](TELEGRAM_VACANCY_SELECTION.md) describe which
postings appear in Telegram. The [browsing counters design](TELEGRAM_BROWSING_COUNTERS.md#contract)
explains how to keep the list stable as reviewers move between cards.
The status lines in both notes describe the work at the time of writing.
