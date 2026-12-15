from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from ..core import Delivery, DeliveryError, WriteUnknown, encoded, validate_archive
from ..discovery import evidence
from ..store import LocalStore
from ..workflow_entry import (BACKEND_ID, BACKEND_REPOSITORY, REF, WORKFLOW_REF,
                              automatic_prepare, execute, parse_request, prepare_archive,
                              rollback_description, trusted_job)
from .support import archive, seed


CONTROLLER = '1' * 40


class ProductionApprovalTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.store = LocalStore(self.directory / 'objects.db')
        seed(self.store)
        self.raw, self.run, self.jobs, self.checks, self.artifact = archive()
        self.proof = evidence(self.run, self.jobs, self.checks, self.artifact, 77)
        self.candidate = validate_archive(self.raw, self.proof)[0]['id']
        self.policy = {'environment': 'production', 'production_pairs': [
            {'candidate': self.candidate, 'backend': 'b' * 40, 'archive_sha256': self.proof['archive_sha256'], 'probe_sha': '2' * 40}]}
        self.delivery = self.controller()
        self.verify = Mock()

    def controller(self, sha=CONTROLLER, policy=None, callback=None):
        def fixture_compatibility(candidate, archive, backend, etag, hashes):
            return {'candidate': candidate, 'backend': backend, 'passed': True, 'scope': 'connected-api'}
        return Delivery(self.store, policy or self.policy, callback or fixture_compatibility, sha)

    def prepare(self):
        return prepare_archive(self.delivery, self.raw, self.proof)

    def test_schedule_emits_one_approval_and_never_takes_shared_lock(self):
        client = Mock()
        responses = iter([{'workflow_runs': [self.run]}, {'artifacts': [self.artifact]}] * 2)
        client.get.side_effect = lambda _: next(responses)
        client.download.return_value = self.raw
        snapshot = {'run': self.run, 'artifact': self.artifact, 'proof': self.proof}
        with patch('infra.release.frontend_delivery.workflow_entry.snapshot', return_value=snapshot):
            request = automatic_prepare(client, self.delivery, self.directory)
            self.assertIsNone(automatic_prepare(client, self.delivery, self.directory))
        self.assertEqual(self.proof['archive_sha256'], request.artifact_sha256)
        self.assertEqual(CONTROLLER, request.controller_sha)
        self.assertEqual('promote', request.action)
        self.assertIsNone(self.store.get('active.json')[0])

    def test_ineligible_and_missing_connected_evidence_never_emit_an_approval(self):
        for controller, reason in [
            (self.controller(policy={'environment': 'production', 'production_pairs': []}), 'PRODUCTION_PAIR_NOT_APPROVED'),
            (self.controller(callback=lambda c, a, b, t, h: {'passed': True, 'candidate': c, 'backend': b,
                                                   'scope': 'local-static-only'}), 'PRODUCTION_COMPATIBILITY_MISSING'),
        ]:
            with self.assertRaisesRegex(DeliveryError, reason):
                prepare_archive(controller, self.raw, self.proof)
        self.assertIsNone(self.prepare())
        self.assertIsNone(self.store.get('active.json')[0])

    def test_explicit_retry_consumes_exact_attempt_including_lost_handoff(self):
        first = self.prepare()
        retry = {'candidate': self.candidate, 'attempt': 1}
        second = prepare_archive(self.delivery, self.raw, self.proof, retry)
        self.assertNotEqual(first.approval, second.approval)
        self.assertEqual(2, second.attempt)
        self.assertIsNone(prepare_archive(self.delivery, self.raw, self.proof, retry))
        before = self.store.get('pointer.json')
        with self.assertRaises(DeliveryError):
            execute(self.delivery, first, self.verify)
        self.assertEqual(before, self.store.get('pointer.json'))

    def test_promotion_rollback_and_action_substitution(self):
        first = self.prepare()
        execute(self.delivery, first, self.verify)
        rollback = rollback_description(self.delivery, self.candidate)
        self.assertEqual('0' * 64, rollback.target)
        before = self.store.get('pointer.json')
        with self.assertRaisesRegex(DeliveryError, 'ROLLBACK_APPROVAL_MISMATCH'):
            execute(self.delivery, replace(rollback, approval=first.approval), self.verify)
        self.assertEqual(before, self.store.get('pointer.json'))
        execute(self.delivery, rollback, self.verify)
        self.assertEqual('0' * 64, self.store.json('pointer.json')[0]['version'])
        self.assertIsNone(self.store.get('active.json')[0])

    def test_wrong_controller_artifact_attempt_and_backend_leave_pointer_unchanged(self):
        request = self.prepare()
        before = self.store.get('pointer.json')
        for change in (dict(controller_sha='2'*40), dict(artifact_sha256='0'*64), dict(attempt=2),
                       dict(approval='f'*64)):
            with self.subTest(change=change), self.assertRaises(DeliveryError):
                execute(self.delivery, replace(request, **change), self.verify)
            self.assertEqual(before, self.store.get('pointer.json'))
            self.assertIsNone(self.store.get('active.json')[0])
        with self.assertRaisesRegex(DeliveryError, 'PROMOTION_BINDING_MISMATCH'):
            execute(self.controller('2'*40), replace(request, controller_sha='2'*40), self.verify)
        backend, tag = self.store.json('backend.json')
        self.store.put('backend.json', encoded({**backend, 'verification': 'new A5 receipt'}), tag=tag)
        with self.assertRaisesRegex(DeliveryError, 'PREPARATION_STALE'):
            execute(self.delivery, request, self.verify)
        self.assertEqual(before, self.store.get('pointer.json'))

    def test_legacy_or_missing_workflow_request_is_rejected(self):
        with self.assertRaises(DeliveryError):
            parse_request('{"action":"promote"}')
        request = self.prepare()
        key = 'candidates/' + self.candidate + '.json'
        journal, tag = self.store.json(key)
        journal.pop('binding')
        self.store.put(key, encoded(journal), tag=tag)
        before = self.store.get('pointer.json')
        with self.assertRaisesRegex(DeliveryError, 'APPROVAL_BINDING_REQUIRED'):
            execute(self.delivery, request, self.verify)
        self.assertEqual(before, self.store.get('pointer.json'))

    def test_recovery_requires_original_approval_for_both_actions(self):
        def lose(request):
            original = self.store.put

            def write(key, data, **kwargs):
                etag = original(key, data, **kwargs)
                if key == 'pointer.json':
                    raise WriteUnknown('OBJECT_WRITE_UNKNOWN')
                return etag

            with patch.object(self.store, 'put', side_effect=write), self.assertRaises(WriteUnknown):
                execute(self.delivery, request, self.verify)
            before = self.store.get('pointer.json')
            with self.assertRaises(DeliveryError):
                execute(self.delivery, replace(request, approval='f'*64), self.verify)
            with self.assertRaises(DeliveryError):
                execute(self.controller('2'*40), replace(request, controller_sha='2'*40), self.verify)
            execute(self.controller(), request, self.verify)
            self.assertEqual(before, self.store.get('pointer.json'))
            self.assertIsNone(self.store.get('active.json')[0])

        lose(self.prepare())
        lose(rollback_description(self.delivery, self.candidate))


