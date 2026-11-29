"""Apply a reviewed column-only upgrade to the existing page reader."""

import json
import os
from pathlib import Path
import runpy
import sys

from prepare_feedback import READ_COLUMNS, LEGACY_READ_COLUMNS, DECISION_READ_COLUMNS
import prepare_reader as reader

LEGACY_EXPECTED = frozenset(reader.EXPECTED_COLUMNS - reader.COUNTRY_EVIDENCE_COLUMNS - reader.DATE_COLUMNS)

PHASE7_COLUMNS = frozenset({f"gmail_alert_cards.{column}"
                  for column in reader.TABLE_COLUMNS["gmail_alert_cards"]} | {"source_items.fetched_at"})
EXPECTED_COLUMNS = frozenset(LEGACY_EXPECTED - PHASE7_COLUMNS - reader.SOURCE_REPORT_COLUMNS - reader.EVALUATION_INPUT_COLUMNS - reader.ENRICHMENT_COLUMNS)

LEGACY_REGISTRY_COLUMNS = tuple(column for column in reader.TABLE_COLUMNS["verified_source_registry"]
                                if column not in reader.SOURCE_REPORT_GRANTS["verified_source_registry"])
OLD_COLUMNS = frozenset(EXPECTED_COLUMNS - {
    "source_items.source_namespace", "source_items.listing_id",
    "vacancy_evaluations.country_evidence_policy", "vacancy_evaluations.country_eligibility",
    *(f"verified_source_registry.{column}" for column in LEGACY_REGISTRY_COLUMNS),
})
ADDITIONAL_GRANTS = (
    f"GRANT SELECT (source_namespace, listing_id) ON public.source_items TO {reader.ROLE}",
    f"GRANT SELECT (country_evidence_policy, country_eligibility) "
    f"ON public.vacancy_evaluations TO {reader.ROLE}",
    f"GRANT SELECT ({', '.join(LEGACY_REGISTRY_COLUMNS)}) "
    f"ON public.verified_source_registry TO {reader.ROLE}",
)


REPORT_GRANTS = tuple(f"GRANT SELECT ({', '.join(columns)}) ON public.{table} TO {reader.ROLE}"
                      for table, columns in reader.SOURCE_REPORT_GRANTS.items())
FEEDBACK_READ_COLUMNS = frozenset(f"review_feedback.{column}" for column in READ_COLUMNS)


