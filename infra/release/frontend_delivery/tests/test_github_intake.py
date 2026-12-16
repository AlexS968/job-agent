"""Synthetic transport tests; real pinned ZIP evidence is kept outside Git."""
import copy
import json
from io import BytesIO
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from ..core import DeliveryError
from ..github_intake import GitHub, WORKFLOW_ID, NoChecksRedirect, collection, snapshot, verify
from .support import archive


class FixtureGitHub:
    def __init__(self):
        self.data, self.run, self.jobs, self.checks, self.artifact = archive()
        self.run.update(workflow_id=WORKFLOW_ID, head_repository={'id': 1496282955})
        self.jobs[0].update(status='completed', head_sha=self.run['head_sha'])
        self.checks[0]['status'] = 'completed'
        self.artifact['workflow_run'].update(repository_id=1496282955, head_repository_id=1496282955, head_branch='main')
        self.workflow = {'id': WORKFLOW_ID, 'path': '.github/workflows/ci.yml', 'state': 'active'}
        self.downloads = 0

    def get(self, endpoint):
        if 'actions/workflows/' in endpoint:
            value = self.workflow
        elif '/jobs?' in endpoint:
            value = {'total_count': len(self.jobs), 'jobs': self.jobs}
        elif '/check-runs?' in endpoint:
            value = {'total_count': len(self.checks), 'check_runs': self.checks}
        elif 'actions/artifacts/' in endpoint:
            value = self.artifact
        else:
            value = self.run
        return copy.deepcopy(value)

    def download(self, artifact_id, destination):
        self.downloads += 1
        destination.write_bytes(self.data)
        return self.data


