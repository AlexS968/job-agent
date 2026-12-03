"""Offline HTTPS classification and no-secret traceback tests."""

import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import Mock, patch

import telegram_http as http
import telegram_worker as worker
from telegram_messages import MESSAGES, render


class Response:
    def __init__(self, status, body):
        self.status = status
        self.body = body
        self.position = 0

    def read(self, length):
        chunk = self.body[self.position:self.position + length]
        self.position += len(chunk)
        return chunk


class Connection:
    def __init__(self, status=200, body=b'{"ok":true,"result":{"message_id":9}}'):
        self.sock = Mock()
        self.response = Response(status, body)
        self.request_call = None
        self.connect_error = None
        self.request_error = None

    def connect(self):
        if self.connect_error:
            raise self.connect_error

    def request(self, *args, **kwargs):
        self.request_call = (args, kwargs)
        if self.request_error:
            raise self.request_error

    def getresponse(self):
        return self.response

    def close(self):
        pass


class HttpTest(unittest.TestCase):
    def send(self, connection):
        host = []
        def factory(name, timeout):
            host.append((name, timeout))
            return connection
        result = http.send_message("123:synthetic_token", "123", 456, "Synthetic message",
            True, 1020, lambda: 1000, connection_factory=factory)
        self.assertEqual([("api.telegram.org", 3)], host)
        return result

    def test_success_and_code_protection(self):
        connection = Connection()
        self.assertEqual(("DELIVERED", 9, None, "OK"), self.send(connection))
        args, kwargs = connection.request_call
        self.assertEqual(("POST", "/bot123:synthetic_token/sendMessage"), args[:2])
        self.assertTrue(json.loads(kwargs["body"])["protect_content"])
        self.assertNotIn("parse_mode", json.loads(kwargs["body"]))

    def test_connect_failure_proven_and_post_request_ambiguous(self):
        connection = Connection()
        connection.connect_error = TimeoutError("synthetic-secret")
        self.assertEqual("PROVEN_NOT_DELIVERED", self.send(connection)[0])
        connection = Connection()
        connection.request_error = TimeoutError("synthetic-secret")
        self.assertEqual("AMBIGUOUS", self.send(connection)[0])

    def test_http_and_response_bounds(self):
        cases = ((200, b'{"ok":true,"result":{"message_id":true}}', "AMBIGUOUS"),
                 (429, b'{"ok":false,"error_code":429,"parameters":{"retry_after":61}}',
                  "PROVEN_NOT_DELIVERED"),
                 (429, b'{"ok":false}', "AMBIGUOUS"),
                 (400, b'{}', "PERMANENT"), (401, b'{}', "PERMANENT"),
                 (404, b'{}', "PERMANENT"),
                 (302, b'{}', "AMBIGUOUS"), (500, b'{}', "AMBIGUOUS"),
                 (200, b'x' * 16385, "AMBIGUOUS"))
        for status, body, expected in cases:
            with self.subTest(status=status, body_size=len(body)):
                result = self.send(Connection(status, body))
                self.assertEqual(expected, result[0])
                if status in (401, 404):
                    self.assertEqual("TOKEN_CONFIG", result[3])
                if status == 429 and expected == "PROVEN_NOT_DELIVERED":
                    self.assertEqual(61, result[2])

    def test_invalid_token_and_complete_locales(self):
        self.assertEqual("PERMANENT", http.send_message("999:private", "123", 456,
            "text", False, 1020, lambda: 1000)[0])
        self.assertEqual(5, len(MESSAGES["en"]))
        self.assertEqual(set(MESSAGES["en"]), set(MESSAGES["de"]))
        self.assertEqual(set(MESSAGES["en"]), set(MESSAGES["ru"]))
        self.assertEqual(MESSAGES["en"]["STATUS_ACTIVE"], render("STATUS_ACTIVE", "unknown"))

    def test_owner_approved_code_copy_interpolates_once_in_each_locale(self):
        code = "a" * 64
        for locale in ("en", "de", "ru"):
            with self.subTest(locale=locale):
                result = render("CONNECTION_CODE", locale, code)
                self.assertEqual(1, result.count(code))
                self.assertNotIn("{code}", result)
                self.assertIn("\n\n", result)

    def test_lambda_boundary_never_prints_secret_exception(self):
        event = {"Records": [{"messageId": "synthetic-item", "body": "{}"}]}
        output = io.StringIO()
        with patch.object(worker, "_runtime", None), patch.object(worker, "Worker",
                side_effect=RuntimeError("synthetic-private-token")), redirect_stdout(output), \
                redirect_stderr(output):
            result = worker.lambda_handler(event, None)
        self.assertEqual([{"itemIdentifier": "synthetic-item"}], result["batchItemFailures"])
        self.assertNotIn("synthetic-private-token", output.getvalue())


if __name__ == "__main__":
    unittest.main()
