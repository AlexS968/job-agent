"""Human-operated B2a worker role/secret preparation; never run in bot runtime."""

import json
import os
import re
import secrets
import sys

from botocore.exceptions import ClientError

import prepare_reader as base

ROLE = "job_agent_telegram_worker"
SECRET_NAME = "job-agent-p10-telegram-worker"
LEGACY_FUNCTIONS = (
    "public.telegram_process_update(text,bigint,text,bytea,bigint,bigint)",
    "public.telegram_reconcile_update(text,bigint,text,bytea,bigint,bigint)",
    "public.telegram_claim_reply(text,bigint,text,bytea,bigint,bigint,uuid)",
    "public.telegram_complete_reply(text,bigint,text,bytea,bigint,bigint,uuid,text,bigint)",
)
BROWSE_FUNCTIONS = tuple(f"public.telegram_browse_{name}(jsonb)"
                         for name in ("process", "reconcile", "claim", "complete"))
FUNCTIONS = LEGACY_FUNCTIONS + BROWSE_FUNCTIONS

FUNCTION_OIDS = ",".join(f"'{name}'::regprocedure" for name in FUNCTIONS)

ROLE_STATE_SQL = f"""
SELECT json_build_object(
 'login',r.rolcanlogin,'inherit',r.rolinherit,'super',r.rolsuper,
 'createdb',r.rolcreatedb,'createrole',r.rolcreaterole,
 'replication',r.rolreplication,'bypassrls',r.rolbypassrls,
 'memberships',(SELECT count(*) FROM pg_auth_members WHERE member=r.oid),
 'connect',has_database_privilege(r.rolname,current_database(),'CONNECT'),
 'databaseCreate',has_database_privilege(r.rolname,current_database(),'CREATE'),
 'schemaUsage',has_schema_privilege(r.rolname,'public','USAGE'),
 'schemaCreate',has_schema_privilege(r.rolname,'public','CREATE'),
 'tableAccess',(SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
    AND has_table_privilege(r.rolname,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')),
 'columnAccess',(SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
    WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
    AND has_column_privilege(r.rolname,c.oid,a.attnum,'SELECT,INSERT,UPDATE,REFERENCES')),
 'sequenceAccess',(SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relkind='S'
    AND CASE WHEN c.relkind='S' THEN has_sequence_privilege(r.rolname,c.oid,'USAGE,SELECT,UPDATE')
             ELSE false END),
 'allowedFunctions',(SELECT count(*) FROM pg_proc p WHERE p.oid IN ({FUNCTION_OIDS})
    AND has_function_privilege(r.rolname,p.oid,'EXECUTE')),
 'otherFunctions',(SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='public' AND p.oid NOT IN ({FUNCTION_OIDS})
    AND has_function_privilege(r.rolname,p.oid,'EXECUTE'))
)::text FROM pg_roles r WHERE r.rolname='{ROLE}'
"""

# PUBLIC is ACL grantee 0, not a pg_roles row accepted by has_*_privilege.
# Include PostgreSQL's implicit defaults when the object's ACL is NULL.
PUBLIC_STATE_SQL = f"""
SELECT json_build_object(
 'databaseCreate',(SELECT count(*) FROM pg_database d
    CROSS JOIN LATERAL aclexplode(coalesce(d.datacl,acldefault('d',d.datdba))) acl
    WHERE d.datname=current_database() AND acl.grantee=0 AND acl.privilege_type='CREATE'),
 'schemaCreate',(SELECT count(*) FROM pg_namespace n
    CROSS JOIN LATERAL aclexplode(coalesce(n.nspacl,acldefault('n',n.nspowner))) acl
    WHERE n.nspname='public' AND acl.grantee=0 AND acl.privilege_type='CREATE'),
 'tableAccess',(SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) acl
    WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f') AND acl.grantee=0
      AND acl.privilege_type IN ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER')),
 'columnAccess',(SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
    CROSS JOIN LATERAL aclexplode(a.attacl) acl
    WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f') AND acl.grantee=0
      AND acl.privilege_type IN ('SELECT','INSERT','UPDATE','REFERENCES')),
 'sequenceAccess',(SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('S',c.relowner))) acl
    WHERE n.nspname='public' AND c.relkind='S' AND acl.grantee=0
      AND acl.privilege_type IN ('USAGE','SELECT','UPDATE')),
 'otherFunctions',(SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl
    WHERE n.nspname='public' AND p.oid NOT IN ({FUNCTION_OIDS})
      AND acl.grantee=0 AND acl.privilege_type='EXECUTE')
)::text
"""


