"""Offline bootstrap exception contracts with the real installed SDK."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).parent))
import prepare_reader
import prepare_feedback


class BootstrapSdkTest(unittest.TestCase):
    def test_resource_not_found_is_the_only_accepted_secret_error(self):
        for module in (prepare_reader, prepare_feedback):
            with self.subTest(module=module.__name__, code="ResourceNotFoundException"):
                client = Mock()
                client.describe_secret.side_effect = ClientError(
                    {"Error": {"Code": "ResourceNotFoundException", "Message": "synthetic"}}, "DescribeSecret")
                self.assertIsNone(module.secret_absent(client))
                client.describe_secret.assert_called_once()
            for code in ("AccessDeniedException", "ThrottlingException", "InvalidRequestException"):
                with self.subTest(module=module.__name__, code=code):
                    error = ClientError({"Error": {"Code": code, "Message": "synthetic"}}, "DescribeSecret")
                    client = Mock()
                    client.describe_secret.side_effect = error
                    with self.assertRaises(ClientError) as caught:
                        module.secret_absent(client)
                    self.assertIs(error, caught.exception)

    def test_existing_secret_and_non_sdk_failures_are_not_silenced(self):
        for module in (prepare_reader, prepare_feedback):
            with self.subTest(module=module.__name__):
                client = Mock()
                client.describe_secret.return_value = {}
                with self.assertRaisesRegex(RuntimeError, "secret already exists"):
                    module.secret_absent(client)
                error = RuntimeError("synthetic transport failure")
                client.describe_secret.side_effect = error
                with self.assertRaises(RuntimeError) as caught:
                    module.secret_absent(client)
                self.assertIs(error, caught.exception)

    def test_sdk_first_and_fixture_first_imports_keep_real_exception_identity(self):
        fixtures = ("infra.page.test_prepare_reader", "infra.page.test_prepare_feedback",
                    "infra.page.test_upgrade_reader", "infra.page.test_sql_integration")
        # Separate processes exercise cold import orders without replacing global
        # SDK/helper modules or leaking test patches into other test classes.
        code = """
import importlib, sys
from unittest.mock import Mock
for name in sys.argv[1:]:
    importlib.import_module(name)
import boto3, botocore.exceptions
assert boto3.__file__ and botocore.exceptions.__file__
real_error = botocore.exceptions.ClientError
reader_tests = importlib.import_module('infra.page.test_prepare_reader')
feedback_tests = importlib.import_module('infra.page.test_prepare_feedback')
upgrade_tests = importlib.import_module('infra.page.test_upgrade_reader')
sql_tests = importlib.import_module('infra.page.test_sql_integration')
assert reader_tests.reader.ClientError is real_error
assert feedback_tests.feedback.ClientError is real_error
assert feedback_tests.feedback.base is upgrade_tests.upgrade.reader is sql_tests.reader
assert sql_tests.feedback is feedback_tests.feedback
for error_code in ('ResourceNotFoundException', 'AccessDeniedException'):
    error = reader_tests.FakeClientError(error_code)
    assert isinstance(error, real_error)
    assert error.response['Error']['Code'] == error_code
    for module in (reader_tests.reader, feedback_tests.feedback):
        client = Mock()
        client.describe_secret.side_effect = error
        if error_code == 'ResourceNotFoundException':
            assert module.secret_absent(client) is None
        else:
            try:
                module.secret_absent(client)
            except real_error as caught:
                assert caught is error
            else:
                raise AssertionError('Unexpected SDK failure was swallowed')
"""
        orders = (("boto3", "botocore.exceptions", *fixtures),
                  (*reversed(fixtures), "boto3", "botocore.exceptions"))
        for order in orders:
            with self.subTest(first=order[0]):
                result = subprocess.run([sys.executable, "-c", code, *order],
                    cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, timeout=15,
                    env={**os.environ, "AWS_EC2_METADATA_DISABLED": "true"})
                self.assertEqual(0, result.returncode, result.stderr)


if __name__ == "__main__":
    unittest.main()
