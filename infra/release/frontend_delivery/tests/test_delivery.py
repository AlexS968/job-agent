import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from ..core import Delivery, DeliveryError, StaticReader, digest, encoded, validate_archive
from ..discovery import evidence, poll
from ..store import LocalStore
from .support import archive, compatible, seed, transport


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = LocalStore(Path(self.directory.name) / 'objects.db')
        seed(self.store)
        self.delivery = Delivery(self.store, {'environment': 'rehearsal'}, compatible)
        self.bundle = archive()
        self.data, self.run, self.jobs, self.checks, self.artifact = self.bundle
        self.proof = evidence(self.run, self.jobs, self.checks, self.artifact, 77)

    def prepare(self):
        return self.delivery.discover(self.data, self.proof)[0]

    def verify(self, pointer):
        reader = StaticReader(self.store, "default-src 'self'")
        for route in ['/', '/app.js', '/style.css']:
            data, headers = reader.read(route, pointer['version'])
            self.assertEqual(headers['X-Frontend-Version'], pointer['version'])
            self.assertEqual(digest(data), pointer['hashes']['index.html' if route == '/' else route[1:]])

    def test_poll_deduplicates_before_approval_and_across_restarts(self):
        read, download = transport(self.bundle)
        self.assertTrue(poll(read, download, self.delivery, 77)[0]['new_approval'])
        restarted = Delivery(LocalStore(self.store.path), {'environment': 'rehearsal'}, compatible)
        self.assertFalse(poll(read, download, restarted, 77)[0]['new_approval'])
        self.assertEqual(self.store.json('pointer.json')[0]['version'], '0' * 64)

    def test_explicit_approval_switch_version_and_separate_rollback_approval(self):
        state = self.prepare()
        with self.assertRaisesRegex(DeliveryError, 'APPROVAL_MISMATCH'):
            self.delivery.promote(state['candidate']['id'], 'wrong', self.verify)
        self.delivery.promote(state['candidate']['id'], state['approval'], self.verify)
        with self.assertRaisesRegex(DeliveryError, 'ROLLBACK_APPROVAL_MISMATCH'):
            self.delivery.rollback(state['candidate']['id'], state['approval'], self.verify)
        approval = self.delivery.rollback_request(state['candidate']['id'])
        self.delivery.rollback(state['candidate']['id'], approval, self.verify)
        self.assertEqual(self.store.json('pointer.json')[0]['version'], '0' * 64)
        self.assertIsNone(self.store.get('active.json')[0])

    def test_backend_change_requires_new_compatibility_and_approval(self):
        state = self.prepare()
        _, tag = self.store.get('backend.json')
        self.store.put('backend.json', encoded({'revision': 'c' * 40}), tag=tag)
        with self.assertRaisesRegex(DeliveryError, 'PREPARATION_STALE'):
            self.delivery.promote(state['candidate']['id'], state['approval'], self.verify)
        refreshed, announced = self.delivery.discover(self.data, self.proof, retry=True)
        self.assertTrue(announced)
        self.assertNotEqual(refreshed['approval'], state['approval'])
        self.assertEqual(refreshed['attempt'], 2)
        self.assertEqual(refreshed['previous_attempt']['approval'], state['approval'])

    def test_site_change_invalidates_preparation_even_if_version_is_same(self):
        state = self.prepare()
        data, tag = self.store.get('pointer.json')
        self.store.put('pointer.json', data, tag=tag)
        with self.assertRaisesRegex(DeliveryError, 'PREPARATION_STALE'):
            self.delivery.promote(state['candidate']['id'], state['approval'], self.verify)

    def test_cancelled_and_failed_preparation_require_explicit_retry(self):
        state = self.prepare()
        self.delivery.cancel(state['candidate']['id'])
        self.assertFalse(self.delivery.discover(self.data, self.proof)[1])
        self.assertTrue(self.delivery.discover(self.data, self.proof, retry=True)[1])
        self.delivery.cancel(state['candidate']['id'])
        def fail(candidate, backend):
            raise RuntimeError('synthetic failure')
        broken = Delivery(self.store, {'environment': 'rehearsal'}, fail)
        with self.assertRaises(RuntimeError):
            broken.discover(self.data, self.proof, retry=True)
        self.assertEqual(self.delivery.discover(self.data, self.proof)[0]['phase'], 'preparation_failed')
        self.assertTrue(self.delivery.discover(self.data, self.proof, retry=True)[1])

    def test_production_admission_is_backend_owned_not_manifest_label(self):
        delivery = Delivery(self.store, {'environment': 'production', 'production_pairs': []}, compatible)
        for stage in ['foundation', 'production-ready']:
            data, run, jobs, checks, artifact = archive(stage=stage)
            with self.assertRaisesRegex(DeliveryError, 'PRODUCTION_PAIR_NOT_APPROVED'):
                delivery.discover(data, evidence(run, jobs, checks, artifact, 77))

    def test_production_pair_still_requires_connected_api_receipt(self):
        candidate = validate_archive(self.data, self.proof)[0]
        policy = {'environment': 'production', 'production_pairs': [{'candidate': candidate['id'], 'backend': 'b' * 40}]}
        with self.assertRaisesRegex(DeliveryError, 'PRODUCTION_COMPATIBILITY_MISSING'):
            Delivery(self.store, policy, compatible).discover(self.data, self.proof)

    def test_compatibility_failure_never_changes_pointer(self):
        delivery = Delivery(self.store, {'environment': 'rehearsal'}, lambda candidate, backend: {'passed': False})
        with self.assertRaisesRegex(DeliveryError, 'COMPATIBILITY_FAILED'):
            delivery.discover(self.data, self.proof)
        self.assertEqual(self.store.json('pointer.json')[0]['version'], '0' * 64)

    def test_uncertain_pointer_write_is_reconciled_without_second_switch(self):
        state = self.prepare()
        original = self.store.put
        def uncertain(key, value, **kwargs):
            tag = original(key, value, **kwargs)
            if key == 'pointer.json':
                raise TimeoutError('synthetic lost completion')
            return tag
        self.store.put = uncertain
        with self.assertRaises(TimeoutError):
            self.delivery.promote(state['candidate']['id'], state['approval'], self.verify)
        before_tag = self.store.get('pointer.json')[1]
        self.store.put = original
        self.delivery.reconcile(state['candidate']['id'], self.verify)
        self.assertEqual(self.store.get('pointer.json')[1], before_tag)
        self.assertIsNone(self.store.get('active.json')[0])

    def test_failed_public_verification_retains_lock_and_reconciles(self):
        state = self.prepare()
        def fail(pointer):
            raise RuntimeError('synthetic verify failure')
        with self.assertRaises(RuntimeError):
            self.delivery.promote(state['candidate']['id'], state['approval'], fail)
        self.assertIsNotNone(self.store.get('active.json')[0])
        self.assertEqual(self.store.json('candidates/' + state['candidate']['id'] + '.json')[0]['phase'], 'switched')
        self.delivery.reconcile(state['candidate']['id'], self.verify)

    def test_existing_backend_lock_and_obsolete_release_cannot_be_overwritten(self):
        state = self.prepare()
        self.store.acquire('d' * 40)
        with self.assertRaisesRegex(DeliveryError, 'OBJECT_CAS_CONFLICT'):
            self.delivery.promote(state['candidate']['id'], state['approval'], self.verify)
        with self.assertRaisesRegex(DeliveryError, 'LOCK_OWNER_MISMATCH'):
            self.store.release('e' * 40)
        self.assertEqual(self.store.json('active.json')[0]['release'], 'd' * 40)

    def test_unknown_version_never_falls_back_to_current(self):
        reader = StaticReader(self.store, "default-src 'self'")
        with self.assertRaisesRegex(DeliveryError, 'STATIC_VERSION_UNAVAILABLE'):
            reader.read('/app.js', 'f' * 64)

    def test_tampered_archive_and_wrong_run_checks_are_rejected(self):
        with self.assertRaisesRegex(DeliveryError, 'ARCHIVE_DIGEST_MISMATCH'):
            validate_archive(self.data + b'tamper', self.proof)
        checks = copy.deepcopy(self.checks)
        checks[0]['conclusion'] = 'failure'
        with self.assertRaisesRegex(DeliveryError, 'DISCOVERY_SONAR_INVALID'):
            evidence(self.run, self.jobs, checks, self.artifact, 77)
        with self.assertRaisesRegex(DeliveryError, 'DISCOVERY_RUN_INVALID'):
            evidence(self.run, self.jobs, self.checks, self.artifact, 88)

    def test_unsafe_duplicate_and_extra_archive_entries_are_rejected(self):
        for name in ['../outside', '/absolute', 'candidate.json']:
            buffer = io.BytesIO(self.data)
            with zipfile.ZipFile(buffer, 'a') as output:
                output.writestr(name, 'unexpected')
            data = buffer.getvalue()
            proof = {**self.proof, 'archive_sha256': digest(data)}
            with self.assertRaises(DeliveryError):
                validate_archive(data, proof)

    def test_rehearsal_state_cannot_be_promoted_by_production_controller(self):
        state = self.prepare()
        production = Delivery(self.store, {'environment': 'production', 'production_pairs': []}, compatible)
        with self.assertRaisesRegex(DeliveryError, 'POLICY_CHANGED'):
            production.promote(state['candidate']['id'], state['approval'], self.verify)
        with self.assertRaisesRegex(DeliveryError, 'ENVIRONMENT_MISMATCH'):
            production.discover(self.data, self.proof)

    def test_delivery_tooling_does_not_replace_runtime_artifacts(self):
        from infra.release.core import components
        self.assertEqual(components(['infra/release/frontend_delivery/core.py',
                                     'infra/release/frontend_delivery/store.py',
                                     'infra/release/frontend_delivery/production-policy.json']), [])

    def test_production_cannot_reconcile_or_restore_rehearsal_state(self):
        state = self.prepare()
        candidate = state['candidate']['id']
        self.delivery.promote(candidate, state['approval'], self.verify)
        context = self.delivery.context()
        production = Delivery(self.store, {'environment': 'production', 'production_pairs': []}, compatible)
        for action in [lambda: production.reconcile(candidate, self.verify),
                       lambda: production.rollback_request(candidate),
                       lambda: production.rollback(candidate, self.delivery.rollback_request(candidate), self.verify)]:
            with self.assertRaisesRegex(DeliveryError, 'POLICY_CHANGED'):
                action()
        self.assertEqual(self.delivery.context(), context)
