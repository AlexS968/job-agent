import base64
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from infra.release.tests.test_release_flow import MemoryStore
from ..compatibility import reduced_deployment, verify_frozen_deployment
from ..core import DeliveryError, digest, encoded
from ..cutover import DEPLOYED, initialize

ROOT = Path(__file__).resolve().parents[4]


class BootstrapTest(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.page = Mock()
        self.page.get_function_configuration.side_effect = lambda FunctionName: {
            'FunctionName': FunctionName, 'State': 'Active', 'LastUpdateStatus': 'Successful',
            'CodeSha256': base64.b64encode(bytes(32)).decode(), 'RevisionId': 'one'}
        last = {'revision': DEPLOYED, 'artifacts': {'page': {'sha256': '00' * 32}}}
        manifest = dict(last, ci_run=42)
        self.store.put('last.json', encoded(last))
        self.store.put(f'runs/{DEPLOYED}/manifest.json', encoded(manifest))
        self.journal = {'revision': DEPLOYED, 'phase': 'complete', 'acl_verified': True,
                        'approval': {'manifest_sha256': digest(encoded(manifest)), 'revision': DEPLOYED},
                        'operations': {'apply': {'status': 'done'}}}
        self.store.record(DEPLOYED, self.journal)
        self.args = self.store, self.page, Mock()

    def test_resume_after_receipt_write_verifies_exact_etag_and_frozen_inputs(self):
        record = self.store.record

        def interrupt(*args):
            if self.store.get('frontend/backend.json')[0]:
                raise TimeoutError
            return record(*args)

        self.store.record = interrupt
        with self.assertRaises(TimeoutError):
            initialize(*self.args)
        original = self.store.json('frontend/backend.json')
        self.store.record = record
        initialize(*self.args)
        initialize(*self.args)
        self.assertEqual(original, self.store.json('frontend/backend.json'))
        journal, _ = self.store.journal(DEPLOYED)
        frozen = reduced_deployment(*original, journal)
        self.assertEqual(DEPLOYED, verify_frozen_deployment(frozen, digest(encoded(frozen)))['revision'])
        self.assertEqual(digest(encoded(self.journal)),
                         journal['operations']['frontend_backend_receipt']['completed_journal_sha256'])
        self.store.put('frontend/backend.json', encoded(original[0]), original[1])
        with self.assertRaises(DeliveryError):
            initialize(*self.args)

    def test_incomplete_or_unbound_deployment_cannot_initialize(self):
        for mutation in ({'phase': 'verified'}, {'acl_verified': False},
                         {'approval': {'revision': DEPLOYED, 'manifest_sha256': '0' * 64}}):
            self.store.record(DEPLOYED, self.journal | mutation, self.store.journal(DEPLOYED)[1])
            with self.assertRaisesRegex(DeliveryError, 'DEPLOYMENT_MISMATCH'):
                initialize(*self.args)
            self.assertIsNone(self.store.get('frontend/backend.json')[0])

    def test_origin_requires_exact_version_bytes_no_store_and_csp(self):
        from unittest.mock import patch, MagicMock
        from ..workflow_entry import site_verifier, CSP

        version = 'a' * 64
        pointer = {'version': version, 'hashes': {key: digest(b'asset')
                   for key in ('index.html', 'app.js', 'style.css')}}
        with patch('infra.release.frontend_delivery.workflow_entry.build_opener') as opener:
            response = MagicMock(status=200, headers={'X-Frontend-Version': version,
                                 'Cache-Control': 'no-store', 'Content-Security-Policy': CSP})
            response.read.return_value = b'asset'
            opener.return_value.open.return_value.__enter__.return_value = response
            verify = site_verifier('https://test.invalid')
            verify(pointer)
            self.assertEqual(3, opener.return_value.open.call_count)
            for key in response.headers:
                with patch.dict(response.headers, {key: 'wrong'}), self.assertRaises(DeliveryError):
                    verify(pointer)
            response.read.return_value = b'other'
            with self.assertRaises(DeliveryError):
                verify(pointer)

    def test_optional_key_requires_positive_missing_evidence(self):
        from ..store import S3Store
        client = Mock()
        store = S3Store(client, 'synthetic')
        client.list_objects_v2.return_value = {'KeyCount': 0, 'IsTruncated': False}
        self.assertEqual((None, None), store.get('active.json'))
        client.get_object.assert_not_called()
        client.list_objects_v2.return_value = {'KeyCount': 1}
        client.get_object.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            store.get('active.json')

    def test_all_production_writers_share_the_apply_interval(self):
        def workflow(name):
            return json.loads((ROOT / '.github/workflows' / (name + '.yml')).read_text())
        queue = workflow('production-release')['concurrency']
        for job in [workflow('frontend-serving-mode')['jobs']['change_mode'],
                    workflow('frontend-delivery')['jobs']['mutate'],
                    *workflow('frontend-bootstrap')['jobs'].values()]:
            self.assertEqual(queue, job['concurrency'])
            self.assertEqual('production', job['environment'])
        probe = workflow('frontend-compatibility')['jobs']['probe']
        self.assertNotIn('id-token', json.dumps(probe))
        self.assertNotIn('secrets.', json.dumps(probe))
        self.assertIn('unshare --net', json.dumps(probe))
