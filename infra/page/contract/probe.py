"""Credential-free connected browser check against real page and session handlers."""
import argparse
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib import import_module
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.parse import parse_qsl, urlsplit
from unittest.mock import patch

from infra.page.contract.live import ICON, favicon_path
from infra.release.core import ReleaseError as DeliveryError, digest, encoded, require

CHECKS = ('owner-read-boundary', 'vacancies-normal-excluded', 'skills-inventory',
          'protected-write-idempotent-retry', 'vacancy-decision-replay', 'skills-override-replay',
          'source-report', 'market-analysis', 'session-lifecycle')
ASSET_NAMES = ('index.html', 'app.js', 'style.css')
MAX_ASSET_BYTES = 2_000_000


def strict_json(value):
    def unique(pairs):
        result = {}
        for key, item in pairs:
            require(key not in result, 'DUPLICATE_JSON_KEY')
            result[key] = item
        return result
    return json.loads(value, object_pairs_hook=unique)


ISSUER = 'https://synthetic-issuer.test'
OWNER = 'synthetic-owner'
COOKIE = 'a' * 42 + 'A'
EXPIRED_COOKIE = 'b' * 42 + 'Q'
CSRF = 'synthetic-csrf'
NORMAL = 'Synthetic A9 platform engineer'
EXCLUDED = 'Synthetic A9 excluded engineer'
SKILL_NAME = 'Synthetic A9 Java'
GIT_FILES = ('infra/page/lambda', 'infra/page/session', 'infra/page/test_handler.py', 'infra/page/test_skills_handler.py')
LOCAL_ENV = {'HOME', 'PATH', 'TMPDIR', 'SYSTEMROOT', 'LANG', 'LC_ALL'}
BROWSER_OUTPUT_LIMIT = 8192
BROWSER_PROCESS_CODES = {'PROBE_BROWSER_CLOSED', 'PROBE_BROWSER_COMMAND_FAILED', 'PROBE_BROWSER_TIMEOUT'}
BROWSER_CHECK_CODES = {
    'PROBE_ADVISORY_EVIDENCE', 'PROBE_ADVISORY_NOT_RETAINED', 'PROBE_ADVISORY_RECEIPT',
    'PROBE_CONTROL_MISSING', 'PROBE_DECISION_CARD', 'PROBE_DECISION_EDITOR_MISSING',
    'PROBE_DECISION_RECEIPT', 'PROBE_EDIT',
    'PROBE_MARKET_ANALYSIS', 'PROBE_MARKET_ANALYSIS_ROWS', 'PROBE_OVERRIDE_NOT_RETAINED',
    'PROBE_OVERRIDE_RECEIPT', 'PROBE_SELECT_MISSING', 'PROBE_SIGNED_OUT', 'PROBE_SKILLS_INVENTORY',
    'PROBE_SOURCE_REPORT', 'PROBE_SOURCE_REPORT_ROWS', 'PROBE_UI_EVALUATION_FAILED',
    'PROBE_VACANCIES_EXCLUDED', 'PROBE_VACANCIES_NORMAL', 'PROBE_VACANCIES_SELECTOR',
    'PROBE_WRITE_CONFIRMATION', 'PROBE_ZERO',
    'PROBE_LIFECYCLE_OWNER_ACTIVE', 'PROBE_LIFECYCLE_ACTIVE_CSRF', 'PROBE_LIFECYCLE_EXPIRED_SESSION',
    'PROBE_LIFECYCLE_OBSOLETE_CSRF', 'PROBE_LIFECYCLE_LOGOUT_CONTROL', 'PROBE_LIFECYCLE_SIGNED_OUT',
    'PROBE_LIFECYCLE_LOGOUT_CONFIRMED', 'PROBE_LIFECYCLE_REVOKED_SESSION', 'PROBE_LIFECYCLE_REVOKED_CSRF',
}


class DiagnosedFailure(DeliveryError):
    """The probe already emitted a safe diagnostic for this terminal failure."""


def check_outcomes(checks):
    return {name: checks[name] for name in CHECKS
            if type(checks.get(name)) is str and checks[name] in ('pass', 'fail', 'not_run')}


