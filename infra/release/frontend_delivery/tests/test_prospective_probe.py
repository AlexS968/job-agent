"""Verify the prospective runner consumes the approved package and frontend bytes."""
from io import BytesIO
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from ...core import package
from ..probe import check_report
from ..prospective_package_read import reconstruct_page
from ..core import DeliveryError, digest, encoded
from ..prospective_probe import PROSPECTIVE_CHECKS, materialize_unchanged, prepare, verify_origin, verify_release_report


class ProspectiveInputsTest(unittest.TestCase):
    def test_exact_package_and_consumer_bindings_reject_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            inputs = Path(folder)
            package('.', 'page', inputs / 'page.zip')
            with ZipFile(inputs / 'session.zip', 'w') as archive:
                for name in ('session_handler.py', 'session_store.py'):
                    archive.write(Path('infra/page/session', name), name)
            assets = {'index.html': b'html', 'app.js': b'script', 'style.css': b'css'}
            for name, content in assets.items():
                (inputs / name).write_bytes(content)
            revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
            identity = {'revision': revision, 'pointer': {'version': 'a' * 64, 'hashes': {
                name: digest(content) for name, content in assets.items()}}, 'packages': {
                key: digest((inputs / (key + '.zip')).read_bytes()) for key in ('page', 'session')}}
            self.assertEqual(assets, prepare(inputs / 'first', inputs, identity))
            (inputs / 'app.js').write_bytes(b'changed script')
            with self.assertRaisesRegex(DeliveryError, 'PROSPECTIVE_INPUT_CHANGED'):
                prepare(inputs / 'changed-client', inputs, identity)
            (inputs / 'app.js').write_bytes(assets['app.js'])
            (inputs / 'page.zip').write_bytes(b'changed package')
            with self.assertRaisesRegex(DeliveryError, 'PROSPECTIVE_INPUT_CHANGED'):
                prepare(inputs / 'changed-package', inputs, identity)

    def test_incompatible_report_and_replaced_pointer_fail_before_release(self):
        revision = 'a' * 40
        artifacts = {key: {'sha256': digit * 64} for key, digit in [('page', 'b'), ('session', 'c')]}
        pointer = {'version': 'd' * 64, 'hashes': {}}
        identity = dict(revision=revision, pointer=pointer, pointer_etag='pointer-etag',
                        sources={key: dict(revision=revision, run=1) for key in artifacts},
                        packages={key: item['sha256'] for key, item in artifacts.items()})
        fixtures = {'provider-test.py': 'e' * 64}
        report = dict(passed=True, browser_version='158.0.0', identity=identity, fixtures=fixtures,
                      checks={name: 'pass' for name in PROSPECTIVE_CHECKS})
        with patch('infra.release.frontend_delivery.prospective_probe.fixture_hashes', return_value=fixtures):
            self.assertEqual(identity, verify_release_report(report, revision, artifacts, pointer, 'pointer-etag'))
            bad = {**report, 'checks': {**report['checks'], 'source-report': 'fail'}}
            with self.assertRaisesRegex(DeliveryError, 'PROSPECTIVE_COMPATIBILITY_FAILED'):
                verify_release_report(bad, revision, artifacts, pointer, 'pointer-etag')
            with self.assertRaisesRegex(DeliveryError, 'PROSPECTIVE_RELEASE_INPUT_CHANGED'):
                verify_release_report(report, revision, artifacts, pointer, 'changed-etag')

    def test_isolated_job_provenance_rejects_marker_substitution(self):
        controller = 'a' * 40
        report = {'execution': dict(run=1, attempt=2, controller=controller)}
        api = Mock()
        run = dict(id=1, run_attempt=2, path='.github/workflows/production-release.yml',
                   event='workflow_run', repository={'id': 1414298987}, head_branch='main', head_sha=controller)
        job = dict(id=42, run_id=1, name='Check prospective backend against live React',
                   conclusion='success', status='completed', head_sha=controller)
        jobs = dict(total_count=1, jobs=[job])
        for marker in (digest(encoded(report)), 'b' * 64):
            api.get.side_effect = [run, jobs]
            api.publication_log.return_value = ("timestamp print('JOB_AGENT_' + 'PROSPECTIVE_REPORT ' + digest(raw))\n"
                                                "timestamp JOB_AGENT_PROSPECTIVE_REPORT " + marker)
            if marker == digest(encoded(report)):
                verify_origin(report, api)
            else:
                with self.assertRaisesRegex(DeliveryError, 'PROSPECTIVE_REPORT_PROVENANCE_INVALID'):
                    verify_origin(report, api)

    def test_expired_ci_artifact_uses_exact_immutable_object_and_checks_bytes(self):
        raw = b'unchanged private page ZIP'
        key = 'runs/' + 'a' * 40 + '/page.zip'
        identity = dict(sources={'page': {'object_key': key}, 'session': {'revision': 'b' * 40, 'run': 59}},
                        packages={'page': digest(raw)})
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            missing = Mock(side_effect=FileNotFoundError)
            with self.assertRaises(FileNotFoundError):
                materialize_unchanged(identity, output, missing)
            corrupt = Mock(return_value=BytesIO(b'corrupt'))
            with self.assertRaisesRegex(DeliveryError, 'PROSPECTIVE_INPUT_CHANGED'):
                materialize_unchanged(identity, output, corrupt)
            exact = Mock(return_value=BytesIO(raw))
            materialize_unchanged(identity, output, exact)
            exact.assert_called_once_with('release/' + key)
            self.assertEqual(raw, (output / 'page.zip').read_bytes())
            self.assertFalse((output / 'session.zip').exists())

    def test_report_contract_rejects_missing_fields_wrong_count_type_and_enum(self):
        source = dict(total=7, asOf='2026-10-31T12:00:00Z',
                      channels=[dict(channel='LINKEDIN', vacancies=7)])
        month = lambda number: dict(total=number, sources=[dict(channel='LINKEDIN', vacancies=number)])
        market = dict(coverage='UNKNOWN', months=[month(3), month(7)])
        check_report('/source-report', source)
        check_report('/market-analysis', market)
        for route, bad in [
                ('/source-report', {**source, 'asOf': None}),
                ('/source-report', {**source, 'channels': [{'channel': 'LINKEDIN', 'vacancies': '7'}]}),
                ('/market-analysis', {**market, 'coverage': 'COMPLETE'}),
                ('/market-analysis', {**market, 'months': [month(3), month(True)]})]:
            with self.subTest(route=route, value=bad), self.assertRaises(DeliveryError):
                check_report(route, bad)

    def test_page_reconstruction_only_reuses_identical_package(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            package('.', 'page', root / 'baseline.zip')
            revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
            key = f'runs/{revision}/page.zip'
            baseline = (root / 'baseline.zip').read_bytes()
            self.assertTrue(reconstruct_page(key, root / 'recovered.zip', digest(baseline)))
            self.assertEqual(baseline, (root / 'recovered.zip').read_bytes())
            self.assertFalse(reconstruct_page(key, root / 'other.zip', '0' * 64))
            self.assertFalse((root / 'other.zip').exists())
