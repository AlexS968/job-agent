"""Offline operator-tool checks with synthetic identities and service doubles."""

import contextlib
import io
import json
import pathlib
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import telegram_operator as tool


ACCOUNT = "123456789012"
BOT = "123456"
CLUSTER = f"arn:aws:rds:us-east-1:{ACCOUNT}:cluster:synthetic"
MIGRATOR = f"arn:aws:secretsmanager:us-east-1:{ACCOUNT}:secret:synthetic-a1b2c3"


class ParameterStore:
    def __init__(self):
        self.values = {}
        self.writes = []
        self.fail_after_write = False

    def get_parameter(self, *, Name, WithDecryption):
        if Name not in self.values:
            error = Exception()
            error.response = {"Error": {"Code": "ParameterNotFound"}}
            raise error
        return {"Parameter": {"Name": Name, "Type": "SecureString", "Value": self.values[Name]}}

    def put_parameter(self, **kwargs):
        self.writes.append(kwargs)
        if not kwargs["Overwrite"] and kwargs["Name"] in self.values:
            raise RuntimeError("exists")
        self.values[kwargs["Name"]] = kwargs["Value"]
        if self.fail_after_write:
            raise RuntimeError("lost response")
        return {"Version": 1}


class Session:
    region_name = "us-east-1"

    def __init__(self, **clients):
        self.clients = clients
        self.calls = []

    def client(self, name, **kwargs):
        self.calls.append(name)
        return self.clients[name]


def db_result(value):
    return {"records": [[{"stringValue": value}]]}


