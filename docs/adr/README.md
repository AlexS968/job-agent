# Job Agent AI architecture decisions

[Documentation](../README.md) · [Application overview](../../README.md) · [Production extraction](../PRODUCTION_LLM_HANDOFF.md)

Each architecture decision record (ADR) describes a choice at a particular
stage of the project. Its status reflects the evidence available at that
stage. For example, [ADR 0001](0001-event-driven-processing.md) describes
local event processing, while [ADR 0009](0009-sqs-outbox-delivery.md)
records the later work on SQS delivery.

## Application structure and event delivery

| Record | Engineering question | Decision or proposal |
| --- | --- | --- |
| [0001](0001-event-driven-processing.md) | How can a posting survive a failure in a later processing step? | Commit the domain change and its outbox event in one PostgreSQL transaction. Consumers must tolerate repeated delivery. |
| [0002](0002-layers-and-naming.md) | Where do transactions and business rules belong? | The layering convention puts both in services. Repositories handle persistence and mappers convert models. |
| [0009](0009-sqs-outbox-delivery.md) | How should a consumer handle an SQS message for an older revision? | The consumer checks the event against its outbox record. If a newer revision has superseded the event, the consumer records a `STALE` receipt without evaluating the newer content. |

## Finding and verifying sources

| Record | Engineering question | Decision or proposal |
| --- | --- | --- |
| [0003](0003-tavily-search-pilot.md) | How can the application look for employer career pages within a fixed request budget? | The Tavily pilot reserved attempts before sending requests and treated the resulting URLs as candidates. |
| [0004](0004-source-verification-registry.md) | What connects a job board to an employer? | Check the link from a trusted employer page to a recognized board. Activation is a separate step that rechecks the evidence. |
| [0010](0010-multi-channel-vacancy-portfolio.md) | Can a posting enter the system before an official career page is known? | The target design allows direct observations from approved channels alongside verified employer sources. It preserves the origin of each observation. |

## Screening and model evidence

| Record | Engineering question | Decision or proposal |
| --- | --- | --- |
| [0005](0005-rule-evaluation-baseline.md) | What happens when work eligibility is unclear? | The original rules use a versioned profile and route missing or contradictory eligibility evidence to review. |
| [0006](0006-anthropic-extraction-pilot.md) | How can a reviewer check an extracted claim? | The Anthropic pilot requested a supporting quote, its source field and an indication of uncertainty. |
| [0007](0007-extraction-aware-evaluation.md) | Which extraction can accompany a shortlist decision? | The early evaluation policy matches evidence to the source revision and extraction configuration while preserving the original ranking and exclusion rules. |
| [0013](0013-model-comparison-outcome.md) | Which model should suggest skills for review? | The study favored Claude for availability and response time in the tested setup. It found no clear advantage in skill discovery. |

**ADR 0013 remains Proposed.** The owner approved the production design
separately. The [study follow-up](../MODEL_COMPARISON_REPORT.md#production-follow-up--2026-12-25)
links the implementation changes. The [operator guide](../PRODUCTION_LLM_HANDOFF.md#extraction-and-comparison)
explains how the deployed extractor handles suggestions. Skills v2 still
controls ranking and exclusion.

## Infrastructure, sessions and releases

| Record | Engineering question | Decision or proposal |
| --- | --- | --- |
| [0008](0008-terraform-cloud-foundation.md) | What AWS infrastructure did the first one-off batches need? | The initial Terraform plan used ECS tasks and a private Aurora database. The recurring schedule came later. |
| [0011](0011-bounded-browser-sessions.md) | How can the browser keep a session without holding OAuth tokens? | The session design uses an opaque cookie and stores session state in DynamoDB. The server enforces expiry. |
| [0012](0012-independent-automatic-delivery.md) | How can the frontend and backend ship independently? | Each release checks compatibility with a specific revision of the other component. The record covers overlapping releases and limits on rollback. |
