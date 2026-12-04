"""Offline admission and recovery checks for the dedicated Telegram worker credential."""

import io
import json
import sys
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

try:
    import botocore.exceptions
except ModuleNotFoundError:
    botocore = types.ModuleType("botocore")
    exceptions = types.ModuleType("botocore.exceptions")

    class ClientError(Exception):
        def __init__(self, response, operation_name):
            self.response = response
            super().__init__(operation_name)

    exceptions.ClientError = ClientError
    botocore.exceptions = exceptions
    sys.modules.setdefault("botocore", botocore)
    sys.modules.setdefault("botocore.exceptions", exceptions)

try:
    import boto3
except ModuleNotFoundError:
    sys.modules.setdefault("boto3", types.ModuleType("boto3"))

import prepare_telegram_worker as worker


class WorkerPreparationTest(unittest.TestCase):
    def setUp(self):
        self.account = "123456789012"
        self.cluster = f"arn:aws:rds:us-east-1:{self.account}:cluster:synthetic"
        self.credential = f"arn:aws:secretsmanager:us-east-1:{self.account}:secret:synthetic"
        self.worker_secret = f"arn:aws:secretsmanager:us-east-1:{self.account}:secret:worker"
        self.sts = Mock()
        self.sts.get_caller_identity.return_value = {"Account": self.account}
        self.clusters = Mock()
        self.clusters.describe_db_clusters.return_value = {"DBClusters": [{
            "DBClusterArn": self.cluster, "Status": "available", "HttpEndpointEnabled": True}]}
        self.rds = Mock()
        self.sql = []
        self.state = None
        self.public_state = {key: 0 for key in (
            "databaseCreate", "schemaCreate", "tableAccess", "columnAccess",
            "sequenceAccess", "otherFunctions")}
        self.migrations = "3"
        self.upgrade_migrations = "4"

        def execute(**kwargs):
            query = kwargs["sql"]
            self.sql.append(query)
            if query == "SELECT current_user::text":
                value = worker.ROLE if kwargs["secretArn"] == self.worker_secret else worker.base.MIGRATOR
            elif "flyway_schema_history" in query:
                value = self.upgrade_migrations if "'40'" in query else self.migrations
            elif "telegram_receipt_stats()" in query:
                value = json.dumps({"count": 2, "oldestAt": "2026-12-02T00:00:00Z",
                                    "totalBytes": 16384})
            elif "FROM pg_roles r WHERE" in query:
                value = json.dumps(self.state) if self.state is not None else None
            elif "aclexplode" in query and "databaseCreate" in query:
                value = json.dumps(self.public_state)
            elif "SELECT has_function_privilege" in query:
                value = "true"
            else:
                value = None
            return {"records": [[{"stringValue": value}]]} if value is not None else {"records": []}

        self.rds.execute_statement.side_effect = execute
        self.secrets = Mock()
        self.secrets.describe_secret.side_effect = worker.ClientError(
            {"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret")
        self.secrets.create_secret.return_value = {"ARN": self.worker_secret}

    def invoke(self, mode="prepare", worker_secret=None):
        return worker.prepare(self.sts, self.clusters, self.rds, self.secrets,
                              self.account, self.cluster, self.credential, self.credential,
                              worker_secret, mode)

    def valid_state(self):
        return {"login": True, "inherit": False, "super": False, "createdb": False,
                "createrole": False, "replication": False, "bypassrls": False,
                "memberships": 0, "connect": True, "databaseCreate": False,
                "schemaUsage": True, "schemaCreate": False, "tableAccess": 0,
                "columnAccess": 0, "sequenceAccess": 0,
                "allowedFunctions": len(worker.FUNCTIONS), "otherFunctions": 0}

    def test_preflight_rejects_target_and_migration_mismatch_before_mutation(self):
        self.sts.get_caller_identity.return_value = {"Account": "000000000000"}
        with self.assertRaisesRegex(RuntimeError, "AWS account differs"):
            self.invoke()
        self.assertEqual([], self.sql)
        self.sts.get_caller_identity.return_value = {"Account": self.account}
        self.migrations = "2"
        with self.assertRaisesRegex(RuntimeError, "V34-V36"):
            self.invoke()
        self.assertFalse(any(query.startswith(("CREATE ROLE", "GRANT")) for query in self.sql))

    def test_verify_repeat_and_partial_recovery_are_fail_closed(self):
        self.state = self.valid_state()
        with self.assertRaisesRegex(RuntimeError, "Partial role bootstrap"):
            self.invoke()
        self.secrets.describe_secret.side_effect = None
        self.secrets.describe_secret.return_value = {"ARN": self.worker_secret}
        self.assertEqual("VERIFIED", self.invoke("verify", self.worker_secret))
        self.assertEqual("REPLAY", self.invoke("prepare", self.worker_secret))
        self.state["otherFunctions"] = 1
        with self.assertRaisesRegex(RuntimeError, "effective privileges"):
            self.invoke("verify", self.worker_secret)
        self.secrets.describe_secret.side_effect = worker.ClientError(
            {"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret")
        self.state["otherFunctions"] = 0
        self.rds.execute_statement.reset_mock()
        with patch.object(worker.secrets, "token_urlsafe", return_value="synthetic-private-password"):
            self.secrets.describe_secret.side_effect = [
                worker.ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret"),
                worker.ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret"),
                worker.ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret"),
                worker.ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret"),
                {"ARN": self.worker_secret}]
            self.assertEqual("PREPARED", self.invoke("recover"))
        self.assertTrue(any(query.startswith("ALTER ROLE") for query in self.sql))
        self.assertFalse(any("synthetic-private-password" in query for query in self.sql))

    def test_prepare_grants_only_allowlist_and_never_logs_password(self):
        original = self.rds.execute_statement.side_effect

        def execute(**kwargs):
            if kwargs["sql"].startswith("GRANT EXECUTE ON FUNCTION public.telegram_complete_reply"):
                self.state = self.valid_state()
            return original(**kwargs)

        self.rds.execute_statement.side_effect = execute
        self.secrets.describe_secret.side_effect = [
            worker.ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret"),
            worker.ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret"),
            worker.ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret"),
            {"ARN": self.worker_secret}]
        with patch.object(worker.secrets, "token_urlsafe", return_value="synthetic-private-password"):
            self.assertEqual("PREPARED", self.invoke())
        grants = [query for query in self.sql if query.startswith("GRANT EXECUTE")]
        self.assertEqual([f"GRANT EXECUTE ON FUNCTION {name} TO {worker.ROLE}"
                          for name in worker.FUNCTIONS], grants)
        self.assertNotIn("synthetic-private-password", "\n".join(self.sql))
        self.assertEqual(worker.ROLE, json.loads(self.secrets.create_secret.call_args.kwargs[
            "SecretString"])["username"])

    def test_main_redacts_errors_and_never_prints_secret(self):
        with patch.object(worker, "main", side_effect=RuntimeError("synthetic-private-password")):
            output = io.StringIO()
            with redirect_stderr(output), redirect_stdout(io.StringIO()):
                self.assertEqual(1, worker.entrypoint())
            self.assertNotIn("synthetic-private-password", output.getvalue())

    def test_stats_uses_operator_preflight_without_role_or_secret_mutation(self):
        self.assertEqual("RECEIPTS count=2 oldestAt=2026-12-02T00:00:00Z totalBytes=16384",
                         self.invoke("stats"))
        self.assertFalse(any(query.startswith(("CREATE ROLE", "GRANT", "ALTER ROLE"))
                             for query in self.sql))
        self.secrets.assert_not_called()

    def test_public_and_unsafe_partial_role_refuse_before_password_or_grants(self):
        self.public_state["otherFunctions"] = 1
        with self.assertRaisesRegex(RuntimeError, "PUBLIC privileges"):
            self.invoke()
        self.assertFalse(any(query.startswith(("CREATE ROLE", "GRANT", "ALTER ROLE")) for query in self.sql))
        self.public_state["otherFunctions"] = 0
        for field, value in (("inherit", True), ("memberships", 1), ("tableAccess", 1),
                             ("columnAccess", 1), ("sequenceAccess", 1),
                             ("otherFunctions", 1), ("databaseCreate", True),
                             ("schemaCreate", True)):
            self.state = self.valid_state()
            self.state[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError, "effective privileges"):
                self.invoke("recover")
        self.assertFalse(any(query.startswith(("CREATE ROLE", "GRANT", "ALTER ROLE")) for query in self.sql))

    def test_safe_partial_recovery_restores_only_missing_grants(self):
        self.state = self.valid_state()
        self.state.update(connect=False, schemaUsage=False, allowedFunctions=len(worker.FUNCTIONS)-2)
        original = self.rds.execute_statement.side_effect
        missing_functions = set(worker.FUNCTIONS[-2:])

        def execute(**kwargs):
            query = kwargs["sql"]
            if query.startswith("SELECT has_function_privilege"):
                value = "false" if any(f"'{name}'" in query for name in missing_functions) else "true"
                return {"records": [[{"stringValue": value}]]}
            if query.startswith("GRANT CONNECT"):
                self.state["connect"] = True
            elif query.startswith("GRANT USAGE"):
                self.state["schemaUsage"] = True
            elif query.startswith("GRANT EXECUTE"):
                name = query.split("FUNCTION ", 1)[1].split(" TO ", 1)[0]
                if name in missing_functions:
                    missing_functions.remove(name)
                    self.state["allowedFunctions"] += 1
            return original(**kwargs)

        self.rds.execute_statement.side_effect = execute
        absent = worker.ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "DescribeSecret")
        self.secrets.describe_secret.side_effect = [absent, absent, absent, absent,
                                                    {"ARN": self.worker_secret}]
        with patch.object(worker.secrets, "token_urlsafe", return_value="synthetic-private-password"):
            self.assertEqual("PREPARED", self.invoke("recover"))
        grants = [query for query in self.sql if query.startswith("GRANT")]
        self.assertEqual(4, len(grants))
        self.assertEqual(2, sum(query.startswith("GRANT EXECUTE") for query in grants))
        self.assertTrue(any(query.startswith("ALTER ROLE") for query in self.sql))

    def test_upgrade_adds_only_missing_c1_grants_without_secret_or_password_changes(self):
        self.state = self.valid_state()
        self.state['allowedFunctions'] = len(worker.LEGACY_FUNCTIONS)
        self.secrets.describe_secret.side_effect = None
        self.secrets.describe_secret.return_value = {'ARN': self.worker_secret}
        original = self.rds.execute_statement.side_effect
        missing = set(worker.BROWSE_FUNCTIONS)
        def execute(**kwargs):
            query = kwargs['sql']
            if query.startswith('SELECT has_function_privilege'):
                self.sql.append(query)
                present = not any("'"+name+"'" in query for name in missing)
                return {'records': [[{'stringValue': 'true' if present else 'false'}]]}
            if query.startswith('GRANT EXECUTE'):
                name = query.split('FUNCTION ', 1)[1].split(' TO ', 1)[0]
                self.assertIn(name, missing)
                missing.remove(name)
                self.state['allowedFunctions'] += 1
            return original(**kwargs)
        self.rds.execute_statement.side_effect = execute
        self.assertEqual('UPGRADED', self.invoke('upgrade', self.worker_secret))
        self.assertFalse(missing)
        count = len([q for q in self.sql if q.startswith('GRANT')])
        self.assertEqual(len(worker.BROWSE_FUNCTIONS), count)
        self.assertEqual('UPGRADED', self.invoke('upgrade', self.worker_secret))
        self.assertEqual(count, len([q for q in self.sql if q.startswith('GRANT')]))
        self.assertFalse(any(q.startswith(('CREATE ROLE','ALTER ROLE')) for q in self.sql))
        self.secrets.create_secret.assert_not_called()
        self.secrets.get_secret_value.assert_not_called()

    def test_upgrade_requires_v40_without_mutation(self):
        self.state = self.valid_state()
        self.secrets.describe_secret.side_effect = None
        self.secrets.describe_secret.return_value = {'ARN': self.worker_secret}
        self.upgrade_migrations = '3'
        with self.assertRaisesRegex(RuntimeError, 'V37-V40'):
            self.invoke('upgrade', self.worker_secret)
        self.assertFalse(any(q.startswith(('GRANT','ALTER ROLE','CREATE ROLE')) for q in self.sql))
        self.secrets.create_secret.assert_not_called()

    def test_upgrade_fails_closed_for_extra_privileges_and_uncertain_secret(self):
        self.state = self.valid_state()
        self.state['otherFunctions'] = 1
        with self.assertRaisesRegex(RuntimeError, 'effective privileges'):
            self.invoke('upgrade', self.worker_secret)
        self.state = self.valid_state()
        self.secrets.describe_secret.side_effect = RuntimeError('uncertain')
        with self.assertRaisesRegex(RuntimeError, 'uncertain'):
            self.invoke('upgrade', self.worker_secret)
        self.assertFalse(any(q.startswith(('GRANT','ALTER ROLE','CREATE ROLE')) for q in self.sql))

    def test_uncertain_or_present_secret_never_rotates_password(self):
        self.state = self.valid_state()
        with self.assertRaisesRegex(RuntimeError, "worker secret ARN differs"):
            self.invoke("verify", "arn:aws:secretsmanager:us-east-1:000000000000:secret:other")
        self.assertFalse(any(query.startswith("ALTER ROLE") for query in self.sql))
        self.secrets.describe_secret.side_effect = RuntimeError("unknown secret state")
        with self.assertRaisesRegex(RuntimeError, "unknown secret state"):
            self.invoke("recover")
        self.assertFalse(any(query.startswith("ALTER ROLE") for query in self.sql))
        self.secrets.describe_secret.side_effect = None
        self.secrets.describe_secret.return_value = {"ARN": self.worker_secret}
        with self.assertRaisesRegex(RuntimeError, "explicit review"):
            self.invoke("recover")
        self.assertEqual("REPLAY", self.invoke("prepare", self.worker_secret))
        self.state = None
        with self.assertRaisesRegex(RuntimeError, "explicit review"):
            self.invoke("prepare", self.worker_secret)
        self.secrets.describe_secret.return_value = {"ARN": self.worker_secret,
                                                     "DeletedDate": "synthetic"}
        with self.assertRaisesRegex(RuntimeError, "pending deletion"):
            self.invoke("prepare", self.worker_secret)
        self.assertFalse(any(query.startswith("ALTER ROLE") for query in self.sql))


if __name__ == "__main__":
    unittest.main()
