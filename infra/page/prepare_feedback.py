"""One-time reviewed bootstrap of separate read projection and feedback writer grants."""

import json
import os
import secrets
import sys

import prepare_reader as base
from botocore.exceptions import ClientError

ROLE = "job_agent_feedback_writer"
SECRET_NAME = "job-agent-p5a-feedback-writer"
REASON_FUNCTION_GRANT = ("GRANT EXECUTE ON FUNCTION public.review_reason_set(text,jsonb), "
                         "public.review_reasons_valid(text,text,jsonb) TO " + ROLE)
LEGACY_READ_COLUMNS = ("id", "vacancy_id", "profile_id", "evaluation_id", "owner_decision",
                       "owner_reason", "recorded_at")
DECISION_READ_COLUMNS = ("owner_subject", "context_version", "context_hash", "owner_reasons")
READ_COLUMNS = LEGACY_READ_COLUMNS + DECISION_READ_COLUMNS
FINGERPRINT_COLUMNS = ("vacancy_id", "source_item_id", "input_fingerprint", "expires_at")
WRITER_SELECT = {
    "vacancy_evaluation_inputs": FINGERPRINT_COLUMNS,
    "evaluation_profiles": ("profile_id", "profile_version", "criteria_hash", "first_seen_at"),
    "vacancy_sources": ("vacancy_id", "source_item_id"),
    "vacancies": ("id", "source_namespace", "content_digest"),
    "source_items": ("id", "content_digest", "input_version"),
    "vacancy_evaluations": ("id", "vacancy_id", "source_item_id", "profile_id", "profile_version",
                            "vacancy_revision", "criteria_hash", "policy_version", "evaluated_at",
                            "decision", "role_classification", "country_evidence_policy", "country_eligibility"),
    "review_feedback": ("id", "request_id", "vacancy_id", "evaluation_id", "profile_id",
                        "profile_version", "vacancy_revision", "owner_decision", "owner_reason"),
}
WRITER_INSERT = ("request_id", "vacancy_id", "evaluation_id", "profile_id", "profile_version",
                 "vacancy_revision", "owner_decision", "owner_reason")
LEGACY_WRITER_SELECT = dict(WRITER_SELECT)
LEGACY_WRITER_INSERT = WRITER_INSERT
DATE_SELECT = {"vacancy_date_facts": ("vacancy_id", "facts")}
DATE_SELECT_COLUMNS = {f"{table}.{column}" for table, columns in DATE_SELECT.items() for column in columns}
DECISION_SELECT = {
    **DATE_SELECT,
    "vacancies": ("title", "location"),
    "source_items": ("listing_id", "fetched_at"),
    "gmail_alert_cards": ("source_item_id", "advertised_title", "advertised_employer", "advertised_location",
                         "direction_evidence", "parsed_direction", "advertised_direction"),
    "review_feedback": DECISION_READ_COLUMNS,
}
DECISION_INSERT = ("owner_subject", "source_item_id", "context_version", "context_hash", "review_context", "owner_reasons")
for table, columns in DECISION_SELECT.items():
    WRITER_SELECT[table] = WRITER_SELECT.get(table, ()) + columns
WRITER_INSERT += DECISION_INSERT
LEGACY_EXPECTED_SELECT = {f"{table}.{column}" for table, columns in LEGACY_WRITER_SELECT.items() for column in columns}
DECISION_SELECT_COLUMNS = {f"{table}.{column}" for table, columns in DECISION_SELECT.items() for column in columns}
EXPECTED_SELECT = {f"{table}.{column}" for table, columns in WRITER_SELECT.items() for column in columns}
FINGERPRINT_SELECT = {f"vacancy_evaluation_inputs.{column}" for column in FINGERPRINT_COLUMNS}
FINGERPRINT_GRANT = (f"GRANT SELECT ({', '.join(FINGERPRINT_COLUMNS)}) "
                     f"ON public.vacancy_evaluation_inputs TO {ROLE}")