def diagnostic(category, *, phase, checks=None, code=None, replay=None):
    entry = {'category': category, 'phase': phase}
    if checks is not None:
        entry['checks'] = check_outcomes(checks)
    if code in BROWSER_PROCESS_CODES or code in BROWSER_CHECK_CODES:
        entry['code'] = code
    if replay is not None:
        submissions, persisted_writes = replay
        entry['submissions'] = min(submissions, 1000)
        entry['persisted_writes'] = min(persisted_writes, 1000)
    print('COMPATIBILITY_DIAGNOSTIC ' + encoded(entry).decode(), file=sys.stderr)


class ProbeServer(HTTPServer):
    def __init__(self, request_handler, phase):
        super().__init__(('127.0.0.1', 0), request_handler)
        self.phase = phase
        self.request_failed = False

    def handle_error(self, _request, _client_address):
        if not self.request_failed:
            self.request_failed = True
            diagnostic('server_request', phase=self.phase)


def child_environment(home):
    return {**{key: os.environ[key] for key in LOCAL_ENV - {'HOME'} if key in os.environ},
            'HOME': str(home), 'XDG_CONFIG_HOME': str(home), 'XDG_CACHE_HOME': str(home),
            'AWS_EC2_METADATA_DISABLED': 'true', 'PYTHONDONTWRITEBYTECODE': '1'}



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


