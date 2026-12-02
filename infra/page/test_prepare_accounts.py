"""Offline ordering and fail-closed checks for owner account preparation."""

import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

import prepare_accounts as accounts


class AccountPreparationTest(unittest.TestCase):
    def setUp(self):
        self.account = "123456789012"
        self.cluster = f"arn:aws:rds:us-east-1:{self.account}:cluster:synthetic"
        self.secret = f"arn:aws:secretsmanager:us-east-1:{self.account}:secret:synthetic"
        self.issuer = "https://cognito-idp.us-east-1.amazonaws.com/synthetic"
        self.subject = "synthetic-owner"
        self.sts = Mock()
        self.sts.get_caller_identity.return_value = {"Account": self.account}
        self.clusters = Mock()
        self.clusters.describe_db_clusters.return_value = {"DBClusters": [{
            "DBClusterArn": self.cluster, "HttpEndpointEnabled": True}]}
        self.cognito = Mock()
        self.cognito.list_users.return_value = {"Users": [{"Username": "synthetic-user", "Enabled": True,
            "Attributes": [{"Name": "sub", "Value": self.subject}]}]}
        self.cognito.admin_list_groups_for_user.return_value = {"Groups": [{"GroupName": "job-agent-owner"}]}
        self.rds = Mock()
        self.statements = []

        def execute(**kwargs):
            self.statements.append(kwargs["sql"])
            sql = kwargs["sql"]
            if "max(version" in sql:
                result = "34"
            elif "count(*)::text FROM flyway_schema_history" in sql:
                result = "1"
            elif "account_actor_for_cognito" in sql and sql.startswith("SELECT"):
                result = self.subject
            elif "count(DISTINCT owner_subject)" in sql:
                result = "0"
            else:
                result = None
            return {"records": [[{"stringValue": result}]]} if result is not None else {"records": []}

        self.rds.execute_statement.side_effect = execute

    def prepare(self):
        accounts.prepare(self.sts, self.clusters, self.cognito, self.rds, self.account,
                         self.cluster, self.secret, self.secret, self.secret,
                         self.issuer, self.subject, "synthetic")

    def test_migration_then_bootstrap_then_grants_then_runtime_verification(self):
        self.prepare()
        self.assertIn("flyway_schema_history", self.statements[0])
        self.assertIn("bootstrap_owner_account", self.statements[3])
        self.assertTrue(all(sql.startswith("GRANT EXECUTE") for sql in self.statements[4:6]))
        self.assertEqual(8, sum(sql.startswith("SELECT feedback_namespace") for sql in self.statements))

    def test_wrong_account_or_missing_migration_stops_before_bootstrap(self):
        self.sts.get_caller_identity.return_value = {"Account": "000000000000"}
        with self.assertRaisesRegex(RuntimeError, "AWS account differs"):
            self.prepare()
        self.assertEqual([], self.statements)
        self.sts.get_caller_identity.return_value = {"Account": self.account}
        self.rds.execute_statement.side_effect = lambda **_kwargs: {
            "records": [[{"stringValue": "33"}]]}
        with self.assertRaisesRegex(RuntimeError, "V34 must be applied"):
            self.prepare()

    def test_verification_failure_never_claims_activation(self):
        original = self.rds.execute_statement.side_effect
        def wrong_lookup(**kwargs):
            if kwargs["sql"].startswith("SELECT feedback_namespace"):
                return {"records": [[{"stringValue": "wrong-owner"}]]}
            return original(**kwargs)
        self.rds.execute_statement.side_effect = wrong_lookup
        with self.assertRaisesRegex(RuntimeError, "Owner account or grants"):
            self.prepare()

    def test_cluster_and_independent_identity_must_match_before_bootstrap(self):
        self.clusters.describe_db_clusters.return_value = {"DBClusters": [{"DBClusterArn": "other"}]}
        with self.assertRaisesRegex(RuntimeError, "Reviewed cluster ARN"):
            self.prepare()
        self.assertFalse(any("bootstrap_owner_account" in sql for sql in self.statements))
        self.clusters.describe_db_clusters.return_value = {"DBClusters": [{
            "DBClusterArn": self.cluster, "HttpEndpointEnabled": True}]}
        self.cognito.list_users.return_value = {"Users": []}
        with self.assertRaisesRegex(RuntimeError, "independently verify"):
            self.prepare()
        self.assertFalse(any("bootstrap_owner_account" in sql for sql in self.statements))

    def test_stored_feedback_mismatch_stops_before_immutable_bootstrap(self):
        original = self.rds.execute_statement.side_effect
        def mismatched_feedback(**kwargs):
            if "count(DISTINCT owner_subject)" in kwargs["sql"]:
                return {"records": [[{"stringValue": "1"}]]}
            return original(**kwargs)
        self.rds.execute_statement.side_effect = mismatched_feedback
        with self.assertRaisesRegex(RuntimeError, "Stored owner feedback differs"):
            self.prepare()
        self.assertFalse(any("bootstrap_owner_account" in sql for sql in self.statements))

    def test_disabled_user_missing_owner_group_and_pool_mismatch_stop(self):
        self.cognito.list_users.return_value["Users"][0]["Enabled"] = False
        with self.assertRaisesRegex(RuntimeError, "independently verify"):
            self.prepare()
        self.assertFalse(any("bootstrap_owner_account" in sql for sql in self.statements))
        self.cognito.list_users.return_value["Users"][0]["Enabled"] = True
        self.cognito.admin_list_groups_for_user.return_value = {"Groups": []}
        with self.assertRaisesRegex(RuntimeError, "owner group"):
            self.prepare()
        self.assertFalse(any("bootstrap_owner_account" in sql for sql in self.statements))
        with self.assertRaisesRegex(RuntimeError, "issuer and pool differ"):
            accounts.prepare(self.sts, self.clusters, self.cognito, self.rds, self.account,
                             self.cluster, self.secret, self.secret, self.secret,
                             self.issuer, self.subject, "other-pool")

    def test_wrong_role_arn_and_failed_migration_record_stop(self):
        with self.assertRaisesRegex(RuntimeError, "credential ARN differs"):
            accounts.prepare(self.sts, self.clusters, self.cognito, self.rds, self.account,
                             self.cluster, self.secret, self.secret, "arn:aws:secretsmanager:other",
                             self.issuer, self.subject, "synthetic")
        self.assertEqual([], self.statements)
        original = self.rds.execute_statement.side_effect
        def absent_v34(**kwargs):
            if "count(*)::text FROM flyway_schema_history" in kwargs["sql"]:
                return {"records": [[{"stringValue": "0"}]]}
            return original(**kwargs)
        self.rds.execute_statement.side_effect = absent_v34
        with self.assertRaisesRegex(RuntimeError, "V34 migration history"):
            self.prepare()
        self.assertFalse(any("bootstrap_owner_account" in sql for sql in self.statements))

    def test_verify_mode_runs_preflight_without_bootstrap_or_grant(self):
        clients = {"sts": self.sts, "rds": self.clusters, "cognito-idp": self.cognito,
                   "rds-data": self.rds}
        session = types.SimpleNamespace(client=lambda name: clients[name])
        env = {"PAGE_EXPECTED_ACCOUNT_ID": self.account, "PAGE_CLUSTER_ARN": self.cluster,
               "PAGE_MIGRATOR_SECRET_ARN": self.secret, "PAGE_READER_SECRET_ARN": self.secret,
               "PAGE_FEEDBACK_WRITER_SECRET_ARN": self.secret, "PAGE_OWNER_ISSUER": self.issuer,
               "PAGE_OWNER_SUB": self.subject, "PAGE_OWNER_USER_POOL_ID": "synthetic"}
        fake_reader = types.SimpleNamespace(credential_session=lambda: session)
        with patch.dict(os.environ, env), patch.dict(sys.modules, {"prepare_reader": fake_reader}), \
             patch.object(sys, "argv", ["prepare_accounts.py", "verify"]):
            accounts.main()
        self.assertTrue(any("flyway_schema_history" in sql for sql in self.statements))
        self.assertEqual(8, sum(sql.startswith("SELECT feedback_namespace") for sql in self.statements))
        self.assertFalse(any("bootstrap_owner_account" in sql or sql.startswith("GRANT")
                             for sql in self.statements))


if __name__ == "__main__":
    unittest.main()