# Inspect effective privileges, including grants inherited through PUBLIC. No data or secrets.
WRITER_STATE_SQL = """
SELECT (baseline.state::jsonb || jsonb_build_object(
 'insertedColumns', (SELECT coalesce(json_agg(n.nspname || '.' || c.relname || '.' || a.attname), '[]'::json)
   FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
   WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_toast%'
     AND c.relkind IN ('r','p','v','m','f') AND has_column_privilege('job_agent_feedback_writer',c.oid,a.attnum,'INSERT')),
 'forbiddenWriteColumns', (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
   WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_toast%'
     AND c.relkind IN ('r','p','v','m','f') AND has_column_privilege('job_agent_feedback_writer',c.oid,a.attnum,'UPDATE,REFERENCES')),
 'sequencePrivileges', (SELECT coalesce(json_agg(n.nspname || '.' || c.relname || ':' || privilege), '[]'::json)
   FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   CROSS JOIN (VALUES ('USAGE'),('SELECT'),('UPDATE')) privileges(privilege)
   WHERE c.relkind='S' AND n.nspname NOT IN ('pg_catalog','information_schema')
     AND n.nspname NOT LIKE 'pg_toast%' AND has_sequence_privilege('job_agent_feedback_writer',c.oid,privilege))
))::text FROM (
""" + base.ROLE_STATE_SQL.replace(base.ROLE, ROLE) + ") baseline(state)"


def inspect_writer(rds, cluster, secret):
    value = base.one_text(execute(rds, cluster, secret, WRITER_STATE_SQL))
    return json.loads(value) if value is not None else None


def validate_writer(state, complete=True, decision_upgrade=False):
    inserted = set(state.get("insertedColumns", [])) if state else set()
    old_insert = {f"public.review_feedback.{c}" for c in LEGACY_WRITER_INSERT}
    new_insert = {f"public.review_feedback.{c}" for c in WRITER_INSERT}
    expanded = inserted == new_insert
    if (state is None or any(state.get(key) is not True for key in ("login", "connect", "schemaUsage"))
            or any(state.get(key) not in (False, 0) for key in (
                "super", "createdb", "createrole", "replication", "bypassrls", "memberships",
                "databaseCreate", "schemaCreate", "otherSelectedColumns", "writeTables",
                "tableSelectAcl", "forbiddenWriteColumns"))
            or state.get("writeColumns") != len(inserted)
            or not (old_insert <= inserted <= new_insert if decision_upgrade else inserted in (old_insert, new_insert))
            or set(state.get("sequencePrivileges", [])) != {"public.review_feedback_id_seq:USAGE"}):
        raise RuntimeError("Feedback writer has unexpected privileges")
    selected = state.get("selectedColumns")
    if not isinstance(selected, list) or not all(isinstance(column, str) for column in selected):
        raise RuntimeError("Feedback writer column grants are unknown")
    expected = EXPECTED_SELECT if expanded or decision_upgrade else LEGACY_EXPECTED_SELECT
    baseline = expected
    if decision_upgrade:
        baseline = LEGACY_EXPECTED_SELECT
    elif not complete:
        baseline = expected - FINGERPRINT_SELECT - DATE_SELECT_COLUMNS
    if not baseline <= set(selected) <= expected:
        raise RuntimeError("Feedback writer SELECT grants differ from reviewed baseline")


def verify_schema(rds, cluster, migrator, minimum=29):
    metadata = base.one_text(execute(rds, cluster, migrator,
        "SELECT (SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid = "
        "'public.review_feedback'::regclass) || ':' || "
        "(SELECT version::text FROM flyway_schema_history WHERE success "
        "ORDER BY installed_rank DESC LIMIT 1)"))
    owner, _, version = (metadata or "").partition(":")
    if owner != base.MIGRATOR or not version.isdecimal() or int(version) < minimum:
        raise RuntimeError("Feedback migration or table owner is unexpected")
    if base.one_text(execute(rds, cluster, migrator,
            "SELECT pg_get_userbyid(relowner)::text FROM pg_class "
            "WHERE oid='public.vacancy_evaluation_inputs'::regclass")) != base.MIGRATOR:
        raise RuntimeError("Evaluation input table owner is unexpected")
    if minimum >= 33 and base.one_text(execute(rds, cluster, migrator,
            "SELECT pg_get_userbyid(relowner)::text FROM pg_class "
            "WHERE oid='public.vacancy_date_facts'::regclass")) != base.MIGRATOR:
        raise RuntimeError("Date view owner is unexpected")


