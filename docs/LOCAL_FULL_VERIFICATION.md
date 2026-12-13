# Local full verification — PR #124

Status: prepared only. **Do not use `--run` until the Architect authorizes the full
sequence after reviewing the CI fixture corrections.** Preparation is not a full
passing result and does not replace GitHub CI/Sonar.

Entry point: `infra/tests/local_full.py`. It derives the repository root;
Python, Chrome, evidence, cached providers and the session ZIP are configurable.
No system Python changes, package installation, image downloads, release-candidate
publication, AWS/provider/model/Telegram calls, scans, deployment or auto-fixes.

## CI and browser coverage

| Current `.github/workflows/ci.yml` or handoff | Local group / difference |
| --- | --- |
| Java clean verify | Maven `-o -B clean verify`, Java21, actual LocalImagesOnlyPullPolicy, existing Postgres/Ryuk/ElasticMQ; all unit/Failsafe ITs, including frozen-v3, SqsEvaluationIT and startup consumers. |
| Analysis inputs | Require actual JaCoCo XML/classes and nonempty Surefire/Failsafe reports; record executed counts and individual skipped cases. Only the documented opt-in synthetic baseline skip is expected. No baseline measurement is enabled. |
| Session shell harness | Same session/JWT, real conditional DynamoDB and handler test modules. Runner owns one bounded DynamoDB Local lifecycle rather than running the shell's unguarded Docker launch. |
| Page Python discovery | Complete `infra/page/test_*.py`, including both SQL modules and session tests with a real DynamoDB endpoint. The 13 session lifecycle tests are explicitly included in the separate session group too. This CI overlap is deliberate, not a count of unique tests. |
| PostgreSQL reverse | Complete `test_sql_integration` and `test_skills_exclusion_sql`, reverse testcase-ID order, isolated fresh containers. |
| Node | All four current `*.test.js` files, including read-recovery in addition to the three CI command names. |
| Telegram | Complete `infra/telegram/test_*.py`, offline transports. |
| Browser handoff | Real Chrome inventory/export and selector scenarios, production handler, runtime-role PostgreSQL. Separate fixtures/containers and evidence directories; not DOM mocks. |
| Reassessment | Exact stored-reassessment operator module from CI. |
| Release contracts | Complete release test discovery; temporary GITHUB_OUTPUT reproduces the relevant Actions output-file contract. Live AWS/GitHub/controller mutations are mocked. |
| Bootstrap | Existing local bootstrap image must match current bootstrap.py and declared dependency versions. Run the existing bootstrap + reconciliation suites using an internal-only Docker network and read-only mounts. No bootstrap image build/push. |
| Terraform local checks | Same IAM/reassessment contract modules and fmt; init/validate only in an isolated copy with a local-only provider mirror and an existing real Linux session ZIP. Backend initialization and direct registry installation are disabled. |
| Final checks | Tracked/untracked whitespace, source before/after preservation and owned-resource cleanup. |

Standalone `skills_exclusion_benchmark.py` and dictionary measurement drivers are
not run. The ordinary bounded population/query-plan regression remains part of
CI's required SQL discovery; its artifacts go to separate sql-main/sql-reverse
folders. This does not repeat the standalone X1 benchmark or close R4.

## Existing environment and prerequisites

Preparation found real CPython3.12 and the eleven dependency versions declared by
`infra/page/session/test-requirements.lock`, including boto3 1.43.123, botocore
1.43.127, PyJWT 2.15.1 and cryptography 50.0.2. Native macOS packages are not claimed
to match Linux wheel hashes. Java21, Node24.10.0 (WebSocket), Terraform1.17.1 and
Chrome exist. Maven wrapper3.9.11 is already cached; Maven stays offline.

Read-only image inspection found postgres:17.11-alpine, ryuk:0.14.0,
elasticmq-native:1.7.1, amazon/dynamodb-local:latest and the existing bootstrap tag.
The bootstrap source/dependency probe is deferred to the authorized run, not
claimed passed by image presence alone. Missing/mismatched images/dependencies are
BLOCKED, never downloaded/rebuilt automatically.

