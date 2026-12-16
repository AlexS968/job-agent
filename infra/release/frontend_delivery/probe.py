"""Run an exact frontend ZIP against a Git-object checkout of the page and session handlers."""
import argparse
import base64
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib import import_module
import json
import os
import socket
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.parse import parse_qsl, urlsplit
from unittest.mock import patch

from .compatibility import (CHECKS, FIXTURE_PATHS, PRODUCTION, SYNTHETIC, WORKFLOW_REF,
                            hex_digest, record, settings, subject, verify_frozen_deployment)
from .core import MAX_ARCHIVE, DeliveryError, digest, encoded, require, served_assets, strict_json, validate_archive

ISSUER = 'https://synthetic-issuer.test'
OWNER = 'synthetic-owner'
COOKIE = 'a' * 42 + 'A'
NORMAL = 'Synthetic A9 platform engineer'
EXCLUDED = 'Synthetic A9 excluded engineer'
SKILL_NAME = 'Synthetic A9 Java'
GIT_FILES = ['infra/page/lambda', 'infra/page/session', *FIXTURE_PATHS[:2]]
LOCAL_ENV = {'HOME', 'PATH', 'TMPDIR', 'SYSTEMROOT', 'LANG', 'LC_ALL'}


def child_environment(home):
    return {**{key: os.environ[key] for key in LOCAL_ENV - {'HOME'} if key in os.environ},
            'HOME': str(home), 'XDG_CONFIG_HOME': str(home), 'XDG_CACHE_HOME': str(home),
            'AWS_EC2_METADATA_DISABLED': 'true', 'PYTHONDONTWRITEBYTECODE': '1'}


def fixture_hashes(revision):
    require(hex_digest(revision, 40), 'PROBE_BACKEND_REVISION_INVALID')
    return {path: digest(subprocess.check_output(['git', 'show', f'{revision}:{path}'], timeout=10))
            for path in FIXTURE_PATHS}


class SkillsFixture:
    """Capture provider rows from the production revision's own handler tests."""
    def __init__(self, module):
        self.module = module
        self.inventory = self.capture('test_dense_lists_are_projected_and_history_paginates_without_losing_full_rows')[0]
        self.write = self.capture('test_v2_receipt_requires_complete_original_request')[0]
        self.inventory.update(v2Revision=module.ZERO, v2Active=False)
        self.inventory['items'] = [{**self.inventory['items'][0], 'skillId': module.SKILL,
                                    'name': SKILL_NAME, 'active': True, 'classification': None, 'v2': None}]

    def assessment_response(self, args):
        require(args == {'skillId': self.module.SKILL, 'offset': 0, 'limit': 20}, 'PROBE_EDITOR_IDENTITY')
        row, = self.inventory['items']
        return self.module.result({
            'skill': {key: row[key] for key in ('skillId', 'kind', 'name', 'active')},
            'assessment': row['assessment'], 'v2': None, 'classification': None,
            'v2Revision': self.inventory['v2Revision'], 'inventoryRevision': self.inventory['inventoryRevision'],
            'dictionaryVersion': self.inventory['dictionaryVersion'], 'remapFrom': [],
            'previousAssessments': [], 'nextOffset': None}).records

    def capture(self, test):
        values = []
        original = self.module.result

        def observe(body):
            import copy
            values.append(copy.deepcopy(body))
            return original(body)

        with patch.object(self.module, 'result', side_effect=observe):
            case = self.module.SkillsHandlerTest(test)
            outcome = case.run()
        require(outcome.wasSuccessful() and values, 'PROBE_SKILLS_FIXTURE_INVALID')
        return values

    def inventory_response(self):
        return self.module.result(self.inventory).records

    def write_response(self, request, replayed):
        template = self.write['request']
        require({key: value for key, value in request.items() if key != 'requestId'}
                == {key: value for key, value in template.items() if key != 'requestId'},
                'PROBE_SKILLS_WRITE_SHAPE')
        return self.module.result({**self.write, 'request': request, 'replayed': replayed}).records


