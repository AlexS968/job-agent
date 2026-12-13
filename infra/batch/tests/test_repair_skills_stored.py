import json
from pathlib import Path
import sys
import tempfile
import unittest
from infra.batch.repair_skills_stored import launch


class SkillsStoredLauncherTest(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name)
        self.freeze=self.root/'freeze.json'
        self.freeze.write_text('{"synthetic":true}')
        self.report=self.root/'report.json'

    def run_child(self,code,timeout=2):
        result=launch([sys.executable,'-c',code],self.freeze,self.report,timeout)
        return result,json.loads(self.report.read_text())

    def test_external_timeout_is_nonzero_and_never_claims_no_writes(self):
        code,report=self.run_child('import time;time.sleep(10)',timeout=.1)
        self.assertEqual(124,code);self.assertEqual('TIMEOUT',report['status'])
        self.assertTrue(report['committedWritesUnknown'])
        self.assertEqual(-9,report['childExitCode'])

    def test_zero_exit_without_verified_report_is_failure(self):
        code,report=self.run_child('pass')
        self.assertNotEqual(0,code);self.assertEqual('FAILED',report['status'])
        self.assertEqual(0,report['childExitCode'])

    def test_child_failure_preserves_exit_code_and_log(self):
        code,report=self.run_child('print("synthetic diagnostic");raise SystemExit(7)')
        self.assertEqual(7,code);self.assertEqual(7,report['childExitCode'])
        self.assertIn('synthetic diagnostic',(self.root/'report.json.log').read_text())

    def test_existing_receipt_is_not_overwritten(self):
        self.report.write_text('prior evidence')
        with self.assertRaises(ValueError):
            launch([sys.executable,'-c','pass'],self.freeze,self.report,2)
        self.assertEqual('prior evidence',self.report.read_text())
