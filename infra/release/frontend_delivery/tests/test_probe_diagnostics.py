"""Offline regression coverage for bounded A9 diagnostics."""
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from .. import probe
from ..compatibility import CHECKS

PRIVATE = 'https://private.test/path?credential=sample-cookie-or-payload'


class ProbeDiagnosticsTest(unittest.TestCase):
    def messages(self, output):
        self.assertNotIn(PRIVATE, output.getvalue())
        lines = output.getvalue().splitlines()
        self.assertTrue(all(line.startswith('A9_DIAGNOSTIC ') and len(line) < 1024 for line in lines))
        return [json.loads(line.removeprefix('A9_DIAGNOSTIC ')) for line in lines]

    def read_browser(self, output, error='', status=0, **mode):
        with patch.object(probe.subprocess, 'run', return_value=SimpleNamespace(
                stdout=output, stderr=error.encode(), returncode=status)):
            return probe.run_browser(Path('/synthetic'), 'chrome', 'node', 'http://127.0.0.1:8080', **mode)

    def test_browser_failure_snapshots_original_status_and_allowlists_code(self):
        browser = dict(version='123.0.0.0', checks={'owner-read-boundary': 'pass',
                        'skills-inventory': 'fail', 'not-an-allowed-check': PRIVATE})
        out = io.StringIO()
        with redirect_stderr(out):
            actual, status = self.read_browser(json.dumps(browser).encode(),
                                               f'blocked: {PRIVATE}\nPROBE_CONTROL_MISSING: {PRIVATE}\n', 1)
        self.assertEqual((browser, 1), (actual, status))
        self.assertEqual([dict(category='browser_check', phase='react', code='PROBE_CONTROL_MISSING',
                               checks={'owner-read-boundary': 'pass', 'skills-inventory': 'fail'})],
                         self.messages(out))

    def test_server_postcondition_failure_is_independent_of_browser_status(self):
        checks = {name: 'pass' for name in CHECKS}
        provider = SimpleNamespace(partitions={'NORMAL', 'EXCLUDED'}, inventory_reads=1,
                                   inventory_contract_failed=False, accepted=[None, None], writes=2)
        out = io.StringIO()
        with redirect_stderr(out):
            self.read_browser(json.dumps(dict(version='123.0.0.0', checks=checks)).encode(), PRIVATE)
            probe.react_postconditions(provider, checks, extended=False)
        self.assertEqual('fail', checks['protected-write-idempotent-retry'])
        self.assertEqual([dict(category='server_postcondition', phase='react', submissions=2, persisted_writes=2,
                               checks={'protected-write-idempotent-retry': 'fail'})], self.messages(out))

    def test_browser_timeout_process_failure_and_invalid_report_stay_distinct(self):
        cases = [
            (b'', f'captured: {PRIVATE}', 70, 'browser_process'),
            (PRIVATE.encode(), '', 0, 'report_validation'),
            (b' ' * (probe.BROWSER_OUTPUT_LIMIT + 1), '', 0, 'report_validation'),
            (b'', f'{PRIVATE}\nPROBE_BROWSER_TIMEOUT\n', 1, 'browser_timeout'),
        ]
        for body, error, status, category in cases:
            with self.subTest(category=category), redirect_stderr(out := io.StringIO()):
                with self.assertRaises(probe.DiagnosedFailure):
                    self.read_browser(body, error, status, embedded=True)
                self.assertEqual([(category, 'embedded')],
                                 [(row['category'], row['phase']) for row in self.messages(out)])
        with redirect_stderr(out := io.StringIO()), patch.object(
                probe.subprocess, 'run', side_effect=subprocess.TimeoutExpired([PRIVATE], 55, stderr=PRIVATE)):
            with self.assertRaises(probe.DiagnosedFailure):
                probe.run_browser(Path('/synthetic'), 'chrome', 'node', 'http://127.0.0.1:8080')
        self.assertEqual([dict(category='browser_timeout', phase='react')], self.messages(out))

    def test_invalid_attestation_report_emits_only_allowed_checks(self):
        browser = dict(version=PRIVATE, checks={'owner-read-boundary': 'fail', 'private-key': PRIVATE})
        out = io.StringIO()
        with redirect_stderr(out), self.assertRaises(probe.DiagnosedFailure):
            probe.build_report({}, {}, {}, browser, 0, 4)
        self.assertEqual([dict(category='report_validation', phase='report',
                               checks={'owner-read-boundary': 'fail'})], self.messages(out))

    def test_failed_checks_are_not_passed_report(self):
        execution = dict(mode=probe.SYNTHETIC, controller_sha='a'*40, workflow_ref=None, workflow_id=None,
                         run_id=None, attempt=None, created_at='2026-01-01T00:00:00Z')
        checks = {name: 'pass' for name in CHECKS}
        checks['skills-inventory'] = 'fail'
        browser = dict(version='123.0.0.0', checks=checks)
        fixtures = dict.fromkeys(probe.FIXTURE_PATHS, 'a'*64)
        self.assertFalse(probe.build_report({}, execution, fixtures, browser, 0, 2)['passed'])
