"""Verify declared archive sources can be imported without side effects."""

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


TERRAFORM = pathlib.Path(__file__).resolve().parents[1]
SOURCE = (TERRAFORM / "telegram.tf").read_text()
RUNTIME = TERRAFORM.parent / "telegram"


def archive_files(name):
    start = SOURCE.index(f'data "archive_file" "{name}" {{')
    end = SOURCE.index('\n}', start)
    declaration = SOURCE[start:end]
    return re.findall(r'filename = "([^"]+)"', declaration)


class TelegramPackagingTest(unittest.TestCase):
    def test_exact_sources_and_isolated_imports(self):
        declared = {
            "telegram_ingress": ["telegram_ingress.py", "telegram_shared.py"],
            "telegram_worker": ["telegram_worker.py", "telegram_shared.py", "telegram_http.py", "telegram_messages.py", "telegram_browsing.py", "telegram_decisions.py"],
        }
        for name, expected in declared.items():
            with self.subTest(name=name):
                self.assertEqual(expected, archive_files(name))
                with tempfile.TemporaryDirectory() as directory:
                    for filename in expected:
                        shutil.copyfile(RUNTIME / filename, pathlib.Path(directory) / filename)
                    code = '''
import builtins, socket, sys
real_import = builtins.__import__
def guarded_import(name, *args, **kwargs):
    if name == "boto3" or name.startswith("botocore"):
        raise AssertionError("client import during handler import")
    return real_import(name, *args, **kwargs)
builtins.__import__ = guarded_import
def no_network(*args, **kwargs):
    raise AssertionError("network during handler import")
socket.socket.connect = no_network
socket.socket.connect_ex = no_network
sys.path.insert(0, sys.argv[1])
module = __import__(sys.argv[2])
assert callable(module.lambda_handler)
'''
                    result = subprocess.run(
                        [sys.executable, "-I", "-c", code, directory, name],
                        capture_output=True, text=True, timeout=15, check=False,
                    )
                    self.assertEqual(0, result.returncode, result.stderr)


if __name__ == "__main__":
    unittest.main()