def call(rds, cluster, secret, sql):
    return rds.execute_statement(resourceArn=cluster, secretArn=secret,
                                 database=base.DATABASE, sql=sql)


def inspect_role(rds, cluster, admin):
    value = base.one_text(call(rds, cluster, admin, ROLE_STATE_SQL))
    return None if value is None else json.loads(value)


def inspect_public(rds, cluster, admin):
    value = base.one_text(call(rds, cluster, admin, PUBLIC_STATE_SQL))
    state = json.loads(value) if value is not None else None
    if not isinstance(state, dict) or set(state) != {
            "databaseCreate", "schemaCreate", "tableAccess", "columnAccess",
            "sequenceAccess", "otherFunctions"} or any(
            type(count) is not int or count != 0 for count in state.values()):
        raise RuntimeError("Inherited PUBLIC privileges differ from reviewed boundary")


def validate_role(state):
    validate_recoverable_role(state)
    if state["connect"] is not True or state["schemaUsage"] is not True \
            or state["allowedFunctions"] != len(FUNCTIONS):
        raise RuntimeError("Worker effective privileges differ from reviewed allowlist")


def validate_recoverable_role(state):
    if state is None:
        raise RuntimeError("Worker role is absent")
    expected = {"login": True, "inherit": False, "super": False, "createdb": False,
                "createrole": False, "replication": False, "bypassrls": False,
                "memberships": 0, "databaseCreate": False,
                "schemaCreate": False, "tableAccess": 0, "columnAccess": 0,
                "sequenceAccess": 0, "otherFunctions": 0}
    if any(state.get(key) != value for key, value in expected.items()) or \
            type(state.get("connect")) is not bool or type(state.get("schemaUsage")) is not bool or \
            type(state.get("allowedFunctions")) is not int or \
            not 0 <= state["allowedFunctions"] <= len(FUNCTIONS):
        raise RuntimeError("Worker effective privileges differ from reviewed allowlist")


def secret_metadata(client):
    try:
        metadata = client.describe_secret(SecretId=SECRET_NAME)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
            return None
        raise
    if metadata.get("DeletedDate") is not None:
        raise RuntimeError("Worker secret is pending deletion")
    return metadata


def preflight(sts, clusters, rds, account, cluster, admin, migrator):
    if not re.fullmatch(r"[0-9]{12}", account or ""):
        raise RuntimeError("Reviewed AWS account is missing")
    if sts.get_caller_identity().get("Account") != account:
        raise RuntimeError("AWS account differs from reviewed target")
    if not cluster.startswith(f"arn:aws:rds:{base.REGION}:{account}:cluster:"):
        raise RuntimeError("Reviewed cluster ARN differs")
    for credential in (admin, migrator):
        if not credential.startswith(f"arn:aws:secretsmanager:{base.REGION}:{account}:secret:"):
            raise RuntimeError("Reviewed credential ARN differs")
    found = clusters.describe_db_clusters(DBClusterIdentifier=cluster).get("DBClusters", [])
    if (len(found) != 1 or found[0].get("DBClusterArn") != cluster
            or found[0].get("Status") != "available"
            or found[0].get("HttpEndpointEnabled") is not True):
        raise RuntimeError("Reviewed cluster state differs")
    if base.one_text(call(rds, cluster, migrator, "SELECT current_user::text")) != base.MIGRATOR:
        raise RuntimeError("Migration owner credential differs")
    versions = base.one_text(call(rds, cluster, migrator,
        "SELECT count(*)::text FROM flyway_schema_history "
        "WHERE version IN ('34','35','36') AND success"))
    if versions != "3":
        raise RuntimeError("V34-V36 migration prerequisites are not verified")