def check_report(route, value):
    """Match the exercised nonempty consumer rows without accepting coerced counts."""
    def count(value):
        return type(value) is int and value >= 0

    require(isinstance(value, dict), 'PROBE_REPORT_SHAPE')
    if route == '/source-report':
        require(count(value.get('total')) and value['total'] == 7
                and isinstance(value.get('asOf'), str) and isinstance(value.get('channels'), list)
                and any(isinstance(row, dict) and row.get('channel') == 'LINKEDIN' and count(row.get('vacancies'))
                        and row['vacancies'] == 7 for row in value['channels']), 'PROBE_SOURCE_REPORT_SHAPE')
    else:
        months = value.get('months')
        require(value.get('coverage') == 'UNKNOWN' and isinstance(months, list) and len(months) == 2
                and all(isinstance(row, dict) and count(row.get('total')) and isinstance(row.get('sources'), list) for row in months)
                and [row['total'] for row in months] == [3, 7]
                and all(any(isinstance(source, dict) and source.get('channel') == 'LINKEDIN' and count(source.get('vacancies'))
                            and source['vacancies'] == row['total'] for source in row['sources'])
                        for row in months), 'PROBE_MARKET_ANALYSIS_SHAPE')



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
        self.saved_decisions = {}
        self.saved_skills = {}
        self.saved_dictionary = {}
        self.advisory_reads = 0
        self.replays = {}

    def evidence(self):
        return dict(state='CURRENT', identity='123', sourceId=10, sourceRevision='probe-source-revision',
                    inventoryRevision=self.skills.inventory['inventoryRevision'],
                    dictionaryVersion=self.skills.inventory['dictionaryVersion'], formulaVersion='v2.0',
                    writeRevision=self.skills.module.ZERO,
                    items=[dict(id='synthetic-requirement', importance='PREFERRED',
                                alternatives=[dict(id=self.skills.module.SKILL, name=SKILL_NAME,
                                                   kind='TECHNOLOGY', target=2, mandatoryAllowed=True)],
                                assessed={})], nextOffset=None)

    def verify_decision(self, args):
        matched = self.saved_decisions.get(args['request'])
        require(matched and args['owner'] == OWNER, 'PROBE_PROVIDER_MISMATCH')
        fields = [7, matched['vacancy'], matched['profile'], matched['context_hash'], matched['decision'],
                  matched['reason'], None, matched.get('selected_reasons', '[]')]
        return {'records': [[{'isNull': True} if value is None else
                 {'longValue': value} if type(value) is int else {'stringValue': value} for value in fields]]}


    def execute_statement(self, **args):
        sql = args['sql']
        if sql == 'SELECT status::text FROM public.linkedin_enrichment_owner_status':
            require(not args.get('parameters') and args['secretArn'] == 'synthetic-reader',
                    'PROBE_PROVIDER_MISMATCH')
            return {'records': []}
        values = {item['name']: self.handler.cell_value(item['value']) for item in args['parameters']}
        if sql in (self.handler.INSERT_FEEDBACK_SQL, self.handler.INSERT_FEEDBACK_SET_SQL):
            require(args['secretArn'] == 'synthetic-writer' and values['owner'] == OWNER
                    and values['profile'] == 'alex-de' and values['vacancy'] == 10
                    and values['context_hash'] == 'a' * 64 and values['decision'] == 'INTERESTED',
                    'PROBE_DECISION_WRITE_SHAPE')
            request = values['request']
            if request in self.saved_decisions:
                require(values == self.saved_decisions[request], 'PROBE_RETRY_CHANGED_REQUEST')
                return {'numberOfRecordsUpdated': 0}
            self.saved_decisions[request] = values
            return {'numberOfRecordsUpdated': 1}
        if sql == self.handler.READ_FEEDBACK_SQL:
            return self.verify_decision(values)
        if sql == self.handler.SOURCE_REPORT_SQL:
            require(values['days'] in (7, 30) and args['secretArn'] == 'synthetic-reader',
                    'PROBE_PROVIDER_MISMATCH')
            report = dict(total=7, overlap=0, asOf='2026-10-31T12:00:00Z', channels=[dict(channel='LINKEDIN', vacancies=7, candidates=4)],
                          employers=[], cohortExceeded=False,
                          employersTruncated=False)
            return {'records': [[{'stringValue': json.dumps(report)}]]}
        if sql == self.handler.MARKET_ANALYSIS_SQL:
            empty = dict(total=0, overlap=0, sources={}, geographies={}, boards=[], boardsTruncated=False)
            report = dict(observationLimitExceeded=False,
                          months=[dict(empty, month='2026-09', total=3, sources={'LINKEDIN': 3}),
                                  dict(empty, month='2026-10', total=7, sources={'LINKEDIN': 7})])
            return {'records': [[{'stringValue': json.dumps(report)}]]}
        if sql == self.handler.SKILLS_READ_SQL:
            require(values['issuer'] == ISSUER and values['subject'] == OWNER
                    and values['scope'] == 'alex-de' and args['secretArn'] == 'synthetic-reader',
                    'PROBE_PROVIDER_MISMATCH')
            if values['action'] == 'assessment':
                return {'records': self.skills.assessment_response(strict_json(values['args']))}
            if values['action'] == 'card':
                params = strict_json(values['args'])
                require(params['vacancyId'] == 10 and params['sourceId'] == 10
                        and params.get('expectedCalculationId', '123') == '123', 'PROBE_CARD_IDENTITY')
                body = dict(self.evidence(), reasonContext='UNCHANGED', expectedCalculationId='123')
                return {'records': self.skills.module.result(body).records}
            require(values['action'] == 'inventory', 'PROBE_PROVIDER_MISMATCH')
            self.inventory_reads += 1
            return {'records': self.skills.inventory_response()}
        if sql == self.handler.LLM_CARD_READ_SQL:
            require(values['issuer'] == ISSUER and values['subject'] == OWNER and values['scope'] == 'alex-de'
                    and values['vacancy'] == 10 and values['source'] == 10 and values['offset'] == 0
                    and args['secretArn'] == 'synthetic-reader', 'PROBE_ADVISORY_READ_SHAPE')
            self.advisory_reads += 1
            body = dict(state='CURRENT', extractionState='READY', sourceId=10, extractionId='123',
                        dictionaryRevision=self.skills.module.ZERO, inventoryRevision=self.skills.module.ZERO,
                        items=[dict(operator='SINGLE', importance='REQUIRED', matchState='UNKNOWN', alternatives=[
                            dict(name='Synthetic advisory skill', nameKey='synthetic advisory skill', kind='TECHNOLOGY',
                                 strength='REQUIRED', matchState='UNKNOWN', skillId=None,
                                 suggestionState='REJECTED' if self.saved_dictionary else 'NEW',
                                 evidence=dict(start=0, end=33, text='Synthetic advisory skill required'))])], nextOffset=None)
            return {'records': self.skills.module.result(body).records}
        if sql == self.handler.LLM_DICTIONARY_WRITE_SQL:
            data = strict_json(values['request'])
            require(values['issuer'] == ISSUER and values['subject'] == OWNER and args['secretArn'] == 'synthetic-writer'
                    and data['profile'] == 'alex-de' and data['expectedRevision'] == self.skills.module.ZERO
                    and data['payload'] == dict(vacancyId=10, sourceId=10, extractionId='123',
                        nameKey='synthetic advisory skill',decision='REJECT',targetSkillId=None), 'PROBE_ADVISORY_WRITE_SHAPE')
            request = data['requestId']
            previous = self.saved_dictionary.get(request)
            require(previous is None or previous == data, 'PROBE_RETRY_CHANGED_REQUEST')
            self.saved_dictionary[request] = data
            receipt = dict(saved=True,replayed=previous is not None,revision=self.skills.module.ZERO,request=data)
            return {'records':self.skills.module.result(receipt).records}
        if sql == self.handler.SKILLS_V2_WRITE_SQL:
            data = strict_json(values['request'])
            require(values['issuer'] == ISSUER and values['subject'] == OWNER
                    and args['secretArn'] == 'synthetic-writer',
                    'PROBE_PROVIDER_MISMATCH')
            request = data['requestId']
            previous = self.saved_skills.get(request)
            require(previous is None or previous == data, 'PROBE_RETRY_CHANGED_REQUEST')
            if data['action'] == 'skills_v2_override':
                require(data['payload'] == dict(vacancyId=10, sourceId=10, identity='123',
                    sourceRevision='probe-source-revision', alternative=self.skills.module.SKILL,
                    target=4, importance=None), 'PROBE_OVERRIDE_WRITE_SHAPE')
                records = self.skills.module.result({**self.skills.write, 'request': data,
                                                      'replayed': previous is not None}).records
            else:
                records = self.skills.write_response(data, previous is not None)
                self.accepted.append(data)
                if previous is None:
                    self.writes += 1
            self.saved_skills[request] = data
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
        records[0][38] = {'stringValue': 'a' * 64}
        records[0][47] = {'longValue': 10}
        records[0][49] = {'stringValue': '{"normal":1,"excluded":1}'}
        records[0][50] = {'stringValue': json.dumps({**self.evidence(), 'items': []})}
        return {'records': records}