class GitHubIntakeTest(unittest.TestCase):
    def setUp(self):
        self.client = FixtureGitHub()
        self.revision = self.client.run['head_sha']
        self.sha = self.client.artifact['digest'][7:]

    def snapshot(self):
        return snapshot(self.client, 42, 5, self.revision, self.sha)

    def test_command_is_get_only_and_fixed_repository(self):
        command = GitHub.command('repos/AlexS968/job-agent-frontend/actions/runs/42')
        self.assertEqual(command[:6], ['gh', 'api', '--hostname', 'github.com', '--method', 'GET'])
        self.assertEqual(command[6], 'repos/AlexS968/job-agent-frontend/actions/runs/42')
        for path in ['https://other.test', 'repos/other/project/actions/runs/42',
                     'repos/AlexS968/job-agent-frontend/../secrets', 'repos/AlexS968/job-agent-frontend/' + chr(10) + 'POST']:
            with self.assertRaises(DeliveryError):
                GitHub.command(path)

    def test_transport_failure_does_not_expose_stderr(self):
        result = subprocess.CompletedProcess([], 1, b'', b'synthetic-private-credential')
        with patch('subprocess.run', return_value=result):
            with self.assertRaisesRegex(DeliveryError, '^GITHUB_GET_FAILED$'):
                GitHub().get('repos/AlexS968/job-agent-frontend/actions/runs/42')

    def test_transport_timeout_and_invalid_json_fail_closed(self):
        with patch('subprocess.run', side_effect=subprocess.TimeoutExpired('gh', 30)):
            with self.assertRaisesRegex(DeliveryError, 'TRANSPORT_UNAVAILABLE'):
                GitHub().get('repos/AlexS968/job-agent-frontend/actions/runs/42')
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, b'not-json', b'')):
            with self.assertRaisesRegex(DeliveryError, 'JSON_INVALID'):
                GitHub().get('repos/AlexS968/job-agent-frontend/actions/runs/42')

    def test_download_preserves_exact_bytes_and_never_uses_write_method(self):
        def execute(command, **kwargs):
            self.assertEqual(command[5], 'GET')
            kwargs['stdout'].write(self.client.data)
            return subprocess.CompletedProcess(command, 0, None, b'')
        with tempfile.TemporaryDirectory() as directory, patch('subprocess.run', side_effect=execute):
            path = Path(directory) / 'original.zip'
            self.assertEqual(GitHub().download(5, path), self.client.data)
            self.assertEqual(path.read_bytes(), self.client.data)

    def test_download_limit_and_existing_destination(self):
        def execute(command, **kwargs):
            kwargs['stdout'].write(b'oversized')
            return subprocess.CompletedProcess(command, 0, None, b'')
        with tempfile.TemporaryDirectory() as directory, patch('subprocess.run', side_effect=execute):
            with patch('infra.release.frontend_delivery.github_intake.MAX_ARCHIVE', 2):
                with self.assertRaisesRegex(DeliveryError, 'ARCHIVE_TOO_LARGE'):
                    GitHub().download(5, Path(directory) / 'original.zip')
            with self.assertRaisesRegex(DeliveryError, 'DOWNLOAD_UNAVAILABLE'):
                GitHub().download(5, Path(directory) / 'original.zip')

    def test_full_metadata_pin(self):
        proof = self.snapshot()['proof']
        self.assertEqual(proof['revision'], self.revision)
        self.assertEqual(proof['archive_sha256'], self.sha)
        self.assertEqual(proof['run_id'], '42')
        self.assertEqual(proof['run_attempt'], '1')

    def test_wrong_workflow_fork_or_branch_rejected(self):
        for field, value in [('workflow_id', 1), ('event', 'pull_request'), ('head_branch', 'other')]:
            original = copy.deepcopy(self.client.run)
            self.client.run[field] = value
            with self.assertRaises(DeliveryError):
                self.snapshot()
            self.client.run = original
        self.client.run['head_repository']['id'] = 1
        with self.assertRaisesRegex(DeliveryError, 'HEAD_REPOSITORY_INVALID'):
            self.snapshot()

    def test_wrong_revision_artifact_id_and_digest_rejected(self):
        with self.assertRaisesRegex(DeliveryError, 'RUN_PIN_MISMATCH'):
            snapshot(self.client, 42, 5, 'f' * 40, self.sha)
        with self.assertRaisesRegex(DeliveryError, 'ARTIFACT_PIN_MISMATCH'):
            snapshot(self.client, 42, 6, self.revision, self.sha)
        with self.assertRaisesRegex(DeliveryError, 'ARTIFACT_PIN_MISMATCH'):
            snapshot(self.client, 42, 5, self.revision, 'f' * 64)

    def test_latest_sonar_failure_or_ambiguity_rejected(self):
        self.client.checks[0]['conclusion'] = 'failure'
        with self.assertRaisesRegex(DeliveryError, 'SONAR_NOT_SUCCESSFUL'):
            self.snapshot()
        self.client.checks[0]['conclusion'] = 'success'
        self.client.checks.append(copy.deepcopy(self.client.checks[0]))
        with self.assertRaisesRegex(DeliveryError, 'SONAR_NOT_SUCCESSFUL'):
            self.snapshot()

    def test_wrong_attempt_job_failed_or_expired_artifact_rejected(self):
        self.client.jobs[0]['run_attempt'] = 2
        with self.assertRaises(DeliveryError):
            self.snapshot()
        self.client.jobs[0]['run_attempt'] = 1
        self.client.jobs[0]['conclusion'] = 'failure'
        with self.assertRaises(DeliveryError):
            self.snapshot()
        self.client.jobs[0]['conclusion'] = 'success'
        self.client.artifact['expired'] = True
        with self.assertRaises(DeliveryError):
            self.snapshot()

    def test_incomplete_or_wrong_collection_rejected(self):
        for payload in [{'total_count': 2, 'jobs': [{}]}, {'jobs': 'invalid'}]:
            with self.assertRaises(DeliveryError):
                collection(payload, 'jobs')

    def test_end_to_end_original_validation_repeat_and_production_denial(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'intake'
            result = verify(self.client, 42, 5, self.revision, self.sha, output)
            self.assertEqual((output / 'original.zip').read_bytes(), self.client.data)
            self.assertEqual(result['result'], 'PASS')
            self.assertTrue(result['first_local_preparation'])
            self.assertFalse(result['repeat_local_preparation'])
            self.assertEqual(result['production'], 'PRODUCTION_PAIR_NOT_APPROVED')
            self.assertFalse(result['archive_repacked'])
            with self.assertRaises(FileExistsError):
                verify(self.client, 42, 5, self.revision, self.sha, output)

    def test_tampered_bytes_rejected_by_existing_validator(self):
        self.client.data += b'changed'
        self.client.artifact['size_in_bytes'] = len(self.client.data)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(DeliveryError, 'ARCHIVE_DIGEST_MISMATCH'):
                verify(self.client, 42, 5, self.revision, self.sha, Path(directory) / 'intake')

    def test_metadata_size_limit_is_enforced(self):
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, b'{} ', b'')):
            with patch('infra.release.frontend_delivery.github_intake.MAX_JSON', 2):
                with self.assertRaisesRegex(DeliveryError, 'GITHUB_JSON_LIMIT'):
                    GitHub().get('repos/AlexS968/job-agent-frontend/actions/runs/42')


