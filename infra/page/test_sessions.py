"""Synthetic lifecycle/JWT tests; no credentials or external requests."""
import copy
import json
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
    return {'rawPath':path, 'requestContext':{'http':{'method':method}},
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


if __name__ == '__main__':
    unittest.main()