def verify(rds, client, cluster, admin, worker_secret):
    validate_role(inspect_role(rds, cluster, admin))
    metadata = secret_metadata(client)
    if (metadata is None or metadata.get("ARN") != worker_secret
            or not worker_secret.startswith("arn:aws:secretsmanager:")):
        raise RuntimeError("Worker secret identity differs")
    if base.one_text(call(rds, cluster, worker_secret, "SELECT current_user::text")) != ROLE:
        raise RuntimeError("Worker credential does not resolve to reviewed role")


def prepare(sts, clusters, rds, client, account, cluster, admin, migrator,
            worker_secret=None, mode="prepare"):
    preflight(sts, clusters, rds, account, cluster, admin, migrator)
    if worker_secret is not None and not worker_secret.startswith(
            f"arn:aws:secretsmanager:{base.REGION}:{account}:secret:"):
        raise RuntimeError("Reviewed worker secret ARN differs")
    if mode == "stats":
        value = base.one_text(call(rds, cluster, migrator,
            "SELECT json_build_object('count',receipt_count,'oldestAt',oldest_at,"
            "'totalBytes',total_bytes)::text FROM public.telegram_receipt_stats()"))
        stats = json.loads(value)
        if (not isinstance(stats, dict) or type(stats.get("count")) is not int
                or type(stats.get("totalBytes")) is not int
                or stats["count"] < 0 or stats["totalBytes"] < 0):
            raise RuntimeError("Receipt statistics differ from reviewed shape")
        return f"RECEIPTS count={stats['count']} oldestAt={stats.get('oldestAt')} totalBytes={stats['totalBytes']}"
    inspect_public(rds, cluster, admin)
    state = inspect_role(rds, cluster, admin)
    metadata = secret_metadata(client)
    if mode == "upgrade":
        # Ordinary additive grants never enter password preparation or secret recovery.
        validate_recoverable_role(state)
        if not state["connect"] or not state["schemaUsage"]:
            raise RuntimeError("Existing worker connection privileges differ")
        if metadata is None or not worker_secret or metadata.get("ARN") != worker_secret:
            raise RuntimeError("Existing worker secret identity differs")
        if base.one_text(call(rds, cluster, worker_secret, "SELECT current_user::text")) != ROLE:
            raise RuntimeError("Worker credential does not resolve to reviewed role")
        versions = base.one_text(call(rds, cluster, migrator,
            "SELECT count(*)::text FROM flyway_schema_history WHERE version IN ('37','38','39','40') AND success"))
        if versions != "4":
            raise RuntimeError("V37-V40 migration prerequisites are not verified")
        for function in LEGACY_FUNCTIONS:
            present = base.one_text(call(rds, cluster, admin,
                f"SELECT has_function_privilege('{ROLE}','{function}','EXECUTE')::text"))
            if present not in ("true", "t"):
                raise RuntimeError("Existing connection function privileges differ")
        for function in BROWSE_FUNCTIONS:
            present = base.one_text(call(rds, cluster, admin,
                f"SELECT has_function_privilege('{ROLE}','{function}','EXECUTE')::text"))
            if present not in ("true", "false", "t", "f"):
                raise RuntimeError("Worker function privilege cannot be classified")
            if present in ("false", "f"):
                call(rds, cluster, migrator, f"GRANT EXECUTE ON FUNCTION {function} TO {ROLE}")
        verify(rds, client, cluster, admin, worker_secret)
        return "UPGRADED"
    if mode == "verify":
        if not worker_secret:
            raise RuntimeError("Worker secret ARN is required for verification")
        verify(rds, client, cluster, admin, worker_secret)
        return "VERIFIED"
    if metadata is not None:
        if state is None or not worker_secret or metadata.get("ARN") != worker_secret:
            raise RuntimeError("Existing worker secret requires explicit review")
        verify(rds, client, cluster, admin, worker_secret)
        return "REPLAY"
    if mode == "prepare" and state is not None:
        raise RuntimeError("Partial role bootstrap; use reviewed recover mode")
    if mode == "recover":
        validate_recoverable_role(state)
    elif mode != "prepare" or state is not None:
        raise RuntimeError("Unexpected worker preparation state")
    # Refuse password mutation if a second metadata read is uncertain or now present.
    if secret_metadata(client) is not None:
        raise RuntimeError("Worker secret appeared before password preparation")
    password = secrets.token_urlsafe(48)
    verifier = base.scram_verifier(password)
    if mode == "prepare":
        call(rds, cluster, admin,
             f"CREATE ROLE {ROLE} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE "
             f"NOREPLICATION PASSWORD '{verifier}'")
        call(rds, cluster, admin, f"GRANT CONNECT ON DATABASE {base.DATABASE} TO {ROLE}")
        call(rds, cluster, admin, f"GRANT USAGE ON SCHEMA public TO {ROLE}")
        for function in FUNCTIONS:
            call(rds, cluster, migrator, f"GRANT EXECUTE ON FUNCTION {function} TO {ROLE}")
    else:
        if not state["connect"]:
            call(rds, cluster, admin, f"GRANT CONNECT ON DATABASE {base.DATABASE} TO {ROLE}")
        if not state["schemaUsage"]:
            call(rds, cluster, admin, f"GRANT USAGE ON SCHEMA public TO {ROLE}")
        for function in FUNCTIONS:
            privilege_sql = ("SELECT has_function_privilege('" + ROLE + "','" + function +
                             "','EXECUTE')::text")
            present = base.one_text(call(rds, cluster, admin, privilege_sql))
            if present not in ("true", "false", "t", "f"):
                raise RuntimeError("Worker function privilege cannot be classified")
            if present in ("false", "f"):
                call(rds, cluster, migrator, f"GRANT EXECUTE ON FUNCTION {function} TO {ROLE}")
        validate_role(inspect_role(rds, cluster, admin))
        if secret_metadata(client) is not None:
            raise RuntimeError("Worker secret appeared before password change")
        call(rds, cluster, admin, f"ALTER ROLE {ROLE} PASSWORD '{verifier}'")
    validate_role(inspect_role(rds, cluster, admin))
    if secret_metadata(client) is not None:
        raise RuntimeError("Worker secret appeared during preparation")
    created = client.create_secret(Name=SECRET_NAME,
        SecretString=json.dumps({"username": ROLE, "password": password}),
        Description="Restricted Job Agent Telegram command worker")
    confirmed = secret_metadata(client)
    if not created.get("ARN") or confirmed is None or confirmed.get("ARN") != created["ARN"]:
        raise RuntimeError("Worker secret creation is uncertain; verify before retry")
    return "PREPARED"


def main(argv=None):
    mode = (argv if argv is not None else sys.argv[1:])
    if mode not in (["prepare"], ["verify"], ["recover"], ["stats"], ["upgrade"]):
        raise RuntimeError("Choose prepare, verify, recover, upgrade or stats")
    account = os.environ.get("TELEGRAM_EXPECTED_ACCOUNT_ID")
    cluster = os.environ.get("TELEGRAM_CLUSTER_ARN")
    admin = os.environ.get("TELEGRAM_ADMIN_SECRET_ARN")
    migrator = os.environ.get("TELEGRAM_MIGRATOR_SECRET_ARN")
    worker = os.environ.get("TELEGRAM_WORKER_SECRET_ARN")
    if not all((account, cluster, admin, migrator)):
        raise RuntimeError("Reviewed worker target and operator credentials are required")
    session = base.credential_session()
    result = prepare(session.client("sts"), session.client("rds"),
        session.client("rds-data"), session.client("secretsmanager"),
        account, cluster, admin, migrator, worker, mode[0])
    print(f"Worker preparation outcome: {result}; transport activation remains separate.")
    return 0


def entrypoint():
    try:
        return main()
    except Exception:
        print("Worker preparation stopped; inspect reviewed metadata before retry.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(entrypoint())
