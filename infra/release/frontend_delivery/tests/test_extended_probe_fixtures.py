"""Verify real provider adapters used by the expanded browser scenario."""
import json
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

from ..probe import COOKIE, CSRF, EXPIRED_COOKIE, DataApi, SkillsFixture, session_service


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

    def test_session_requires_refresh_and_rejects_expired_or_logged_out_authority(self):
        origin = 'http://127.0.0.1:8000'
        session = session_service(session_handler, origin, refresh_required=True)

        def req(path, method='GET', cookie=COOKIE, csrf=CSRF):
            return {'rawPath': path, 'requestContext': {'http': {'method': method}},
                    'headers': {'origin': origin, 'x-csrf-token': csrf},
                    'cookies': [session_handler.SESSION + '=' + cookie]}

        self.assertEqual('REFRESH_REQUIRED', json.loads(session.handle(req('/session'))['body'])['state'])
        self.assertEqual(403, session.handle(req('/auth/refresh', 'POST', csrf='obsolete'))['statusCode'])
        self.assertEqual(200, session.handle(req('/auth/refresh', 'POST'))['statusCode'])
        self.assertTrue(session.handle(dict(req('/feedback', 'POST'), type='REQUEST'))['isAuthorized'])
        self.assertEqual('ENDED', json.loads(session.handle(req('/session', cookie=EXPIRED_COOKIE))['body'])['state'])
        self.assertEqual(200, session.handle(req('/logout', 'POST'))['statusCode'])
        self.assertFalse(session.handle(dict(req('/feedback', 'POST'), type='REQUEST'))['isAuthorized'])
