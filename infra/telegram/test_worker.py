"""Offline worker state, Data API shape and FIFO acknowledgment tests."""

import json
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import telegram_worker as worker
from telegram_shared import validate_payload


class FakeDb:
    def __init__(self, replies, clock=None):
        self.replies = {key: list(value) for key, value in replies.items()}
        self.calls = []
        self.clock = clock

    def call(self, operation, payload, **extra):
        self.calls.append((operation, dict(extra)))
        if self.clock:
            self.clock(operation)
        item = self.replies[operation].pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class WorkerTest(unittest.TestCase):
    def setUp(self):
        self.time = [1000]
        self.payload = {"v": 1, "bot_id": "123", "update_id": 9,
            "kind": "STATUS", "user_id": 456, "private_chat_id": 456,
            "message_date": 1000}
        self.record = {"messageId": "synthetic-item", "receiptHandle": "synthetic-handle",
                       "body": validate_payload(self.payload)}
        self.ssm = Mock()
        self.ssm.get_parameter.return_value = {"Parameter": {
            "Name": "/bot", "Type": "SecureString", "Value": "123:synthetic_token"}}
        self.sqs = Mock()
        self.sender = Mock(return_value=("DELIVERED", 9001, None, "OK"))
        self.app = worker.Worker("123", "/bot", "synthetic-cluster", "job_agent",
            "synthetic-secret", rds=Mock(), ssm=self.ssm, sqs=self.sqs,
            queue_url="synthetic-queue", wall=lambda: self.time[0],
            monotonic=lambda: 1000, sender=self.sender)

    def run_with(self, db, records=None):
        with patch.object(worker, "Database", return_value=db):
            return self.app.handle({"Records": records or [self.record]})

    def test_ordinary_success_and_replay_terminal(self):
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
            "claim": [("OK", "00000000-0000-4000-8000-000000000001", "STATUS_ACTIVE", "en")],
            "complete": [("SENT",)]})
        self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual(["process", "claim", "complete"], [call[0] for call in db.calls])
        self.assertEqual(1, self.sender.call_count)
        replay = FakeDb({"process": [("REPLAY", None, None, None, None)],
                         "reconcile": [("FOUND", "SENT")]})
        self.assertEqual({"batchItemFailures": []}, self.run_with(replay))
        self.assertEqual(1, self.sender.call_count)

    def test_code_loss_replay_claims_null_and_never_sends(self):
        db = FakeDb({"process": [("REPLAY", None, None, None, None)],
            "reconcile": [("FOUND", "PENDING")],
            "claim": [("UNCERTAIN", None, None, None)]})
        self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual([None], [extra.get("cap") for name, extra in db.calls if name == "claim"])
        self.sender.assert_not_called()

    def test_redelivered_sending_becomes_uncertain_without_send(self):
        db = FakeDb({"process": [("REPLAY", None, None, None, None)],
            "reconcile": [("FOUND", "SENDING")],
            "claim": [("UNCERTAIN", None, None, None)]})
        self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual(["process", "reconcile", "claim"], [name for name, _ in db.calls])
        self.sender.assert_not_called()

    def test_first_code_uses_exact_claim_capability_and_one_send(self):
        self.payload["kind"] = "START_LINK"
        self.payload["token_digest"] = "a" * 64
        self.record["body"] = validate_payload(self.payload)
        capability = "00000000-0000-4000-8000-000000000002"
        db = FakeDb({"process": [("OK", "CONNECTION_CODE", "de", "a" * 64, capability)],
            "claim": [("OK", "00000000-0000-4000-8000-000000000003", "CONNECTION_CODE", "de")],
            "complete": [("UNCERTAIN",)]})
        self.sender.return_value = ("PROVEN_NOT_DELIVERED", None, None, "CONNECT")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual("TELEGRAM_WORKER_CODE_REPLY_UNCERTAIN\n", output.getvalue())
        self.assertNotIn("a" * 64, output.getvalue())
        self.assertEqual(capability, db.calls[1][1]["cap"])
        self.assertTrue(self.sender.call_args.args[4])
        self.assertEqual(1, self.sender.call_count)

    def test_age_gates_before_sql_before_claim_and_before_send(self):
        self.time[0] = 1301
        db = FakeDb({})
        self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual([], db.calls)
        self.time[0] = 1000
        def advance(operation):
            if operation == "process":
                self.time[0] = 1301
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)]}, advance)
        self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual(["process"], [call[0] for call in db.calls])
        self.time[0] = 1000
        def after_claim(operation):
            if operation == "claim":
                self.time[0] = 1301
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
            "claim": [("OK", "00000000-0000-4000-8000-000000000001", "STATUS_ACTIVE", "en")],
            "complete": [("PENDING",)]}, after_claim)
        self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.sender.assert_not_called()

    def test_low_budget_after_claim_defers_retryable_ordinary_reply(self):
        monotonic = [1000]
        self.app.monotonic = lambda: monotonic[0]
        def after_claim(operation):
            if operation == "claim":
                monotonic[0] = 1040  # Ten seconds remain, but the command is still fresh.
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
            "claim": [("OK", "00000000-0000-4000-8000-000000000001", "STATUS_ACTIVE", "en")],
            "complete": [("PENDING",)]}, after_claim)
        self.assertEqual([{"itemIdentifier": "synthetic-item"}],
                         self.run_with(db)["batchItemFailures"])
        self.assertEqual("PROVEN_NOT_DELIVERED", db.calls[-1][1]["result"])
        self.assertEqual(30, self.sqs.change_message_visibility.call_args.kwargs["VisibilityTimeout"])
        self.sender.assert_not_called()

    def test_constant_token_and_lost_code_diagnostics_are_redacted(self):
        self.sender.return_value = ("PERMANENT", None, None, "TOKEN_CONFIG")
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
            "claim": [("OK", "00000000-0000-4000-8000-000000000001", "STATUS_ACTIVE", "en")],
            "complete": [("FAILED_PERMANENT",)]})
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual("TELEGRAM_WORKER_TOKEN_CONFIG\n", output.getvalue())
        token_log = output.getvalue()
        db = FakeDb({"process": [("REPLAY", None, None, None, None)],
            "reconcile": [("FOUND", "PENDING")],
            "claim": [("UNCERTAIN", None, None, None)]})
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual("TELEGRAM_WORKER_CODE_REPLY_UNCERTAIN\n", output.getvalue())
        for secret in ("123:synthetic_token", "456", "synthetic-handle", "synthetic-secret"):
            self.assertNotIn(secret, token_log + output.getvalue())

    def test_uncertain_process_reconciles_then_same_identity_retry(self):
        db = FakeDb({"process": [TimeoutError("private"),
                ("REPLAY", None, None, None, None)],
            "reconcile": [("NOT_FOUND", None), ("FOUND", "SENT")]})
        self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual(["process", "reconcile", "process", "reconcile"],
                         [name for name, _ in db.calls])
        self.sender.assert_not_called()

    def test_terminal_process_and_claim_outcomes_never_send(self):
        for outcome in ("SILENT", "INVALID", "CONFLICT"):
            with self.subTest(stage="process", outcome=outcome):
                db = FakeDb({"process": [(outcome, None, None, None, None)]})
                self.assertEqual({"batchItemFailures": []}, self.run_with(db))
                self.assertEqual(["process"], [name for name, _ in db.calls])
        for outcome in ("SILENT", "SENT", "FAILED_PERMANENT", "UNCERTAIN",
                        "LIMIT_REACHED", "MISMATCH", "INVALID", "CONFLICT", "NOT_FOUND"):
            with self.subTest(stage="claim", outcome=outcome):
                db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
                    "claim": [(outcome, None, None, None)]})
                self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.sender.assert_not_called()

    def test_reconcile_not_found_and_malformed_mutation_defer(self):
        db = FakeDb({"process": [("REPLAY", None, None, None, None)],
            "reconcile": [("NOT_FOUND", None)]})
        self.assertEqual([{"itemIdentifier": "synthetic-item"}],
                         self.run_with(db)["batchItemFailures"])
        self.sqs.reset_mock()
        db = FakeDb({"process": [ValueError("DATA_API_SHAPE")],
            "reconcile": [TimeoutError("private")]})
        self.assertEqual([{"itemIdentifier": "synthetic-item"}],
                         self.run_with(db)["batchItemFailures"])
        self.sender.assert_not_called()

    def test_uncertain_claim_and_complete_never_resend(self):
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
            "claim": [TimeoutError("private")]})
        self.assertEqual([{"itemIdentifier": "synthetic-item"}],
            self.run_with(db)["batchItemFailures"])
        self.sender.assert_not_called()
        self.assertEqual(1, self.sqs.change_message_visibility.call_count)
        self.sqs.reset_mock()
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
            "claim": [("OK", "00000000-0000-4000-8000-000000000001", "STATUS_ACTIVE", "en")],
            "complete": [TimeoutError("private"), TimeoutError("private"),
                         TimeoutError("private")]})
        self.assertEqual([{"itemIdentifier": "synthetic-item"}],
            self.run_with(db)["batchItemFailures"])
        self.assertEqual(1, self.sender.call_count)
        self.assertEqual(3, len([name for name, _ in db.calls if name == "complete"]))

    def test_proven_nondelivery_defers_fifo_tail(self):
        self.sender.return_value = ("PROVEN_NOT_DELIVERED", None, 10, "RATE_LIMIT")
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
            "claim": [("OK", "00000000-0000-4000-8000-000000000001", "STATUS_ACTIVE", "en")],
            "complete": [("PENDING",)]})
        other = dict(self.record, messageId="second")
        self.assertEqual([{"itemIdentifier": "synthetic-item"}, {"itemIdentifier": "second"}],
            self.run_with(db, [self.record, other])["batchItemFailures"])
        self.assertEqual(10, self.sqs.change_message_visibility.call_args.kwargs["VisibilityTimeout"])

    def test_429_beyond_retry_window_ends_without_early_send(self):
        self.sender.return_value = ("PROVEN_NOT_DELIVERED", None, 61, "RATE_LIMIT")
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
            "claim": [("OK", "00000000-0000-4000-8000-000000000001", "STATUS_ACTIVE", "en")],
            "complete": [("FAILED_PERMANENT",)]})
        self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual("PERMANENT", db.calls[-1][1]["result"])
        self.sqs.change_message_visibility.assert_not_called()

    def test_stale_completion_acknowledges_without_second_send(self):
        db = FakeDb({"process": [("OK", "STATUS_ACTIVE", "en", None, None)],
            "claim": [("OK", "00000000-0000-4000-8000-000000000001", "STATUS_ACTIVE", "en")],
            "complete": [("STALE",)]})
        self.assertEqual({"batchItemFailures": []}, self.run_with(db))
        self.assertEqual(1, self.sender.call_count)

    def test_poison_payload_and_invalid_token(self):
        bad = dict(self.record, body=json.dumps(dict(self.payload, update_id=True)))
        self.assertEqual({"batchItemFailures": []}, self.run_with(FakeDb({}), [bad]))
        self.ssm.get_parameter.return_value["Parameter"]["Value"] = "999:wrong"
        self.assertEqual([{"itemIdentifier": "synthetic-item"}],
            self.run_with(FakeDb({}))["batchItemFailures"])

    def test_data_api_row_shape_and_parameterized_sql(self):
        rds = Mock()
        rds.execute_statement.return_value = {"records": [[{"stringValue": "REPLAY"},
            {"isNull": True}, {"isNull": True}, {"isNull": True}, {"isNull": True}]]}
        db = worker.Database(rds, "cluster", "job_agent", "worker-secret")
        self.assertEqual("REPLAY", db.call("process", self.payload)[0])
        self.assertEqual(6, len(rds.execute_statement.call_args.kwargs["parameters"]))
        self.assertIn(":digest", rds.execute_statement.call_args.kwargs["sql"])
        rds.execute_statement.return_value = {"records": [[{"stringValue": "OK"}]]}
        with self.assertRaisesRegex(ValueError, "DATA_API_SHAPE"):
            db.call("process", self.payload)

    def test_sdk_configuration_has_one_total_attempt(self):
        fake_config = Mock(side_effect=lambda **kwargs: kwargs)
        with patch.dict("sys.modules", {"boto3": Mock(client=lambda name, config: (name, config)),
                                        "botocore": Mock(),
                                        "botocore.config": Mock(Config=fake_config)}):
            self.assertEqual(("rds-data", {"connect_timeout": 2, "read_timeout": 8,
                "retries": {"total_max_attempts": 1}}), worker.sdk_client("rds-data", 2, 8))


if __name__ == "__main__":
    unittest.main()
