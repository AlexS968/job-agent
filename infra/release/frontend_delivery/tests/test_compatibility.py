"""Exact-pair compatibility and admission through the A6 and A7 entry points."""
import base64
from io import BytesIO
from zipfile import ZipFile
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .. import mode_control as mode
from ..compatibility import (CHECKS, FIXTURE_PATHS, PRODUCTION, SYNTHETIC, WORKFLOW_PATH, WORKFLOW_REF,
                             CompatibilityVerifier, DOMAIN, INVALID, MISSING, receipt_key, record, reduced_deployment, signing_revision, subject,
                             verify_deployment, verify_frozen_deployment, verify_report)
from ..core import Delivery, DeliveryError, WriteUnknown, digest, encoded, served_assets, strict_json, validate_archive
from ..discovery import evidence
from ..probe import SkillsFixture, check_inventory, child_environment, fixture_hashes
from ..seal_compatibility import seal_verified
from ..attestation_intake import JOB_NAME, MARKER, PROBE_JOB, freeze
from ..store import LocalStore
from ..workflow_entry import execute, prepare_archive
from .support import archive, seed
from .test_first_cutover import FixtureLambda

CONTROLLER = '1' * 40
WORKFLOW_ID = 101
RUN_ID = 102
ATTEMPT = 2
ARTIFACT_ID = 103
JOB_ID = 104
CHROME = os.environ.get('A9_TEST_CHROME')
BROWSER = b"""
const root = document.querySelector('#root');
const get = async url => {
  const response = await fetch(url);
  if (!response.ok) throw Error(response.status);
  return response.json();
};
const session = await get('/session');
if (session.state !== 'ACTIVE') throw Error('session required');
root.innerHTML = '<select><option value="NORMAL">Normal</option><option value="EXCLUDED">Excluded by Skills</option></select><button>Skills</button><main></main>';
const main = root.querySelector('main');
async function vacancies(value) {
  const data = await get('/vacancies?skills=' + value);
  if (data.skills !== value || data.skillsCounts.normal !== 1 || data.skillsCounts.excluded !== 1 ||
      data.items.length !== 1 || data.total !== 1 || data.nextOffset !== null) throw Error('vacancy contract');
  main.textContent = data.items[0].title;
}
root.querySelector('select').onchange = e => vacancies(e.target.value);
await vacancies('NORMAL');
root.querySelector('button').onclick = async () => {
  const data = await get('/vacancies?view=skills&action=inventory');
  if (data.action !== 'inventory' || !data.dictionaryVersion || !data.inventoryRevision) throw Error('Skills contract');
  main.textContent = data.items[0].name;
  const save = document.createElement('button');
  const edit = document.createElement('button');
  edit.ariaLabel = 'Edit ' + data.items[0].name;
  edit.textContent = 'Edit';
  main.append(edit);
  edit.onclick = async () => {
    const response = await get('/vacancies?view=skills&action=assessment&skillId=' + data.items[0].skillId);
    if (response.skill.skillId !== data.items[0].skillId) throw Error('assessment identity');
    const form = document.createElement('section');
    form.className = 'skill-editor-row';
    form.innerHTML = '<label>Class</label><label>Level<select><option></option><option>0</option></select></label>';
    save.textContent = 'Save';
    save.disabled = true;
    form.querySelector('select').onchange = e => { save.disabled = e.target.value !== '0'; };
    form.append(save);
    main.append(form);
  };
  const request = JSON.stringify({action:'skills_v2_assess', profile:'alex-de', requestId:crypto.randomUUID(),
    expectedRevision:data.inventoryRevision, skillId:data.items[0].skillId, payload:{scale:"v2.0",level:0,fact:null,classification:null,source:"self",from:[],dictionaryVersion:data.dictionaryVersion}});
  save.onclick = async () => {
    const response = await fetch('/feedback', {
      method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':session.csrf}, body:request
    });
    if (response.status === 503) {
      save.textContent = 'Retry saved request';
    } else {
      const confirmed = await response.json();
      if (response.status !== 200 || !confirmed.replayed ||
          confirmed.request.requestId !== JSON.parse(request).requestId) throw Error('retry contract');
      save.textContent = 'Server confirmed the earlier save';
    }
  };
};
"""


class CompatibilityTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.store = LocalStore(self.directory / 'objects.db')
        self.store.bucket = 'synthetic-release-bucket'
        seed(self.store)
        self.checkout = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
        self.backend, operation = self.deployment(self.checkout)
        _, previous = self.store.get('backend.json')
        self.tag = self.store.put('backend.json', encoded(self.backend), tag=previous)
        operation['result'] = {'etag': self.tag}
        self.journal = {'phase': 'complete', 'operations': {'frontend_backend_receipt': operation}}
        self.raw, self.proof, self.pair = self.bundle(BROWSER)
        self.policy = self.admission(self.pair)
        self.private = Ed25519PrivateKey.generate()
        public = base64.b64encode(self.private.public_key().public_bytes_raw()).decode()
        self.public = public
        self.verifier = CompatibilityVerifier(self.store, public, self.policy, WORKFLOW_ID)
        self.delivery = Delivery(self.store, self.policy, self.verifier, CONTROLLER)
        self.lambda_client = FixtureLambda('approved-package')

    @staticmethod
    def deployment(revision):
        verification = {'status': 'verified_and_restored', 'revision': revision, 'ci_run': '1',
                        'manifest_sha256': 'c' * 64}
        receipt = {'revision': revision, 'apiContract': 'job-agent-page-api-v1', 'verification': {
            'record': '/operations/frontend_backend_receipt/verification',
            'key': f'release/runs/{revision}/journal.json', 'sha256': digest(encoded(verification)),
        }}
        return receipt, {'receipt': receipt, 'verification': verification, 'status': 'done'}

    def bundle(self, browser):
        raw, run, jobs, checks, artifact = archive(browser=browser)
        proof = evidence(run, jobs, checks, artifact, 77)
        assets = validate_archive(raw, proof)
        served = served_assets(*assets)
        pair = subject(assets[0]['id'], digest(raw), self.backend, self.tag,
                       {name: digest(value) for name, value in served.items()}, digest(encoded(self.journal)))
        return raw, proof, pair

    @staticmethod
    def admission(pair):
        return {'environment': 'production', 'production_pairs': [{
            'candidate': pair['candidate'], 'backend': pair['backend']['revision'],
            'archive_sha256': pair['archive_sha256'], 'probe_sha': CONTROLLER,
        }]}

    def publish(self, document):
        key = receipt_key(self.pair, CONTROLLER, WORKFLOW_ID, self.private.public_key().public_bytes_raw())
        _, tag = self.store.get(key)
        self.store.put(key, encoded(document), tag=tag, create=tag is None)

    def report(self, passed=True, mode=PRODUCTION, pair=None, revision=CONTROLLER):
        prod = mode == PRODUCTION
        execution = {'mode': mode, 'controller_sha': revision,
                     'workflow_ref': WORKFLOW_REF if prod else None, 'workflow_id': WORKFLOW_ID if prod else None,
                     'run_id': RUN_ID if prod else None, 'attempt': ATTEMPT if prod else None,
                     'browser_version': '159.0.8140.0', 'created_at': '2026-12-15T10:00:00Z'}
        return record(pair or self.pair, execution, fixture_hashes(self.checkout),
                      {name: 'pass' if passed else 'fail' for name in CHECKS})

    def signed(self, passed=True, mode=PRODUCTION, pair=None, revision=CONTROLLER):
        report = self.report(passed, mode, pair, revision)
        document = {'receipt': report, 'publication': {'artifact_id': ARTIFACT_ID, 'job_id': JOB_ID,
                                                       'artifact_sha256': 'c' * 64, 'probe_job_id': JOB_ID + 1}}
        return {**document, 'signature': base64.b64encode(
            self.private.sign(DOMAIN + encoded(document))).decode()}

    def staged_pointer(self):
        assets = served_assets(*validate_archive(self.raw, self.proof))
        for name, data in assets.items():
            self.store.immutable(f"versions/{self.pair['candidate']}/{name}", data)
        _, etag = self.store.get('pointer.json')
        self.store.put('pointer.json', encoded({'version': self.pair['candidate'],
                                                'hashes': self.pair['served_hashes']}), tag=etag)

    def plan(self, policy=None):
        policy = policy or self.policy
        return mode.plan(self.lambda_client, CONTROLLER, 'remote', self.store, policy,
                         CompatibilityVerifier(self.store, self.verifier.public_key, policy, WORKFLOW_ID))

    def _registry_pair(self, version, archive_digest, hashes, first=False):
        from ..admission_registry import apply, plan
        from ..compatibility import EXTENDED_CHECKS
        pair = subject(version, archive_digest, self.backend, self.tag, hashes, digest(encoded(self.journal)))
        seed = self.report(pair=pair)
        receipt = record(pair, seed['execution'], seed['fixtures'],
                         dict.fromkeys(EXTENDED_CHECKS, 'pass'), schema=4)
        envelope = {**self.signed(pair=pair), 'receipt': receipt}
        unsigned = {key: value for key, value in envelope.items() if key != 'signature'}
        envelope['signature'] = base64.b64encode(self.private.sign(DOMAIN + encoded(unsigned))).decode()
        slot = receipt_key(pair, CONTROLLER, WORKFLOW_ID, self.private.public_key().public_bytes_raw())
        self.store.immutable(slot, encoded(envelope))
        entry, = self.admission(pair)['production_pairs']
        def prove(_):
            policy = self.admission(pair)
            proof = CompatibilityVerifier(self.store, self.public, policy, WORKFLOW_ID)(
                version, archive_digest, self.backend, self.tag, hashes)
            return dict(a5_etag=self.tag, proof=digest(encoded(proof)), hashes=hashes, schema=4)
        operation = plan(self.store, 'initialize' if first else 'admit', entry, CONTROLLER, prove)
        apply(self.store, operation, digest(encoded(operation)), CONTROLLER, prove)
        return entry

    def _registry_controller(self):
        from ..admission_registry import production_policy
        def read():
            return production_policy(self.store)
        policy = read()
        return Delivery(self.store, policy, CompatibilityVerifier(self.store, self.public, policy, WORKFLOW_ID),
                        CONTROLLER, current_policy=read,
                        mode_reader=lambda: {'mode': 'remote', 'revision': 'one', 'package': 'fixed'})

    def test_registry_lifecycle_after_backend_change_and_revocation(self):
        from ..admission_registry import apply, plan
        from ..workflow_entry import rollback_description
        for changes_backend in (False, True):
            with self.subTest(changes_backend=changes_backend):
                if changes_backend:
                    self.setUp()
                original, _ = self.store.json('pointer.json')
                a = self._registry_pair(original['version'], '7' * 64, original['hashes'], first=True)
                b = self._registry_pair(self.pair['candidate'], self.pair['archive_sha256'], self.pair['served_hashes'])
                delivery = self._registry_controller()
                prepared = prepare_archive(delivery, self.raw, self.proof)
                execute(delivery, prepared, lambda _: None)
                promoted, promoted_tag = self.store.json('pointer.json')
                assets = {name: self.store.get(f"versions/{promoted['version']}/{name}")
                          for name in promoted['hashes']}
                if changes_backend:
                    self.assertTrue(self.store.acquire('e' * 40))
                    self.backend, operation = self.deployment('e' * 40)
                    self.tag = self.store.put('backend.json', encoded(self.backend), tag=self.tag)
                    operation['result'] = {'etag': self.tag}
                    self.journal = {'phase': 'complete', 'operations': {'frontend_backend_receipt': operation}}
                    self.store.release('e' * 40)
                    with self.assertRaises(DeliveryError):
                        rollback_description(self._registry_controller(), b['candidate'])
                    self.assertIsNone(self.store.json('active.json')[0])
                    a = self._registry_pair(a['candidate'], a['archive_sha256'], original['hashes'])
                    b = self._registry_pair(b['candidate'], b['archive_sha256'], promoted['hashes'])
                delivery = self._registry_controller()
                old_plan = rollback_description(delivery, b['candidate'])
                for entry in (a, b):
                    revoke = plan(self.store, 'revoke', entry, CONTROLLER, None)
                    apply(self.store, revoke, digest(encoded(revoke)), CONTROLLER, None)
                with self.assertRaises(DeliveryError):
                    execute(delivery, old_plan, lambda _: None)
                self.assertEqual((promoted, promoted_tag), self.store.json('pointer.json'))
                self.assertIsNone(self.store.json('active.json')[0])
                self._registry_pair(a['candidate'], a['archive_sha256'], original['hashes'])
                delivery = self._registry_controller()
                execute(delivery, rollback_description(delivery, b['candidate']), lambda _: None)
                self.assertEqual(original, self.store.json('pointer.json')[0])
                self._registry_pair(b['candidate'], b['archive_sha256'], promoted['hashes'])
                delivery = self._registry_controller()
                again = prepare_archive(delivery, self.raw, self.proof,
                    {'candidate': b['candidate'], 'attempt': prepared.attempt})
                self.assertNotEqual(prepared.approval, again.approval)
                execute(delivery, again, lambda _: None)
                self.assertEqual(promoted, self.store.json('pointer.json')[0])
                self.assertEqual(assets, {name: self.store.get(f"versions/{promoted['version']}/{name}")
                                          for name in promoted['hashes']})
                self.assertTrue(self.store.acquire('6' * 40))

    def test_registry_reprepares_a_completed_nonlive_artifact(self):
        original, _ = self.store.json('pointer.json')
        self._registry_pair(original['version'], '7' * 64, original['hashes'], first=True)
        a = self._registry_pair(self.pair['candidate'], self.pair['archive_sha256'], self.pair['served_hashes'])
        first = prepare_archive(self._registry_controller(), self.raw, self.proof)
        execute(self._registry_controller(), first, lambda _: None)
        raw, proof, pair = self.bundle(b'console.log("another synthetic client")')
        self._registry_pair(pair['candidate'], pair['archive_sha256'], pair['served_hashes'])
        second = prepare_archive(self._registry_controller(), raw, proof)
        execute(self._registry_controller(), second, lambda _: None)
        self.assertEqual('complete', self.store.json(f"candidates/{a['candidate']}.json")[0]['phase'])
        request = prepare_archive(self._registry_controller(), self.raw, self.proof,
                                  {'candidate': a['candidate'], 'attempt': first.attempt})
        self.assertNotEqual(request.approval, first.approval)
        execute(self._registry_controller(), request, lambda _: None)
        self.assertEqual(a['candidate'], self.store.json('pointer.json')[0]['version'])

    def test_registry_rollback_rechecks_target_under_original_lock(self):
        from ..admission_registry import production_policy
        from ..workflow_entry import rollback_description
        original, _ = self.store.json('pointer.json')
        a = self._registry_pair(original['version'], '7' * 64, original['hashes'], first=True)
        self._registry_pair(self.pair['candidate'], self.pair['archive_sha256'], self.pair['served_hashes'])
        delivery = self._registry_controller()
        execute(delivery, prepare_archive(delivery, self.raw, self.proof), lambda _: None)
        approved = rollback_description(delivery, self.pair['candidate'])
        before = self.store.json('pointer.json')
        read = delivery.current_policy
        def drift():
            policy = production_policy(self.store)
            if self.store.json('active.json')[0]:
                policy['production_pairs'].remove(a)
            return policy
        delivery.current_policy = drift
        with self.assertRaises(DeliveryError):
            execute(delivery, approved, lambda _: None)
        delivery.current_policy = read
        self.assertIsNone(self.store.json('active.json')[0])
        self.assertEqual(before, self.store.json('pointer.json'))
        self.assertEqual('complete', self.store.json(f"candidates/{self.pair['candidate']}.json")[0]['phase'])

    def test_receipt_rejection_before_a6_approval_and_a7_planning(self):
        tampered = self.signed()
        tampered['receipt']['execution']['run_id'] = 999
        foreign = self.signed()
        foreign['signature'] = base64.b64encode(Ed25519PrivateKey.generate().sign(
            DOMAIN + encoded({key: foreign[key] for key in ('receipt', 'publication')}))).decode()
        documents = ((None, MISSING), ({'passed': True}, INVALID), (self.signed(False), INVALID),
                     (tampered, INVALID), (foreign, INVALID), (self.signed(mode=SYNTHETIC), INVALID))
        self.staged_pointer()
        pointer = self.store.get('pointer.json')
        for index, (document, category) in enumerate(documents):
            if document is not None:
                self.publish(document)
            with self.subTest(index=index):
                with self.assertRaisesRegex(DeliveryError, category):
                    self.plan()
                with self.assertRaisesRegex(DeliveryError, category):
                    self.delivery.discover(self.raw, self.proof, retry=index > 0)
                self.assertEqual(pointer, self.store.get('pointer.json'))
                self.assertEqual([], self.lambda_client.updates)

    def test_exact_archive_and_owner_policy_are_required(self):
        self.publish(self.signed())
        raw, proof, changed = self.bundle(BROWSER + b'\n// different bytes')
        with self.assertRaisesRegex(DeliveryError, 'PRODUCTION_PAIR_NOT_APPROVED'):
            prepare_archive(self.delivery, raw, proof)
        admitted_policy = self.admission(changed)
        admitted = Delivery(self.store, admitted_policy,
                            CompatibilityVerifier(self.store, self.public, admitted_policy, WORKFLOW_ID), CONTROLLER)
        with self.assertRaisesRegex(DeliveryError, MISSING):
            prepare_archive(admitted, raw, proof)
        self.staged_pointer()
        with self.assertRaisesRegex(DeliveryError, 'REMOTE_PAIR_NOT_APPROVED'):
            self.plan({'environment': 'production', 'production_pairs': []})
        altered = {'environment': 'production', 'production_pairs': [
            {**self.policy['production_pairs'][0], 'archive_sha256': 'a' * 64}]}
        with self.assertRaisesRegex(DeliveryError, MISSING):
            self.plan(altered)

    def test_receipt_change_blocks_approved_a6_and_a7_before_mutation(self):
        self.publish(self.signed())
        self.staged_pointer()
        approval = prepare_archive(self.delivery, self.raw, self.proof)
        plan = self.plan()
        sealed = mode.digest(mode.encoded(plan))
        before = self.store.get('pointer.json')
        self.store.put('backend.json', encoded(self.backend), tag=self.tag)  # ETag changes, revision does not.
        with self.assertRaisesRegex(DeliveryError, 'PREPARATION_STALE'):
            execute(self.delivery, approval, lambda _: None)
        with self.assertRaisesRegex(DeliveryError, MISSING):
            mode.apply(self.lambda_client, CONTROLLER, plan, sealed, self.store, self.policy, self.verifier)
        self.assertEqual([], self.lambda_client.updates)
        self.assertEqual(before, self.store.get('pointer.json'))
        self.assertEqual((None, None), self.store.get('active.json'))

    def test_proof_tampering_after_approval_blocks_both_mutations(self):
        self.publish(self.signed())
        self.staged_pointer()
        approval = prepare_archive(self.delivery, self.raw, self.proof)
        plan = self.plan()
        before = self.store.get('pointer.json')
        self.publish(self.signed(False))
        with self.assertRaisesRegex(DeliveryError, INVALID):
            execute(self.delivery, approval, lambda _: None)
        with self.assertRaisesRegex(DeliveryError, INVALID):
            mode.apply(self.lambda_client, CONTROLLER, plan, digest(encoded(plan)), self.store, self.policy, self.verifier)
        self.assertEqual([], self.lambda_client.updates)
        self.assertEqual(before, self.store.get('pointer.json'))
        self.assertEqual((None, None), self.store.get('active.json'))

    def test_probe_inputs_require_the_exact_verified_backend_record_and_no_ambient_credentials(self):
        with self.assertRaisesRegex(DeliveryError, INVALID):
            verify_deployment(self.backend, self.tag, {**self.journal, 'phase': 'verified'})
        with self.assertRaisesRegex(DeliveryError, INVALID):
            verify_deployment(self.backend, 'different-etag', self.journal)
        with patch.dict(os.environ, {'AWS_ACCESS_KEY_ID': 'synthetic', 'AWS_PROFILE': 'prod',
                                                  'GITHUB_TOKEN': 'synthetic', 'ACTIONS_ID_TOKEN_REQUEST_TOKEN': 'synthetic'}):
            env = child_environment(self.directory)
        self.assertEqual(str(self.directory), env['HOME'])
        self.assertEqual('true', env['AWS_EC2_METADATA_DISABLED'])
        for key in ('AWS_ACCESS_KEY_ID', 'AWS_PROFILE', 'GITHUB_TOKEN', 'ACTIONS_ID_TOKEN_REQUEST_TOKEN'):
            self.assertNotIn(key, env)

    def test_inventory_shape_comes_from_revision_fixture(self):
        from infra.page import test_skills_handler
        from infra.page.test_handler import event
        fixture = SkillsFixture(test_skills_handler)
        args = {'skillId': test_skills_handler.SKILL, 'limit': 20, 'offset': 0}
        editor = strict_json(fixture.assessment_response(args)[0][0]['stringValue'])
        self.assertEqual(editor['skill']['skillId'], fixture.inventory['items'][0]['skillId'])
        self.assertEqual(editor['v2Revision'], fixture.write['request']['expectedRevision'])
        with self.assertRaisesRegex(DeliveryError, 'PROBE_EDITOR_IDENTITY'):
            fixture.assessment_response(dict(args, skillId=None))
        # Call through the class fixture environment, matching the deployed contract.
        case = test_skills_handler.SkillsHandlerTest()
        case.setUp()
        try:
            response = test_skills_handler.page.read_skills(event(view='skills'), test_skills_handler.result(fixture.inventory))
        finally:
            case.doCleanups()
        body = strict_json(response['body'])
        check_inventory(body, fixture)
        with self.assertRaisesRegex(DeliveryError, 'PROBE_SKILLS_RESPONSE_SHAPE'):
            check_inventory({**body, 'dictionaryVersion': 12}, fixture)
        self.assertEqual(set(FIXTURE_PATHS), set(fixture_hashes(self.checkout)))

    def interrupted(self):
        self.publish(self.signed())
        request = prepare_archive(self.delivery, self.raw, self.proof)
        with patch.object(self.delivery, '_finish_promotion', side_effect=WriteUnknown('STOPPED')):
            with self.assertRaises(WriteUnknown):
                execute(self.delivery, request, lambda _: None)
        return request

    def test_evidence_loss_rejects_only_before_pointer_write_claim(self):
        for fault in ('key_missing', 'key_rotated', 'receipt_missing', 'receipt_invalid', 'intact'):
            with self.subTest(fault=fault):
                if fault != 'key_missing':
                    self.setUp()
                request = self.interrupted()
                baseline = self.store.get('pointer.json')
                if fault == 'key_missing':
                    self.verifier.public_key = None
                if fault == 'key_rotated':
                    self.verifier.public_key = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes_raw()).decode()
                if fault == 'receipt_missing':
                    key = receipt_key(self.pair, CONTROLLER, WORKFLOW_ID, self.private.public_key().public_bytes_raw())
                    self.store.delete(key, self.store.get(key)[1])
                if fault == 'receipt_invalid':
                    self.publish(self.signed(False))
                key = 'candidates/' + request.candidate + '.json'
                if fault == 'intact':
                    self.assertEqual('complete', execute(self.delivery, request, lambda _: None)['phase'])
                else:
                    with self.assertRaises(DeliveryError):
                        execute(self.delivery, request, lambda _: None)
                    self.assertEqual(baseline, self.store.get('pointer.json'))
                    state = self.store.json(key)[0]
                    self.assertEqual('switch_rejected', state['phase'])
                    self.assertEqual('COMPATIBILITY_UNAVAILABLE', state['rejection_reason'])
                self.assertEqual((None, None), self.store.get('active.json'))

    def test_claimed_or_switched_pointer_survives_evidence_loss(self):
        for committed in (False, True):
            with self.subTest(committed=committed):
                if committed:
                    self.setUp()
                self.publish(self.signed())
                request = prepare_archive(self.delivery, self.raw, self.proof)
                real_put = self.store.put
                def lose(key, value, **cas):
                    if key == 'pointer.json':
                        if committed:
                            real_put(key, value, **cas)
                        raise WriteUnknown('LOST_POINTER_WRITE')
                    return real_put(key, value, **cas)
                with patch.object(self.store, 'put', side_effect=lose), self.assertRaises(WriteUnknown):
                    execute(self.delivery, request, lambda _: None)
                before = self.store.get('pointer.json')
                self.verifier.public_key = None
                if committed:
                    self.assertEqual('complete', execute(self.delivery, request, lambda _: None)['phase'])
                else:
                    with self.assertRaises(DeliveryError):
                        execute(self.delivery, request, lambda _: None)
                    self.assertIsNotNone(self.store.json('active.json')[0])
                self.assertEqual(before, self.store.get('pointer.json'))

    def test_rejection_lost_response_and_concurrent_claim(self):
        for concurrent in (False, True):
            with self.subTest(concurrent=concurrent):
                if concurrent:
                    self.setUp()
                request = self.interrupted()
                key = 'candidates/' + request.candidate + '.json'
                baseline = self.store.get('pointer.json')
                self.verifier.public_key = None
                real_put = self.store.put
                def lose(name, value, **cas):
                    if name == key and strict_json(value)['phase'] == 'switch_rejected':
                        state = strict_json(value)
                        if concurrent:
                            real_put(name, encoded({**state, 'phase': 'switching', 'pointer_write_started': True}), **cas)
                        else:
                            real_put(name, value, **cas)
                        raise WriteUnknown('LOST_REJECTION')
                    return real_put(name, value, **cas)
                with patch.object(self.store, 'put', side_effect=lose), self.assertRaises(DeliveryError):
                    execute(self.delivery, request, lambda _: None)
                self.assertEqual(baseline, self.store.get('pointer.json'))
                self.assertEqual(concurrent, self.store.get('active.json')[0] is not None)

    def test_other_admitted_revision_preserves_receipt_but_invalidates_prepared_approval(self):
        self.publish(self.signed())
        prepared = prepare_archive(self.delivery, self.raw, self.proof)
        raw, proof, second = self.bundle(BROWSER + b'\n// another candidate')
        probe_y = '9' * 40
        entry_y = {**self.admission(second)['production_pairs'][0], 'probe_sha': probe_y}
        self.policy['production_pairs'].append(entry_y)
        version = self.pair['candidate']
        args = (version, self.pair['archive_sha256'], self.backend, self.tag, self.pair['served_hashes'])
        self.assertEqual(CONTROLLER, self.verifier(*args)['execution']['controller_sha'])
        with self.assertRaisesRegex(DeliveryError, 'POLICY_CHANGED'):
            execute(self.delivery, prepared, lambda _: None)
        wrong = self.signed(pair=second)
        key = receipt_key(second, probe_y, WORKFLOW_ID, self.private.public_key().public_bytes_raw())
        tag = self.store.put(key, encoded(wrong), create=True)
        second_args = (second['candidate'], second['archive_sha256'], self.backend, self.tag, second['served_hashes'])
        with self.assertRaisesRegex(DeliveryError, INVALID):
            self.verifier(*second_args)
        self.store.put(key, encoded(self.signed(pair=second, revision=probe_y)), tag=tag)
        self.assertIsNotNone(prepare_archive(self.delivery, raw, proof))
        self.policy['production_pairs'].append({**self.policy['production_pairs'][0], 'probe_sha': probe_y})
        with self.assertRaisesRegex(DeliveryError, 'PRODUCTION_PAIR_NOT_APPROVED'):
            self.verifier(*args)
        self.policy['production_pairs'][:] = [entry_y]
        with self.assertRaisesRegex(DeliveryError, 'PRODUCTION_PAIR_NOT_APPROVED'):
            self.verifier(*args)
        self.assertEqual(probe_y, signing_revision({'FRONTEND_COMPATIBILITY_SIGNING_PROBE_SHAS':
                                                  encoded([CONTROLLER, probe_y]).decode()}, probe_y))
        with self.assertRaisesRegex(DeliveryError, INVALID):
            signing_revision({'FRONTEND_COMPATIBILITY_SIGNING_PROBE_SHAS': encoded([probe_y]).decode()}, CONTROLLER)

    def test_transient_receipt_read_keeps_owned_lock_then_retry_completes(self):
        request = self.interrupted()
        journal_key = 'candidates/' + request.candidate + '.json'
        receipt = receipt_key(self.pair, CONTROLLER, WORKFLOW_ID, self.private.public_key().public_bytes_raw())
        before = {name: self.store.get(name) for name in ('active.json', 'pointer.json', journal_key)}
        original = self.store.get

        def timeout(name):
            if name == receipt:
                raise TimeoutError('synthetic timeout')
            return original(name)

        with patch.object(self.store, 'get', side_effect=timeout), self.assertRaises(TimeoutError):
            execute(self.delivery, request, lambda _: None)
        self.assertEqual(before, {name: self.store.get(name) for name in before})
        self.assertEqual('complete', execute(self.delivery, request, lambda _: None)['phase'])

    def test_claim_crash_waits_for_exact_evidence_to_be_restored(self):
        request = self.interrupted()
        real_put = self.store.put
        journal_key = 'candidates/' + request.candidate + '.json'

        def claim_then_crash(name, value, **cas):
            result = real_put(name, value, **cas)
            if name == journal_key and strict_json(value).get('pointer_write_started'):
                raise WriteUnknown('LOST_CLAIM_RESPONSE')
            return result

        with patch.object(self.store, 'put', side_effect=claim_then_crash), self.assertRaises(WriteUnknown):
            execute(self.delivery, request, lambda _: None)
        receipt = receipt_key(self.pair, CONTROLLER, WORKFLOW_ID, self.private.public_key().public_bytes_raw())
        raw, tag = self.store.get(receipt)
        self.store.delete(receipt, tag)
        unchanged = {name: self.store.get(name) for name in ('active.json', 'pointer.json', journal_key)}
        with self.assertRaisesRegex(DeliveryError, MISSING):
            execute(self.delivery, request, lambda _: None)
        self.assertEqual(unchanged, {name: self.store.get(name) for name in unchanged})
        self.store.put(receipt, raw, create=True)
        self.assertEqual('complete', execute(self.delivery, request, lambda _: None)['phase'])

    def test_claimed_write_preserves_lock_on_key_rotation_or_policy_revocation(self):
        for fault in ('key rotation', 'policy revocation'):
            with self.subTest(fault=fault):
                if fault == 'policy revocation':
                    self.setUp()
                request = self.interrupted()
                key = 'candidates/' + request.candidate + '.json'
                state, tag = self.store.json(key)
                self.store.put(key, encoded({**state, 'pointer_write_started': True}), tag=tag)
                if fault == 'key rotation':
                    alternate = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
                    self.verifier.public_key = base64.b64encode(alternate).decode()
                    category = MISSING
                else:
                    self.policy['production_pairs'].clear()
                    category = 'POLICY_CHANGED'
                before = {name: self.store.get(name) for name in ('active.json', 'pointer.json', key)}
                with self.assertRaisesRegex(DeliveryError, category):
                    execute(self.delivery, request, lambda _: None)
                self.assertEqual(before, {name: self.store.get(name) for name in before})

    def test_changed_valid_evidence_rejects_before_write_claim(self):
        request = self.interrupted()
        document = self.signed()
        report = document['receipt']
        report['execution']['run_id'] += 1
        signed = {key: value for key, value in document.items() if key != 'signature'}
        document['signature'] = base64.b64encode(self.private.sign(DOMAIN + encoded(signed))).decode()
        self.publish(document)
        with self.assertRaisesRegex(DeliveryError, 'PRODUCTION_COMPATIBILITY_CHANGED'):
            execute(self.delivery, request, lambda _: None)
        self.assertEqual('switch_rejected', self.store.json('candidates/' + request.candidate + '.json')[0]['phase'])
        self.assertEqual((None, None), self.store.get('active.json'))

    def test_recovery_rejects_replaced_lock_backend_pointer_and_legacy_claim(self):
        for fault, reason in [('same owner', 'PROMOTION_LOCK_REPLACED'), ('legacy', 'PROMOTION_LOCK_CONTINUITY_UNKNOWN'),
                              ('backend', 'BACKEND_CHANGED'), ('pointer', 'SWITCH_OUTCOME_REQUIRES_REVIEW')]:
            with self.subTest(fault=fault):
                if fault != 'same owner':
                    self.setUp()
                request = self.interrupted()
                key = 'candidates/' + request.candidate + '.json'
                state, tag = self.store.json(key)
                state['pointer_write_started'] = True
                if fault == 'legacy':
                    state.pop('lock_identity')
                self.store.put(key, encoded(state), tag=tag)
                if fault == 'same owner':
                    lock, lock_tag = self.store.json('active.json')
                    self.store.delete('active.json', lock_tag)
                    self.store.acquire(lock['release'], unique=True)
                if fault == 'backend':
                    self.store.put('backend.json', encoded(self.backend), tag=self.tag)
                if fault == 'pointer':
                    pointer, pointer_tag = self.store.json('pointer.json')
                    self.store.put('pointer.json', encoded({**pointer, 'version': 'd' * 64}), tag=pointer_tag)
                before = {name: self.store.get(name) for name in ('active.json', 'pointer.json', key)}
                with self.assertRaisesRegex(DeliveryError, reason):
                    execute(self.delivery, request, lambda _: None)
                self.assertEqual(before, {name: self.store.get(name) for name in before})

    def test_frozen_deployment_excludes_unrelated_journal_and_requires_trusted_digest(self):
        from unittest.mock import Mock
        full = {**self.journal, 'internal': {'credential_hint': 'synthetic-only'}}
        store = Mock()
        store.json.side_effect = [(self.backend, self.tag), (full, 'journal'), (self.backend, self.tag)]
        path = self.directory / 'frozen'
        checksum = freeze(store, path)
        self.assertEqual(['deployment.json'], [file.name for file in path.iterdir()])
        raw = (path / 'deployment.json').read_bytes()
        doc = strict_json(raw)
        self.assertNotIn(b'synthetic-only', raw)
        self.assertEqual(digest(encoded(full)), doc['journal_sha256'])
        self.assertEqual(self.checkout, verify_frozen_deployment(doc, checksum)['revision'])
        for changes in ({'verification': {**doc['verification'], 'status': 'changed'}},
                        {'journal_sha256': 'd' * 64}, {'receipt': {**self.backend, 'apiContract': 'other'}}):
            with self.subTest(changes=changes), self.assertRaisesRegex(DeliveryError, INVALID):
                verify_frozen_deployment({**doc, **changes}, checksum)
        altered = {**doc, 'verification': {**doc['verification'], 'status': 'changed'}}
        with self.assertRaisesRegex(DeliveryError, INVALID):
            verify_frozen_deployment(altered, digest(encoded(altered)))

    def test_signing_requires_authenticated_artifact_lineage_and_current_deployment(self):
        from unittest.mock import Mock
        report = self.report()
        buffer = BytesIO()
        with ZipFile(buffer, 'w') as archive_file:
            archive_file.writestr('report.json', encoded(report))
        raw = buffer.getvalue()
        anchor = 'sha256:' + digest(raw)
        repository = {'id': 1414298987}
        workflow = {'id': WORKFLOW_ID, 'path': WORKFLOW_PATH}
        run = {'id': RUN_ID, 'run_attempt': ATTEMPT, 'workflow_id': WORKFLOW_ID, 'head_sha': CONTROLLER,
               'head_branch': 'main', 'event': 'workflow_dispatch', 'status': 'completed', 'conclusion': 'success',
               'repository': repository, 'head_repository': repository, 'run_started_at': '2026-12-15T09:00:00Z'}
        job = {'id': JOB_ID, 'name': JOB_NAME, 'run_id': RUN_ID, 'head_sha': CONTROLLER, 'status': 'completed',
               'conclusion': 'success', 'started_at': '2026-12-15T10:00:30Z', 'completed_at': '2026-12-15T10:01:00Z'}
        probe_job = {**job, 'id': JOB_ID + 1, 'name': PROBE_JOB, 'started_at': '2026-12-15T09:30:00Z',
                     'completed_at': '2026-12-15T10:00:20Z'}
        artifact = {'id': ARTIFACT_ID, 'expired': False, 'name': f'connected-probe-{RUN_ID}-{ATTEMPT}',
                    'workflow_run': {'id': RUN_ID, 'head_sha': CONTROLLER, 'repository_id': repository['id'],
                                     'head_repository_id': repository['id']}, 'digest': anchor, 'size_in_bytes': len(raw)}
        marker = {'artifact_id': ARTIFACT_ID, 'digest': anchor, 'run_id': RUN_ID, 'attempt': ATTEMPT}
        def signed(attempt=ATTEMPT, mutate=None):
            data = [workflow, run, {'total_count': 2, 'jobs': [probe_job, job]}, artifact]
            log_marker, blob = marker, raw
            if mutate == 'attempt':
                log_marker = {**marker, 'attempt': ATTEMPT - 1}
            if mutate == 'job':
                data[2] = {'total_count': 2, 'jobs': [{**probe_job, 'conclusion': 'failure'}, job]}
            if mutate == 'bytes':
                blob += b'changed'
            if mutate == 'workflow path':
                data[0] = {**workflow, 'path': '.github/workflows/other.yml'}
            if mutate == 'workflow id':
                data[0] = {**workflow, 'id': WORKFLOW_ID + 1}
            if mutate == 'controller sha':
                data[1] = {**run, 'head_sha': 'c' * 40}
            if mutate == 'run failure':
                data[1] = {**run, 'conclusion': 'failure'}
            if mutate == 'lineage':
                data[3] = {**artifact, 'workflow_run': {**artifact['workflow_run'], 'id': RUN_ID + 1}}
            if mutate == 'artifact name':
                data[3] = {**artifact, 'name': 'other'}
            if mutate == 'timestamps':
                data[2] = {'total_count': 2, 'jobs': [probe_job, {**job, 'started_at': probe_job['started_at']}]}
            client = Mock()
            client.get.side_effect = data
            log = MARKER + encoded(log_marker).decode()
            client.publication_log.return_value = log + '\n' + log if mutate == 'marker ambiguity' else log
            client.read_bytes.return_value = blob
            store = Mock()
            store.json.side_effect = [(self.backend, self.tag), (self.journal, 'journal'), (self.backend, self.tag)]
            if mutate == 'deployment':
                store.json.side_effect = [(self.backend, 'wrong-tag'), (self.journal, 'journal')]
            if mutate == 'journal digest':
                store.json.side_effect = [(self.backend, self.tag),
                                          ({**self.journal, 'unrelated_changed': True}, 'journal'),
                                          (self.backend, self.tag)]
            result = seal_verified(client, store, self.private, CONTROLLER, WORKFLOW_ID, RUN_ID, attempt, ARTIFACT_ID)
            client.publication_log.assert_called_once_with(JOB_ID)
            client.read_bytes.assert_called_once_with(f'repos/AlexS968/job-agent/actions/artifacts/{ARTIFACT_ID}/zip', 32768)
            return result
        self.assert_accepted(signed())
        for fault in ('attempt', 'job', 'bytes', 'deployment', 'journal digest', 'workflow path', 'workflow id',
                      'controller sha', 'run failure', 'lineage', 'artifact name', 'timestamps', 'marker ambiguity'):
            with self.subTest(fault=fault), self.assertRaisesRegex(DeliveryError, INVALID):
                signed(mutate=fault)

    @unittest.skipUnless(CHROME, 'set A9_TEST_CHROME for an isolated headless Chrome run')
    def test_exact_connected_pair_and_concrete_mismatch(self):
        report = self.run_probe(self.raw, self.proof, 'pass', expected=0)
        self.assertEqual(SYNTHETIC, report['execution']['mode'])
        self.assertTrue(report['passed'])
        with self.assertRaisesRegex(DeliveryError, INVALID):
            verify_report(report, report['pair'], CONTROLLER, WORKFLOW_ID)
        bad, proof, _ = self.bundle(BROWSER.replace(b'view=skills&action=inventory', b'view=skills&action=unsupported'))
        negative = self.run_probe(bad, proof, 'mismatched-skills-route', expected=1)
        self.assertEqual('pass', negative['checks']['vacancies-normal-excluded'])
        self.assertEqual('fail', negative['checks']['skills-inventory'])
        self.assertEqual('not_run', negative['checks']['protected-write-idempotent-retry'])

    def first(self, owner='1'*40):
        from ..cutover import bootstrap_pointer
        files = validate_archive(self.raw, self.proof)
        bootstrap_pointer(self.store, self.lambda_client, self.policy, self.verifier, self.pair['candidate'],
                          served_assets(*files), digest(self.raw), owner,
                          lambda: (self.backend, self.tag, self.journal))

    def interrupt_first(self, lose=True):
        self.publish(self.signed())
        self.store.delete('pointer.json', self.store.get('pointer.json')[1])
        put = self.store.put

        def lost(key, value, **options):
            tag = put(key, value, **options)
            if key == 'pointer.json':
                self.assertEqual({'create': True}, options)
                raise WriteUnknown('lost')
            return tag

        interrupt = (patch.object(self.store, 'put', side_effect=lost) if lose else
                     patch.object(self.store, 'release_if_owned', side_effect=WriteUnknown('stopped')))
        with interrupt, self.assertRaises(WriteUnknown):
            self.first()
        return self.store.get('pointer.json')

    def test_first_pointer_recovers_lost_response_without_any_rewrite(self):
        before = self.interrupt_first()
        with patch.object(self.store, 'put', side_effect=AssertionError('unexpected write')):
            self.first()
        self.assertEqual(before, self.store.get('pointer.json'))
        self.assertTrue(self.store.acquire('b'*40))

    def test_first_pointer_stop_before_unlock_requires_original_run_and_exact_assets(self):
        before = self.interrupt_first(False)
        with self.assertRaises(DeliveryError):
            self.first('2'*40)
        path = 'versions/' + self.pair['candidate'] + '/style.css'
        raw, tag = self.store.get(path)
        changed = self.store.put(path, b'wrong', tag=tag)
        with self.assertRaises(DeliveryError):
            self.first()
        self.store.put(path, raw, tag=changed)
        self.first()
        self.assertEqual(before, self.store.get('pointer.json'))
        self.assertTrue(self.store.acquire('b'*40))

    def test_first_pointer_rejects_foreign_and_replaced_lock(self):
        before = self.interrupt_first()
        lock, tag = self.store.get('active.json')
        tag = self.store.put('active.json', encoded({'release': 'b'*40}), tag=tag)
        with self.assertRaises(DeliveryError):
            self.first()
        replacement = self.store.put('active.json', lock, tag=tag)
        with self.assertRaisesRegex(DeliveryError, 'BOOTSTRAP_INTENT_CHANGED'):
            self.first()
        self.assertEqual((lock, replacement), self.store.get('active.json'))
        self.assertEqual(before, self.store.get('pointer.json'))

    def test_first_pointer_refuses_changed_journal_signature_or_pointer(self):
        _, tag = self.interrupt_first()
        self.journal['changed'] = True
        with self.assertRaisesRegex(DeliveryError, 'BOOTSTRAP_JOURNAL_CHANGED'):
            self.first()
        del self.journal['changed']
        original = self.signed()
        self.publish(self.signed(False))
        with self.assertRaisesRegex(DeliveryError, INVALID):
            self.first()
        self.publish(original)
        self.store.put('pointer.json', encoded({'version': 'wrong'}), tag=tag)
        with self.assertRaises(DeliveryError):
            self.first()
        self.assertTrue(self.store.get('active.json')[0])

    def test_signed_first_pointer_is_create_only_and_preserves_embedded_mode(self):
        from ..cutover import DEPLOYED
        self.assertNotEqual(DEPLOYED, self.backend['revision'])
        self.publish(self.signed())
        self.store.delete('pointer.json', self.store.get('pointer.json')[1])
        self.first()
        pointer = self.store.get('pointer.json')
        with self.assertRaises(DeliveryError):
            self.first()
        self.assertIsNone(self.store.get('active.json')[0])
        self.assertEqual(pointer, self.store.get('pointer.json'))
        self.assertFalse(self.lambda_client.updates)
        from ..workflow_entry import prepare_discovered
        self.assertIsNone(prepare_discovered(self.delivery, self.raw, self.proof))
        self.publish(self.signed(False))
        with self.assertRaisesRegex(DeliveryError, INVALID):
            prepare_discovered(self.delivery, self.raw, self.proof)

    def test_signed_fixture_pair_is_accepted_by_both_consumers(self):
        self.assert_accepted(self.signed())

    def assert_accepted(self, envelope):
        self.publish(envelope)
        approval = prepare_archive(self.delivery, self.raw, self.proof)
        self.assertIsNotNone(approval)
        self.assertIsNone(prepare_archive(self.delivery, self.raw, self.proof))
        self.assertEqual('complete', execute(self.delivery, approval, lambda _: None)['phase'])
        plan = self.plan()
        self.assertEqual('remote', mode.env(mode.apply(self.lambda_client, CONTROLLER, plan, digest(encoded(plan)),
                                                       self.store, self.policy, self.verifier))[mode.MODE])

    def run_probe(self, raw, proof, scenario, expected):
        frozen = encoded(reduced_deployment(self.backend, self.tag, self.journal))
        for name, value in [('candidate', raw), ('run', encoded(proof)), ('deployment', frozen)]:
            (self.directory / name).write_bytes(value)
        output = self.directory / scenario
        command = [sys.executable, '-B', '-m', 'infra.release.frontend_delivery.probe',
                   '--archive', str(self.directory / 'candidate'), '--run', str(self.directory / 'run'),
                   '--deployment', str(self.directory / 'deployment'), '--deployment-sha256', digest(frozen), '--report', str(output), '--chrome', CHROME, '--local-synthetic']
        run = subprocess.run(command, capture_output=True, text=True, timeout=70,
                             env=child_environment(self.directory))
        print(f'{scenario} probe exit {run.returncode}: {run.stdout.strip()} {run.stderr.strip()}')
        self.assertEqual(expected, run.returncode)
        if expected:
            self.assertIn('PROBE_SKILLS_INVENTORY', run.stderr)
        return strict_json(output.read_bytes())
