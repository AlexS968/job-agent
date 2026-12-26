"""Synthetic lifecycle/JWT tests; no credentials or external requests."""
import copy
import json
import re
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).parent / 'session'
sys.path.insert(0, str(ROOT))
import session_handler as sessions
from session_store import Conflict


class MemoryStore:
    """Deterministic race injection. Real conditional-store tests are separate."""
    def __init__(self):
        self.items = {}

    def get(self, key):
        return copy.deepcopy(self.items.get(key))

    def commit(self, *changes):
        for old, value in changes:
            if self.items.get(value['pk']) != old:
                raise Conflict()
        for old, value in changes:
            self.items[value['pk']] = dict(copy.deepcopy(value), version=old['version'] + 1 if old else 1)


class Provider:
    client, domain = 'synthetic-client', 'https://auth.example.test'
    def __init__(self, now):
        self.now, self.calls, self.during, self.failure = now, 0, None, None

    def exchange(self, grant):
        self.calls += 1
        if self.during:
            self.during()
        if self.failure:
            raise self.failure
        return {'access_token':'synthetic-access', 'refresh_token':'synthetic-refresh'}

    def verify(self, _value):
        return {'iss':'https://issuer.example.test', 'sub':'owner', 'exp':self.now + 3600}


def request(method='GET', path='/session', cookies=None, csrf=None):
    return {'rawPath':path, 'requestContext':{'domainName':'page.example.test', 'http':{'method':method}},
            'cookies':cookies or [], 'headers':{'origin':'https://page.example.test',
            'x-csrf-token':csrf or '', 'x-job-agent-intent':'login'}}


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.now = 2_000_000_000
        self.store = MemoryStore()
        self.provider = Provider(self.now)
        self.service = sessions.Sessions(self.store, self.provider, 'https://page.example.test', lambda:self.now)

    def login(self):
        result = self.service.login(request('POST','/auth/login'))
        from urllib.parse import parse_qs, urlsplit
        state = parse_qs(urlsplit(json.loads(result['body'])['url']).query)['state'][0]
        flow_cookie = result['cookies'][0].split(';')[0]
        event = request('GET','/auth/callback',[flow_cookie])
        event['queryStringParameters'] = {'state':state, 'code':'synthetic-code'}
        return event

    def signed_in(self):
        event = self.login()
        result = self.service.callback(event)
        cookies = [result['cookies'][0].split(';')[0], *event['cookies']]
        return cookies, self.service.read(request(cookies=cookies))

    def test_single_use_callback_absolute_lifetime_and_cookie(self):
        event = self.login()
        result = self.service.callback(event)
        self.assertIn('Secure; HttpOnly; SameSite=Lax', result['cookies'][0])
        self.assertNotIn('synthetic-refresh', json.dumps(result))
        self.assertEqual(303, result['statusCode'])
        with self.assertRaises(sessions.Rejected):
            self.service.callback(event)
        self.assertEqual(1, self.provider.calls)
        cookies = [result['cookies'][0].split(';')[0]]
        self.assertTrue(self.service.authorize(request(cookies=cookies))['isAuthorized'])
        self.now += 7200
        self.assertFalse(self.service.authorize(request(cookies=cookies))['isAuthorized'])

    def test_refresh_keeps_absolute_expiry_and_requires_csrf(self):
        cookies, old = self.signed_in()
        self.now += 3590
        self.assertEqual('REFRESH_REQUIRED',json.loads(self.service.bootstrap(request(cookies=cookies))['body'])['state'])
        with self.assertRaises(sessions.Rejected):
            self.service.refresh(request('POST','/auth/refresh',cookies))
        self.provider.now = self.now
        self.service.refresh(request('POST','/auth/refresh',cookies,old['csrf']))
        new = self.service.read(request(cookies=cookies))
        self.assertEqual(old['expires'],new['expires'])
        self.assertGreater(new['accessExpires'],old['accessExpires'])

    def test_access_only_refresh_retains_token_and_absolute_deadline(self):
        cookies, old = self.signed_in()
        self.now += 3590
        self.provider.now = self.now
        with patch.object(self.provider, 'exchange', return_value={
                'access_token': 'synthetic-new-access'}) as exchange, patch.object(
                self.provider, 'verify', wraps=self.provider.verify) as verify:
            result = self.service.refresh(request('POST', '/auth/refresh', cookies, old['csrf']))
        exchange.assert_called_once_with({'grant_type': 'refresh_token', 'refresh_token': old['refresh']})
        verify.assert_called_once_with('synthetic-new-access')
        current = self.service.read(request(cookies=cookies))
        self.assertEqual(200, result['statusCode'])
        self.assertEqual('ACTIVE', json.loads(result['body'])['state'])
        self.assertEqual(old['refresh'], current['refresh'])
        self.assertEqual(old['expires'], current['expires'])
        self.assertGreater(current['accessExpires'], old['accessExpires'])
        self.assertEqual('IDLE', current['refreshState'])
        self.assertTrue(self.service.authorize(request(cookies=cookies))['isAuthorized'])
        self.assertNotIn(old['refresh'], json.dumps(result))
        self.now = old['expires']
        self.assertFalse(self.service.authorize(request(cookies=cookies))['isAuthorized'])

    def test_logout_during_refresh_cannot_restore_revoked_authority(self):
        cookies, old = self.signed_in()
        self.provider.during = lambda:self.service.logout(request('POST','/logout',cookies,old['csrf']))
        with self.assertRaises(Conflict):
            self.service.refresh(request('POST','/auth/refresh',cookies,old['csrf']))
        new = self.service.read(request(cookies=cookies))
        self.assertEqual('REVOKED',new['status'])
        self.assertNotIn('refresh',new)
        self.assertFalse(self.service.authorize(request(cookies=cookies))['isAuthorized'])

    def test_cancel_during_callback_fences_session_creation(self):
        event = self.login()
        flow = self.service.read(event,sessions.FLOW,'flow:')
        self.provider.during = lambda:self.service.logout(request('POST','/logout',event['cookies'],flow['csrf']))
        with self.assertRaises(Conflict):
            self.service.callback(event)
        self.assertFalse(any(k.startswith('session:') for k in self.store.items))

    def test_completed_flow_cancellation_revokes_lost_callback_session(self):
        event = self.login()
        self.service.callback(event)  # Browser lost the Set-Cookie response.
        flow = self.service.read(event,sessions.FLOW,'flow:')
        self.service.logout(request('POST','/logout',event['cookies'],flow['csrf']))
        self.assertEqual('REVOKED',self.store.get(flow['session'])['status'])

    def test_uncertain_refresh_never_retries_provider(self):
        cookies, old = self.signed_in()
        self.provider.failure = sessions.Rejected('PROVIDER_UNCERTAIN',503)
        with self.assertRaises(sessions.Rejected):
            self.service.refresh(request('POST','/auth/refresh',cookies,old['csrf']))
        with self.assertRaises(sessions.Rejected):
            self.service.refresh(request('POST','/auth/refresh',cookies,old['csrf']))
        self.assertEqual(2,self.provider.calls)  # One sign-in, one refresh.

    def test_refresh_ownership_and_abandoned_lease(self):
        cookies, old = self.signed_in()
        self.store.commit((old,dict(old,refreshState='IN_FLIGHT',lease=self.now+25)))
        with self.assertRaises(sessions.Rejected) as failure:
            self.service.refresh(request('POST','/auth/refresh',cookies,old['csrf']))
        self.assertEqual('REFRESH_IN_PROGRESS',failure.exception.code)
        self.now += 26
        with self.assertRaises(sessions.Rejected):
            self.service.refresh(request('POST','/auth/refresh',cookies,old['csrf']))
        self.assertEqual('UNCERTAIN',self.service.read(request(cookies=cookies))['refreshState'])
        self.assertEqual(1,self.provider.calls)

    def test_authorizer_no_refresh_and_no_header_identity_bypass(self):
        cookies, old = self.signed_in()
        denied = request()
        denied['headers']['authorization'] = 'Bearer synthetic'
        self.assertFalse(self.service.authorize(denied)['isAuthorized'])
        with self.assertRaises(sessions.Rejected):
            self.service.authorize(request('POST','/feedback',cookies))
        self.now += 3601
        self.assertFalse(self.service.authorize(request(cookies=cookies))['isAuthorized'])
        self.assertEqual(1,self.provider.calls)

    def test_cookie_ambiguity_and_cross_origin_mutations(self):
        cookies, old = self.signed_in()
        with self.assertRaises(sessions.Rejected):
            self.service.authorize(request(cookies=[cookies[0],cookies[0]]))
        event = request('POST','/logout',cookies,old['csrf'])
        event['headers']['origin'] = 'https://other.example.test'
        with self.assertRaises(sessions.Rejected):
            self.service.logout(event)
        self.assertTrue(self.service.authorize(request(cookies=cookies))['isAuthorized'])

    def test_storage_failure_is_not_false_expiry(self):
        with patch.object(self.store,'get',side_effect=RuntimeError('private diagnostic')):
            result = self.service.handle(request(cookies=[sessions.SESSION+'='+sessions.opaque()]))
        self.assertEqual(503,result['statusCode'])
        self.assertNotIn('private',result['body'])