def check_inventory(body, fixture):
    item, = body['items']
    expected, = fixture.inventory['items']
    require(body.get('action') == 'inventory' and body.get('scope') == 'alex-de'
            and type(body.get('offset')) is int and body['offset'] == 0
            and body.get('inventoryRevision') == fixture.inventory['inventoryRevision']
            and body.get('dictionaryVersion') == fixture.inventory['dictionaryVersion']
            and 'nextOffset' in body and body['nextOffset'] is None
            and all(item.get(key) == expected[key] for key in ('skillId', 'name', 'kind'))
            and isinstance(item.get('assessment'), dict), 'PROBE_SKILLS_RESPONSE_SHAPE')


def execution_identity(local, browser_version, environ):
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    if local:
        workflow_ref = workflow_id = run_id = attempt = None
    else:
        expected, workflow_id = settings(environ)
        workflow_ref = environ.get('GITHUB_WORKFLOW_REF')
        run_id = int(environ.get('GITHUB_RUN_ID', '0'))
        attempt = int(environ.get('GITHUB_RUN_ATTEMPT', '0'))
        require(environ.get('GITHUB_REPOSITORY_ID') == '1414298987' and environ.get('GITHUB_REF') == 'refs/heads/main'
                and environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and workflow_ref == WORKFLOW_REF
                and revision == expected == environ.get('GITHUB_WORKFLOW_SHA') == environ.get('GITHUB_SHA')
                and not subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=all']),
                'PROBE_UNTRUSTED_EXECUTION')
    return {'mode': SYNTHETIC if local else PRODUCTION, 'controller_sha': revision,
            'workflow_ref': workflow_ref, 'workflow_id': workflow_id, 'run_id': run_id, 'attempt': attempt,
            'browser_version': browser_version, 'created_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}


class DataApi:
    """Synthetic provider; real handlers still validate requests and encode consumer responses."""
    def __init__(self, handler, fixtures, skills):
        self.handler = handler
        self.fixtures = fixtures
        self.skills = skills
        self.accepted = []
        self.inventory_reads = 0
        self.inventory_contract_failed = False
        self.partitions = set()
        self.writes = 0

    def execute_statement(self, **args):
        values = {item['name']: self.handler.cell_value(item['value']) for item in args['parameters']}
        sql = args['sql']
        if sql == self.handler.SKILLS_READ_SQL:
            require(values['issuer'] == ISSUER and values['subject'] == OWNER
                    and values['scope'] == 'alex-de' and args['secretArn'] == 'synthetic-reader',
                    'PROBE_PROVIDER_MISMATCH')
            if values['action'] == 'assessment':
                return {'records': self.skills.assessment_response(strict_json(values['args']))}
            require(values['action'] == 'inventory', 'PROBE_PROVIDER_MISMATCH')
            self.inventory_reads += 1
            return {'records': self.skills.inventory_response()}
        if sql == self.handler.SKILLS_V2_WRITE_SQL:
            data = strict_json(values['request'])
            require(values['issuer'] == ISSUER and values['subject'] == OWNER
                    and args['secretArn'] == 'synthetic-writer',
                    'PROBE_PROVIDER_MISMATCH')
            require(not self.accepted or data == self.accepted[0], 'PROBE_RETRY_CHANGED_REQUEST')
            records = self.skills.write_response(data, bool(self.accepted))
            self.accepted.append(data)
            self.writes = 1
            return {'records': records}
        require('AS skills_counts' in sql and values['profile'] == 'alex-de' and args['secretArn'] == 'synthetic-reader',
                'PROBE_PROVIDER_MISMATCH')
        partition = values['skills']
        self.partitions.add(partition)
        excluded = partition == 'EXCLUDED'
        item = self.fixtures.row()
        item[2] = {'stringValue': EXCLUDED if excluded else NORMAL}
        records = self.fixtures.projected_records([item], sql)
        records[0][48] = {'stringValue': json.dumps({
            'excluded': excluded, 'state': 'CURRENT', 'reason': 'REQUIRED_BLOCKER' if excluded else 'NO_REQUIRED_BLOCKER',
            'blockerCount': int(excluded), 'calculationId': '123',
        })}
        records[0][49] = {'stringValue': '{"normal":1,"excluded":1}'}
        return {'records': records}


def session_service(module, origin):
    now = int(time.time())
    item = {'status': 'ACTIVE', 'issuer': ISSUER, 'subject': OWNER, 'owner': True,
            'expires': now + 600, 'accessExpires': now + 600, 'csrf': 'synthetic-csrf'}

    class Store:
        def get(self, key):
            return item if key == 'session:' + module.digest(COOKIE) else None

    return module.Sessions(Store(), None, origin)


def bridge(handler, session, provider):
    class Gateway(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.dispatch()

        def do_POST(self):
            self.dispatch()

        def dispatch(self):
            url = urlsplit(self.path)
            event = {'rawPath': url.path, 'queryStringParameters': dict(parse_qsl(url.query)),
                     'headers': dict(self.headers), 'cookies': self.headers.get_all('Cookie', []),
                     'requestContext': {'http': {'method': self.command}}}
            if self.command == 'POST':
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 <= length <= 16000:
                    return self.send_error(413)
                event['body'] = self.rfile.read(length).decode()
            if url.path == '/session':
                result = session.handle(event)
            else:
                if url.path in ('/vacancies', '/feedback'):
                    auth = session.handle({**event, 'type': 'REQUEST'})
                    if not auth['isAuthorized']:
                        return self.reply(handler.response(403, {'error': 'synthetic gateway denied'}))
                    event['requestContext']['authorizer'] = {'lambda': auth['context']}
                result = handler.handler(event, None)
                if url.path == '/vacancies' and event['queryStringParameters'].get('view') == 'skills' and event['queryStringParameters'].get('action', 'inventory') == 'inventory' and result['statusCode'] == 200:
                    try:
                        check_inventory(strict_json(result['body']), provider.skills)
                    except (ValueError, KeyError, TypeError, DeliveryError):
                        provider.inventory_contract_failed = True
                        result = handler.response(502, {'error': 'synthetic Skills contract mismatch'})
                if url.path == '/feedback' and result['statusCode'] == 201 and provider.writes == 1:
                    # Lose the first response after the synthetic provider committed it.
                    result = handler.response(503, {'error': 'synthetic response lost'})
            self.reply(result)

        def reply(self, result):
            body = result['body']
            body = base64.b64decode(body) if result.get('isBase64Encoded') else body.encode()
            self.send_response(result['statusCode'])
            for name, value in result['headers'].items():
                self.send_header(name, value)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Gateway


def run_browser(directory, chrome, node, origin):
    command = [node, str(Path(__file__).with_name('probe_browser.cjs')), chrome, str(directory), origin, COOKIE,
               NORMAL, EXCLUDED, SKILL_NAME]
    run = subprocess.run(command, env=child_environment(directory), capture_output=True, text=True, timeout=55)
    if run.stderr:
        print(run.stderr, file=sys.stderr, end='')
    return strict_json(run.stdout), run.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('archive', 'run', 'deployment', 'deployment-sha256', 'report', 'chrome'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--node', default='node')
    parser.add_argument('--local-synthetic', action='store_true', help='Allow a synthetic local smoke test')
    options = parser.parse_args()
    require(options.local_synthetic or (
        sys.platform == 'linux' and {name for _, name in socket.if_nameindex()} == {'lo'}
    ), 'PROBE_REQUIRES_LOOPBACK_ONLY_RUNNER')
    with Path(options.deployment).open('rb') as evidence:
        raw = evidence.read(8193)
    require(len(raw) <= 8192, 'PROBE_DEPLOYMENT_EVIDENCE_TOO_LARGE')
    frozen = strict_json(raw)
    deployment = verify_frozen_deployment(frozen, options.deployment_sha256)
    execution = execution_identity(options.local_synthetic, None, os.environ)
    hashes_from_git = fixture_hashes(deployment['revision'])
    with Path(options.archive).open('rb') as archive:
        raw = archive.read(MAX_ARCHIVE + 1)
    run = strict_json(Path(options.run).read_bytes())
    candidate, contents, script, css = validate_archive(raw, run)
    served = served_assets(candidate, contents, script, css)
    hashes = {name: digest(value) for name, value in served.items()}
    pair = subject(candidate['id'], digest(raw), frozen['receipt'], frozen['etag'], hashes, frozen['journal_sha256'])
    with tempfile.TemporaryDirectory(prefix='a9-probe-') as name:
        directory = Path(name)
        # Read Git objects so working-tree edits cannot change the provider under test.
        with (directory / 'backend.tar').open('wb') as bundle:
            subprocess.run(['git', 'archive', deployment['revision'], *GIT_FILES], stdout=bundle, check=True, timeout=10)
        subprocess.run(['tar', '-xf', 'backend.tar'], cwd=directory, check=True, timeout=10)
        fixture = directory / 'infra/page/test_handler.py'
        sys.path.insert(0, str(fixture.parent / 'lambda'))
        from importlib.util import module_from_spec, spec_from_file_location
        for module, file in (('infra.page.test_handler', fixture),
                             ('infra.page.test_skills_handler', fixture.with_name('test_skills_handler.py'))):
            spec = spec_from_file_location(module, file)
            loaded = module_from_spec(spec)
            sys.modules[module] = loaded
            spec.loader.exec_module(loaded)
        fixtures = sys.modules['infra.page.test_handler']
        skills = SkillsFixture(loaded)
        sys.path.insert(0, str(fixture.parent / 'session'))
        sessions = import_module('session_handler')
        page = fixtures.page
        provider = DataApi(page, fixtures, skills)
        guard = {'FRONTEND_SERVING_MODE': 'remote', 'FRONTEND_RELEASE_BUCKET': 'synthetic-bucket',
                 'COGNITO_ISSUER': ISSUER, 'DB_CLUSTER_ARN': 'synthetic-cluster',
                 'DB_READER_SECRET_ARN': 'synthetic-reader', 'DB_FEEDBACK_SECRET_ARN': 'synthetic-writer',
                 'PAGE_FEEDBACK_ENABLED': 'true', 'ACCOUNT_FOUNDATION_ENABLED': 'false',
                 'LEGACY_FEEDBACK_OWNER_SUB': OWNER}
        paths = {f"release/frontend/versions/{candidate['id']}/{key}": value for key, value in served.items()}
        paths['release/frontend/pointer.json'] = encoded({'version': candidate['id'], 'hashes': hashes})

        class Storage:
            def get_object(self, *, Bucket, Key, **_):
                from io import BytesIO
                require(Bucket == 'synthetic-bucket' and Key in paths, 'PROBE_STORAGE_DENIED')
                return {'Body': BytesIO(paths[Key]), 'ETag': '"synthetic"'}

        storage = Storage()
        clients = {'s3': storage, 'rds-data': provider}
        with patch.dict(os.environ, {**child_environment(directory), **guard}, clear=True), \
                patch.object(page.boto3, 'client', side_effect=lambda service, **_: clients[service]):
            # Only the single synthetic gateway listens. Neither SDK substitute has a release write method.
            with HTTPServer(('127.0.0.1', 0), BaseHTTPRequestHandler) as server:
                origin = f'http://127.0.0.1:{server.server_port}'
                server.RequestHandlerClass = bridge(page, session_service(sessions, origin), provider)
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    browser, status = run_browser(directory, options.chrome, options.node, origin)
                finally:
                    server.shutdown()
                    thread.join(timeout=3)
        checks = browser['checks']
        for field, passed in (('vacancies-normal-excluded', provider.partitions == {'NORMAL', 'EXCLUDED'}),
                              ('skills-inventory', provider.inventory_reads and not provider.inventory_contract_failed),
                              ('protected-write-idempotent-retry', len(provider.accepted) == 2 and provider.writes == 1)):
            if checks.get(field) == 'pass' and not passed:
                checks[field] = 'fail'
        execution['browser_version'] = browser['version']
        if execution['browser_version'] is None:
            print(encoded(checks).decode(), file=sys.stderr)
            raise SystemExit(1)
        report = record(pair, execution, hashes_from_git, checks, runner_completed=status == 0)
    with Path(options.report).open('xb') as output:
        output.write(encoded(report) + b'\n')
    if status or not report['passed']:
        raise SystemExit(1)



if __name__ == '__main__':
    main()