def upgrade(sts, clusters, rds, secrets, account, cluster, migrator, report_reader=None, input_reader=None, enrichment_reader=None, country_reader=None, dates_reader=None):
    if not account or sts.get_caller_identity().get("Account") != account:
        raise RuntimeError("Unexpected account")
    if not cluster.startswith(f"arn:aws:rds:{reader.REGION}:{account}:cluster:"):
        raise RuntimeError("Unexpected cluster")
    if not migrator.startswith(f"arn:aws:secretsmanager:{reader.REGION}:{account}:secret:"):
        raise RuntimeError("Unexpected migrator secret")
    found = clusters.describe_db_clusters(DBClusterIdentifier=cluster).get("DBClusters", [])
    if (len(found) != 1 or found[0].get("DBClusterArn") != cluster
            or found[0].get("Status") != "available" or found[0].get("HttpEndpointEnabled") is not True):
        raise RuntimeError("Unexpected cluster state")
    metadata = secrets.describe_secret(SecretId=reader.SECRET_NAME)
    if metadata.get("DeletedDate") is not None:
        raise RuntimeError("Reader secret is unavailable")
    if report_reader and (metadata.get("ARN") != report_reader
                          or not report_reader.startswith(f"arn:aws:secretsmanager:{reader.REGION}:{account}:secret:")):
        raise RuntimeError("Unexpected report reader secret")
    actor = reader.one_text(rds.execute_statement(resourceArn=cluster, secretArn=migrator,
                                                   database=reader.DATABASE, sql="SELECT current_user::text"))
    if actor != reader.MIGRATOR:
        raise RuntimeError("Grant actor is not the table-owning migrator")
    state = reader.inspect_role(rds, cluster, migrator)
    approved_feedback = FEEDBACK_READ_COLUMNS if report_reader or input_reader or enrichment_reader or country_reader or dates_reader else frozenset()
    reader.validate_role(state, additional_select_columns=approved_feedback)
    if state is None or not state["connect"] or not state["schemaUsage"]:
        raise RuntimeError("Reader bootstrap is incomplete")
    columns = set(state["selectedColumns"])
    if dates_reader:
        if metadata.get("ARN") != dates_reader or not dates_reader.startswith(
                f"arn:aws:secretsmanager:{reader.REGION}:{account}:secret:"):
            raise RuntimeError("Unexpected date reader secret")
        baseline = reader.EXPECTED_COLUMNS - reader.DATE_COLUMNS
        feedback = columns & FEEDBACK_READ_COLUMNS
        legacy_feedback = frozenset(f"review_feedback.{column}" for column in LEGACY_READ_COLUMNS)
        if feedback not in (frozenset(), legacy_feedback, FEEDBACK_READ_COLUMNS):
            raise RuntimeError("Reader feedback projection differs from reviewed baseline")
        baseline |= feedback
        if not baseline <= columns <= baseline | reader.DATE_COLUMNS:
            raise RuntimeError("Reader grants differ from reviewed date baseline")
        owner = reader.one_text(rds.execute_statement(resourceArn=cluster,secretArn=migrator,database=reader.DATABASE,
            sql="SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid='public.vacancy_date_facts'::regclass"))
        if owner != reader.MIGRATOR:
            raise RuntimeError("Date view is not owned by the trusted migrator")
        for table, projection in reader.DATE_GRANTS.items():
            rds.execute_statement(resourceArn=cluster,secretArn=migrator,database=reader.DATABASE,
                sql=f"GRANT SELECT ({', '.join(projection)}) ON public.{table} TO {reader.ROLE}")
        after = reader.inspect_role(rds,cluster,migrator)
        reader.validate_role(after,additional_select_columns=approved_feedback)
        if set(after["selectedColumns"]) != baseline | reader.DATE_COLUMNS:
            raise RuntimeError("Date reader grant is incomplete")
        if reader.one_text(rds.execute_statement(resourceArn=cluster,secretArn=dates_reader,database=reader.DATABASE,
                sql="SELECT current_user::text")) != reader.ROLE:
            raise RuntimeError("Date probe did not use existing page reader")
        rds.execute_statement(resourceArn=cluster,secretArn=dates_reader,database=reader.DATABASE,
            sql="SELECT vacancy_id,facts FROM public.vacancy_date_facts LIMIT 1")
        return
    if columns & reader.DATE_COLUMNS:
        if not reader.DATE_COLUMNS <= columns:
            raise RuntimeError("Partial date projection requires the date upgrade")
    previous = LEGACY_EXPECTED - reader.EVALUATION_INPUT_COLUMNS - reader.ENRICHMENT_COLUMNS
    baseline = (previous - reader.SOURCE_REPORT_COLUMNS) if report_reader else OLD_COLUMNS
    expected = previous if report_reader else EXPECTED_COLUMNS
    if input_reader:
        if (metadata.get("ARN") != input_reader or not input_reader.startswith(
                f"arn:aws:secretsmanager:{reader.REGION}:{account}:secret:")):
            raise RuntimeError("Unexpected evaluation input reader secret")
        baseline = previous
        expected = LEGACY_EXPECTED - reader.ENRICHMENT_COLUMNS
    if not input_reader and columns & reader.EVALUATION_INPUT_COLUMNS:
        if not reader.EVALUATION_INPUT_COLUMNS <= columns:
            raise RuntimeError("Reader grants differ from reviewed baseline")
        baseline = baseline | reader.EVALUATION_INPUT_COLUMNS
        expected = expected | reader.EVALUATION_INPUT_COLUMNS
    if enrichment_reader:
        owner = reader.one_text(rds.execute_statement(resourceArn=cluster, secretArn=migrator,
            database=reader.DATABASE, sql="SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid='public.linkedin_enrichment_owner_status'::regclass"))
        if owner != reader.MIGRATOR:
            raise RuntimeError("Enrichment status view is not owned by the trusted migrator")
        if metadata.get("ARN") != enrichment_reader or not enrichment_reader.startswith(
                f"arn:aws:secretsmanager:{reader.REGION}:{account}:secret:"):
            raise RuntimeError("Unexpected enrichment reader secret")
        baseline = LEGACY_EXPECTED - reader.ENRICHMENT_COLUMNS
        expected = LEGACY_EXPECTED
    if not enrichment_reader and columns & reader.ENRICHMENT_COLUMNS:
        if not reader.ENRICHMENT_COLUMNS <= columns:
            raise RuntimeError("Incomplete enrichment reader projection")
        baseline |= reader.ENRICHMENT_COLUMNS
        expected |= reader.ENRICHMENT_COLUMNS
    if country_reader:
        if metadata.get("ARN") != country_reader or not country_reader.startswith(
                f"arn:aws:secretsmanager:{reader.REGION}:{account}:secret:"):
            raise RuntimeError("Unexpected country-evidence reader secret")
        baseline = LEGACY_EXPECTED
        if not columns & reader.ENRICHMENT_COLUMNS:
            baseline -= reader.ENRICHMENT_COLUMNS
        expected = baseline | reader.COUNTRY_EVIDENCE_COLUMNS
    elif columns & reader.COUNTRY_EVIDENCE_COLUMNS:
        baseline |= reader.COUNTRY_EVIDENCE_COLUMNS
        expected |= reader.COUNTRY_EVIDENCE_COLUMNS
    if columns & approved_feedback:
        present_feedback = columns & approved_feedback
        legacy_feedback = {f"review_feedback.{column}" for column in LEGACY_READ_COLUMNS}
        if present_feedback not in (legacy_feedback, approved_feedback):
            raise RuntimeError("Reader feedback projection differs from reviewed baseline")
        baseline |= present_feedback
        expected |= present_feedback
    if columns & reader.DATE_COLUMNS:
        baseline |= reader.DATE_COLUMNS
        expected |= reader.DATE_COLUMNS
    if not baseline <= columns <= expected:
        raise RuntimeError("Reader grants differ from reviewed baseline")
    if columns != expected:
        grants = tuple(f"GRANT SELECT ({', '.join(columns)}) ON public.{table} TO {reader.ROLE}"
                       for table, columns in reader.COUNTRY_EVIDENCE_GRANTS.items()) if country_reader else tuple(
                       f"GRANT SELECT ({', '.join(columns)}) ON public.{table} TO {reader.ROLE}"
                       for table, columns in reader.ENRICHMENT_GRANTS.items()) if enrichment_reader else tuple(
                       f"GRANT SELECT ({', '.join(columns)}) ON public.{table} TO {reader.ROLE}"
                       for table, columns in reader.EVALUATION_INPUT_GRANTS.items()) if input_reader else (
                           REPORT_GRANTS if report_reader else ADDITIONAL_GRANTS)
        for statement in grants:
            rds.execute_statement(resourceArn=cluster, secretArn=migrator,
                                  database=reader.DATABASE, sql=statement)
        updated = reader.inspect_role(rds, cluster, migrator)
        reader.validate_role(updated, additional_select_columns=approved_feedback)
        if updated is None or set(updated["selectedColumns"]) != expected:
            raise RuntimeError("Reader grant upgrade is incomplete")
    if report_reader:
        verify_source_report(rds, cluster, report_reader)
    if input_reader or enrichment_reader or country_reader:
        input_reader = input_reader or enrichment_reader or country_reader
        handler = runpy.run_path(str(Path(__file__).parent / "lambda" / "handler.py"))
        actor = reader.one_text(rds.execute_statement(resourceArn=cluster, secretArn=input_reader,
                    database=reader.DATABASE, sql="SELECT current_user::text"))
        if actor != reader.ROLE:
            raise RuntimeError("Evaluation input read did not use the existing reader")
        if country_reader and not reader.ENRICHMENT_COLUMNS <= expected:
            rds.execute_statement(resourceArn=cluster, secretArn=input_reader, database=reader.DATABASE,
                sql="SELECT country_evidence FROM public.vacancy_evaluations LIMIT 0")
            return
        # Probe only columns available at this stage. The new context/page SQL
        # requires dates and decision grants, supplied by the subsequent upgrades.
        decision_projection = {f"review_feedback.{c}" for c in DECISION_READ_COLUMNS} <= expected
        if not reader.DATE_COLUMNS <= expected:
            probe_sql = "SELECT vacancy_id,source_item_id,input_fingerprint,expires_at FROM public.vacancy_evaluation_inputs WHERE CAST(:profile AS text) IN ('alex-de','alex-at') LIMIT 1"
            probe_keys = {"profile"}
        elif decision_projection:
            probe_sql = handler["SQL"]
            probe_keys = {"profile", "source", "status", "limit", "offset", "owner", "legacy_owner"}
        else:
            probe_sql = "SELECT context_hash FROM (" + handler["review_context_sql"]("NULL") + ") ctx"
            probe_keys = {"profile", "owner"}
        for profile in ("alex-de", "alex-at"):
            rds.execute_statement(resourceArn=cluster, secretArn=input_reader, database=reader.DATABASE,
                sql=probe_sql, parameters=[handler["parameter"](name, value) for name, value in
                {"profile": profile, "source": "ALL", "status": "ALL", "limit": 1, "offset": 0,
                 "owner": "permission-probe", "legacy_owner": ""}.items() if name in probe_keys])


