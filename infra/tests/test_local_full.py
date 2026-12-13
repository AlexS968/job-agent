"""Cheap runner control-flow checks, without Docker, SDK calls or application suites."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from infra.tests.local_full import Runner


class LocalFullRunnerTest(unittest.TestCase):
    def test_failure_does_not_prevent_independent_group_and_logs_exit_codes(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);runner=Runner(root,root,dict(os.environ))
            failed=runner.group('failed',[sys.executable,'-c','import sys;print("failed group output");sys.exit(3)'])
            passed=runner.group('independent',[sys.executable,'-c','print("independent group output")'])
            self.assertEqual(('FAIL',3),(failed['status'],failed['exit_code']))
            self.assertEqual(('PASS',0),(passed['status'],passed['exit_code']))
            self.assertIn('failed group output',(root/'failed.log').read_text())
            self.assertIn('independent group output',(root/'independent.log').read_text())
            self.assertTrue(runner.incomplete())

    def test_blocked_and_skipped_are_incomplete_and_do_not_execute(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);runner=Runner(root,root,dict(os.environ))
            row=runner.group('blocked',[sys.executable,'-c','raise AssertionError("must not execute")'],needs=[(False,'missing local image')])
            self.assertEqual('BLOCKED',row['status']);self.assertIsNone(row['exit_code'])
            runner.deadline=0
            skipped=runner.group('unreached',[sys.executable,'-c','raise AssertionError("must not execute")'])
            self.assertEqual('SKIPPED',skipped['status'])
            self.assertTrue(runner.incomplete())
            self.assertIn('missing local image',(root/'blocked.log').read_text())

    def test_zero_exit_with_skipped_or_empty_suite_is_not_success(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);runner=Runner(root,root,dict(os.environ))
            skipped=runner.group('postgres-reverse',[sys.executable,'-c','print("Ran 3 tests\\nOK (skipped=1)")'])
            empty=runner.group('bootstrap',[sys.executable,'-c','print("Ran 0 tests\\nOK")'])
            self.assertEqual('FAIL',skipped['status']);self.assertEqual('FAIL',empty['status'])
            self.assertEqual(0,skipped['exit_code']);self.assertEqual(0,empty['exit_code'])
            self.assertTrue(runner.incomplete())