def upgrade_inputs(sts, clusters, rds, secrets_client, account, cluster, migrator, writer_secret, decisions=False):
    if (not account or len(account) != 12 or not account.isdigit()
            or sts.get_caller_identity().get("Account") != account):
        raise RuntimeError("Unexpected AWS account")
    if (not cluster.startswith(f"arn:aws:rds:{base.REGION}:{account}:cluster:")
            or not all(value.startswith(f"arn:aws:secretsmanager:{base.REGION}:{account}:secret:")
                       for value in (migrator, writer_secret))):
        raise RuntimeError("Unexpected cluster or secret identity")
    found = clusters.describe_db_clusters(DBClusterIdentifier=cluster).get("DBClusters", [])
    if (len(found) != 1 or found[0].get("DBClusterArn") != cluster or found[0].get("Status") != "available"
            or found[0].get("HttpEndpointEnabled") is not True):
        raise RuntimeError("Unexpected database state")
    metadata = secrets_client.describe_secret(SecretId=SECRET_NAME)
    if metadata.get("ARN") != writer_secret or metadata.get("DeletedDate") is not None:
        raise RuntimeError("Feedback writer secret metadata is unexpected")
    if base.one_text(execute(rds, cluster, migrator, "SELECT current_user::text")) != base.MIGRATOR:
        raise RuntimeError("Grant actor is not the table owner")
    verify_schema(rds, cluster, migrator, minimum=45 if decisions else 29)
    state = inspect_writer(rds, cluster, migrator)
    if decisions:
        validate_writer(state, decision_upgrade=True)
        reader = base.inspect_role(rds, cluster, migrator)
        allowed_feedback = {f"review_feedback.{column}" for column in READ_COLUMNS}
        base.validate_role(reader, additional_select_columns=allowed_feedback)
        reader_baseline = base.EXPECTED_COLUMNS - base.DATE_COLUMNS
        if reader is None or not reader_baseline <= set(reader["selectedColumns"]) <= base.EXPECTED_COLUMNS | allowed_feedback:
            raise RuntimeError("Page reader baseline is incomplete")
        present_feedback = set(reader["selectedColumns"]) & allowed_feedback
        legacy_feedback = {f"review_feedback.{column}" for column in LEGACY_READ_COLUMNS}
        if present_feedback not in (set(), legacy_feedback, allowed_feedback):
            raise RuntimeError("Reader feedback projection differs from reviewed baseline")
        execute(rds, cluster, migrator, REASON_FUNCTION_GRANT)
        if not base.DATE_COLUMNS <= set(reader["selectedColumns"]):
            for table, columns in base.DATE_GRANTS.items():
                execute(rds, cluster, migrator, f"GRANT SELECT ({', '.join(columns)}) ON public.{table} TO {base.ROLE}")
        if set(state["selectedColumns"]) != EXPECTED_SELECT or set(state["insertedColumns"]) != {
                f"public.review_feedback.{c}" for c in WRITER_INSERT}:
            for table, columns in DECISION_SELECT.items():
                execute(rds, cluster, migrator, f"GRANT SELECT ({', '.join(columns)}) ON public.{table} TO {ROLE}")
            execute(rds, cluster, migrator, f"GRANT INSERT ({', '.join(DECISION_INSERT)}) ON public.review_feedback TO {ROLE}")
        if not {f"review_feedback.{c}" for c in READ_COLUMNS} <= set(reader["selectedColumns"]):
            execute(rds, cluster, migrator, f"GRANT SELECT ({', '.join(READ_COLUMNS)}) ON public.review_feedback TO {base.ROLE}")
        reader_after = base.inspect_role(rds, cluster, migrator)
        base.validate_role(reader_after, additional_select_columns=allowed_feedback)
        if reader_after is None or set(reader_after["selectedColumns"]) != base.EXPECTED_COLUMNS | allowed_feedback:
            raise RuntimeError("Reader decision projection is incomplete")
    else:
        validate_writer(state, complete=False)
        expected = EXPECTED_SELECT if len(state["insertedColumns"]) == len(WRITER_INSERT) else LEGACY_EXPECTED_SELECT
        if set(state["selectedColumns"]) != expected:
            execute(rds, cluster, migrator, FINGERPRINT_GRANT)
    updated_writer = inspect_writer(rds, cluster, migrator)
    validate_writer(updated_writer)
    if decisions and (set(updated_writer["selectedColumns"]) != EXPECTED_SELECT or set(updated_writer["insertedColumns"]) != {
            f"public.review_feedback.{c}" for c in WRITER_INSERT}):
        raise RuntimeError("Decision writer grant upgrade is incomplete")
    if base.one_text(execute(rds, cluster, writer_secret, "SELECT current_user::text")) != ROLE:
        raise RuntimeError("Fingerprint read did not authenticate as the existing feedback writer")
    execute(rds, cluster, writer_secret,
            "SELECT vacancy_id, source_item_id, input_fingerprint, expires_at "
            "FROM public.vacancy_evaluation_inputs WHERE false")
    if decisions:
        import runpy
        from pathlib import Path
        page = runpy.run_path(str(Path(__file__).parent / "lambda" / "handler.py"))
        rds.execute_statement(resourceArn=cluster, secretArn=writer_secret, database=base.DATABASE,
            sql=page["review_context_sql"](":vacancy"), parameters=[page["parameter"](key,value) for key,value in
                {"vacancy": -1, "profile": "alex-de", "owner": "permission-probe"}.items()])