def verify_source_report(rds, cluster, secret):
    connection = {"resourceArn": cluster, "secretArn": secret, "database": reader.DATABASE}
    actor = reader.one_text(rds.execute_statement(**connection, sql="SELECT current_user::text"))
    if actor != reader.ROLE:
        raise RuntimeError("Source report did not authenticate as the existing page reader")
    handler = runpy.run_path(str(Path(__file__).parent / "lambda" / "handler.py"))
    for days in (7, 30):
        params = {"days": days, "geography": "ALL",
                  "cohort_limit": handler["MAX_REPORT_OBSERVATIONS"], "employer_limit": handler["MAX_REPORT_EMPLOYERS"]}
        result = rds.execute_statement(**connection, sql=handler["SOURCE_REPORT_SQL"], parameters=[
            handler["parameter"](name, value) for name, value in params.items()])
        report = json.loads(reader.one_text(result))
        if report["cohortExceeded"]:
            raise RuntimeError("Source report exceeds the bounded cohort")


def main():
    if sys.argv[1:] not in ([], ["--source-report"], ["--evaluation-inputs"], ["--enrichment"], ["--country-evidence"], ["--dates"]):
        print("Expected no arguments, --source-report, --evaluation-inputs or --enrichment / --country-evidence / --dates.", file=sys.stderr)
        return 2
    report_reader = os.environ.get("PAGE_READER_SECRET_ARN") if sys.argv[1:] == ["--source-report"] else None
    input_reader = os.environ.get("PAGE_READER_SECRET_ARN") if sys.argv[1:] == ["--evaluation-inputs"] else None
    enrichment_reader = os.environ.get("PAGE_READER_SECRET_ARN") if sys.argv[1:] == ["--enrichment"] else None
    if sys.argv[1:] and not (report_reader or input_reader or enrichment_reader or os.environ.get("PAGE_READER_SECRET_ARN")):
        print("Set PAGE_READER_SECRET_ARN to the reviewed existing reader secret ARN.", file=sys.stderr)
        return 2
    dates_reader = os.environ.get("PAGE_READER_SECRET_ARN") if sys.argv[1:] == ["--dates"] else None
    country_reader = os.environ.get("PAGE_READER_SECRET_ARN") if sys.argv[1:] == ["--country-evidence"] else None
    account = os.environ.get("PAGE_EXPECTED_ACCOUNT_ID")
    cluster = os.environ.get("PAGE_CLUSTER_ARN")
    migrator = os.environ.get("PAGE_MIGRATOR_SECRET_ARN")
    if not all((account, cluster, migrator)):
        print("Set the reviewed account, cluster and migrator secret ARNs in the environment.", file=sys.stderr)
        return 2
    try:
        session = reader.credential_session()
        upgrade(session.client("sts"), session.client("rds"), session.client("rds-data"),
                session.client("secretsmanager"), account, cluster, migrator, report_reader, input_reader, enrichment_reader, country_reader, dates_reader)
    except KeyboardInterrupt:
        print("Interrupted; inspect reader grants before retry.", file=sys.stderr)
        return 130
    except Exception:
        print("Reader grant upgrade stopped; inspect role metadata before retry.", file=sys.stderr)
        return 1
    print("Shared dates verified as the existing read-only page reader." if dates_reader else
          "Country evidence verified as existing read-only page reader." if country_reader else
          "Enrichment projection verified as page reader; no raw-payload or write grants added." if enrichment_reader else
          "Evaluation inputs verified as page reader for both profiles." if input_reader else
          "Source Report verified as page reader for both periods." if report_reader
          else "Phase 6A.2 reader columns verified; no credentials changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
