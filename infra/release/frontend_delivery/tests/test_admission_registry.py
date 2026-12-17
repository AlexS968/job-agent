from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ..admission_registry import KEY, apply, plan, production_policy
from ..core import DeliveryError, WriteUnknown, digest, encoded
from ..store import LocalStore

CONTROLLER = 'a' * 40
FIRST = dict(candidate='b' * 64, backend='c' * 40, archive_sha256='d' * 64, probe_sha='e' * 40)
SECOND = dict(FIRST, candidate='f' * 64)
PROOF = dict(a5_etag='synthetic-receipt-etag', proof='1' * 64, schema=4)


class AdmissionTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = LocalStore(Path(folder.name) / 'objects.db')

    def request(self, action, pair):
        return plan(self.store, action, pair, CONTROLLER, self.evidence)

    @staticmethod
    def evidence(pair):
        return dict(PROOF, candidate=pair['candidate'])

    def install(self):
        # The checked-in migration seed is still explicit. Use a synthetic pair in the test.
        with patch('infra.release.frontend_delivery.admission_registry.strict_json',
                   return_value=dict(environment='production', production_pairs=[FIRST])):
            op = self.request('migrate', FIRST)
            self.execute(op)
        return op

    def execute(self, operation):
        apply(self.store, operation, digest(encoded(operation)), CONTROLLER, self.evidence)

    def test_exact_migration_admission_revocation_and_retry(self):
        with self.assertRaisesRegex(DeliveryError, 'NOT_INITIALIZED'):
            production_policy(self.store)
        op = self.install()
        self.execute(op)
        self.assertIsNone(self.store.json('active.json')[0])
        unchanged = self.request('admit', SECOND)
        self.execute(self.request('revoke', FIRST))
        with self.assertRaisesRegex(DeliveryError, 'APPROVAL_STALE'):
            self.execute(unchanged)
        self.assertIsNone(self.store.json('active.json')[0])
        self.execute(self.request('admit', SECOND))
        self.assertEqual([SECOND], production_policy(self.store)['production_pairs'])

    def test_unknown_registry_write_reconciles_using_original_acquisition(self):
        self.install()
        op = self.request('admit', SECOND)
        put = self.store.put

        def lose(key, value, **condition):
            tag = put(key, value, **condition)
            if key == KEY:
                raise WriteUnknown('lost')
            return tag

        with patch.object(self.store, 'put', side_effect=lose), self.assertRaises(WriteUnknown):
            self.execute(op)
        saved = self.store.get(KEY)
        self.assertIsNotNone(self.store.json('active.json')[0])
        self.execute(op)
        self.assertEqual(saved, self.store.get(KEY))
        self.assertTrue(self.store.acquire('f' * 40))

    def test_fresh_signed_pair_initializes_and_lock_cannot_reinitialize_after_deletion(self):
        initial = self.request('initialize', SECOND)
        self.execute(initial)
        self.execute(self.request('revoke', SECOND))
        _, tag = self.store.json(KEY)
        self.store.delete(KEY, tag)
        with self.assertRaisesRegex(DeliveryError, 'ALREADY_INITIALIZED'):
            self.request('initialize', FIRST)
        with self.assertRaisesRegex(DeliveryError, 'APPROVAL_STALE'):
            self.execute(initial)
        self.assertIsNone(self.store.json(KEY)[0])