Existing read-only caches available on this host:

- Providers: `/Users/alex/Java-Projects/job-agent/infra/terraform/.terraform/providers`
  (archive2.8.1 and aws6.71.0, matching the current lock).
- Session ZIP: `/Users/alex/Java-Projects/job-agent/infra/page/session/.session.zip`.
  SHA256 `4059116f2734c7ea8ed9d418707a43c383dae18995888f65188e13e6484a1b1e`;
  both session source files, declared runtime dependency versions and native Linux
  x86_64 ELF libraries were checked without extracting/executing them.

These paths are command arguments, not hardcoded runner assumptions. The runner
reads them and copies only to its evidence staging directory. Neither original
frontend/backend checkout nor cache tree is modified. If a cache is unavailable,
provide another verified local copy; installation/build needs separate approval.

## Preparation command — already executed, not a full run

```sh
/private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python -B \
  infra/tests/local_full.py --prepare-only \
  --python /private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python \
  --terraform-plugin-dir /Users/alex/Java-Projects/job-agent/infra/terraform/.terraform/providers \
  --session-archive /Users/alex/Java-Projects/job-agent/infra/page/session/.session.zip \
  --evidence-dir /private/tmp/job-agent-pr124-ci/preparation-final
```

The prepare mode only reads existing dependencies/tool versions/archive metadata
and writes a plan and source/environment receipt. It launches no test groups,
Docker resources, Maven or Terraform initialization.

## Future full command — requires separate Architect authorization

```sh
/private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python -B \
  infra/tests/local_full.py --run --budget-minutes 120 \
  --python /private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python \
  --terraform-plugin-dir /Users/alex/Java-Projects/job-agent/infra/terraform/.terraform/providers \
  --session-archive /Users/alex/Java-Projects/job-agent/infra/page/session/.session.zip \
  --evidence-dir /private/tmp/job-agent-pr124-full
```

Use a new empty evidence directory for each run. Optional `--expected-source`
binds execution to the source identity printed by a fresh preparation receipt.
No approval is inferred from creating this script or reading this command.

## Outcomes and isolation

Groups run sequentially within a 120-minute total default budget and explicit
per-group timeouts. Every group retains full stdout/stderr, actual process exit
code, duration and a separate log; results.json and the final table show
PASS/FAIL/BLOCKED/SKIPPED. Independent groups continue after a test failure.
Unexpected skips, no executed tests, missing prerequisites, timeout, incomplete
execution, cleanup failure or source drift make the overall exit nonzero. A
zero-exit child with skipped tests still records its actual zero exit code and a
FAIL validation outcome. The Java baseline skip is separately identified, not
reported as executed acceptance.

Credential-bearing environment variables are not inherited. Python's generated
loopback socket guard is a test-network restriction, not an SDK/JWT stub. Java
fixtures use local synthetic adapters/HTTP emulators; Maven is offline and no
live provider modes are enabled. Chrome's fixture launch disables background
networking and resolves only loopback hosts. Bootstrap uses an internal Docker
network with only synthetic DB credentials. No test group is intended to contact
production. This is not a claim of a general OS/network sandbox for every JVM.

The Docker wrapper forces --pull=never on legacy shell/Python harness launches,
blocks build/push/pull/login, labels owned resources and makes bootstrap networks
internal. Testcontainers uses the existing real LocalImagesOnlyPullPolicy/Ryuk.
DynamoDB is capped at512MiB/one CPU. Only runner-labelled resources are cleaned up;
there is no prune or removal of another worker's containers. Source hashes, HEAD,
branch and git status are recorded before/after; code is never patched/restored.

## Separate GitHub/artifact gates

Sonar remote analysis/new-code Quality Gate, trusted PR/main event evidence,
producer aggregate, artifact upload/download and push-only release-candidate
binding are not emulated as local passing checks. Release classification/candidate
build and publication are excluded. The CI bootstrap image build and Linux session
ZIP dependency-download step are also not performed; existing verified local
artifacts are used for their test consumers. Their exact release artifact/security
checks, GitHub CI and later deployment/owner acceptance remain separate gates.