class OperatorTest(unittest.TestCase):
    def test_constants_match_terraform_and_import_has_no_clients(self):
        source = (pathlib.Path(__file__).resolve().parents[1] / "terraform" / "telegram.tf").read_text()
        for value in tool.PARAMETERS:
            self.assertIn(f'"{value}"', source)
        code = '''
import builtins, socket, sys
original = builtins.__import__
def guarded(name, *args, **kwargs):
    if name == "boto3" or name.startswith("botocore"):
        raise AssertionError("cloud import")
    return original(name, *args, **kwargs)
builtins.__import__ = guarded
socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(AssertionError("network"))
sys.path.insert(0, sys.argv[1])
import telegram_operator
'''
        result = subprocess.run([sys.executable, "-I", "-c", code,
            str(pathlib.Path(__file__).resolve().parent)], capture_output=True, text=True, timeout=15)
        self.assertEqual(0, result.returncode, result.stderr)

    def test_preflight_before_mutation_and_db_boundary(self):
        sts = Mock()
        sts.get_caller_identity.return_value = {"Account": ACCOUNT}
        tool.common_preflight(sts, "us-east-1", ACCOUNT)
        with self.assertRaises(tool.Stopped):
            tool.common_preflight(sts, "eu-central-1", ACCOUNT)
        with self.assertRaises(tool.Stopped):
            tool.common_preflight(sts, "us-east-1", "000000000000")
        clusters = Mock()
        clusters.describe_db_clusters.return_value = {"DBClusters": [{"DBClusterArn": CLUSTER,
            "DatabaseName": "job_agent", "Status": "available", "HttpEndpointEnabled": True}]}
        rds = Mock()
        rds.execute_statement.side_effect = [db_result("job_agent_migrator"), db_result("4")]
        tool.db_preflight(clusters, rds, ACCOUNT, CLUSTER, MIGRATOR)
        self.assertIn("'34','35','36','37'", rds.execute_statement.call_args.kwargs["sql"])
        with self.assertRaises(tool.Stopped):
            tool.db_preflight(clusters, rds, ACCOUNT, "wrong", MIGRATOR)

    def test_parameter_create_replay_conflict_uncertain_and_no_rotation(self):
        ssm = ParameterStore()
        self.assertEqual("OK", tool.put_parameter(ssm, tool.BOT_TOKEN, "synthetic", overwrite=False))
        self.assertEqual("REPLAY", tool.put_parameter(ssm, tool.BOT_TOKEN, "synthetic", overwrite=False))
        with self.assertRaises(tool.Stopped):
            tool.put_parameter(ssm, tool.BOT_TOKEN, "different", overwrite=False)
        self.assertEqual(1, len(ssm.writes))
        ssm.fail_after_write = True
        self.assertEqual("VERIFIED", tool.put_parameter(ssm, tool.ADMISSION, '["123"]', overwrite=False))
        self.assertEqual("VERIFIED", tool.put_parameter(ssm, tool.ADMISSION, '["456"]', overwrite=True))
        self.assertTrue(ssm.writes[-1]["Overwrite"])
        self.assertTrue(all(write["Type"] == "SecureString" and write["Tier"] == "Standard"
                            and write["KeyId"] == "alias/aws/ssm" for write in ssm.writes))
        ssm.values[tool.WEBHOOK_SECRET] = "existing-secret"
        with patch.object(tool.secrets, "token_urlsafe", side_effect=AssertionError("rotation")):
            self.assertEqual("REPLAY", tool.create_webhook_secret(ssm))

    def test_admission_validation_and_bot_scoped_query(self):
        for ids in ([], ["01"], ["0"], ["123", "123"], ["1"] * 17,
                    ["9223372036854775808"]):
            with self.assertRaises(tool.Stopped):
                tool.admission_value(ids)
        self.assertEqual('["2","10"]', tool.admission_value(["10", "2"]))
        rds = Mock()
        rds.execute_statement.return_value = {"records": [
            [{"stringValue": "123"}, {"stringValue": "OWNER"}],
            [{"stringValue": "456"}, {"stringValue": "TESTER"}]]}
        self.assertEqual({"123", "456"}, tool.db_ids(rds, CLUSTER, MIGRATOR, BOT))
        query = rds.execute_statement.call_args.kwargs["sql"]
        self.assertIn("i.issuer=:bot", query)
        self.assertIn("l.bot_id=:bot", query)
        self.assertIn("a.state='ACTIVE'", query)
        self.assertIn("l.confirmation_deadline > statement_timestamp()", query)
        self.assertNotIn("expires_at", query)  # Expired grants do not remove connected users.
        ssm = ParameterStore()
        ssm.values[tool.ADMISSION] = '["123","456","789"]'
        self.assertEqual((2, 1, {"OWNER": 1, "TESTER": 1}),
                         tool.verify_admission(ssm, rds, CLUSTER, MIGRATOR, BOT))
        ssm.values[tool.ADMISSION] = '["123"]'
        with self.assertRaises(tool.Stopped):
            tool.verify_admission(ssm, rds, CLUSTER, MIGRATOR, BOT)

    def test_getme_target_registration_retry_and_shutdown(self):
        calls = []
        def send(url, payload):
            calls.append((url, payload))
            method = url.rsplit("/", 1)[-1]
            if method == "getMe":
                return {"is_bot": True, "id": int(BOT), "username": tool.USERNAME}
            if method == "setWebhook":
                if sum(item[0].endswith("/setWebhook") for item in calls) == 1:
                    raise tool.Stopped("uncertain")
                return True
            if method == "getWebhookInfo":
                return {"url": "https://abc123def4.execute-api.us-east-1.amazonaws.com/telegram/webhook",
                        "allowed_updates": ["message", "callback_query"], "max_connections": 2}
            return True
        token = f"{BOT}:" + "x" * 35
        tool.verify_bot(token, BOT, send)
        with self.assertRaises(tool.Stopped):
            tool.verify_bot(token, "999", send)
        endpoint = "https://abc123def4.execute-api.us-east-1.amazonaws.com/telegram/webhook"
        api = Mock()
        api.get_api.return_value = {"ApiId": "abc123def4", "ApiEndpoint": endpoint.rsplit("/telegram", 1)[0], "ProtocolType": "HTTP"}
        self.assertEqual(endpoint, tool.reviewed_endpoint(api, "abc123def4", endpoint))
        with self.assertRaises(tool.Stopped):
            tool.reviewed_endpoint(api, "abc123def4", endpoint + "?x=1")
        self.assertEqual("VERIFIED", tool.register_webhook(token, "synthetic-secret", endpoint, send))
        attempts = [payload for url, payload in calls if url.endswith("/setWebhook")]
        self.assertEqual(2, len(attempts))
        self.assertEqual(attempts[0], attempts[1])
        self.assertEqual({"url": endpoint, "allowed_updates": ["message", "callback_query"], "max_connections": 2,
                          "drop_pending_updates": False, "secret_token": "synthetic-secret"}, attempts[0])
        def stop_send(url, payload):
            if url.endswith("/getWebhookInfo"):
                return {"url": ""}
            calls.append((url, payload))
            return True
        self.assertEqual("VERIFIED", tool.delete_webhook(token, stop_send))
        self.assertFalse(calls[-1][1]["drop_pending_updates"])

    def test_probes_and_redacted_cli_failure(self):
        class Reply:
            def __init__(self, status):
                self.status = status
            def __enter__(self):
                return self
            def __exit__(self, *_):
                pass
            def read(self, _):
                return b""
        opener = Mock()
        opener.open.return_value = Reply(200)
        endpoint = "https://synthetic.invalid/telegram/webhook"
        self.assertEqual("VERIFIED", tool.probe(endpoint, "synthetic", wrong=False, opener=opener))
        request = opener.open.call_args.args[0]
        self.assertEqual("synthetic", request.headers["X-telegram-bot-api-secret-token"])
        opener.open.return_value = Reply(403)
        self.assertEqual("VERIFIED", tool.probe(endpoint, "synthetic", wrong=True, opener=opener))
        self.assertNotEqual("synthetic", opener.open.call_args.args[0].headers["X-telegram-bot-api-secret-token"])
        with patch.object(tool, "main", side_effect=RuntimeError("SECRET_VALUE_123")):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                self.assertEqual(1, tool.safe_main([]))
        self.assertNotIn("SECRET_VALUE_123", stderr.getvalue())

    def test_shutdown_uses_no_database_client(self):
        sts = Mock()
        sts.get_caller_identity.return_value = {"Account": ACCOUNT}
        ssm = ParameterStore()
        ssm.values[tool.BOT_TOKEN] = f"{BOT}:" + "x" * 35
        session = Session(sts=sts, ssm=ssm)
        stdout = io.StringIO()
        with patch.dict("os.environ", {"PAGE_EXPECTED_ACCOUNT_ID": ACCOUNT,
                                      "TELEGRAM_BOT_ID": BOT}, clear=True), \
             patch.object(tool, "verify_bot"), patch.object(tool, "delete_webhook", return_value="VERIFIED"), \
             contextlib.redirect_stdout(stdout):
            self.assertEqual(0, tool.main(["shutdown"], session_factory=lambda: session))
        self.assertEqual(["sts", "ssm"], session.calls)
        self.assertNotIn(BOT, stdout.getvalue())

    def test_existing_values_are_validated_before_replay_or_update(self):
        sts = Mock()
        sts.get_caller_identity.return_value = {"Account": ACCOUNT}
        ssm = ParameterStore()
        ssm.values[tool.BOT_TOKEN] = "bad-existing-token"
        session = Session(sts=sts, ssm=ssm)
        environment = {"PAGE_EXPECTED_ACCOUNT_ID": ACCOUNT, "TELEGRAM_BOT_ID": BOT,
                       "PAGE_CLUSTER_ARN": CLUSTER, "PAGE_MIGRATOR_SECRET_ARN": MIGRATOR}
        output = io.StringIO()
        with patch.dict("os.environ", environment, clear=True), contextlib.redirect_stderr(output):
            self.assertEqual(1, tool.safe_main(["create-token"], session_factory=lambda: session,
                                                hidden=lambda _: f"{BOT}:" + "x" * 35))
        self.assertEqual([], ssm.writes)
        self.assertNotIn("bad-existing-token", output.getvalue())
        ssm.values[tool.ADMISSION] = "malformed"
        session = Session(sts=sts, ssm=ssm, rds=Mock(), **{"rds-data": Mock()})
        with patch.dict("os.environ", environment, clear=True), \
             patch.object(tool, "db_preflight"), patch.object(tool, "db_ids", return_value={"123"}), \
             contextlib.redirect_stderr(output):
            self.assertEqual(1, tool.safe_main(["update-admission"], session_factory=lambda: session,
                                                hidden=lambda _: "123"))
        self.assertEqual([], ssm.writes)

    def test_verify_admission_prints_counts_only(self):
        sts = Mock()
        sts.get_caller_identity.return_value = {"Account": ACCOUNT}
        ssm = ParameterStore()
        ssm.values[tool.ADMISSION] = '["123","456","789"]'
        session = Session(sts=sts, ssm=ssm, rds=Mock(), **{"rds-data": Mock()})
        environment = {"PAGE_EXPECTED_ACCOUNT_ID": ACCOUNT, "TELEGRAM_BOT_ID": BOT,
                       "PAGE_CLUSTER_ARN": CLUSTER, "PAGE_MIGRATOR_SECRET_ARN": MIGRATOR}
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict("os.environ", environment, clear=True), \
             patch.object(tool, "db_preflight"), \
             patch.object(tool, "db_expected", return_value=({"123", "456"}, {"OWNER": 1, "TESTER": 1})), \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            self.assertEqual(0, tool.safe_main(["verify-admission"], session_factory=lambda: session))
        self.assertEqual("expected_count=2 owner_count=1 tester_count=1 extra_count=1\n", stdout.getvalue())
        self.assertEqual("", stderr.getvalue())

    def test_malformed_telegram_results_and_readback_fail_closed(self):
        token = f"{BOT}:" + "x" * 35
        endpoint = "https://abc123def4.execute-api.us-east-1.amazonaws.com/telegram/webhook"
        for result in (None, {}, {"id": int(BOT), "is_bot": False, "username": tool.USERNAME},
                       {"id": int(BOT), "is_bot": True, "username": "OtherBot"}):
            with self.assertRaises(tool.Stopped):
                tool.verify_bot(token, BOT, lambda *_: result)
        calls = []
        def malformed_readback(url, payload):
            calls.append(url.rsplit("/", 1)[-1])
            if url.endswith("/getWebhookInfo"):
                return {"url": endpoint, "allowed_updates": ["message", "callback_query"], "max_connections": 3}
            raise tool.Stopped("uncertain")
        with self.assertRaises(tool.Stopped):
            tool.register_webhook(token, "synthetic", endpoint, malformed_readback)
        self.assertEqual(["setWebhook", "setWebhook", "getWebhookInfo"], calls)


if __name__ == "__main__":
    unittest.main()
