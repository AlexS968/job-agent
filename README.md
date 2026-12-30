# Job Agent AI

A job posting asks for Java **or** Kotlin. If I know Java, should Kotlin
show up as a missing skill? In Job Agent AI, I can see how the rules
calculated a posting’s score and check the requirements against the
employer’s wording.

The application collects job postings, screens them against explicit rules
and compares the requirements with my skills inventory. I can revisit a
comparison whenever I update my assessment of a skill.

**Java 21 · Spring Boot · PostgreSQL · AWS · Terraform · Claude API**

[Frontend](https://github.com/AlexS968/job-agent-frontend) · [Evaluation](docs/MODEL_COMPARISON_REPORT.md) · [Architecture](docs/TARGET_ARCHITECTURE.md) · [Architecture decisions](docs/adr/)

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

A scheduled Java batch on AWS handles ingestion and evaluation. The web
app uses a separate API so I can review results after the batch exits.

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

The batch runs on weekdays at 19:00 (Europe/Berlin). It waits for queue
and model responses outside database transactions to keep them short.

## LLM integration and evaluation

> Experience with Java or Kotlin is required. Familiarity with Kafka is a plus.

If I know Java, I meet the first requirement, so Kotlin shouldn’t show up
as a missing skill. The employer lists Kafka as a preference.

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

Claude identifies which skills the employer expects applicants to have
and which ones appear in examples, job responsibilities or descriptions
of the company’s technology stack. Java checks that each quote can be
located unambiguously in the posting and contains the named skill.

A quote can be genuine even when the model misreads its meaning. I keep
Claude’s suggestions separate from the Skills v2 rules that determine
ranking and exclusion.

[![Java or Kotlin earns 50 points. SQL at level 3 against a target of 4 earns 40 points.](docs/images/comparison.png)](docs/images/comparison.png)

*Synthetic data. Java rules calculate the 90/100 score. The SQL gap costs 10 points. Advisory results do not affect the score.*

### What the comparison showed

The experiment compared Claude Haiku 5.5, a local Qwen3 14B model and a
dictionary baseline on 30 real job postings, 15 in English and 15 in German.
Each model had 90 scheduled attempts, three per posting.

| Measure | Claude | Qwen3 |
| --- | ---: | ---: |
| Attempts with parseable evidence | 88/90 | 61/90 |
| Median recorded response time | 5.412 s | 116.223 s |
| Mean recall on 22 paired postings | 48.46% | 49.14% |

In this experiment, Claude responded faster and returned parseable
evidence more often.
On the 22 postings with comparable results, neither model had a clear
advantage in recall.

Of the 180 scheduled attempts, 18 timed out. Only two responses passed
every check in the experimental contract. An offline analysis checked
each complete group of requirements separately under the same rules and
recovered 225 valid claim occurrences from 41 rejected responses. The
same skill could appear more than once in that count.

The production extractor uses a simpler contract. Java can now keep a
complete group that passes validation even if another group in the same
response fails. The [evaluation report](docs/MODEL_COMPARISON_REPORT.md)
explains the validation failures, the dictionary results and the limits
of the comparison.

## How I build with AI

I set the product requirements, chose the skill assessment scale and decided
which steps needed independent review. I used ChatGPT to explore architectural
options and chose which approach to implement. As the design evolved, I
revisited those choices. I used Codex for implementation and tests, and
Claude for a separate review of the changes and their evidence.

One review showed that Java was interpreting headings and words like “or”
a second time, sometimes overriding the model’s labels. After the two
approaches were compared on saved responses, I decided to limit Java’s
role in this step to checking the structure and the supporting text.
I can still read the original quote and check the interpretation myself.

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

**Independent releases.** I chose to trigger routine releases when a pull
request passes the required checks and merges into the protected `main`
branch. The frontend can ship without rebuilding the Java batch. Backend
releases check compatibility with the deployed frontend.
See [the delivery decision](docs/adr/0012-independent-automatic-delivery.md)
and [the completed rollout](https://github.com/AlexS968/job-agent/pull/144).

## Quality and operations

PostgreSQL integration tests exercise the persistence boundary. Flyway manages
schema changes. GitHub Actions runs checks, with JaCoCo reporting coverage and
SonarCloud analyzing code quality.

Before each model call, the application reserves a conservative estimate
of the cost. It adjusts the reservation when the provider reports usage.
If the outcome is uncertain, the amount stays reserved because the
provider may still have charged for the request.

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

On December 28, 2026, the first scheduled run after activation made four
model requests. One failed. The other three returned partial results. A result is
partial when the model marks it incomplete or Java has to reject or adjust
part of it. Across those three postings, Java retained 75 groups and
rejected 19.
The application compared all three partial results with my skills inventory.
Measuring extraction accuracy would require independent labels.

The website is private. The model can miss skills or misinterpret their importance.
I review the evidence and decide whether to apply.

[Operator guide](docs/PRODUCTION_LLM_HANDOFF.md) · [Frontend delivery](docs/FRONTEND_DELIVERY.md)
