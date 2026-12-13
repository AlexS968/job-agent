# Parallel CI gates — implementation handoff

Prepared 2026-12-13. Branch `codex/parallel-ci-gates`; base
`9ba184d412f5418cd19c0500428f52c7000540e6`, tree
`956b4ed02a897c5879f44b2f41e46f1fec7fa831`. The initial worktree was clean.
The owner's CI_PARALLELIZATION_TASK.md and full independent review supplied in
chat are the authority. The documentation worktree and owner files were untouched.

## Change and dependency contract

| Job | Work / dependency | Token permissions |
|---|---|---|
| `java` — Java build and tests | Existing Java/cache setup, exact `./mvnw -B clean verify`, analysis verification and Sonar upload; no job dependency | contents read |
| `page` — Page and SQL tests | Existing Python/hash lock, real session storage, Node, reassessment, full page/SQL and release contracts, in the original order; no job dependency | contents read |
| `candidates` — Release candidates and bootstrap | Own Python setup; existing candidate build, push-only upload, bootstrap image/test; no job dependency | contents and deployments read |
| `build` — Build and test | `needs: [java, page, candidates]`, `if: always()`; only a strict producer-result command | none |
| `sonar` — Sonar Quality Gate | Depends on `java`, consumes its current-run artifact; existing trusted-event/secret boundary | contents read |
| `terraform` — Terraform validate | Entire original job unchanged, including session packaging/upload and lock verification | contents read |

```mermaid
flowchart LR
  J[Java] --> S[Sonar Quality Gate]
  J --> B[Build and test aggregate]
  P[Page and SQL] --> B
  C[Candidates and bootstrap] --> B
  T[Terraform validate]
```

All three producers and Sonar check out the same PR head/main-push expression,
with full history. The aggregate needs no checkout, artifacts, packages or secrets.
It accepts exactly the three expected producer objects, with every result exactly
`success`; absent, malformed, duplicate or unsuccessful evidence exits nonzero.
A green Sonar alone still cannot release: all required gates and the complete
trusted main-push run must succeed for the exact revision.

Preservation checks compared the baseline and final workflow structurally:
all 10 original producer command blocks and all 3 upload-artifact objects are
identical. Terraform is identical. Sonar differs only in `needs`. Triggers,
workflow name/default permissions, artifact pins/names/paths/hidden-file flags,
missing-file errors/retention/upload conditions and revision checks are retained.
CHECKS, validate_ci(), resolve.py, controller.py, pom.xml, bootstrap scripts,
application/runtime files and production-release.yml were not changed.

Candidate setup was checked independently: ci.py/core.py require only host stdlib,
Git and Docker; application image compilation is inside its Dockerfile. Bootstrap
checks execute in their own image with its own packages. No new host installs or
cross-job local-image/dependency assumption was added. Page retains its existing
hash-locked install and hosted-runner Node/Docker behavior. Full page discovery
continues to include all handler/configuration regression tests; Skills Save 403
remains a separate open correction and was not implemented here.

## Focused proof and execution history

- JSON/YAML-subset and Python AST parsing passed. Independent installed Ruby YAML
  parsing matched JSON; Ruby is not a CI/test dependency. actionlint was unavailable;
  nothing was installed and no live Actions evaluation is claimed.
- First cheap pass: 8/9 methods passed; the gate matrix had 36 failed negative
  subcase assertions because a stripped PATH selected a macOS Python shim whose
  confstr warning prefixed otherwise-correct diagnostics. The fixture now prepends
  its current Python directory and retains platform temp/home variables. Assertions
  and the gate command were not relaxed. Its affected repeat passed.
- Final focused release suite: **142 tests, 0 failures/errors/skips**, 1.885 s test
  time (2.121 s process time). Baseline 136 + 6 new contract methods; no old test was
  removed. GITHUB_OUTPUT was a temporary file. Synthetic Git repositories, mocked
  transports and temporary archives were used; no SDK/JWT stubs or installs.
- The matrix executes the actual bash command extracted from ci.yml, not a copied
  gate implementation. Every mandatory command's unique job ownership, original
  page order, candidate/Java ordering, independent producers, aggregate condition,
  narrow permissions, artifacts and historical/main release validation are checked.