class PublicChecksTest(unittest.TestCase):
    setUp = GitHubIntakeTest.setUp
    snapshot = GitHubIntakeTest.snapshot

    def anonymous(self, payload):
        class Response(BytesIO):
            status = 200
        return patch('infra.release.frontend_delivery.github_intake.build_opener',
                     return_value=Mock(open=Mock(return_value=Response(payload))))

    def checks_endpoint(self):
        return f'repos/AlexS968/job-agent-frontend/commits/{self.revision}/check-runs?filter=latest&per_page=100'

    def test_public_checks_uses_no_credentials_or_proxy_and_preserves_sonar_validation(self):
        original = self.client.get
        def get(endpoint):
            return GitHub().get(endpoint) if '/check-runs?' in endpoint else original(endpoint)
        body = json.dumps(original(self.checks_endpoint())).encode()
        with (
            patch.dict(os.environ, {'GH_TOKEN': 'synthetic-secret', 'GITHUB_TOKEN': 'synthetic-secret',
                                    'HTTPS_PROXY': 'https://user:synthetic-secret@proxy.test'}),
            self.anonymous(body) as factory,
            patch('subprocess.run') as authenticated,
        ):
            self.client.get = get
            self.assertEqual('success', self.snapshot()['proof']['sonar'])
            authenticated.assert_not_called()
            proxy, redirects = factory.call_args.args
            self.assertEqual({}, proxy.proxies)
            self.assertIsNone(redirects.redirect_request(None, None, 302, 'redirect', {}, 'https://other.test'))
            request = factory.return_value.open.call_args.args[0]
            self.assertEqual('https://api.github.com/' + self.checks_endpoint(), request.full_url)
            self.assertEqual('GET', request.get_method())
            self.assertEqual({'accept', 'x-github-api-version', 'user-agent'},
                             {key.lower() for key in request.headers})
            self.assertNotIn('synthetic-secret', repr(request.headers))

    def test_public_checks_fails_closed_for_transport_json_limit_and_endpoint(self):
        from urllib.error import HTTPError, URLError
        for error in (TimeoutError(), URLError('synthetic-secret'),
                      HTTPError('https://api.github.com', 403, 'denied', {}, None)):
            with patch('infra.release.frontend_delivery.github_intake.build_opener') as factory:
                factory.return_value.open.side_effect = error
                with self.assertRaisesRegex(DeliveryError, '^GITHUB_TRANSPORT_UNAVAILABLE$'):
                    GitHub().get(self.checks_endpoint())
        with self.anonymous(b'invalid'):
            with self.assertRaisesRegex(DeliveryError, 'GITHUB_JSON_INVALID'):
                GitHub().get(self.checks_endpoint())
        with self.anonymous(b'1234'), patch('infra.release.frontend_delivery.github_intake.MAX_JSON', 3):
            with self.assertRaisesRegex(DeliveryError, 'GITHUB_JSON_LIMIT'):
                GitHub().get(self.checks_endpoint())
        for endpoint in (self.checks_endpoint().replace('job-agent-frontend', 'other'),
                         self.checks_endpoint() + '&token=private',
                         self.checks_endpoint().replace(self.revision, 'main')):
            with self.assertRaisesRegex(DeliveryError, 'GITHUB_ENDPOINT_INVALID'):
                GitHub().get(endpoint)

    def test_anonymous_sonar_missing_failed_ambiguous_or_incomplete_is_rejected(self):
        original = self.client.get
        sonar = original(self.checks_endpoint())['check_runs'][0]
        cases = [
            ({'total_count': 0, 'check_runs': []}, 'SONAR_NOT_SUCCESSFUL'),
            ({'total_count': 1, 'check_runs': [{**sonar, 'conclusion': 'failure'}]}, 'SONAR_NOT_SUCCESSFUL'),
            ({'total_count': 1, 'check_runs': [{**sonar, 'status': 'in_progress'}]}, 'SONAR_NOT_SUCCESSFUL'),
            ({'total_count': 1, 'check_runs': [{**sonar, 'head_sha': 'f' * 40}]}, 'SONAR_NOT_SUCCESSFUL'),
            ({'total_count': 1, 'check_runs': [{**sonar, 'app': {'slug': 'other'}}]}, 'SONAR_NOT_SUCCESSFUL'),
            ({'total_count': 2, 'check_runs': [sonar, sonar]}, 'SONAR_NOT_SUCCESSFUL'),
            ({'total_count': 2, 'check_runs': [sonar]}, 'GITHUB_COLLECTION_INCOMPLETE'),
            ({'check_runs': 'wrong'}, 'GITHUB_COLLECTION_INVALID'),
        ]
        def get(endpoint):
            return GitHub().get(endpoint) if '/check-runs?' in endpoint else original(endpoint)
        self.client.get = get
        for payload, reason in cases:
            with self.subTest(payload=payload), self.anonymous(json.dumps(payload).encode()):
                with self.assertRaisesRegex(DeliveryError, reason):
                    self.snapshot()
