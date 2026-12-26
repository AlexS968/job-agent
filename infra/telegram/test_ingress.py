"""Offline ingress admission, precedence and queue normalization tests."""

import base64
import json
import unittest
from unittest.mock import Mock, patch

import telegram_ingress as ingress


class IngressTest(unittest.TestCase):
    def setUp(self):
        self.time = [1000]
        self.ssm = Mock()
        self.ssm.get_parameters.return_value = {"Parameters": [
            {"Name": "/secret", "Value": "synthetic_Secret-123", "Type": "SecureString"},
            {"Name": "/allow", "Value": '["456"]', "Type": "SecureString"}],
            "InvalidParameters": []}
        self.sqs = Mock()
        self.sqs.send_message.return_value = {"MessageId": "synthetic"}
        self.app = ingress.Ingress("123", "/secret", "/allow", "synthetic-queue",
            ssm=self.ssm, sqs=self.sqs, wall=lambda: self.time[0],
            monotonic=lambda: self.time[0])

    def event(self, text="/status", user=456, update=9):
        command = text.split(" ", 1)[0]
        message = {"message_id": 77, "date": 1000, "from": {"id": user, "is_bot": False},
            "chat": {"id": user, "type": "private"}, "text": text,
            "entities": [{"type": "bot_command", "offset": 0, "length": len(command)}]}
        return {"headers": {"Content-Type": "application/json; charset=utf-8",
            "X-Telegram-Bot-Api-Secret-Token": "synthetic_Secret-123"},
            "body": json.dumps({"update_id": update, "message": message}),
            "isBase64Encoded": False}

    def test_both_gateway_hosts_require_the_same_webhook_secret(self):
        for host in ("abc123def4.execute-api.us-east-1.amazonaws.com", "jobs.alexsablin.dev"):
            event = self.event()
            event.update(version="2.0", rawPath="/telegram/webhook",
                         requestContext={"domainName": host, "http": {"method": "POST"}})
            header = "X-Telegram-Bot-Api-Secret-Token"
            secret = event["headers"].pop(header)
            self.sqs.reset_mock()
            self.assertEqual(403, self.app.handle(event)["statusCode"])
            event["headers"][header] = "incorrect"
            self.assertEqual(403, self.app.handle(event)["statusCode"])
            self.sqs.send_message.assert_not_called()
            event["headers"][header] = secret
            self.assertEqual(200, self.app.handle(event)["statusCode"])
            self.sqs.send_message.assert_called_once()

    def test_precedence_and_no_ssm_for_missing_header(self):
        event = self.event()
        event["body"] = "%%%"
        event["isBase64Encoded"] = True
        event["headers"].pop("X-Telegram-Bot-Api-Secret-Token")
        self.assertEqual(400, self.app.handle(event)["statusCode"])
        event["body"] = "{}"
        event["isBase64Encoded"] = False
        self.assertEqual(403, self.app.handle(event)["statusCode"])
        self.ssm.get_parameters.assert_not_called()
        event["headers"]["x-telegram-bot-api-secret-token"] = "wrong"
        self.assertEqual(403, self.app.handle(event)["statusCode"])
        self.assertEqual(1, self.ssm.get_parameters.call_count)
        self.sqs.send_message.assert_not_called()

    def test_normalized_queue_body_has_no_raw_token_or_text(self):
        token = "A" * 43
        event = self.event("/start " + token)
        event["body"] = base64.b64encode(event["body"].encode()).decode()
        event["isBase64Encoded"] = True
        self.assertEqual(200, self.app.handle(event)["statusCode"])
        submitted = self.sqs.send_message.call_args.kwargs
        payload = json.loads(submitted["MessageBody"])
        self.assertEqual({"v", "bot_id", "update_id", "kind", "user_id", "private_chat_id",
                          "message_date", "token_digest"}, set(payload))
        self.assertEqual("START_LINK", payload["kind"])
        self.assertNotIn(token, submitted["MessageBody"])
        self.assertNotIn("/start", submitted["MessageBody"])
        self.assertEqual("123:456", submitted["MessageGroupId"])
        self.assertEqual("123:9", submitted["MessageDeduplicationId"])
        self.assertEqual(1, self.ssm.get_parameters.call_count)

    def test_grammar_bool_ids_duplicate_json_and_unsupported_types(self):
        for text in ("/start  " + "A" * 43, "/start " + "A" * 43 + " ",
                     "/start@bot", "/status x", "/start " + "A" * 42):
            self.assertEqual(200, self.app.handle(self.event(text))["statusCode"])
        for field in ("update_id", "message"):
            event = self.event()
            data = json.loads(event["body"])
            if field == "update_id":
                data[field] = True
            else:
                data[field]["from"]["id"] = True
            event["body"] = json.dumps(data)
            self.assertEqual(400, self.app.handle(event)["statusCode"])
        event = self.event()
        event["body"] = '{"update_id":9,"update_id":10,"message":{}}'
        self.assertEqual(400, self.app.handle(event)["statusCode"])
        event = self.event()
        event["body"] = '{"update_id":9,"edited_message":{}}'
        self.assertEqual(200, self.app.handle(event)["statusCode"])
        event = self.event()
        data = json.loads(event["body"])
        data["message"]["forward_origin"] = {}
        event["body"] = json.dumps(data)
        self.assertEqual(200, self.app.handle(event)["statusCode"])
        self.sqs.send_message.assert_not_called()

    def test_unsupported_message_forms_are_silent_after_authentication(self):
        cases = (
            ("group", lambda message: message["chat"].update(type="group")),
            ("missing_sender", lambda message: message.pop("from")),
            ("bot_sender", lambda message: message["from"].update(is_bot=True)),
            ("identity_mismatch", lambda message: message["chat"].update(id=999)),
            ("long_allowed", lambda message: message.update(text="/status" + "x" * 251)),
        )
        for label, change in cases:
            with self.subTest(case=label):
                event = self.event()
                data = json.loads(event["body"])
                change(data["message"])
                event["body"] = json.dumps(data)
                self.assertEqual(200, self.app.handle(event)["statusCode"])
        event = self.event(user=457)
        data = json.loads(event["body"])
        data["message"]["text"] = "/status" + "x" * 251
        event["body"] = json.dumps(data)
        self.assertEqual(200, self.app.handle(event)["statusCode"])
        self.sqs.send_message.assert_not_called()

    def test_group_and_supergroup_negative_chat_ids_are_unsupported(self):
        for chat_type in ("group", "supergroup"):
            for user in (456, 457):  # Both admitted and non-admitted senders.
                with self.subTest(chat_type=chat_type, user=user):
                    event = self.event(user=user)
                    update = json.loads(event["body"])
                    update["message"]["chat"] = {
                        "id": -1001234567890, "type": chat_type}
                    event["body"] = json.dumps(update)
                    self.assertEqual(200, self.app.handle(event)["statusCode"])
                    self.sqs.send_message.assert_not_called()

    def test_size_age_admission_cache_and_fail_closed_refresh(self):
        event = self.event()
        event["body"] = "x" * 65537
        self.assertEqual(400, self.app.handle(event)["statusCode"])
        event = self.event(user=457)
        self.assertEqual(200, self.app.handle(event)["statusCode"])
        self.sqs.send_message.assert_not_called()
        event = self.event()
        data = json.loads(event["body"])
        data["message"]["date"] = 1061
        event["body"] = json.dumps(data)
        self.assertEqual(400, self.app.handle(event)["statusCode"])
        self.time[0] = 1061
        self.ssm.get_parameters.side_effect = TimeoutError("synthetic-private-value")
        self.assertEqual(503, self.app.handle(self.event())["statusCode"])
        self.assertEqual(2, self.ssm.get_parameters.call_count)

    def test_bad_secret_before_cache_expiry_does_not_refresh(self):
        self.assertEqual(200, self.app.handle(self.event())["statusCode"])
        event = self.event()
        event["headers"]["X-Telegram-Bot-Api-Secret-Token"] = "wrong"
        self.time[0] = 1059
        self.assertEqual(403, self.app.handle(event)["statusCode"])
        self.assertEqual(1, self.ssm.get_parameters.call_count)

    def test_no_database_client_and_missing_ssm_parameter(self):
        self.ssm.get_parameters.return_value["InvalidParameters"] = ["/allow"]
        with patch.object(ingress, "sdk_client", side_effect=AssertionError("unexpected client")):
            self.assertEqual(503, self.app.handle(self.event())["statusCode"])
        self.sqs.send_message.assert_not_called()

    def test_invalid_allowlist_or_queue_uncertainty_returns_503(self):
        event = self.event()
        self.ssm.get_parameters.return_value["Parameters"][1]["Value"] = '["456","456"]'
        self.assertEqual(503, self.app.handle(event)["statusCode"])
        self.ssm.get_parameters.return_value["Parameters"][1]["Value"] = '["456"]'
        self.sqs.send_message.side_effect = TimeoutError("synthetic-private-value")
        self.assertEqual(503, self.app.handle(event)["statusCode"])
        self.assertEqual(1, self.ssm.get_parameters.call_args.kwargs["WithDecryption"])

    def test_sdk_configuration_has_one_total_attempt(self):
        fake_config = Mock(side_effect=lambda **kwargs: kwargs)
        with patch.dict("sys.modules", {"boto3": Mock(client=lambda name, config: (name, config)),
                                        "botocore": Mock(),
                                        "botocore.config": Mock(Config=fake_config)}):
            self.assertEqual(("ssm", {"connect_timeout": 2, "read_timeout": 3,
                "retries": {"total_max_attempts": 1}}), ingress.sdk_client("ssm", 2, 3))


if __name__ == "__main__":
    unittest.main()
