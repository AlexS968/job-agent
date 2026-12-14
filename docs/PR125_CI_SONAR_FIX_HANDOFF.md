# PR125 combined CI/Sonar correction — affected review handoff

2026-12-14. Existing branch `codex/skills-cpp-targeting-fix`, base/published head
`29edb6117073b0440bba442f6a6c715d147e3116`. No other worktree's uncommitted changes
were imported. The existing untracked Telegram pycache was left outside the patch.
The owner's combined PR125_CI_SONAR_FIX_BRIEF.md was read in the original workspace.

## Combined correction

The shared PostgreSQL fixture now waits for a successful SELECT 1 through the
final TCP listener (127.0.0.1:5432), first on postgres, then on the intended job_agent
database after creation. Readiness, createdb and the shared migration/query helper
use identical connection settings. The Unix-socket initialization server cannot
satisfy this gate. Startup retries are limited to recognized connection/startup
failures; authentication, invalid query output and other unrelated errors fail
immediately. Readiness has a 15-second deadline and bounded command timeouts;
createdb retains its 10-second bound. Migrations are never retried. Failures retain
safe stderr plus bounded container State/tail diagnostics before cleanup. Existing
fixture subclasses inherit this setup; role-specific query helpers retain their
roles after readiness. No SQL permission or result assertion was weakened.

The published CI job log was inspected: the isolated reader fixture failed during
migration on the Unix socket with database system is shutting down. That supports
the startup-race diagnosis, but the available log has no container State/tail proof
excluding an unrelated container crash. The new fake-initialization regression
and real-PG reader checks verify the intended readiness boundary, not a claim that
the original CI race was reproduced on this host.

The actual stored-selection contract returns null when no work remains. The stored
refresh loop now transports Optional.ofNullable inside the transaction, matching
the existing normal-scoring pattern, and exits normally on Optional.empty. It does
not delete the completion check or pretend absent work is a successful save.
No-work, saved/lost-fence, expired-budget, cancellation and invalid-bound tests
exercise that behavior. SQL, scoring formulas, owner data and scope fences stay
unchanged.

All 15 reported Sonar code sites are addressed without suppression or scope edits:

| Reported finding | Correction |
| --- | --- |
| S2583 stored-loop null condition | Non-null Optional transaction carrier with tested no-work completion |
| S1192 status / --report / --freeze (3) | Shared constants |
| S6353 numeric ID regex | Concise ASCII-default Java digit shorthand; invalid/overflow IDs tested |
| S3776 execute complexity | Extract historical-identity preflight without changing its fences |
| S1659 declarations | Separate namespace/profile declarations |
| S3358 nested ternary | Explicit source-status helper |
| S2093 datasource lifecycle | Try-with-resources in the real application-role IT |
| S5778 assertion lambdas (6) | Construct inputs/deadlines before the single throwing call |

For meaningful coverage, main delegates to run(args, environment), which returns
the same CLI exit code. main still exits with that value and reads the real process
environment. In-process real-PG tests execute the same adapter with synthetic
application-role credentials, while the existing packaged child-JVM tests remain.
They cover new calculation, idempotency, preserved history/events/text, profile
substitution, changed context/PARTIAL and inactive scope. Unit checks cover invalid
scope/IDs/revisions/budgets, inclusive 64 KiB size bound, private-input redaction,
missing configuration, inaccessible paths and refusal to overwrite receipts/input.
Freeze reading is bounded to 65,537 bytes before enforcing the existing 65,536 cap.
There is no Boot/Flyway/provider/model/scheduler startup in the operator.

## Executed focused evidence

Evidence directory: `/private/tmp/job-agent-pr125-combined-20261214/`.
Every command has a separate log/JSON with actual exit code, elapsed time,
log SHA-256 and checked source hashes. Existing dependencies/images only; no pulls,
installs, image builds, cloud operations, production repair, commit or push.

- Startup regressions: 8/8, exit 0.
- Real PostgreSQL affected methods: 2/2, exit 0, including the exact CI-failed
  current profiles/sources/pagination reader-permissions method and the Skills
  reader-grants fixture. Both nested/shared startup paths use the new TCP gate.
- One offline `./mvnw -o -B -DskipTests package`: exit 0.
- Affected Java/operator/scoring/isolation and real-PG IT: 52/52, exit 0, followed
  by a fresh JaCoCo report. Exact selection is in the receipt. No skips/failures.
- `git diff --check`: exit 0. No Maven/Sonar/JaCoCo configuration or threshold,
  migration, browser source or browser expectation was changed.

The prior execution data/XML were preserved before creating fresh focused data.
Operator coverage changed from 21/104 executable lines to 110/112 (98.2%) and
85/88 branches (96.6%). The packaged operator class bytes exactly match the
instrumented in-process compiled class; both hashes are recorded.

Against local PR merge base e5d5147, a JaCoCo changed-line estimate is 140 covered /
143 executable lines and 118/122 branches: combined estimate 97.36%. This is an
explicit local estimate, not Sonar's actual new-code measurement, and the focused
report is not a full-project coverage report. The reported 41.5% / reliability C
Quality Gate is only closed by actual remote analysis after owner publication.
No new-code baseline, exclusion, threshold or analysis scope was changed.

## Required next checkpoint

One affected independent review of this combined delta, reusing accepted Skills
reviews. After that review, execute one final full local run on the final source:
Maven clean verify, complete page/SQL discovery and both real browser scenarios,
with cached images/dependencies and logs/exit codes/source receipts. Do not silently
repeat the whole suite after a failure. The selector scenario needs a V60-before-
seed test bootstrap (the retained default fixture is historical V59); keep its
expectations intact. No final broad run or browser scenario was run in this task's
focused checkpoint, and no independent review or Sonar success is claimed here.

The owner publishes and updates PR125. Remote CI/Sonar, coordinated release,
production target/freeze/repair approval and live owner website/Telegram acceptance
remain separate. N2/R2/X6, cleanup, React/LLM and export/Frequency work stay deferred.
