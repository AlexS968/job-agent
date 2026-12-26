"""Verify real provider adapters used by the expanded browser scenario."""
import json
import io
from contextlib import redirect_stderr
import subprocess
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

from infra.page import test_handler as fixture
from infra.page import test_skills_handler as skills_fixture
with patch.object(sys, "path", [str(Path("infra/page/session").resolve()), *sys.path]):
    import session_handler

from infra.page.contract.probe import COOKIE, CSRF, EXPIRED_COOKIE, DataApi, SkillsFixture, check_report, session_service, run_browser, CHECKS


class ExtendedProbeFixturesTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'COGNITO_ISSUER': 'https://synthetic-issuer.test',
                                     'DB_CLUSTER_ARN': 'synthetic-cluster',
                                     'DB_READER_SECRET_ARN': 'synthetic-reader',
                                     'DB_FEEDBACK_SECRET_ARN': 'synthetic-writer',
                                     'ACCOUNT_FOUNDATION_ENABLED': 'false',
                                     'PAGE_FEEDBACK_ENABLED': 'true'})
        env.start()
        self.addCleanup(env.stop)
        self.provider = DataApi(fixture.page, fixture, SkillsFixture(skills_fixture))

    def test_skills_card_returns_current_comparison_through_page_handler(self):
        request = fixture.event(view='skills', action='card', vacancyId='10', sourceId='10',
                                expectedCalculationId='123')
        with patch.object(fixture.page.boto3, 'client', return_value=self.provider):
            response = fixture.page.handler(request, None)
        self.assertEqual(200, response['statusCode'], response['body'])
        body = json.loads(response['body'])
        self.assertEqual(('card', 'alex-de', 0), (body['action'], body['scope'], body['offset']))
        self.assertEqual(('CURRENT', '123', 10), (body['state'], body['identity'], body['sourceId']))
        self.assertEqual(('UNCHANGED', '123'), (body['reasonContext'], body['expectedCalculationId']))
        group, = body['items']
        alternative, = group['alternatives']
        self.assertEqual(skills_fixture.SKILL, alternative['id'])
        self.assertIsNone(body['nextOffset'])

    def test_advisory_read_and_exact_rejected_receipt_use_real_handler(self):
        request = fixture.event(view='skills',action='llm_card',vacancyId='10',sourceId='10')
        with patch.object(fixture.page.boto3,'client',return_value=self.provider):
            response = fixture.page.handler(request,None)
        self.assertEqual(200,response['statusCode'])
        card = json.loads(response['body'])
        self.assertEqual('NEW',card['items'][0]['alternatives'][0]['suggestionState'])
        change = dict(action='skills_llm_dictionary',profile='alex-de',requestId=str(uuid4()),expectedRevision=skills_fixture.ZERO,
            payload=dict(vacancyId=10,sourceId=10,extractionId='123',nameKey='synthetic advisory skill',decision='REJECT',targetSkillId=None))
        event = dict(fixture.event(),body=json.dumps(change))
        first = fixture.page.write_page_request(event,self.provider)
        replay = fixture.page.write_page_request(event,self.provider)
        self.assertEqual((201,200),(first['statusCode'],replay['statusCode']))
        self.assertEqual(change,json.loads(replay['body'])['request'])
        self.assertEqual(1,len(self.provider.saved_dictionary))
        with patch.object(fixture.page.boto3,'client',return_value=self.provider):
            response = fixture.page.handler(request,None)
        self.assertEqual('REJECTED',json.loads(response['body'])['items'][0]['alternatives'][0]['suggestionState'])

    def test_source_report_enrichment_accepts_handler_query_without_parameters(self):
        request = dict(fixture.event(days='7'), rawPath='/source-report')
        with patch.object(fixture.page.boto3, 'client', return_value=self.provider), \
                patch.object(self.provider, 'execute_statement', wraps=self.provider.execute_statement) as execute:
            response = fixture.page.handler(request, None)
        self.assertEqual(200, response['statusCode'], response['body'])
        body = json.loads(response['body'])
        check_report('/source-report', body)
        self.assertEqual({}, body['enrichment'])
        self.assertEqual(2, execute.call_count)
        enrichment = execute.call_args.kwargs
        self.assertEqual('SELECT status::text FROM public.linkedin_enrichment_owner_status', enrichment['sql'])
        self.assertNotIn('parameters', enrichment)

    def test_market_analysis_returns_consumer_rows_through_page_handler(self):
        request = dict(fixture.event(), rawPath='/market-analysis')
        with patch.object(fixture.page.boto3, 'client', return_value=self.provider):
            response = fixture.page.handler(request, None)
        self.assertEqual(200, response['statusCode'], response['body'])
        check_report('/market-analysis', json.loads(response['body']))

    def test_decision_and_override_retry_persist_once_with_complete_receipts(self):
        decision = dict(vacancyId=10, profile='alex-de', decision='INTERESTED', reason=None,
                        context={'version': 'review-v1', 'hash': 'a' * 64}, requestId=str(uuid4()))
        override = dict(action='skills_v2_override', profile='alex-de', requestId=str(uuid4()),
                        expectedRevision=skills_fixture.ZERO,
                        payload=dict(vacancyId=10, sourceId=10, identity='123', sourceRevision='probe-source-revision',
                                     alternative=skills_fixture.SKILL, target=4, importance=None))
        for request in (decision, override):
            event = dict(fixture.event(), body=json.dumps(request))
            first = fixture.page.write_page_request(event, self.provider)
            retry = fixture.page.write_page_request(event, self.provider)
            self.assertEqual((201, 200), (first['statusCode'], retry['statusCode']))
            receipt = json.loads(retry['body'])
            if request is decision:
                self.assertEqual(receipt['context'], request['context'])
                self.assertTrue(receipt['reviewed'])
            else:
                self.assertEqual(receipt['request'], request)
                self.assertTrue(receipt['replayed'])
        self.assertEqual(1, len(self.provider.saved_decisions))
        self.assertEqual(1, len(self.provider.saved_skills))
        invalid = dict(override, payload={**override['payload'], 'target': '4'})
        self.assertEqual(503, fixture.page.write_page_request(
            dict(fixture.event(), body=json.dumps(invalid)), self.provider)['statusCode'])
        self.assertEqual(1, len(self.provider.saved_skills))

    def test_assessment_replay_counts_distinct_persisted_requests(self):
        template = self.provider.skills.write['request']
        first = dict(template, requestId=str(uuid4()))
        second = dict(template, requestId=str(uuid4()))
        requests = [first, first, second]
        for request in requests:
            event = dict(fixture.event(), body=json.dumps(request))
            self.assertIn(fixture.page.write_page_request(event, self.provider)['statusCode'], (200, 201))
        self.assertEqual(3, len(self.provider.accepted))
        self.assertEqual(2, self.provider.writes)

    def test_session_requires_refresh_and_rejects_expired_or_logged_out_authority(self):
        origin = 'http://127.0.0.1:8000'
        session = session_service(session_handler, origin, refresh_required=True)

        def req(path, method='GET', cookie=COOKIE, csrf=CSRF):
            return {'rawPath': path, 'requestContext': {'domainName': '127.0.0.1', 'http': {'method': method}},
                    'headers': {'origin': origin, 'x-csrf-token': csrf},
                    'cookies': [session_handler.SESSION + '=' + cookie]}

        self.assertEqual('REFRESH_REQUIRED', json.loads(session.handle(req('/session'))['body'])['state'])
        self.assertEqual(403, session.handle(req('/auth/refresh', 'POST', csrf='obsolete'))['statusCode'])
        self.assertEqual(200, session.handle(req('/auth/refresh', 'POST'))['statusCode'])
        self.assertTrue(session.handle(dict(req('/feedback', 'POST'), type='REQUEST'))['isAuthorized'])
        self.assertEqual('ACTIVE', json.loads(session.handle(req('/session'))['body'])['state'])
        without_csrf = req('/feedback', 'POST')
        del without_csrf['headers']['x-csrf-token']
        self.assertFalse(session.handle(dict(without_csrf, type='REQUEST'))['isAuthorized'])
        obsolete = req('/feedback', 'POST', csrf='obsolete')
        self.assertFalse(session.handle(dict(obsolete, type='REQUEST'))['isAuthorized'])
        self.assertEqual('ENDED', json.loads(session.handle(req('/session', cookie=EXPIRED_COOKIE))['body'])['state'])
        self.assertEqual(200, session.handle(req('/logout', 'POST'))['statusCode'])
        self.assertEqual('ENDED', json.loads(session.handle(req('/session'))['body'])['state'])
        self.assertFalse(session.handle(dict(req('/feedback', 'POST'), type='REQUEST'))['isAuthorized'])

    def test_lifecycle_diagnostics_are_individually_allowlisted_without_raw_output(self):
        codes = ('PROBE_LIFECYCLE_OWNER_ACTIVE', 'PROBE_LIFECYCLE_ACTIVE_CSRF',
                 'PROBE_LIFECYCLE_EXPIRED_SESSION', 'PROBE_LIFECYCLE_OBSOLETE_CSRF',
                 'PROBE_LIFECYCLE_LOGOUT_CONTROL', 'PROBE_LIFECYCLE_SIGNED_OUT',
                 'PROBE_LIFECYCLE_LOGOUT_CONFIRMED', 'PROBE_LIFECYCLE_REVOKED_SESSION',
                 'PROBE_LIFECYCLE_REVOKED_CSRF')
        checks = dict.fromkeys(CHECKS, 'pass') | {'session-lifecycle': 'fail'}
        stdout = json.dumps({'version': '1.2.3.4', 'checks': checks}).encode()
        for code in codes:
            with self.subTest(code=code):
                result = subprocess.CompletedProcess([], 1, stdout, (code+'\nprivate-response-not-for-logs').encode())
                with patch('infra.page.contract.probe.subprocess.run', return_value=result) as process, redirect_stderr(io.StringIO()) as output:
                    _, status = run_browser(Path('/tmp'), 'synthetic-chrome', 'node', 'http://127.0.0.1:8000',
                                            journey=Path('/synthetic/frontend/probe_browser.cjs'), extended=True)
                self.assertEqual(1, status)
                diagnostic = json.loads(output.getvalue().removeprefix('COMPATIBILITY_DIAGNOSTIC '))
                self.assertEqual({'category':'browser_check', 'phase':'react', 'checks':checks, 'code':code}, diagnostic)
