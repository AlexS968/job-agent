"""Reviewed owner bootstrap and narrow account-lookup grants; no raw credential reads."""

import os
import re
import sys

REGION = "us-east-1"
FUNCTION = "public.account_actor_for_cognito(text,text,text,text)"
ROLES = ("job_agent_page_reader", "job_agent_feedback_writer")


def value(result):
    records = result.get("records", [])
    return records[0][0].get("stringValue") if len(records) == 1 and records[0] else None


def call(rds, cluster, secret, sql, parameters=()):
    return rds.execute_statement(resourceArn=cluster, secretArn=secret, database="job_agent",
                                 sql=sql, parameters=list(parameters))


def param(name, value):
    return {"name": name, "value": {"stringValue": value}}


def preflight(sts, clusters, cognito, rds, account, cluster, migrator, reader, writer,
              issuer, subject, user_pool):
    if not account or not account.isdecimal() or len(account) != 12:
        raise RuntimeError("Expected AWS account ID is missing")
    if sts.get_caller_identity().get("Account") != account:
        raise RuntimeError("AWS account differs from reviewed target")
    if not cluster.startswith(f"arn:aws:rds:{REGION}:{account}:cluster:"):
        raise RuntimeError("Cluster differs from reviewed target")
    described = clusters.describe_db_clusters(DBClusterIdentifier=cluster).get("DBClusters", [])
    if len(described) != 1 or described[0].get("DBClusterArn") != cluster or not described[0].get("HttpEndpointEnabled"):
        raise RuntimeError("Reviewed cluster ARN or Data API state differs")
    for secret in (migrator, reader, writer):
        if not secret.startswith(f"arn:aws:secretsmanager:{REGION}:{account}:secret:"):
            raise RuntimeError("Database credential ARN differs from reviewed target")
    latest = value(call(rds, cluster, migrator, "SELECT max(version::int)::text FROM flyway_schema_history WHERE success"))
    if latest is None or int(latest) < 34:
        raise RuntimeError("V34 must be applied before owner bootstrap")
    installed = value(call(rds, cluster, migrator,
                           "SELECT count(*)::text FROM flyway_schema_history WHERE version = '34' AND success"))
    if installed != "1":
        raise RuntimeError("V34 migration history is not verified")
    if (issuer != f"https://cognito-idp.{REGION}.amazonaws.com/{user_pool}"
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", subject or "")):
        raise RuntimeError("Cognito issuer and pool differ from reviewed identity")
    users = cognito.list_users(UserPoolId=user_pool, Filter=f'sub = "{subject}"', Limit=2).get("Users", [])
    if (len(users) != 1 or not users[0].get("Enabled")
            or {a.get("Name"): a.get("Value") for a in users[0].get("Attributes", [])}.get("sub") != subject):
        raise RuntimeError("Cognito did not independently verify the owner subject")
    groups = cognito.admin_list_groups_for_user(UserPoolId=user_pool, Username=users[0]["Username"])
    if "job-agent-owner" not in {g.get("GroupName") for g in groups.get("Groups", [])}:
        raise RuntimeError("Verified Cognito user lacks the owner group")
    mismatches = value(call(rds, cluster, migrator,
        "SELECT count(DISTINCT owner_subject) FILTER (WHERE owner_subject <> :subject)::text "
        "FROM review_feedback WHERE context_version='review-v1'", (param("subject", subject),)))
    if mismatches != "0":
        raise RuntimeError("Stored owner feedback differs from verified Cognito subject")


def verify(rds, cluster, reader, writer, issuer, subject):
    lookup = "SELECT feedback_namespace FROM public.account_actor_for_cognito(:issuer,:subject,:profile,:capability)"
    for secret in (reader, writer):
        for profile in ("alex-de", "alex-at"):
            for capability in ("BROWSE", "DECIDE"):
                result = call(rds, cluster, secret, lookup,
                              (param("issuer", issuer), param("subject", subject),
                               param("profile", profile), param("capability", capability)))
                if value(result) != subject:
                    raise RuntimeError("Owner account or grants are unavailable to a runtime role")


def prepare(sts, clusters, cognito, rds, account, cluster, migrator, reader, writer,
            issuer, subject, user_pool):
    preflight(sts, clusters, cognito, rds, account, cluster, migrator, reader, writer,
              issuer, subject, user_pool)
    call(rds, cluster, migrator,
         "SELECT public.bootstrap_owner_account(:issuer,:subject)::text",
         (param("issuer", issuer), param("subject", subject)))
    for role in ROLES:
        call(rds, cluster, migrator, f"GRANT EXECUTE ON FUNCTION {FUNCTION} TO {role}")
    verify(rds, cluster, reader, writer, issuer, subject)


def main():
    import prepare_reader as reader_bootstrap

    mode = sys.argv[1:] if len(sys.argv) > 1 else []
    if mode != ["prepare"] and mode != ["verify"]:
        raise RuntimeError("Choose prepare or verify")
    required = ("PAGE_EXPECTED_ACCOUNT_ID", "PAGE_CLUSTER_ARN", "PAGE_MIGRATOR_SECRET_ARN",
                "PAGE_READER_SECRET_ARN", "PAGE_FEEDBACK_WRITER_SECRET_ARN", "PAGE_OWNER_ISSUER",
                "PAGE_OWNER_SUB", "PAGE_OWNER_USER_POOL_ID")
    values = [os.environ.get(key) for key in required]
    if not all(values):
        raise RuntimeError("Reviewed account, cluster, role ARNs and verified owner identity are required")
    session = reader_bootstrap.credential_session()
    sts, clusters, cognito, rds = (session.client(name) for name in
                                   ("sts", "rds", "cognito-idp", "rds-data"))
    account, cluster, migrator, reader, writer, issuer, subject, user_pool = values
    if mode == ["prepare"]:
        prepare(sts, clusters, cognito, rds, account, cluster, migrator, reader, writer,
                issuer, subject, user_pool)
    else:
        preflight(sts, clusters, cognito, rds, account, cluster, migrator, reader, writer,
                  issuer, subject, user_pool)
        verify(rds, cluster, reader, writer, issuer, subject)
    print("Owner account and narrow runtime grants verified; runtime activation remains separate.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("Account preparation stopped; inspect reviewed metadata before retrying.", file=sys.stderr)
        raise SystemExit(1)
