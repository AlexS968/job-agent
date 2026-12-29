# Job Agent AI

A job posting asks for Java **or** Kotlin. If I know Java, should Kotlin
show up as a missing skill? I built Job Agent AI to make decisions like this
visible while I review job postings.

The application collects postings, screens them against explicit rules and shows
the source text behind each extracted skill. I can check a requirement against
my skills inventory and revisit it when my assessment changes.
On AWS, a scheduled Java batch processes postings and a separate API serves the web app.

**Java 21 · Spring Boot · PostgreSQL · AWS · Terraform · Claude API**

[Frontend](https://github.com/AlexS968/job-agent-frontend) · [Evaluation](docs/MODEL_COMPARISON_REPORT.md) · [Architecture decisions](docs/adr/)

[![Java or Kotlin is required. SQL has a minor gap. Kafka is preferred and absent.](docs/images/qualification.png)](docs/images/qualification.png)

*Synthetic data. Claude proposes requirement groups. Java checks each quote against the posting. Either Java or Kotlin satisfies the first requirement.*

## Reviewing a shortlist

[![Berlin backend role scored 90/100 and marked Interested. Hamburg platform role scored 60/100 and marked Needs clarification.](docs/images/shortlist.png)](docs/images/shortlist.png)

*Synthetic data. The Hamburg role requires advanced Kotlin. A serious gap caps its score at 60/100. Both postings and salary ranges are fictional.*

I start with the shortlist, open a posting and check why it was selected.
My decision stays linked to the posting and the evaluation I reviewed.

## What the application does

- Collects job postings from sources including LinkedIn alert emails and Himalayas.
- Keeps source identifiers and revisions so repeated deliveries can be recognized.
- Screens postings with explicit rules and records the reasons for decisions.
- Extracts required and preferred skills with supporting quotes.
- Compares qualifications with my skills inventory and flags unknown terms for review.
- Lets me record feedback through the private website and Telegram.

## Architecture

A scheduled Java batch handles ingestion and evaluation. The web application
uses a separate API so I can review results after the batch exits.

```mermaid
flowchart LR
    schedule[EventBridge Scheduler] --> batch[Java batch on ECS Fargate]
    sources[Job posting sources] --> batch
    batch <-->|State and outbox| db[(Aurora PostgreSQL)]
    batch -->|Publish IDs| queue[Amazon SQS]
    queue -->|Deliver work| batch
    batch <-->|Masked text and response| model[Claude API]
    web[React frontend] -->|Session cookie| api[API Gateway]
    api --> handlers[Page and feedback Lambdas]
    api --> sessions[Session Lambda]
    sessions --> auth[Amazon Cognito]
    sessions --> table[(DynamoDB)]
    handlers <-->|Data API| db
```

The diagram shows the main processing and review paths. The batch runs on
weekdays at 19:00 Europe/Berlin. Database transactions stay short while the
application waits for queues and model responses outside the transaction.

## LLM integration and evaluation

> Experience with Java or Kotlin is required. Familiarity with Kafka is a plus.

The first sentence describes a single requirement with two alternatives.
Someone who knows Java should not see a separate gap for Kotlin.

```mermaid
flowchart TD
    post[Job posting] --> screen[Check eligibility]
    screen -->|Eligible| mask[Mask contact information]
    mask --> budget[Check limits and reserve cost]
    budget -->|Admitted| model[Claude identifies roles, importance and alternatives]
    model --> validate[Java checks structure, quotes and skill occurrences]
    validate -->|Supported evidence| store[(Save validated groups)]
    validate -->|Rejected evidence| diagnostics[Record diagnostics]
    store --> basis{Comparable qualification?}
    basis -->|Yes| match[Compare with assessed skills]
    basis -->|No| review[Keep for discovery]
    match --> view[Review alongside source quotes]
    review --> view
```

Claude distinguishes applicant qualifications from responsibilities, examples
and mentions of the employer's technology stack. Java checks whether the quoted
text can be located unambiguously and whether it contains the skill.
Java can keep supported groups when other groups fail validation.

A quote can be genuine even when the model misreads its meaning. I keep
model output separate from the deterministic ranking and exclusion rules.

[![Java or Kotlin earns 50 points. SQL at level 3 against a target of 4 earns 40 points.](docs/images/comparison.png)](docs/images/comparison.png)

*Synthetic data. Java rules calculate the 90/100 score. The SQL gap costs 10 points. Advisory results do not affect the score.*

### What the comparison showed

I compared Claude Haiku 5.5, local Qwen3 14B and a dictionary baseline on
30 English and German job postings. Each model had 90 scheduled attempts.

| Measure | Claude | Qwen3 |
| --- | ---: | ---: |
| Responses with parseable evidence | 88/90 | 61/90 |
| Median recorded response time | 5.412 s | 116.223 s |
| Mean recall on 22 paired postings | 48.46% | 49.14% |

The recall difference was inconclusive. Claude returned parseable evidence more
consistently and responded faster in this setup. Only two of 180 responses
satisfied the entire experimental contract. That result led me to simplify
validation and preserve supported groups when other groups fail.

The [evaluation report](docs/MODEL_COMPARISON_REPORT.md) explains the reference
labels, uncertainty and dictionary results. The production extractor uses a different contract.

## How I build with AI

I set the product requirements, chose the skill assessment scale and decided
which steps needed independent review. I used Codex for implementation and
tests, and Claude for a separate review of the changes and their evidence.

One review exposed a design problem. Java was interpreting headings and
connectors a second time and overriding model labels. I compared the behavior
on saved responses before narrowing Java's role to evidence and structure.
The source quote remains visible so I can challenge the result.

## Engineering decisions

**Modular monolith.** Ingestion, evaluation and skills share one Java codebase.
Keeping these modules together lets a source change and its pending work commit
in one transaction.

**Idempotent delivery.** The outbox records pending work before publication.
A consumer checks identity and revision information when a message arrives
again. See [SQS and outbox delivery](docs/adr/0009-sqs-outbox-delivery.md).

**Skill levels.** I assess numeric skills on a scale from 0 to 4. When a posting
gives no level, rule-based scoring defaults to a target of 3 and a minimum of 2.
Without a matching rule-based target, the advisory comparison leaves levels
1 through 3 unknown.

**Independent releases.** I chose a green merge to protected main as the trigger
for routine delivery. The frontend can ship without rebuilding the Java batch.
Backend releases check compatibility with the deployed frontend.
See [the delivery decision](docs/adr/0012-independent-automatic-delivery.md)
and [the completed rollout](https://github.com/AlexS968/job-agent/pull/144).

## Quality and operations

PostgreSQL integration tests exercise the persistence boundary. Flyway manages
schema changes. GitHub Actions runs checks, with JaCoCo reporting coverage and
SonarCloud analyzing code quality.

Before each model call, the application reserves a conservative cost estimate.
It settles that reservation against reported usage. An uncertain outcome keeps
its reservation, limiting the cost of a lost response.

## Running locally

Use Java 21, Docker with Compose v2 and a POSIX shell. In a fresh checkout,
copy the example environment file and set a local database password.

```sh
cp .env.example .env
```

After editing the file, run the bundled synthetic import twice.

```sh
set -a
. ./.env
set +a
export DB_URL="jdbc:postgresql://localhost:${DB_PORT}/${DB_NAME}"
docker compose up -d --wait
./mvnw -B package -DskipTests
java -jar target/job-agent-0.1.0-SNAPSHOT.jar --mode=synthetic
java -jar target/job-agent-0.1.0-SNAPSHOT.jar --mode=synthetic
```

The second import should leave the existing record unchanged. This exercise
covers local ingestion. It does not start the hosted application or call Claude.

```sh
./mvnw -B clean verify
docker compose down
```

## Status and limitations

The first scheduled run after activation made four model requests on December 28, 2026.
Three returned partial results. Java retained 75 groups and rejected 19 across those three postings.
One attempt failed. All three stored results have inventory comparison records.
These counts describe processing. Measuring accuracy requires independent labels.

The website is private. The model can miss skills or misinterpret their importance.
I review the evidence and decide whether to apply.

[Operator guide](docs/PRODUCTION_LLM_HANDOFF.md) · [Frontend delivery](docs/FRONTEND_DELIVERY.md)