class WorkflowTrustTest(unittest.TestCase):
    def test_job_identity_and_wrong_ref(self):
        context = dict(GITHUB_REPOSITORY=BACKEND_REPOSITORY, GITHUB_REPOSITORY_ID=BACKEND_ID,
                       GITHUB_REF=REF, GITHUB_WORKFLOW_REF=WORKFLOW_REF, GITHUB_SHA=CONTROLLER,
                       GITHUB_WORKFLOW_SHA=CONTROLLER, GITHUB_EVENT_NAME='schedule')
        self.assertEqual(CONTROLLER, trusted_job(context, 'prepare', CONTROLLER))
        for key, value in [('GITHUB_REF', 'refs/heads/topic'), ('GITHUB_EVENT_NAME', 'workflow_dispatch'),
                           ('GITHUB_WORKFLOW_REF', WORKFLOW_REF.replace('frontend-delivery', 'other')),
                           ('GITHUB_REPOSITORY_ID', '42'), ('GITHUB_WORKFLOW_SHA', '2'*40)]:
            with self.subTest(key=key), self.assertRaises(DeliveryError):
                trusted_job(context | {key: value}, 'prepare', CONTROLLER)

    def test_workflow_and_iam_role_split(self):
        root = Path(__file__).resolve().parents[4]
        workflow = json.loads((root/'.github/workflows/frontend-delivery.yml').read_text())
        policies = json.loads((root/'infra/release/frontend_delivery/oidc-trust.json').read_text())
        permissions = json.loads((root/'infra/release/frontend_delivery/aws-permissions.json').read_text())
        self.assertNotIn('environment', workflow['jobs']['prepare'])
        self.assertEqual('production', workflow['jobs']['mutate']['environment'])
        mutation_queue = workflow['jobs']['mutate']['concurrency']
        backend = json.loads((root/'.github/workflows/production-release.yml').read_text())
        self.assertEqual('job-agent-frontend-mutation', mutation_queue['group'])
        self.assertIs(mutation_queue['cancel-in-progress'], False)
        self.assertEqual('job-agent-production', backend['concurrency']['group'])
        self.assertNotEqual(mutation_queue['group'], backend['concurrency']['group'])
        self.assertNotIn('id-token', workflow['jobs']['describe_rollback'].get('permissions', {}))
        for job, role in [('prepare', 'PREPARE'), ('mutate', 'MUTATION')]:
            data = workflow['jobs'][job]
            self.assertIn("github.ref == 'refs/heads/main'", data['if'])
            self.assertIn("== 'true'", data['if'])
            uses = [step for step in data['steps'] if step.get('uses', '').startswith('aws-actions/')]
            self.assertEqual(1, len(uses))
            self.assertIn('FRONTEND_'+role+'_ROLE_ARN', uses[0]['with']['role-to-assume'])
        conditions = [policies[role]['Statement'][0]['Condition']['StringEquals'] for role in ('preparation', 'mutation')]
        prep, mutation = [item['token.actions.githubusercontent.com:sub'] for item in conditions]
        self.assertEqual([f'repository_id:{BACKEND_ID}:ref:{REF}:ref:{REF}:workflow_ref:{WORKFLOW_REF}:event_name:schedule'], prep)
        self.assertEqual([f'repository_id:{BACKEND_ID}:environment:production:ref:{REF}:workflow_ref:{WORKFLOW_REF}:event_name:{event}'
                          for event in ('schedule','workflow_dispatch')], mutation)
        write_targets = [resource for statement in permissions['preparation']['Statement']
                         if statement.get('Effect') == 'Allow' and 's3:PutObject' in statement['Action']
                         for resource in ([statement['Resource']] if isinstance(statement['Resource'], str)
                                          else statement['Resource'])]
        self.assertTrue(write_targets)
        self.assertTrue(all('candidates/*' in item or 'versions/*' in item for item in write_targets))
