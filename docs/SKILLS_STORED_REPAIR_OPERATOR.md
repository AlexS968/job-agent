# Stored Skills repair operator — narrow review required

This standalone adapter calls the tested `refreshStoredUntil` service. It does
not start Spring Boot, Flyway, the scheduled batch, collection, capture, models,
provider adapters or account activation. No cloud run is authorized here.
The new operator requires narrow independent review before real use.

## Freeze and command

Use an already reviewed release jar containing V60-compatible Java, and existing
application-role credentials via `DB_URL` (JDBC), `DB_USER`, `DB_PASSWORD`. Never
pass credentials on the command line or commit a real freeze/report.
The account must already be activated, with the selected profile in
`skills_refresh_scopes()`. Existing source, digest, population and write fences
remain active. No grants are added by the operator.

First select the explicit previously processed source IDs from the approved
read-only inventory freeze. The following read-only psql command creates the
input; psql connection configuration is supplied through normal private PG
configuration, separately from the JVM JDBC URL:

```sh
psql -XAt -v ON_ERROR_STOP=1 \
  -v namespace="$SKILLS_NAMESPACE" -v profile="$SKILLS_PROFILE" \
  -v source_ids="$APPROVED_SOURCE_IDS" \
  -f infra/batch/skills_stored_freeze.sql > "$RUN_DIR/frozen.json"
```

`APPROVED_SOURCE_IDS` is an explicit CSV, never a dynamic scheduled population.
A freeze contains one scope and 1–200 unique positive IDs with an exact retained
revision and a prior calculation ID for that same scope/source/revision:

```json
{"namespace":"synthetic-owner","profile":"alex-de","sources":[
  {"sourceId":"1","sourceRevision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","previousCalculationId":"10"}
]}
```

Missing prior calculations/revisions remain null in the read-only SQL output and
are rejected before any insert. Duplicates, unsupported profiles, overflow IDs,
empty or oversized sets are rejected. An old calculation from another account,
profile or source cannot authorize a repair. Review and retain the generated
freeze privately before execution. Use a separate frozen file per profile.

After explicit approval and narrow operator review, the concrete invocation is:

```sh
python3 infra/batch/repair_skills_stored.py \
  --jar=target/job-agent-0.1.0-SNAPSHOT.jar \
  --freeze="$RUN_DIR/frozen.json" --report="$RUN_DIR/repair-01.json" \
  --budget-seconds=45 --timeout-seconds=90
```

The launcher starts only `SkillsStoredRepairOperator` through the packaged
PropertiesLauncher. It copies the exact freeze bytes into an exclusive local
read-only file before starting the child. Its wall timeout covers JVM startup,
all database calls and reporting; on timeout it kills the child process group.
The service's deadline is checked between calculations (maximum 60 seconds ahead);
SQL statement timeout is 15 seconds, JDBC socket timeout 20 seconds. The external
wall timeout is independently bounded to 120 seconds. No implicit retries occur.

## Trustworthy result and recovery

The outer JSON receipt, `.java.json`, `.freeze.json` and `.log` use one private
run prefix. Existing files are never replaced. Success requires the actual child
exit code 0, a COMPLETE JVM receipt with the same freeze SHA-256, and all requested
sources reported current. Per-source calculation IDs identify the observed
results. `savedByThisCall` is the service's actual inserted count; already-current
sources skip idempotently. Reporting observes state after the call, not a promise
that future account/evidence changes cannot invalidate it.

Exit 0 means COMPLETE. Exit 3 means PARTIAL: some requested sources remain pending,
ineligible or have changed context. Exit 124 means the external timeout fired.
Other nonzero exit codes remain failures. Missing/invalid child reports cannot
turn exit 0 into success. FAILED/TIMEOUT may follow already committed calculations:
`committedWritesUnknown=true` explicitly requires read-only reconciliation of the
same freeze before retry; it never claims zero writes. Do not retry blindly or
switch to the normal scheduled batch as an acceptance shortcut.

The adapter inserts only new immutable calculation history through existing
service permissions/fences. It does not update assessments, decisions, captured
text or old calculations. Stop on failure, preserve all receipts, inspect the
frozen sources read-only and obtain any required correction/review. Use a new
report prefix for an approved idempotent retry. Do not downgrade SQL freshness to
v2.1 to make wrong results current.

## Local verification and remaining gates

See the [correction handoff](SKILLS_CPP_TARGETING_FIX.md) and its source receipt for
executed focused checks: one offline package, 5 Java/PG cases and 4 launcher cases
passed with exit 0. Static B1 checks confirm both snapshot markers and unchanged
browser expectations; browser scenarios have not run in this continuation.
The integration case invokes the packaged command through
the actual Python launcher and actual `job_agent_app` grants on isolated synthetic
PostgreSQL; the timeout tests use local child processes. No real owner inputs,
provider calls or production repair are part of those checks.

One full local run, including both browser scenarios, `test_sql_integration` and
Java IT, follows the focused handoff/review checkpoint. Publication, normal CI,
agreed release, bounded production repair and owner live website/Telegram
acceptance remain separate. R2, X6 and three-month cleanup stay out of scope.

## Owner live acceptance items from review

- N1: Himalayas now exposes its real initial candidate decision in all cohorts,
  including DECISIONS and exact lookup. Verify updated card labels and that
  status CANDIDATES includes Himalayas CANDIDATE/REVIEW rows. This intentional
  alignment with Telegram changes more than hiding NOT_CANDIDATE.
- N3: every exact About You heading is REQUIRED across employers. Verify that
  items without an explicit preferred cue become mandatory, that resulting
  Skills exclusions are intended, and that preferred/negation/OR remain truthful.
- Recheck the supplied C++14 example with confirmed level 0 and a new v2.2
  calculation identity, ordinary ALL counts/pages and Telegram agreement. Owner
  decisions/history and the separate Excluded by Skills view must remain intact.

N2 (`Java+Kotlin` loses the Kotlin alias) is recorded as deferred in BUGS.md and is
not fixed here. Skills is not accepted until the owner's live acceptance.