def session_service(module, origin, refresh_required=False):
    now = int(time.time())
    def entry(cookie, remaining):
        return dict(pk='session:' + module.digest(cookie), version=1, status='ACTIVE',
                    issuer=ISSUER, subject=OWNER, owner=True, expires=now + remaining,
                    accessExpires=now if refresh_required else now + remaining,
                    csrf=CSRF, refresh='synthetic-refresh', refreshState='IDLE')

    items = {item['pk']: item for item in (entry(COOKIE, 600), entry(EXPIRED_COOKIE, -1))}

    class Store:
        def get(self, key):
            return items.get(key)

        def commit(self, *changes):
            for old, new in changes:
                require(items.get(new['pk']) == old, 'PROBE_SESSION_CONFLICT')
                items[new['pk']] = {**new, 'version': (old or {}).get('version', 0) + 1}

    class Provider:
        def exchange(self, request):
            require(request == {'grant_type': 'refresh_token', 'refresh_token': 'synthetic-refresh'},
                    'PROBE_REFRESH_REQUEST_CHANGED')
            return {'access_token': 'synthetic-access'}

        def verify(self, token):
            require(token == 'synthetic-access', 'PROBE_REFRESH_RESPONSE_CHANGED')
            return {'iss': ISSUER, 'sub': OWNER, 'exp': now + 580}

    return module.Sessions(Store(), Provider(), origin)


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
            event = {'rawPath': url.path, 'rawQueryString': url.query,
                     'queryStringParameters': dict(parse_qsl(url.query, keep_blank_values=True)),
                     'headers': dict(self.headers), 'cookies': self.headers.get_all('Cookie', []),
                     'requestContext': {'domainName': '127.0.0.1', 'http': {'method': self.command}}}
            if self.command == 'POST':
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 <= length <= 16000:
                    return self.send_error(413)
                event['body'] = self.rfile.read(length).decode()
            if url.path in ('/session', '/auth/refresh', '/logout'):
                result = session.handle(event)
            else:
                if url.path in ('/vacancies', '/feedback', '/source-report', '/market-analysis'):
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
                if url.path in ('/source-report', '/market-analysis') and result['statusCode'] == 200:
                    try:
                        check_report(url.path, strict_json(result['body']))
                    except (ValueError, KeyError, TypeError, DeliveryError):
                        result = handler.response(502, {'error': 'synthetic report contract mismatch'})
                if url.path == '/feedback' and result['statusCode'] in (200, 201):
                    payload = strict_json(event['body'])
                    action = payload.get('action', 'decision')
                    previous = provider.replays.setdefault(action, [])
                    require(len(previous) < 2 and (not previous or previous[0] == event['body']),
                            'PROBE_RETRY_CHANGED_REQUEST_BYTES')
                    previous.append(event['body'])
                    if result['statusCode'] == 201 and len(previous) == 1:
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


