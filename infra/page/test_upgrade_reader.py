"""Offline tests for the additive, resumable page grant upgrade."""

from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent))
import upgrade_reader as upgrade


def reader_state(columns):
    return {
        "login": True, "super": False, "createdb": False, "createrole": False,
        "replication": False, "bypassrls": False, "memberships": 0,
        "connect": True, "schemaUsage": True, "databaseCreate": False, "schemaCreate": False,
        "otherSelectedColumns": 0, "writeColumns": 0, "writeTables": 0,
        "tableSelectAcl": 0, "selectedColumns": sorted(columns),
    }


class UpgradeReaderTest(unittest.TestCase):
    def setUp(self):
        self.sts = Mock()
        self.sts.get_caller_identity.return_value = {"Account": "123456789012"}
        self.clusters = Mock()
        self.cluster = "arn:aws:rds:us-east-1:123456789012:cluster:synthetic"
        self.clusters.describe_db_clusters.return_value = {"DBClusters": [{
            "DBClusterArn": self.cluster, "Status": "available", "HttpEndpointEnabled": True}]}
        self.rds = Mock()
        self.rds.execute_statement.return_value = {"records": [[{"stringValue": "job_agent_migrator"}]]}
        self.secrets = Mock()
        self.secrets.describe_secret.return_value = {}
        self.migrator = "arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic"

    def run_upgrade(self, report_reader=None):
        upgrade.upgrade(self.sts, self.clusters, self.rds, self.secrets,
                        "123456789012", self.cluster, self.migrator, report_reader)

    def test_dates_upgrade_is_column_only_resumable_and_rejects_raw_access(self):
        secret="arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic-reader"
        self.secrets.describe_secret.return_value={"ARN":secret}
        before=(upgrade.reader.EXPECTED_COLUMNS-upgrade.reader.DATE_COLUMNS) | upgrade.FEEDBACK_READ_COLUMNS
        after=before | upgrade.reader.DATE_COLUMNS
        def execute(**kwargs):
            return {"records":[[{"stringValue":upgrade.reader.ROLE if kwargs["sql"]=="SELECT current_user::text" and kwargs["secretArn"]==secret else upgrade.reader.MIGRATOR}]]}
        self.rds.execute_statement.side_effect=execute
        for columns in (before,after):
            with patch.object(upgrade.reader,"inspect_role",side_effect=[reader_state(columns),reader_state(after)]):
                upgrade.upgrade(self.sts,self.clusters,self.rds,self.secrets,"123456789012",
                    self.cluster,self.migrator,dates_reader=secret)
        grants=[call.kwargs["sql"] for call in self.rds.execute_statement.call_args_list if call.kwargs["sql"].startswith("GRANT")]
        self.assertEqual(["GRANT SELECT (vacancy_id, facts) ON public.vacancy_date_facts TO job_agent_page_reader"]*2,grants)
        self.rds.execute_statement.reset_mock()
        for extra in ({"source_items.raw_payload"},{"source_observation_facts.facts"}):
            with patch.object(upgrade.reader,"inspect_role",return_value=reader_state(before | extra)):
                with self.assertRaises(RuntimeError):
                    upgrade.upgrade(self.sts,self.clusters,self.rds,self.secrets,"123456789012",self.cluster,self.migrator,dates_reader=secret)
            self.assertFalse(any(call.kwargs["sql"].startswith("GRANT") for call in self.rds.execute_statement.call_args_list))

    def test_complete_legacy_upgrade_order_and_repeats_probe_only_available_columns(self):
        import re
        import prepare_feedback as feedback
        baseline_names=("LEGACY_EXPECTED","EXPECTED_COLUMNS","OLD_COLUMNS","PHASE7_COLUMNS")
        baselines={name:frozenset(getattr(upgrade,name)) for name in baseline_names}
        for name in baseline_names:
            self.assertIsInstance(getattr(upgrade,name),frozenset)
        reader_secret="arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic-reader"
        writer_secret="arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic-writer"
        legacy_feedback={f"review_feedback.{c}" for c in feedback.LEGACY_READ_COLUMNS}
        reader_columns=set(upgrade.reader.EXPECTED_COLUMNS-upgrade.reader.DATE_COLUMNS-
                           upgrade.reader.ENRICHMENT_COLUMNS-upgrade.reader.COUNTRY_EVIDENCE_COLUMNS) | legacy_feedback
        writer_columns=set(feedback.LEGACY_EXPECTED_SELECT)
        writer_inserts={f"public.review_feedback.{c}" for c in feedback.LEGACY_WRITER_INSERT}
        probes=[]; grants=[]; writer_functions=set()
        def inspect_reader(*_args,**_kwargs):
            return reader_state(reader_columns)
        def inspect_writer(*_args,**_kwargs):
            return {**reader_state(writer_columns),"writeColumns":len(writer_inserts),
                "insertedColumns":sorted(writer_inserts),"forbiddenWriteColumns":0,
                "sequencePrivileges":["public.review_feedback_id_seq:USAGE"]}
        def execute(**kwargs):
            sql=kwargs["sql"]; secret=kwargs["secretArn"]
            if sql.startswith("GRANT"):
                if sql == feedback.REASON_FUNCTION_GRANT:
                    self.assertEqual(self.migrator, secret)
                    writer_functions.update(('public.review_reason_set(text,jsonb)',
                                             'public.review_reasons_valid(text,text,jsonb)'))
                    grants.append(sql)
                    return {"records":[]}
                match=re.fullmatch(r"GRANT (SELECT|INSERT) \(([^)]+)\) ON public\.(\w+) TO (\w+)",sql)
                self.assertIsNotNone(match,sql)
                privilege, columns, table, role=match.groups(); grants.append(sql)
                names={f"{table}.{column.strip()}" for column in columns.split(",")}
                if privilege=="INSERT":
                    self.assertEqual(feedback.ROLE,role)
                    writer_inserts.update("public."+name for name in names)
                elif role==upgrade.reader.ROLE:
                    reader_columns.update(names)
                else:
                    self.assertEqual(feedback.ROLE,role); writer_columns.update(names)
                return {"records":[]}
            actor=upgrade.reader.ROLE if secret==reader_secret else feedback.ROLE if secret==writer_secret else upgrade.reader.MIGRATOR
            if sql=="SELECT current_user::text":
                return {"records":[[{"stringValue":actor}]]}
            if "pg_get_userbyid(relowner)" in sql:
                return {"records":[[{"stringValue":upgrade.reader.MIGRATOR+(":45" if "flyway_schema_history" in sql else "")}]]}
            if secret in (reader_secret,writer_secret):
                available=reader_columns if secret==reader_secret else writer_columns
                if "vacancy_date_facts" in sql:
                    self.assertTrue(upgrade.reader.DATE_COLUMNS <= available)
                if secret==reader_secret and "feedback_context" in sql:
                    self.assertTrue(upgrade.FEEDBACK_READ_COLUMNS <= available)
                probes.append((secret,sql))
            return {"records":[]}
        self.rds.execute_statement.side_effect=execute
        self.secrets.describe_secret.side_effect=lambda SecretId:{"ARN":reader_secret if SecretId==upgrade.reader.SECRET_NAME else writer_secret}
        with patch.object(upgrade.reader,"inspect_role",side_effect=inspect_reader), \
                patch.object(feedback,"inspect_writer",side_effect=inspect_writer):
            for _ in range(2):
                for flag in ("enrichment_reader","country_reader","dates_reader"):
                    upgrade.upgrade(self.sts,self.clusters,self.rds,self.secrets,"123456789012",self.cluster,self.migrator,**{flag:reader_secret})
                feedback.upgrade_inputs(self.sts,self.clusters,self.rds,self.secrets,"123456789012",self.cluster,self.migrator,writer_secret,decisions=True)
                self.assertEqual(upgrade.reader.EXPECTED_COLUMNS | upgrade.FEEDBACK_READ_COLUMNS,reader_columns)
                self.assertEqual(feedback.EXPECTED_SELECT,writer_columns)
                self.assertEqual({f"public.review_feedback.{c}" for c in feedback.WRITER_INSERT},writer_inserts)
                self.assertEqual({'public.review_reason_set(text,jsonb)',
                                  'public.review_reasons_valid(text,text,jsonb)'},writer_functions)
                for name,original in baselines.items():
                    self.assertEqual(original,getattr(upgrade,name),name)
            self.assertTrue(any("FROM public.vacancy_evaluation_inputs" in sql for _,sql in probes))
            self.assertTrue(any("vacancy_date_facts" in sql for _,sql in probes))
            for forbidden in ('GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO job_agent_feedback_writer',
                              feedback.REASON_FUNCTION_GRANT.replace(feedback.ROLE, 'PUBLIC'),
                              feedback.REASON_FUNCTION_GRANT.replace('review_reason_set', 'unreviewed_function')):
                before=len(grants)
                with self.assertRaises(AssertionError):
                    execute(sql=forbidden,secretArn=self.migrator)
                self.assertEqual(before,len(grants))
            for extra in ("source_items.raw_payload","source_observation_facts.facts"):
                reader_columns.add(extra); before=len(grants)
                with self.assertRaises(RuntimeError):
                    upgrade.upgrade(self.sts,self.clusters,self.rds,self.secrets,"123456789012",self.cluster,self.migrator,dates_reader=reader_secret)
                self.assertEqual(before,len(grants)); reader_columns.remove(extra)
            writer_columns.add("source_items.raw_payload"); before=len(grants)
            with self.assertRaises(RuntimeError):
                feedback.upgrade_inputs(self.sts,self.clusters,self.rds,self.secrets,"123456789012",self.cluster,self.migrator,writer_secret,decisions=True)
            self.assertEqual(before,len(grants))
            # The decisions upgrade can safely establish the same reviewed date
            # projection first too; no cyclic prerequisite or credential rewrite.
            reader_columns.clear()
            reader_columns.update((upgrade.reader.EXPECTED_COLUMNS-upgrade.reader.DATE_COLUMNS) | legacy_feedback)
            writer_columns.clear(); writer_columns.update(feedback.LEGACY_EXPECTED_SELECT)
            writer_inserts.clear(); writer_inserts.update(f"public.review_feedback.{c}" for c in feedback.LEGACY_WRITER_INSERT)
            feedback.upgrade_inputs(self.sts,self.clusters,self.rds,self.secrets,"123456789012",self.cluster,self.migrator,writer_secret,decisions=True)
            upgrade.upgrade(self.sts,self.clusters,self.rds,self.secrets,"123456789012",self.cluster,self.migrator,dates_reader=reader_secret)
            self.assertEqual(upgrade.reader.EXPECTED_COLUMNS | upgrade.FEEDBACK_READ_COLUMNS,reader_columns)
            self.assertEqual(feedback.EXPECTED_SELECT,writer_columns)
        for name,original in baselines.items():
            self.assertEqual(original,getattr(upgrade,name),name)
        self.secrets.create_secret.assert_not_called()
        self.secrets.put_secret_value.assert_not_called()

    def test_enrichment_upgrade_is_narrow_idempotent_and_rejects_raw_payload_access(self):
        secret = "arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic-reader"
        self.secrets.describe_secret.return_value = {"ARN": secret}
        def response(**request):
            actor = "job_agent_page_reader" if request.get("secretArn") == secret else "job_agent_migrator"
            return {"records": [[{"stringValue": actor}]]}
        self.rds.execute_statement.side_effect = response
        expected = upgrade.reader.EXPECTED_COLUMNS | upgrade.FEEDBACK_READ_COLUMNS
        before = reader_state(expected - upgrade.reader.ENRICHMENT_COLUMNS)
        after = reader_state(expected)
        with patch.object(upgrade.reader, "inspect_role", side_effect=[before, after, after]):
            for _ in range(2):
                upgrade.upgrade(self.sts, self.clusters, self.rds, self.secrets,
                    "123456789012", self.cluster, self.migrator, enrichment_reader=secret)
        grants = [c.kwargs["sql"] for c in self.rds.execute_statement.call_args_list
                  if c.kwargs["sql"].startswith("GRANT")]
        self.assertEqual(len(upgrade.reader.ENRICHMENT_GRANTS), len(grants))
        self.assertTrue(all("linkedin_enrichment_" in sql for sql in grants))
        self.assertFalse(any("raw_payload" in sql or "UPDATE" in sql for sql in grants))
        partial = reader_state((expected - upgrade.reader.ENRICHMENT_COLUMNS) | {"linkedin_enrichment_work.vacancy_id"})
        with patch.object(upgrade.reader, "inspect_role", side_effect=[partial, after]):
            upgrade.upgrade(self.sts, self.clusters, self.rds, self.secrets,
                "123456789012", self.cluster, self.migrator, enrichment_reader=secret)
        with patch.object(upgrade.reader, "inspect_role", return_value=reader_state(expected | {"source_items.raw_payload"})):
            with self.assertRaisesRegex(RuntimeError, "unexpected SELECT"):
                upgrade.upgrade(self.sts, self.clusters, self.rds, self.secrets,
                    "123456789012", self.cluster, self.migrator, enrichment_reader=secret)

    def test_country_evidence_upgrade_is_one_column_and_preserves_read_only_boundary(self):
        secret = "arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic-reader"
        self.secrets.describe_secret.return_value = {"ARN": secret}
        self.rds.execute_statement.side_effect = lambda **request: {"records": [[{"stringValue":
            "job_agent_page_reader" if request.get("secretArn") == secret else "job_agent_migrator"}]]}
        expected = upgrade.reader.EXPECTED_COLUMNS | upgrade.FEEDBACK_READ_COLUMNS
        before = reader_state(expected - upgrade.reader.COUNTRY_EVIDENCE_COLUMNS)
        after = reader_state(expected)
        with patch.object(upgrade.reader, "inspect_role", side_effect=[before, after, after]):
            for _ in range(2):
                upgrade.upgrade(self.sts, self.clusters, self.rds, self.secrets,
                    "123456789012", self.cluster, self.migrator, country_reader=secret)
        grants = [c.kwargs["sql"] for c in self.rds.execute_statement.call_args_list if c.kwargs["sql"].startswith("GRANT")]
        self.assertEqual(["GRANT SELECT (country_evidence) ON public.vacancy_evaluations TO job_agent_page_reader"], grants)
        with patch.object(upgrade.reader, "inspect_role", return_value=reader_state(expected | {"source_items.raw_payload"})):
            with self.assertRaisesRegex(RuntimeError, "unexpected SELECT"):
                upgrade.upgrade(self.sts, self.clusters, self.rds, self.secrets,
                    "123456789012", self.cluster, self.migrator, country_reader=secret)

    def test_partial_state_gets_only_additive_grants_and_can_replay(self):
        old = {"connect": True, "schemaUsage": True,
               "selectedColumns": list(upgrade.OLD_COLUMNS)}
        complete = {**old, "selectedColumns": list(upgrade.EXPECTED_COLUMNS)}
        with patch.object(upgrade.reader, "inspect_role", side_effect=[old, complete, complete]), \
             patch.object(upgrade.reader, "validate_role"):
            self.run_upgrade()
            self.run_upgrade()
        self.assertEqual(len(upgrade.ADDITIONAL_GRANTS) + 2, self.rds.execute_statement.call_count)
        for call in self.rds.execute_statement.call_args_list[1:-1]:
            self.assertEqual(self.migrator, call.kwargs["secretArn"])
            self.assertTrue(call.kwargs["sql"].startswith("GRANT SELECT"))

    def test_source_report_grants_only_approved_columns_and_probes_existing_reader(self):
        secret = "arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic-reader"
        self.secrets.describe_secret.return_value = {"ARN": secret}
        columns = (upgrade.reader.EXPECTED_COLUMNS - upgrade.reader.EVALUATION_INPUT_COLUMNS) | upgrade.FEEDBACK_READ_COLUMNS
        before = reader_state(columns - upgrade.reader.SOURCE_REPORT_COLUMNS)
        after = reader_state(columns)
        with patch.object(upgrade.reader, "inspect_role", side_effect=[before, after, after]), \
             patch.object(upgrade, "verify_source_report") as probe:
            for _ in range(2):
                self.run_upgrade(secret)
        self.assertEqual([
            "GRANT SELECT (created_at) ON public.source_items TO job_agent_page_reader",
            "GRANT SELECT (source_item_id, policy_version, decision) ON public.vacancy_candidate_assessments TO job_agent_page_reader",
            "GRANT SELECT (location) ON public.vacancies TO job_agent_page_reader",
            "GRANT SELECT (employer_name) ON public.verified_source_registry TO job_agent_page_reader",
        ], [call.kwargs["sql"] for call in self.rds.execute_statement.call_args_list[1:-1]])
        probe.assert_called_with(self.rds, self.cluster, secret)
        self.assertEqual(2, probe.call_count)

    def test_source_report_preflight_rejects_unapproved_feedback_privileges(self):
        secret = "arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic-reader"
        self.secrets.describe_secret.return_value = {"ARN": secret}
        columns = (upgrade.reader.EXPECTED_COLUMNS - upgrade.reader.EVALUATION_INPUT_COLUMNS) | upgrade.FEEDBACK_READ_COLUMNS
        cases = {
            "extra column": (reader_state(columns | {"review_feedback.request_id"}), "unexpected SELECT"),
            "partial projection": (reader_state(columns - {"review_feedback.recorded_at"}), "reviewed baseline"),
            "write access": ({**reader_state(columns), "writeColumns": 1}, "unexpected privileges"),
        }
        for label, (state, error) in cases.items():
            with self.subTest(label=label):
                self.rds.execute_statement.reset_mock()
                with patch.object(upgrade.reader, "inspect_role", return_value=state), \
                     patch.object(upgrade, "verify_source_report") as probe:
                    with self.assertRaisesRegex(RuntimeError, error):
                        self.run_upgrade(secret)
                self.assertEqual(1, self.rds.execute_statement.call_count)
                probe.assert_not_called()

    def test_evaluation_input_upgrade_is_column_only_and_keeps_feedback_projection(self):
        secret = "arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic-reader"
        self.secrets.describe_secret.return_value = {"ARN": secret}
        columns = upgrade.reader.EXPECTED_COLUMNS | upgrade.FEEDBACK_READ_COLUMNS
        before = reader_state(columns - upgrade.reader.EVALUATION_INPUT_COLUMNS)
        after = reader_state(columns)
        self.rds.execute_statement.side_effect = lambda **kwargs: {"records": [[{"stringValue":
            "job_agent_migrator" if kwargs["secretArn"] == self.migrator else upgrade.reader.ROLE}]]}
        with patch.object(upgrade.reader, "inspect_role", side_effect=[before, after, after]):
            for _ in range(2):
                upgrade.upgrade(self.sts, self.clusters, self.rds, self.secrets, "123456789012",
                                self.cluster, self.migrator, input_reader=secret)
        grants = [c.kwargs["sql"] for c in self.rds.execute_statement.call_args_list
                  if c.kwargs["sql"].startswith("GRANT")]
        self.assertEqual(1, len(grants))
        self.assertIn("ON public.vacancy_evaluation_inputs TO job_agent_page_reader", grants[0])
        self.assertNotIn("raw_payload", grants[0])
        self.assertNotIn("review_feedback", grants[0])
        self.assertNotIn("UPDATE", grants[0])

    def test_unexpected_privilege_state_stops_before_grants(self):
        invalid = {"connect": True, "schemaUsage": True,
                   "selectedColumns": list(upgrade.OLD_COLUMNS | {"source_items.raw_payload"})}
        with patch.object(upgrade.reader, "inspect_role", return_value=invalid), \
             patch.object(upgrade.reader, "validate_role"):
            with self.assertRaises(RuntimeError):
                self.run_upgrade()
        self.assertEqual(1, self.rds.execute_statement.call_count)  # Identity check only.

    def test_account_failure_stops_before_database_access(self):
        self.sts.get_caller_identity.return_value = {"Account": "000000000000"}
        with self.assertRaises(RuntimeError):
            self.run_upgrade()
        self.rds.execute_statement.assert_not_called()


if __name__ == "__main__":
    unittest.main()