def execute(rds, cluster, secret, sql):
    return rds.execute_statement(resourceArn=cluster, secretArn=secret,
                                 database=base.DATABASE, sql=sql)


def secret_absent(client):
    try:
        client.describe_secret(SecretId=SECRET_NAME)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
            return
        raise
    raise RuntimeError("Feedback writer secret already exists; review without rotating")


def prepare(sts, clusters, rds, secrets_client, account, cluster, admin, migrator):
    if (not account or len(account) != 12 or not account.isdigit()
            or sts.get_caller_identity().get("Account") != account):
        raise RuntimeError("Unexpected AWS account")
    if (not cluster.startswith(f"arn:aws:rds:{base.REGION}:{account}:cluster:")
            or not all(value.startswith(f"arn:aws:secretsmanager:{base.REGION}:{account}:secret:")
                       for value in (admin, migrator))):
        raise RuntimeError("Unexpected cluster or secret identity")
    found = clusters.describe_db_clusters(DBClusterIdentifier=cluster).get("DBClusters", [])
    if (len(found) != 1 or found[0].get("DBClusterArn") != cluster
            or found[0].get("Status") != "available"
            or found[0].get("HttpEndpointEnabled") is not True):
        raise RuntimeError("Unexpected database state")
    if base.one_text(execute(rds, cluster, migrator, "SELECT current_user::text")) != base.MIGRATOR:
        raise RuntimeError("Grant actor is not the table owner")
    verify_schema(rds, cluster, migrator, minimum=45)
    secret_absent(secrets_client)
    existing = base.one_text(execute(rds, cluster, admin,
        f"SELECT rolname::text FROM pg_roles WHERE rolname = '{ROLE}'"))
    if existing is not None:
        raise RuntimeError("Feedback writer role exists; inspect partial bootstrap before retry")
    reader = base.inspect_role(rds, cluster, admin)
    base.validate_role(reader)
    if reader is None or not reader["connect"] or not reader["schemaUsage"]:
        raise RuntimeError("Page reader is not ready")
    reader_columns = set(reader["selectedColumns"])
    if not base.EXPECTED_COLUMNS <= reader_columns <= base.EXPECTED_COLUMNS | {
            f"review_feedback.{column}" for column in READ_COLUMNS}:
        raise RuntimeError("Reader grants differ from reviewed baseline")

    # The reader receives only the latest-decision projection. No write privilege is added.
    execute(rds, cluster, migrator,
            "GRANT SELECT (" + ", ".join(READ_COLUMNS) + ") ON public.review_feedback TO " + base.ROLE)
    reader_after = base.inspect_role(rds, cluster, admin)
    if (reader_after is None or set(reader_after["selectedColumns"]) !=
            base.EXPECTED_COLUMNS | {f"review_feedback.{column}" for column in READ_COLUMNS}
            or reader_after["writeColumns"] != 0 or reader_after["writeTables"] != 0):
        raise RuntimeError("Reader feedback grant is incomplete; writer not created")
    password = secrets.token_urlsafe(48)
    verifier = base.scram_verifier(password)
    execute(rds, cluster, admin,
            f"CREATE ROLE {ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            f"NOREPLICATION PASSWORD '{verifier}'")
    execute(rds, cluster, admin, f"GRANT CONNECT ON DATABASE {base.DATABASE} TO {ROLE}")
    execute(rds, cluster, admin, f"GRANT USAGE ON SCHEMA public TO {ROLE}")
    for table, columns in WRITER_SELECT.items():
        execute(rds, cluster, migrator,
                f"GRANT SELECT ({', '.join(columns)}) ON public.{table} TO {ROLE}")
    execute(rds, cluster, migrator,
            f"GRANT INSERT ({', '.join(WRITER_INSERT)}) ON public.review_feedback TO {ROLE}")
    execute(rds, cluster, migrator, f"GRANT USAGE ON SEQUENCE public.review_feedback_id_seq TO {ROLE}")
    execute(rds, cluster, migrator, REASON_FUNCTION_GRANT)
    validate_writer(inspect_writer(rds, cluster, admin))
    checks = base.one_text(execute(rds, cluster, admin, f"""
        SELECT (has_column_privilege('{ROLE}', 'public.review_feedback', 'request_id', 'INSERT')
          AND has_column_privilege('{ROLE}', 'public.review_feedback', 'request_id', 'SELECT')
          AND NOT has_table_privilege('{ROLE}', 'public.review_feedback', 'UPDATE,DELETE,TRUNCATE')
          AND NOT has_table_privilege('{base.ROLE}', 'public.review_feedback', 'INSERT,UPDATE,DELETE'))::text
        """))
    if checks != "true":
        raise RuntimeError("Feedback privileges require review; secret not created")
    secret_absent(secrets_client)
    created = secrets_client.create_secret(
        Name=SECRET_NAME,
        SecretString=json.dumps({"username": ROLE, "password": password}),
        Description="Restricted Job Agent vacancy feedback writer")
    metadata = secrets_client.describe_secret(SecretId=SECRET_NAME)
    if not created.get("ARN") or metadata.get("ARN") != created["ARN"]:
        raise RuntimeError("Feedback secret creation is uncertain; inspect metadata")


def main():
    if sys.argv[1:] not in ([], ["--evaluation-inputs"], ["--decisions"]):
        print("Expected no arguments, --evaluation-inputs or --decisions.", file=sys.stderr)
        return 2
    upgrading = bool(sys.argv[1:])
    account = os.environ.get("PAGE_EXPECTED_ACCOUNT_ID")
    cluster = os.environ.get("PAGE_CLUSTER_ARN")
    admin = os.environ.get("PAGE_ADMIN_SECRET_ARN")
    migrator = os.environ.get("PAGE_MIGRATOR_SECRET_ARN")
    writer = os.environ.get("PAGE_FEEDBACK_WRITER_SECRET_ARN")
    if not all((account, cluster, migrator, writer if upgrading else admin)):
        print("Set reviewed account, cluster, migrator and "
              "writer (upgrade) or admin (fresh bootstrap) ARNs in the environment.", file=sys.stderr)
        return 2
    try:
        session = base.credential_session()
        if upgrading:
            upgrade_inputs(session.client("sts"), session.client("rds"), session.client("rds-data"),
                           session.client("secretsmanager"), account, cluster, migrator, writer, decisions=sys.argv[1:]==["--decisions"])
        else:
            prepare(session.client("sts"), session.client("rds"), session.client("rds-data"),
                    session.client("secretsmanager"), account, cluster, admin, migrator)
    except KeyboardInterrupt:
        print("Interrupted; inspect grants and secret metadata before retry.", file=sys.stderr)
        return 130
    except Exception:
        print("Feedback bootstrap stopped; inspect role and secret metadata before retry.", file=sys.stderr)
        return 1
    print("Existing feedback writer grants verified; no credentials changed." if upgrading
          else "Feedback writer provisioned; verify metadata and grants before enabling the API.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