def run_browser(directory, chrome, node, origin, *, journey, extended=False):
    command = [node, str(journey), chrome, str(directory), origin, COOKIE,
               NORMAL, EXCLUDED, SKILL_NAME]
    if extended:
        command.append('extended')
    phase = 'react'
    try:
        run = subprocess.run(command, env=child_environment(directory), capture_output=True, timeout=55)
    except subprocess.TimeoutExpired:
        diagnostic('browser_timeout', phase=phase)
        raise DiagnosedFailure('PROBE_BROWSER_TIMEOUT') from None
    except OSError:
        diagnostic('browser_process', phase=phase)
        raise DiagnosedFailure('PROBE_BROWSER_PROCESS') from None

    # Only recognize static codes. Ignore browser logs and free-form exception messages.
    lines = set(run.stderr[-BROWSER_OUTPUT_LIMIT:].decode('utf-8', errors='replace').splitlines())
    if any(line.startswith('PROBE_CONTROL_MISSING: ') for line in lines):
        lines.add('PROBE_CONTROL_MISSING')
    process_codes = BROWSER_PROCESS_CODES & lines
    check_codes = BROWSER_CHECK_CODES & lines
    timeout = 'PROBE_BROWSER_TIMEOUT'
    process_code = timeout if timeout in process_codes else min(process_codes, default=None)
    process_category = 'browser_timeout' if process_code == timeout else 'browser_process'
    try:
        require(len(run.stdout) <= BROWSER_OUTPUT_LIMIT, 'PROBE_BROWSER_REPORT_INVALID')
        browser = strict_json(run.stdout)
        require(isinstance(browser, dict) and 'version' in browser
                and isinstance(browser.get('checks'), dict), 'PROBE_BROWSER_REPORT_INVALID')
        version = browser['version']
        require(version is None or (isinstance(version, str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}', version)),
                'PROBE_BROWSER_REPORT_INVALID')
    except (ValueError, DeliveryError, RecursionError):
        category = process_category if process_code or run.returncode else 'report_validation'
        diagnostic(category, phase=phase, code=process_code)
        raise DiagnosedFailure('PROBE_BROWSER_REPORT_INVALID') from None
    checks = browser['checks']
    if process_code or browser['version'] is None:
        diagnostic(process_category, phase=phase, checks=checks, code=process_code)
    elif check_codes or 'fail' in check_outcomes(checks).values():
        diagnostic('browser_check', phase=phase, checks=checks, code=min(check_codes, default=None))
    elif run.returncode:
        diagnostic('browser_process', phase=phase, checks=checks)
    return browser, run.returncode


def failed_postcondition(checks, check, *, phase, replay=None):
    diagnostic('server_postcondition', phase=phase, checks={check: 'fail'}, replay=replay)
    checks[check] = 'fail'


def react_postconditions(provider, checks, *, extended):
    for field, passed in (('vacancies-normal-excluded', provider.partitions == {'NORMAL', 'EXCLUDED'}),
                          ('skills-inventory', provider.inventory_reads and not provider.inventory_contract_failed)):
        if checks.get(field) == 'pass' and not passed:
            failed_postcondition(checks, field, phase='react')
    assessment = (len(provider.accepted), provider.writes)
    if checks.get('protected-write-idempotent-retry') == 'pass' and assessment != (2, 1):
        failed_postcondition(checks, 'protected-write-idempotent-retry', phase='react', replay=assessment)
    if extended:
        for name, action, saved in (
                ('vacancy-decision-replay', 'decision', provider.saved_decisions),
                ('skills-override-replay', 'skills_v2_override',
                 {key: value for key, value in provider.saved_skills.items()
                  if value['action'] == 'skills_v2_override'})):
            replay = (len(provider.replays.get(action, [])), len(saved))
            if replay != (2, 1):
                failed_postcondition(checks, name, phase='react', replay=replay)
        # An older frontend journey does not request the additive advisory API.
        if provider.advisory_reads:
            replay = (len(provider.replays.get('skills_llm_dictionary', [])), len(provider.saved_dictionary))
            if replay != (2, 1):
                failed_postcondition(checks, 'skills-override-replay', phase='react', replay=replay)


def exercise(directory, version, served, chrome, node, *, journey, extended=False):
    hashes = {name: digest(raw) for name, raw in served.items()}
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
    guard = {'FRONTEND_RELEASE_BUCKET': 'synthetic-bucket',
             'COGNITO_ISSUER': ISSUER, 'DB_CLUSTER_ARN': 'synthetic-cluster',
             'DB_READER_SECRET_ARN': 'synthetic-reader', 'DB_FEEDBACK_SECRET_ARN': 'synthetic-writer',
             'PAGE_FEEDBACK_ENABLED': 'true', 'ACCOUNT_FOUNDATION_ENABLED': 'false',
             'LEGACY_FEEDBACK_OWNER_SUB': OWNER}
    paths = {f"release/frontend/versions/{version}/{key}": value for key, value in served.items()}
    paths['release/frontend/pointer.json'] = encoded({'version': version, 'hashes': hashes})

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
        with ProbeServer(BaseHTTPRequestHandler, 'react') as server:
            origin = f'http://127.0.0.1:{server.server_port}'
            server.RequestHandlerClass = bridge(page, session_service(sessions, origin, refresh_required=extended), provider)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser, status = run_browser(directory, chrome, node, origin, extended=extended, journey=journey)
            finally:
                server.shutdown()
                thread.join(timeout=3)
    checks = browser['checks']
    react_postconditions(provider, checks, extended=extended)
    return browser, status


def build_report(revision, version, served, browser, status):
    checks = browser['checks']
    require(set(checks) == set(CHECKS) and checks == check_outcomes(checks),
            'COMPATIBILITY_REPORT_INVALID')
    return {'revision': revision, 'version': version,
            'hashes': {name: digest(raw) for name, raw in served.items()},
            'checks': checks, 'passed': status == 0 and bool(browser['version']) and
            all(outcome == 'pass' for outcome in checks.values())}


def load_assets(directory, version):
    # Frontend candidates carry release.json, backend live reads carry pointer + revision.
    candidate = (directory / 'release.json').exists()
    metadata = {'release.json'} if candidate else {'pointer.json', 'revision.txt'}
    filename = 'release.json' if candidate else 'pointer.json'
    record = strict_json((directory / filename).read_bytes())
    pointer = record['pointer'] if candidate else record
    names = set(pointer['hashes'])
    require(names in (set(ASSET_NAMES), {*ASSET_NAMES, ICON}) and
            {p.name for p in directory.iterdir()} == names | metadata, 'COMPATIBILITY_INVENTORY_INVALID')
    served = {}
    for name in names:
        with (directory / name).open('rb') as asset:
            raw = asset.read(MAX_ASSET_BYTES + 1)
        require(0 < len(raw) <= MAX_ASSET_BYTES, 'COMPATIBILITY_ASSET_INVALID')
        served[name] = raw
    require(pointer == {'version': version, 'hashes': {k: digest(v) for k, v in served.items()}},
            'COMPATIBILITY_POINTER_INVALID')
    require(bool(favicon_path(served['index.html'], version)) == (ICON in names),
            'COMPATIBILITY_ICON_INVALID')
    return served


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--chrome', required=True)
    parser.add_argument('--node', default='node')
    parser.add_argument('--journey', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    options = parser.parse_args()
    require(sys.platform == 'linux' and {name for _, name in socket.if_nameindex()} == {'lo'}
            and os.geteuid() != 0, 'COMPATIBILITY_REQUIRES_LOOPBACK_ONLY_RUNNER')
    require(re.fullmatch('[a-f0-9]{64}', options.version), 'COMPATIBILITY_VERSION_INVALID')
    journey = options.journey.resolve(strict=True)
    require(journey.is_file() and journey.name == 'probe_browser.cjs', 'COMPATIBILITY_JOURNEY_INVALID')
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    served = load_assets(options.assets, options.version)
    with tempfile.TemporaryDirectory(prefix='page-compatibility-') as name:
        directory = Path(name)
        with (directory / 'backend.tar').open('wb') as bundle:
            subprocess.run(['git', 'archive', revision, *GIT_FILES], stdout=bundle, check=True, timeout=15)
        subprocess.run(['tar', '-xf', 'backend.tar'], cwd=directory, check=True, timeout=15)
        browser, status = exercise(directory, options.version, served, options.chrome, options.node,
                                   extended=True, journey=journey)
        report = build_report(revision, options.version, served, browser, status)
    with options.report.open('xb') as output:
        output.write(encoded(report))
    if not report['passed']:
        diagnostic('unsuccessful_report', phase='report', checks=report['checks'])
        raise SystemExit(1)


if __name__ == '__main__':
    try:
        main()
    except DiagnosedFailure:
        raise SystemExit(1) from None
    except Exception:
        diagnostic('probe_execution', phase='runner')
        raise SystemExit(1) from None
