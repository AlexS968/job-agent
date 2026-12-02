"""Offline input, preflight and secret-output tests for the B1 operator."""

import contextlib
from datetime import datetime, timedelta, timezone
import io
import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

import prepare_telegram_links as links


class TelegramOperatorTest(unittest.TestCase):
    def setUp(self):
        self.rds = Mock()
        self.calls = []

        def execute(**kwargs):
            self.calls.append(kwargs)
            sql = kwargs["sql"]
            if "telegram_create_tester" in sql:
                values = ("REPLAY", "00000000-0000-4000-8000-000000000001", "acct_" + "a" * 32)
            elif "telegram_issue_link" in sql:
                values = ("OK", "00000000-0000-4000-8000-000000000002", "2030-01-01 00:15:00+00")
            elif "telegram_inspect_link" in sql:
                values = ("OK", "CAPTURED", "2030-01-01 00:15:00+00", "2030-01-01 00:30:00+00", "4")
            elif "account_actor_for_cognito" in sql:
                values = ("00000000-0000-4000-8000-000000000001",)
            else:
                values = ("OK",)
            return {"records": [[{"stringValue": value} for value in values]]}

        self.rds.execute_statement.side_effect = execute
        self.account = "00000000-0000-4000-8000-000000000001"
        self.link = "00000000-0000-4000-8000-000000000002"

    def operation(self, name, **kwargs):
        return links.run_operation(self.rds, "synthetic-cluster", "synthetic-secret", name, **kwargs)

    def test_create_replay_and_absolute_utc_expiry(self):
        outcome, detail = self.operation("create-tester", key=self.link,
            expiry="2030-01-01T01:00:00+01:00")
        self.assertEqual("REPLAY", outcome)
        self.assertEqual(self.account, detail["account_id"])
        values = self.calls[0]["parameters"]
        self.assertEqual("2030-01-01T00:00:00.000000+00:00", values[1]["value"]["stringValue"])

    def test_issue_displays_deep_link_once_and_never_sends_raw_token_to_sql(self):
        raw = "x" * 43
        outcome, detail = self.operation("issue", account=self.account, bot="123", user="456",
            purpose="OWNER_CONNECT", bot_username="Synthetic_bot", token_factory=lambda: raw)
        self.assertEqual("OK", outcome)
        self.assertEqual(f"https://t.me/Synthetic_bot?start={raw}", detail["deep_link"])
        self.assertNotIn(raw, str(self.calls))
        self.assertNotIn("digest", str(detail))

    def test_confirm_uses_hidden_code_not_argv_or_environment(self):
        code = "a" * 64
        outcome, _ = self.operation("confirm", link=self.link, bot="123", user="456",
            purpose="OWNER_CONNECT", read_code=lambda prompt: code)
        self.assertEqual("OK", outcome)
        self.assertEqual(code, self.calls[0]["parameters"][-1]["value"]["stringValue"])
        self.assertNotIn(code, str(self.calls[0]["sql"]))

    def test_invalid_inputs_stop_before_sql(self):
        bad = (("create-tester", {"key": self.link, "expiry": "2030-01-01T00:00:00"}),
               ("issue", {"account": self.account, "bot": "001", "user": "2",
                          "purpose": "OWNER_CONNECT", "bot_username": "Synthetic_bot"}),
               ("issue", {"account": self.account, "bot": "1", "user": "0",
                          "purpose": "OWNER_CONNECT", "bot_username": "Synthetic_bot"}),
               ("issue", {"account": self.account, "bot": "1", "user": "2",
                          "purpose": "wrong", "bot_username": "Synthetic_bot"}),
               ("confirm", {"link": self.link, "bot": "1", "user": "2",
                            "purpose": "OWNER_CONNECT", "read_code": lambda _: "1234"}),
               ("cancel", {"link": "not-a-uuid"}))
        for operation, kwargs in bad:
            with self.subTest(operation=operation, kwargs=kwargs), self.assertRaises((ValueError, TypeError)):
                self.operation(operation, **kwargs)
        self.assertEqual([], self.calls)

    def test_inspection_returns_only_safe_fields(self):
        _, detail = self.operation("inspect", link=self.link)
        self.assertEqual({"state", "capture_deadline", "confirmation_deadline", "attempts_remaining"},
                         set(detail))

    def test_owner_uuid_uses_verified_cognito_binding(self):
        outcome, detail = self.operation("owner-account", owner_issuer="issuer",
                                         owner_subject="synthetic-owner")
        self.assertEqual("OK", outcome)
        self.assertEqual(self.account, detail["account_id"])
        self.assertEqual("issuer", self.calls[0]["parameters"][0]["value"]["stringValue"])

    def test_lost_issuance_response_cancels_open_link_by_account(self):
        outcome, _ = self.operation("cancel-open", account=self.account)
        self.assertEqual("OK", outcome)
        self.assertIn("telegram_cancel_open_link", self.calls[0]["sql"])

    def test_non_success_outcome_exits_nonzero(self):
        env = {"PAGE_EXPECTED_ACCOUNT_ID": "123456789012", "PAGE_CLUSTER_ARN": "cluster",
               "PAGE_MIGRATOR_SECRET_ARN": "secret", "PAGE_READER_SECRET_ARN": "reader",
               "PAGE_FEEDBACK_WRITER_SECRET_ARN": "writer", "PAGE_OWNER_ISSUER": "issuer",
               "PAGE_OWNER_SUB": "subject", "PAGE_OWNER_USER_POOL_ID": "pool"}
        session = types.SimpleNamespace(client=lambda _: Mock())
        with patch.dict(os.environ, env), patch.dict(sys.modules, {
                "prepare_reader": types.SimpleNamespace(credential_session=lambda: session)}), \
             patch.object(links, "preflight"), \
             patch.object(links, "run_operation", return_value=("CONFLICT", None)), \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            result = links.safe_main(["cancel", "--link", self.link])
        self.assertEqual(1, result)
        self.assertIn("CONFLICT", stderr.getvalue())

    def test_main_fail_closed_on_missing_v35_with_constant_error(self):
        env = {"PAGE_EXPECTED_ACCOUNT_ID": "123456789012", "PAGE_CLUSTER_ARN": "cluster",
               "PAGE_MIGRATOR_SECRET_ARN": "secret", "PAGE_READER_SECRET_ARN": "reader",
               "PAGE_FEEDBACK_WRITER_SECRET_ARN": "writer", "PAGE_OWNER_ISSUER": "issuer",
               "PAGE_OWNER_SUB": "subject", "PAGE_OWNER_USER_POOL_ID": "pool"}
        session = types.SimpleNamespace(client=lambda _: Mock())
        with patch.dict(os.environ, env), patch.dict(sys.modules, {
                "prepare_reader": types.SimpleNamespace(credential_session=lambda: session)}), \
             patch.object(links, "preflight", side_effect=RuntimeError("private secret value")), \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            exit_code = links.safe_main(["inspect", "--link", self.link])
        self.assertNotIn("private secret value", stderr.getvalue())
        self.assertEqual(1, exit_code)

    def test_preflight_requires_v35_after_existing_verified_owner_checks(self):
        values = ("123456789012", "arn:aws:rds:us-east-1:123456789012:cluster:synthetic",
                  "migrator", "reader", "writer", "issuer", "subject", "pool")
        with patch.object(links.prepare_accounts, "preflight") as foundation:
            self.rds.execute_statement.side_effect = lambda **_: {
                "records": [[{"stringValue": "0"}]]}
            with self.assertRaisesRegex(RuntimeError, "V35 migration"):
                links.preflight(Mock(), Mock(), Mock(), self.rds, values)
            foundation.assert_called_once()
            self.assertEqual(1, self.rds.execute_statement.call_count)

    def test_configured_bot_mismatch_stops_before_credentials(self):
        with patch.dict(os.environ, {"TELEGRAM_EXPECTED_BOT_ID": "123",
                                  "TELEGRAM_BOT_USERNAME": "Synthetic_bot"}), \
             patch.object(links.prepare_accounts, "preflight") as foundation, \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(1, links.safe_main(["issue", "--bot", "124",
                "--bot-username", "Synthetic_bot", "--user", "456", "--account", self.account,
                "--purpose", "OWNER_CONNECT"]))
        foundation.assert_not_called()
        self.assertIn("operation stopped", stderr.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
