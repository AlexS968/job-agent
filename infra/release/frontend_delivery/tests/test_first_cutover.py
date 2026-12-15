"""Use the actual controller packager and import the extracted Lambda handler."""
import base64
import copy
import hashlib
from html.parser import HTMLParser
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit
import zipfile

from infra.release.core import package
from .. import mode_control as mode
from ..core import DeliveryError, encoded, digest
from ..store import LocalStore

ROOT = Path(__file__).resolve().parents[4]
CONTROLLER = 'a' * 40


class ServiceError(RuntimeError):
    def __init__(self, code):
        self.response = {'Error': {'Code': code}}


class FixtureLambda:
    def __init__(self, package_hash):
        self.code = package_hash
        self.variables = {'PAGE_FEEDBACK_ENABLED': 'true', 'COGNITO_ISSUER': 'https://test.invalid'}
        self.generation = 1
        self.updates = []
        self.failure = None

    def get_function_configuration(self, FunctionName):
        assert FunctionName == mode.FUNCTION
        return {'FunctionName': FunctionName, 'CodeSha256': self.code, 'RevisionId': str(self.generation),
                'State': 'Active', 'LastUpdateStatus': 'Successful', 'Environment': {'Variables': dict(self.variables)}}

    def update_function_configuration(self, *, FunctionName, RevisionId, Environment):
        assert FunctionName == mode.FUNCTION
        if RevisionId != str(self.generation):
            raise ServiceError('PreconditionFailedException')
        self.updates.append((FunctionName, RevisionId, copy.deepcopy(Environment)))
        if self.failure == 'before':
            raise TimeoutError('synthetic request loss')
        self.variables = dict(Environment['Variables'])
        self.generation += 1
        if self.failure == 'after':
            raise TimeoutError('synthetic response loss')


class FixtureS3:
    def __init__(self, store):
        self.store, self.denied, self.reads = store, False, []

    def get_object(self, *, Bucket, Key):
        self.reads.append(Key)
        assert Bucket == self.store.bucket and Key.startswith('release/frontend/')
        if self.denied:
            raise ServiceError('AccessDenied')
        data, tag = self.store.get(Key.removeprefix('release/frontend/'))
        if data is None:
            raise ServiceError('NoSuchKey')
        return {'Body': io.BytesIO(data), 'ETag': tag}


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag in ('script', 'img') and values.get('src'):
            self.urls.add(values['src'])
        if tag == 'link' and values.get('href'):
            self.urls.add(values['href'])


class FirstCutoverTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.store = LocalStore(self.directory / 'objects.db')
        self.store.bucket = 'synthetic-release-bucket'
        self.s3 = FixtureS3(self.store)
        self.handler, self.files, code = self.packaged('initial')
        self.client = FixtureLambda(code)
        self.version = '1' * 64
        self.remote = {'index.html': (f'<link rel="stylesheet" href="/style.css?v={self.version}">'
                                      f'<script src="/app.js?v={self.version}"></script>').encode(),
                       'app.js': b'console.log("fixture")', 'style.css': b'body{color:navy}'}
        for name, value in self.remote.items():
            self.store.immutable(f'versions/{self.version}/{name}', value)
        self.pointer = {'version': self.version, 'hashes': {k: digest(v) for k, v in self.remote.items()}}
        self.store.put('pointer.json', encoded(self.pointer), create=True)
        self.set_backend('b' * 40)

    def set_backend(self, revision):
        _, old = self.store.get('backend.json')
        self.store.put('backend.json', encoded({'revision': revision, 'apiContract': 'job-agent-page-api-v1'}),
                       tag=old, create=old is None)
        self.policy = {'environment': 'production', 'production_pairs': [{'candidate': self.version, 'backend': revision, 'archive_sha256': '9' * 64, 'probe_sha': '2' * 40}]}

    def packaged(self, name, later=False):
        root = ROOT
        if later:
            import shutil
            root = self.directory / 'later-source'
            folder = root / 'infra/page/lambda'
            shutil.copytree(ROOT / 'infra/page/lambda', folder)
            with (folder / 'handler.py').open('a') as source:
                source.write('\nSYNTHETIC_LATER_API_PACKAGE = True\n')
        archive = self.directory / (name + '.zip')
        package(root, 'page', archive)
        extracted = self.directory / name
        with zipfile.ZipFile(archive) as source:
            names = source.namelist()
            self.assertIn('frontend_static.py', names)
            self.assertIn('embedded-release.json', names)
            source.extractall(extracted)
        spec = importlib.util.spec_from_file_location('fixture_page_'+name, extracted / 'handler.py')
        handler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(handler)
        return handler, extracted, base64.b64encode(hashlib.sha256(archive.read_bytes()).digest()).decode()

    def invoke(self, route, method='GET'):
        import sys
        spec = importlib.util.spec_from_file_location('frontend_static', self.files / 'frontend_static.py')
        static = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(static)
        path = urlsplit(route)
        event = {'rawPath': path.path, 'queryStringParameters': dict(parse_qsl(path.query)),
                 'requestContext': {'http': {'method': method}}}
        with patch.dict(sys.modules, {'frontend_static': static}), \
                patch.dict('os.environ', self.client.variables, clear=True), \
                patch.object(self.handler.boto3, 'client', return_value=self.s3) as client:
            response = self.handler.handler(event, None)
        self.assertEqual('nosniff', response['headers']['X-Content-Type-Options'])
        if path.path in ('/config', '/market-analysis'):
            client.assert_not_called()
        return response

    def assert_owner_session(self):
        from infra.page.test_handler import FakeDataApi, event, row

        db = FakeDataApi([row()])
        claims = event()
        issuer = claims['requestContext']['authorizer']['lambda']['issuer']
        with patch.dict('os.environ', {**self.client.variables, 'COGNITO_ISSUER': issuer,
                        'DB_CLUSTER_ARN': 'fixture-cluster', 'DB_READER_SECRET_ARN': 'fixture-reader'}, clear=True), \
                patch.object(self.handler.boto3, 'client', return_value=db) as client:
            response = self.handler.handler(claims, None)
        self.assertEqual(200, response['statusCode'])
        self.assertEqual(1, len(json.loads(response['body'])['items']))
        client.assert_called_once_with('rds-data')

    def assert_embedded(self):
        start = len(self.s3.reads)
        response = self.invoke('/')
        manifest = json.loads((self.files / 'embedded-release.json').read_text())
        self.assertEqual('5b6053d93baf5df7195154d64b0c0c87ffbae2f9', manifest['sourceRevision'])
        self.assertEqual('job-agent-page-api-v1', manifest['apiContract'])
        self.assertEqual(200, response['statusCode'])
        self.assertEqual('no-store', response['headers']['Cache-Control'])
        self.assertEqual(manifest['files']['index.html'], digest(response['body'].encode()))
        assets = Assets()
        assets.feed(response['body'])
        self.assertEqual({'/app.js','/style.css','/read-recovery.js','/browser-session.js','/?asset=brand-icon'}, assets.urls)
        for route in sorted(assets.urls):
            asset = self.invoke(route)
            self.assertEqual(200, asset['statusCode'])
            self.assertEqual('no-store', asset['headers']['Cache-Control'])
            self.assertEqual(response['headers']['Content-Security-Policy'], asset['headers']['Content-Security-Policy'])
            name = 'brand-icon.png.base64' if route.startswith('/?') else route[1:]
            self.assertEqual(manifest['files'][name], digest((self.files/name).read_bytes()))
            if name.endswith('.base64'):
                self.assertEqual('image/png', asset['headers']['Content-Type'])
                self.assertTrue(base64.b64decode(asset['body']).startswith(b'\x89PNG'))
            else:
                self.assertEqual(manifest['files'][name], digest(asset['body'].encode()))
        self.assertEqual(start, len(self.s3.reads))
        return response['headers']['Content-Security-Policy']

    @staticmethod
    def compatible(version, archive, backend, etag, hashes):
        return {'scope': 'connected-api', 'passed': True, 'candidate': version, 'backend': backend}

    def plan(self, action):
        return mode.plan(self.client, CONTROLLER, action, self.store, self.policy, self.compatible)

    def apply(self, operation, approval=None):
        remote = operation['mode'] == 'remote'
        return mode.apply(self.client, CONTROLLER, operation, approval or digest(encoded(operation)),
                          self.store if remote else None, self.policy, self.compatible, wait=lambda _: None)

    def assert_remote(self, csp):
        for route, name in (('/', 'index.html'), ('/app.js', 'app.js'), ('/style.css', 'style.css')):
            served = self.invoke(route if route == '/' else f'{route}?v={self.version}')
            self.assertEqual(200, served['statusCode'])
            self.assertEqual(self.version, served['headers']['X-Frontend-Version'])
            self.assertEqual(csp, served['headers']['Content-Security-Policy'])
            self.assertEqual(self.remote[name], served['body'].encode())
            content_type = {'index.html':'text/html; charset=utf-8', 'app.js':'text/javascript; charset=utf-8',
                            'style.css':'text/css; charset=utf-8'}[name]
            self.assertEqual(content_type, served['headers']['Content-Type'])
            self.assertEqual('no-store' if route == '/' else 'public, max-age=31536000, immutable',
                             served['headers']['Cache-Control'])
        for route in ('/app.js', '/read-recovery.js', '/browser-session.js', '/?asset=brand-icon'):
            legacy = self.invoke(route)
            self.assertEqual(200, legacy['statusCode'])
            self.assertNotIn('X-Frontend-Version', legacy['headers'])
        self.assertEqual(404, self.invoke('/app.js?v=' + 'f' * 64)['statusCode'])
        self.assertEqual(404, self.invoke('/app.js?v=../invalid')['statusCode'])

    def test_denial_then_explicit_embedded_recovery_with_same_handler_then_later_package(self):
        original = self.handler.handler
        csp = self.assert_embedded()
        self.apply(self.plan('remote'))
        self.assert_remote(csp)
        self.s3.denied = True
        failure = self.invoke('/')
        self.assertEqual(503, failure['statusCode'])
        self.assertEqual({'code':'STATIC_UNAVAILABLE'}, json.loads(failure['body']))
        self.assertEqual(200, self.invoke('/browser-session.js')['statusCode'])
        package_hash = self.client.code
        self.apply(self.plan('embedded'))
        self.assertIs(original, self.handler.handler)
        self.assertEqual(package_hash, self.client.code)
        self.assert_embedded()
        self.assertEqual({'feedbackEnabled': True}, json.loads(self.invoke('/config')['body']))
        self.assertEqual(403, self.invoke('/market-analysis')['statusCode'])
        self.assert_owner_session()
        self.assertEqual(404, self.invoke('/app.js?v=' + self.version)['statusCode'])
        self.handler, self.files, self.client.code = self.packaged('later', later=True)
        self.client.generation += 1
        self.assertNotEqual(package_hash, self.client.code)
        self.assert_embedded()
        self.s3.denied = False
        self.set_backend('c' * 40)
        approved = self.plan('remote')
        self.assertEqual('c' * 40, approved['remote']['backend']['revision'])
        self.assertEqual({'mode':'embedded', 'package': self.client.code}, approved['recovery_target'])
        self.apply(approved)
        self.assert_remote(csp)
        self.assertIsNone(self.store.get('active.json')[0])

    def test_missing_unreadable_or_invalid_pointer_never_falls_back(self):
        self.apply(self.plan('remote'))
        _, tag = self.store.get('pointer.json')
        self.store.delete('pointer.json', tag)
        self.assertEqual(503, self.invoke('/')['statusCode'])
        tag = self.store.put('pointer.json', b'{malformed', create=True)
        self.assertEqual(503, self.invoke('/')['statusCode'])
        self.store.put('pointer.json', encoded({'version': '../invalid'}), tag=tag)
        self.assertEqual(503, self.invoke('/')['statusCode'])
        self.s3.denied = True
        self.apply(self.plan('embedded'))
        self.assert_embedded()

    def test_plan_rejects_bad_hash_and_stale_pointer_package_or_approval(self):
        approved = self.plan('remote')
        data, tag = self.store.get('pointer.json')
        self.store.put('pointer.json', data, tag=tag)
        for request, approval in ((approved, None), (self.plan('remote'), '0' * 64)):
            with self.assertRaises(DeliveryError):
                self.apply(request, approval)
        self.assertFalse(self.client.updates)
        approved = self.plan('remote')
        self.client.generation += 1
        with self.assertRaisesRegex(DeliveryError, 'MODE_APPROVAL_STALE'):
            self.apply(approved)
        data, tag = self.store.get(f'versions/{self.version}/app.js')
        self.store.put(f'versions/{self.version}/app.js', data+b'!', tag=tag)
        with self.assertRaisesRegex(DeliveryError, 'REMOTE_ASSET_MISMATCH'):
            self.plan('remote')
        self.assert_embedded()
        self.assertIsNone(self.store.get('active.json')[0])

    def test_interrupted_first_switch_reads_back_or_retries_with_same_approval(self):
        approved = self.plan('remote')
        self.client.failure = 'before'
        with self.assertRaisesRegex(DeliveryError, 'MODE_UPDATE_UNCONFIRMED'):
            self.apply(approved)
        self.assert_embedded()
        self.assertIsNotNone(self.store.get('active.json')[0])
        self.client.failure = 'after'
        self.apply(approved)
        self.assertEqual(2, len(self.client.updates))
        self.apply(approved)
        self.assertEqual(2, len(self.client.updates))
        self.assertIsNone(self.store.get('active.json')[0])

    def test_new_remote_lock_is_released_if_configuration_read_fails_before_write(self):
        approved = self.plan('remote')
        with patch.object(self.client, 'get_function_configuration', side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                self.apply(approved)
        self.assertEqual([], self.client.updates)
        self.assertIsNone(self.store.get('active.json')[0])
        self.assert_embedded()

    def test_recovery_keeps_original_lock_when_configuration_read_is_unavailable(self):
        approved = self.plan('remote')
        self.client.failure = 'before'
        with self.assertRaisesRegex(DeliveryError, 'MODE_UPDATE_UNCONFIRMED'):
            self.apply(approved)
        lock = self.store.get('active.json')
        self.assertIsNotNone(lock[0])
        with patch.object(self.client, 'get_function_configuration', side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                self.apply(approved)
        self.assertEqual(lock, self.store.get('active.json'))
        self.assertEqual(1, len(self.client.updates))
        self.client.failure = None
        self.apply(approved)
        self.assertIsNone(self.store.get('active.json')[0])

    def test_mode_workflow_is_protected_and_disabled_by_default(self):
        flow = json.loads((ROOT/'.github/workflows/frontend-serving-mode.yml').read_text())
        self.assertNotIn('id-token', flow['permissions'])
        self.assertEqual({'contents': 'read', 'id-token': 'write'}, flow['jobs']['describe']['permissions'])
        apply = flow['jobs']['change_mode']
        self.assertEqual('production', apply['environment'])
        self.assertEqual('describe', apply['needs'])
        self.assertIn("vars.FRONTEND_MODE_CONTROL_ENABLED == 'true'", apply['if'])
        self.assertIn("github.ref == 'refs/heads/main'", apply['if'])
        self.assertEqual("${{ steps.describe.outputs.mode }}", flow['jobs']['describe']['outputs']['mode'])
        steps = flow['jobs']['describe']['steps']
        self.assertIn('mode_control summarize', steps[1]['run'])
        for step in steps[2:]:
            self.assertEqual("steps.describe.outputs.mode == 'remote'", step['if'])
        self.assertEqual('${{ vars.FRONTEND_MODE_PREFLIGHT_ROLE_ARN }}', steps[-2]['with']['role-to-assume'])
        self.assertIn('mode_control preflight', steps[-1]['run'])
        queue = apply['concurrency']
        self.assertIs(queue['cancel-in-progress'], False)
        self.assertEqual('job-agent-frontend-mode-${{ needs.describe.outputs.mode }}', queue['group'])
        groups = set()
        for value in ('embedded', 'remote'):
            with self.subTest(mode=value):
                self.assertIn(f"needs.describe.outputs.mode == '{value}'", apply['if'])
                self.assertEqual('production', apply['environment'])
                groups.add(queue['group'].replace('${{ needs.describe.outputs.mode }}', value))
        self.assertEqual({'job-agent-frontend-mode-embedded', 'job-agent-frontend-mode-remote'}, groups)
        self.assertEqual('${{ needs.describe.outputs.mode }}', apply['env']['VALIDATED_MODE'])

    def test_description_exports_only_a_mode_bound_to_the_approved_request(self):
        import os
        output = self.directory / 'output'
        summary = self.directory / 'summary'
        base = {'GITHUB_REPOSITORY': mode.BACKEND_REPOSITORY, 'GITHUB_REPOSITORY_ID': mode.BACKEND_ID,
                'GITHUB_REF': mode.REF, 'GITHUB_WORKFLOW_REF': mode.WORKFLOW_REF, 'GITHUB_EVENT_NAME': 'workflow_dispatch',
                'GITHUB_SHA': CONTROLLER, 'GITHUB_WORKFLOW_SHA': CONTROLLER,
                'GITHUB_OUTPUT': str(output), 'GITHUB_STEP_SUMMARY': str(summary)}
        with patch('sys.argv', ['mode_control', 'summarize']), \
                patch.object(mode.subprocess, 'check_output', return_value=CONTROLLER):
            for action in ('embedded', 'remote'):
                request = self.plan(action)
                with patch.dict(os.environ, base | {'OPERATION': json.dumps(request),
                                'APPROVAL': digest(encoded(request))}, clear=True):
                    mode.main()
            request = self.plan('embedded')
            with patch.dict(os.environ, base | {'OPERATION': json.dumps(request), 'APPROVAL': '0'*64}, clear=True):
                with self.assertRaisesRegex(DeliveryError, 'MODE_APPROVAL_MISMATCH'):
                    mode.main()
        self.assertEqual('mode=embedded\nmode=remote\n', output.read_text())