class JwtTest(unittest.TestCase):
    def test_verified_claims_and_owner_boundaries(self):
        from cryptography.hazmat.primitives.asymmetric import rsa
        from jwt.algorithms import RSAAlgorithm
        key = rsa.generate_private_key(public_exponent=65537,key_size=2048)
        jwk = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
        jwk['kid'] = 'synthetic'
        provider = sessions.Provider('https://auth.example.test','https://issuer.example.test','client')
        claims = {'iss':provider.issuer,'sub':'owner','exp':int(time.time())+60,
                  'iat':int(time.time()),'token_use':'access','client_id':'client','cognito:groups':['job-agent-owner']}
        with patch.object(provider,'read_json',return_value={'keys':[jwk]}):
            token = sessions.jwt.encode(claims,key,algorithm='RS256',headers={'kid':'synthetic'})
            self.assertEqual('owner',provider.verify(token)['sub'])
            for changes in ({'client_id':'other'},{'token_use':'id'},{'cognito:groups':[]},{'iss':'https://wrong.test'}, {'exp':1}):
                token = sessions.jwt.encode(dict(claims,**changes),key,algorithm='RS256',headers={'kid':'synthetic'})
                with self.assertRaises(sessions.Rejected):
                    provider.verify(token)
            bad = sessions.jwt.encode(claims,'synthetic-key',algorithm='HS256',headers={'kid':'synthetic'})
            with self.assertRaises(sessions.Rejected):
                provider.verify(bad)


    def test_rsa_key_below_2048_bits_is_rejected(self):
        from cryptography.hazmat.primitives.asymmetric import rsa
        from jwt.algorithms import RSAAlgorithm
        import warnings
        key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
        jwk = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
        jwk['kid'] = 'synthetic-weak'
        provider = sessions.Provider('https://auth.example.test', 'https://issuer.example.test', 'client')
        claims = {'iss':provider.issuer, 'sub':'owner', 'exp':int(time.time())+60,
                  'iat':int(time.time()), 'token_use':'access', 'client_id':'client',
                  'cognito:groups':['job-agent-owner']}
        with warnings.catch_warnings(record=True):
            token = sessions.jwt.encode(claims, key, algorithm='RS256', headers={'kid':'synthetic-weak'})
        with patch.object(provider, 'read_json', return_value={'keys':[jwk]}):
            with self.assertRaises(sessions.Rejected) as rejected:
                provider.verify(token)
        self.assertEqual('INVALID_TOKEN', rejected.exception.code)