| Actual gate-command cases | Count | Observed exit |
|---|---:|---:|
| All producers successful | 1 | 0 |
| Each producer failed / skipped / cancelled | 9 | 1 |
| Each producer missing / missing result / non-object | 9 | 1 |
| Malformed result types/case/whitespace | 8 | 1 |
| Unexpected producer | 1 | 1 |
| Missing/empty/invalid JSON, invalid root types, duplicate producer/result keys | 9 | 1 |

Final command, from the repository root:
```sh
PYTHONDONTWRITEBYTECODE=1 \
GITHUB_OUTPUT=/private/tmp/job-agent-parallel-ci/github-output.txt \
CI_GATE_MATRIX_EVIDENCE=/private/tmp/job-agent-parallel-ci/gate-matrix-final.json \
/private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python \
  -m unittest discover -s infra/release/tests -v
git diff --check
```

Tested source identity:
`d36697396e485e522e0267034f36a9d3bf9faf08c76a27d6e4ea878f2663718a`.
The source manifest was checked after execution; only this handoff was added later.
Exact commands, logs, 37-case matrix, baseline/structural preservation and final
receipts are under `/private/tmp/job-agent-parallel-ci/`. Whitespace is checked for
tracked and new files. No Maven, Docker, PostgreSQL, application suite, image build,
scan, dependency install or external call was run for this increment.

## Remaining ordinary-run acceptance and limits

Publication and affected independent review remain owner-controlled. No commit,
push, PR, workflow dispatch/rerun, deployment or performance acceptance occurred.
The local matrix proves the command's behavior; ordinary Actions must establish
job scheduling, artifact hand-off, permissions and the aggregate's live execution.
Do not create throwaway failures or three extra PR/main runs: the task supersedes
those original review suggestions. If review requires a live negative demo,
propose its smallest isolated form for separate approval.

On normal PR CI and post-merge main CI, record run/tree/workflow identities and
job/step timestamps; verify all producers, aggregate, Terraform/Sonar, current-run
artifacts and full coverage inputs. Reference populations: Surefire 411 with one
expected skip, Failsafe 335, page 271, session 62, reassessment 12, release now 142,
bootstrap 2+5. These are comparison references, not permanent hardcoded thresholds;
account for later approved additions and distinguish skipped from passed tests.
Compare coverage counters only with byte-identical measured Java sources and
compatible inputs. The Maven goal, pom and complete child-JVM JaCoCo path are intact.

Baseline PR/main runs 49033437173 / 49035193918 were 17m29s / 21m30s. Review estimates
are approximately 10m40s / 13m05s after splitting, with medium confidence and 27%
observed baseline variance. These are not measurements. Queue/concurrency/setup
and artifact transfer can affect results; collect later ordinary runs for a median.
Do not claim the 8–12 minute target achieved. No larger runners, paid services or
new cache policy were introduced; extra standard jobs add setup/concurrency demand.

Local components() classifies these workflow/test/docs paths as no runtime changes.
The actual deployed baseline may contain unrelated pending runtime changes: verify
NO_RUNTIME_CHANGES during normal publication/release classification rather than
assuming zero artifacts. This task needs no extra image/push, plan/apply, migration
or production run. Normal CI still performs its existing one bootstrap image build
and may build runtime candidates according to its real baseline. No release is
silently authorized here. Recovery is an owner-reviewed workflow/contract correction
or revert; no application/schema rollback is needed for this delta.

Startup instrumentation, JVM tuning, sharding, fixture reuse, PR evidence reuse,
rulesets/protection, PR concurrency and Skills Save are excluded. Existing phase,
security/artifact, real-gold/R4/BUG and activation gates remain unchanged.

## Retained separate startup-test performance follow-up — 2026-12-13

Owner-reported main CI [49105871525](https://github.com/AlexS968/job-agent/actions/runs/49105871525)
spent **496 seconds in BatchStartupIT**. This observation was supplied by the
owner; the Skills Save configuration task did not reread logs or rerun startup
tests. It is not a measured explanation of the time inside each child process.

Retain a separate next task after the Skills Save correction: instrument each
child JVM with a safe scenario identifier, duration and exit status, without
arguments/environment/credentials or private payload logging. Preserve existing
timeouts, isolation and child-JVM JaCoCo. Review those measurements before proposing
optimization. No instrumentation, JVM tuning, sharding, container reuse or new
monitoring was implemented by the configuration fix; none is silently authorized
for deployment. The earlier CI split evidence/acceptance remains separate.