class GatewayOriginTest(unittest.TestCase):
    AWS = 'https://abc123def4.execute-api.us-east-1.amazonaws.com'
    JOBS = 'https://jobs.alexsablin.dev'
    SESSION_PATH = '/session'
    READ = '/vacancies'
    LOGIN = '/auth/login'
    CALLBACK = '/auth/callback'
    REFRESH = '/auth/refresh'
    LOGOUT = '/logout'
    WRITE = '/feedback'

    def setUp(self):
        self.provider = Provider(int(time.time()))
        self.store = MemoryStore()
        env = dict(PAGE_URL=self.AWS, CUSTOM_ORIGIN=self.JOBS, SESSION_TABLE='synthetic',
                   COGNITO_DOMAIN=self.provider.domain, COGNITO_CLIENT_ID=self.provider.client,
                   COGNITO_ISSUER='https://issuer.example.test')
        self.enterContext(patch.dict(sessions.os.environ, env))
        self.enterContext(patch.object(sessions, 'Store', return_value=self.store))
        self.enterContext(patch.object(sessions, 'Provider', return_value=self.provider))

    def event(self, origin, path, cookies=None, csrf=None):
        method = 'GET' if path in (self.SESSION_PATH, self.CALLBACK, self.READ) else 'POST'
        event = request(method, path, cookies, csrf)
        event.update(version='2.0', routeKey=method + ' ' + path)
        event['requestContext'].update(domainName=origin[8:], stage='$default')
        event['headers'].update(origin=origin, host='spoof.invalid',
                                **{'x-forwarded-host': 'spoof.invalid'})
        if path in (self.WRITE, self.READ):
            event.update(type='REQUEST', routeArn='arn:aws:execute-api:us-east-1:000000000000:abc/$default/' + method + path)
        return event

    @staticmethod
    def send(event):
        return sessions.handler(event, None)

    def check_cookie(self, response):
        cookie = response['cookies'][0]
        self.assertTrue(cookie.startswith('__Host-'))
        self.assertIn('Path=/; Secure; HttpOnly; SameSite=Lax', cookie)
        self.assertNotIn('domain=', cookie.lower())
        return cookie.split(';')[0]

    def sign_in(self, origin):
        from urllib.parse import parse_qs, urlsplit
        login = self.send(self.event(origin, self.LOGIN))
        query = parse_qs(urlsplit(json.loads(login['body'])['url']).query)
        self.assertEqual([origin + self.CALLBACK], query['redirect_uri'])
        self.assertEqual(['S256'], query['code_challenge_method'])
        callback = self.event(origin, self.CALLBACK, [self.check_cookie(login)])
        callback['queryStringParameters'] = {'code': 'synthetic', 'state': sessions.opaque()}
        self.assertEqual(401, self.send(callback)['statusCode'])
        callback['queryStringParameters']['state'] = query['state'][0]
        with patch.object(self.provider, 'exchange', wraps=self.provider.exchange) as exchange:
            result = self.send(callback)
            grant = exchange.call_args.args[0]
        self.assertEqual(origin + self.CALLBACK, grant['redirect_uri'])
        digest = sessions.hashlib.sha256(grant['code_verifier'].encode()).digest()
        self.assertEqual([sessions.base64.urlsafe_b64encode(digest).decode().rstrip('=')], query['code_challenge'])
        self.assertEqual(303, result['statusCode'])
        self.assertEqual(origin + '/', result['headers']['Location'])
        return [self.check_cookie(result)]

    def test_approved_host_matches_session_terraform_and_release_policy(self):
        from infra.release.bootstrap import JOBS_HOST
        terraform = (ROOT.parents[1] / 'terraform' / 'custom_domain.tf').read_text()
        self.assertEqual(self.JOBS, sessions.CUSTOM_ORIGIN)
        self.assertEqual(self.JOBS, 'https://' + JOBS_HOST)
        self.assertRegex(terraform, rf'(?m)^  jobs_host\s*= "{re.escape(JOBS_HOST)}"$')

    def test_same_site_siblings_cannot_mutate_or_read_credentialed_responses(self):
        cookies = self.sign_in(self.JOBS)
        session = self.event(self.JOBS, self.SESSION_PATH, cookies)
        csrf = json.loads(self.send(session)['body'])['csrf']
        for sibling in ('https://alexsablin.dev', 'https://www.alexsablin.dev'):
            session['headers']['origin'] = sibling
            self.check_no_cors(self.send(session))
            for path in (self.LOGIN, self.REFRESH, self.LOGOUT, self.WRITE):
                with self.subTest(origin=sibling, path=path):
                    event = self.event(self.JOBS, path, cookies, csrf)
                    event['headers'].update(origin=sibling, host=sibling[8:],
                                            **{'x-forwarded-host': sibling[8:]})
                    self.check_denied(event)
            self.assertTrue(self.send(self.event(self.JOBS, self.WRITE, cookies, csrf))['isAuthorized'])
        self.assertEqual(1, self.provider.calls)

    def check_no_cors(self, result):
        headers = {key.lower() for key in result['headers']}
        self.assertNotIn('access-control-allow-origin', headers)
        self.assertNotIn('access-control-allow-credentials', headers)

    def test_gateway_lifecycle_on_both_hosts(self):
        for origin in (self.AWS, self.JOBS):
            with self.subTest(origin=origin):
                cookies = self.sign_in(origin)
                session = json.loads(self.send(self.event(origin, self.SESSION_PATH, cookies))['body'])
                self.assertEqual('ACTIVE', session['state'])
                read = self.event(origin, self.READ, cookies)
                self.assertEqual('true', self.send(read)['context']['owner'])
                csrf = session['csrf']
                self.assertTrue(self.send(self.event(origin, self.WRITE, cookies, csrf))['isAuthorized'])
                self.assertEqual(200, self.send(self.event(origin, self.REFRESH, cookies, csrf))['statusCode'])
                self.assertEqual(200, self.send(self.event(origin, self.LOGOUT, cookies, csrf))['statusCode'])
                self.assertFalse(self.send(read)['isAuthorized'])

    def test_spoofed_headers_cannot_replace_domain_context(self):
        cookies = self.sign_in(self.AWS)
        for domain in (None, '', [], 'jobs.alexsablin.dev.', self.JOBS, 'jobs.alexsablin.dev:443',
                       'alexsablin.dev', 'www.alexsablin.dev', 'JOBS.alexsablin.dev', 'jobs.alexsablin.dev.invalid'):
            for path in (self.SESSION_PATH, self.READ):
                event = self.event(self.AWS, path, cookies)
                event['headers'].update(host=self.AWS[8:], **{'x-forwarded-host': self.JOBS[8:]})
                context = event['requestContext']
                if domain is None:
                    del context['domainName']
                else:
                    context['domainName'] = domain
                result = self.send(event)
                if path == self.SESSION_PATH:
                    self.assertEqual(403, result['statusCode'])
                else:
                    self.assertEqual({'isAuthorized': False}, result)

    def test_cross_origin_and_missing_csrf_denied_even_with_active_cookie(self):
        for origin, foreign in ((self.AWS, self.JOBS), (self.JOBS, self.AWS)):
            cookies = self.sign_in(origin)
            csrf = json.loads(self.send(self.event(origin, self.SESSION_PATH, cookies))['body'])['csrf']
            for path in (self.LOGIN, self.REFRESH, self.LOGOUT, self.WRITE):
                event = self.event(origin, path, cookies, csrf)
                for invalid in (foreign, origin + '/', 'null'):
                    event['headers']['origin'] = invalid
                    self.check_denied(event)
                event['headers']['origin'] = origin
                del event['headers']['x-job-agent-intent' if path == self.LOGIN else 'x-csrf-token']
                self.check_denied(event)

    def check_denied(self, event):
        result = self.send(event)
        if event.get('type') == 'REQUEST':
            self.assertFalse(result['isAuthorized'])
        else:
            self.assertEqual(403, result['statusCode'])
            self.check_no_cors(result)

    def test_recovery_only_configuration(self):
        del sessions.os.environ['CUSTOM_ORIGIN']
        self.assertEqual(403, self.send(self.event(self.JOBS, self.LOGIN))['statusCode'])
        self.sign_in(self.AWS)
        sessions.os.environ['CUSTOM_ORIGIN'] = 'https://unexpected.invalid'
        self.assertEqual(403, self.send(self.event('https://unexpected.invalid', self.LOGIN))['statusCode'])


if __name__ == '__main__':
    unittest.main()
