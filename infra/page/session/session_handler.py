"""Cookie session lifecycle and side-effect-free HTTP API REQUEST authorization.

Never log events, cookies, provider replies, tokens, OAuth query strings or exceptions.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

import jwt

from session_store import Conflict, Store

CUSTOM_ORIGIN = 'https://jobs.alexsablin.dev'
SESSION = '__Host-job-agent-session'
FLOW = '__Host-job-agent-flow'
LIFETIME = 7200
FLOW_LIFETIME = 300
OWNER = 'job-agent-owner'
IDENTIFIER = re.compile(r'[A-Za-z0-9_-]{43}', re.ASCII)
SUBJECT = re.compile(r'[A-Za-z0-9_-]{1,128}', re.ASCII)


class Rejected(Exception):
    def __init__(self, code, status=401):
        self.code, self.status = code, status


def opaque():
    return secrets.token_urlsafe(32)


def digest(value):
    return hashlib.sha256(value.encode('ascii')).hexdigest()


def cookie(event, name):
    raw = event.get('cookies')
    if raw is None:
        raw = [event.get('headers', {}).get('cookie', '')]
    matches = []
    for header in raw:
        for part in header.split(';'):
            key, _, value = part.strip().partition('=')
            if key == name:
                matches.append(value)
    if not matches:
        return None
    value = matches[0]
    if len(matches) != 1 or not IDENTIFIER.fullmatch(value):
        raise Rejected('INVALID_COOKIE')
    try:
        if base64.urlsafe_b64encode(base64.urlsafe_b64decode(value + '=')).decode().rstrip('=') != value:
            raise ValueError()
    except ValueError:
        raise Rejected('INVALID_COOKIE') from None
    return value


def key_for(event, name, prefix):
    value = cookie(event, name)
    return prefix + digest(value) if value else None


def response(status, body, cookies=None):
    result = {'statusCode': status, 'headers': {'Content-Type': 'application/json',
              'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
              'X-Content-Type-Options': 'nosniff'},
              'body': json.dumps(body, separators=(',', ':'))}
    if cookies:
        result['cookies'] = cookies
    return result


def set_cookie(name, value, age):
    return f'{name}={value}; Max-Age={max(0, int(age))}; Path=/; Secure; HttpOnly; SameSite=Lax'


def active(item, now):
    return bool(item and item.get('status') == 'ACTIVE' and item['expires'] > now)


class Provider:
    def __init__(self, domain, issuer, client):
        self.domain, self.issuer, self.client = domain, issuer, client

    @staticmethod
    def read_json(request, timeout):
        # No redirects: a provider redirect must never forward token material.
        from urllib.request import HTTPRedirectHandler, build_opener
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self, *_args, **_kwargs):
                return None
        with build_opener(NoRedirect()).open(request, timeout=timeout) as result:
            raw = result.read(65537)
            if len(raw) > 65536:
                raise Rejected('PROVIDER_RESPONSE_INVALID', 503)
            return json.loads(raw)

    def exchange(self, grant):
        body = urlencode(dict(grant, client_id=self.client)).encode('ascii')
        try:
            return self.read_json(Request(self.domain + '/oauth2/token', data=body,
                                  headers={'Content-Type': 'application/x-www-form-urlencoded'}), 10)
        except HTTPError as error:
            if error.code == 400:
                # Do not log even an invalid-grant response body.
                raise Rejected('PROVIDER_REJECTED', 401) from None
            raise Rejected('PROVIDER_UNCERTAIN', 503) from None
        except Exception:
            raise Rejected('PROVIDER_UNCERTAIN', 503) from None

    def verify(self, value):
        if not isinstance(value, str) or len(value) > 16384:
            raise Rejected('INVALID_TOKEN')
        try:
            header = jwt.get_unverified_header(value)
            if header.get('alg') != 'RS256' or not isinstance(header.get('kid'), str):
                raise ValueError()
        except (jwt.InvalidTokenError, ValueError, TypeError):
            raise Rejected('INVALID_TOKEN') from None
        try:
            keys = self.read_json(Request(self.issuer + '/.well-known/jwks.json'), 5)['keys']
        except Exception:
            raise Rejected('VERIFICATION_UNAVAILABLE', 503) from None
        try:
            matches = [k for k in keys if k.get('kid') == header['kid'] and k.get('kty') == 'RSA']
            if len(matches) != 1:
                raise ValueError()
            claims = jwt.decode(value, jwt.PyJWK.from_dict(matches[0]).key,
                                algorithms=['RS256'], issuer=self.issuer,
                                options={'verify_aud': False, 'enforce_minimum_key_length': True,
                                         'require': ['exp', 'iat', 'sub', 'iss']})
            if (claims.get('client_id') != self.client or claims.get('token_use') != 'access'
                    or not isinstance(claims.get('sub'), str) or not SUBJECT.fullmatch(claims['sub'])
                    or not isinstance(claims.get('cognito:groups'), list)
                    or OWNER not in claims['cognito:groups']):
                raise ValueError()
            return claims
        except Exception:
            raise Rejected('INVALID_TOKEN') from None


class Sessions:
    def __init__(self, store, provider, origin, clock=time.time):
        self.store, self.provider, self.origin, self.clock = store, provider, origin, clock

    def now(self):
        return int(self.clock())

    def read(self, event, name=SESSION, prefix='session:'):
        key = key_for(event, name, prefix)
        return self.store.get(key) if key else None

    def mutation(self, event, item=None):
        headers = {k.lower(): v for k, v in event.get('headers', {}).items()}
        if headers.get('origin') != self.origin:
            raise Rejected('ORIGIN_DENIED', 403)
        if item is None:
            if headers.get('x-job-agent-intent') != 'login':
                raise Rejected('CSRF_REQUIRED', 403)
        elif not hmac.compare_digest(headers.get('x-csrf-token', ''), item.get('csrf', 'invalid')):
            raise Rejected('CSRF_REQUIRED', 403)

    def cancel(self, event):
        """Fence callback creation and refresh completion, including races at logout."""
        for _ in range(2):
            flow = self.read(event, FLOW, 'flow:')
            session = self.read(event)
            items = {i['pk']: i for i in (flow, session) if i}
            if flow and flow.get('session'):
                associated = self.store.get(flow['session'])
                if associated:
                    items[associated['pk']] = associated
            changes = []
            for item in items.values():
                clean = {k: v for k, v in item.items() if k not in ('refresh', 'verifier', 'claim')}
                clean['status'] = 'REVOKED'
                changes.append((item, clean))
            try:
                if changes:
                    self.store.commit(*changes)
                return
            except Conflict:
                pass
        raise Rejected('SESSION_BUSY', 503)

    def login(self, event):
        self.mutation(event)
        self.cancel(event)
        browser, state, verifier = opaque(), opaque(), opaque()
        now = self.now()
        self.store.commit((None, {'pk': 'flow:' + digest(browser), 'status': 'PENDING',
                           'state': digest(state), 'verifier': verifier, 'csrf': opaque(),
                           'expires': now + FLOW_LIFETIME, 'ttl': now + FLOW_LIFETIME + 3600}))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).decode().rstrip('=')
        query = urlencode({'client_id': self.provider.client, 'response_type': 'code', 'scope': 'openid',
                           'redirect_uri': self.origin + '/auth/callback', 'state': state,
                           'code_challenge': challenge, 'code_challenge_method': 'S256'})
        return response(200, {'url': self.provider.domain + '/oauth2/authorize?' + query},
                        [set_cookie(FLOW, browser, FLOW_LIFETIME), set_cookie(SESSION, '', 0)])

    def callback(self, event):
        flow = self.read(event, FLOW, 'flow:')
        query = event.get('queryStringParameters') or {}
        state, code = query.get('state', ''), query.get('code', '')
        if (not flow or flow['status'] != 'PENDING' or flow['expires'] <= self.now()
                or not IDENTIFIER.fullmatch(state) or not hmac.compare_digest(digest(state), flow['state'])
                or not isinstance(code, str) or not 1 <= len(code) <= 4096):
            raise Rejected('LOGIN_EXPIRED')
        claimed = dict(flow, status='EXCHANGING', claim=opaque())
        self.store.commit((flow, claimed))
        claimed = dict(claimed, version=int(flow['version']) + 1)
        tokens = self.provider.exchange({'grant_type': 'authorization_code', 'code': code,
                 'redirect_uri': self.origin + '/auth/callback', 'code_verifier': flow['verifier']})
        claims = self.provider.verify(tokens.get('access_token'))
        refresh = tokens.get('refresh_token')
        if not isinstance(refresh, str) or not 1 <= len(refresh) <= 16384:
            raise Rejected('PROVIDER_RESPONSE_INVALID', 503)
        raw, now = opaque(), self.now()
        session = {'pk': 'session:' + digest(raw), 'status': 'ACTIVE', 'issuer': claims['iss'],
                   'subject': claims['sub'], 'owner': True, 'expires': now + LIFETIME,
                   'accessExpires': int(claims['exp']), 'refresh': refresh, 'csrf': opaque(),
                   'refreshState': 'IDLE', 'ttl': now + LIFETIME + 3600}
        if flow['expires'] <= now:
            raise Rejected('LOGIN_EXPIRED')
        completed = {k: v for k, v in claimed.items() if k != 'verifier'}
        completed.update(status='COMPLETED', session=session['pk'])
        self.store.commit((claimed, completed), (None, session))
        result = response(303, {}, [set_cookie(SESSION, raw, LIFETIME)])
        # Keep flow cookie until its short expiry so logout can fence a late callback.
        result['headers']['Location'] = self.origin + '/'
        return result

    def bootstrap(self, event):
        session = self.read(event)
        if not active(session, self.now()):
            flow = self.read(event, FLOW, 'flow:')
            cancellation = session.get('csrf') if session else flow.get('csrf') if flow and flow['expires'] > self.now() else None
            return response(200, {'state': 'ENDED', 'csrf': cancellation})
        state = 'ACTIVE' if session['accessExpires'] > self.now() + 30 else 'REFRESH_REQUIRED'
        if session.get('refreshState') == 'UNCERTAIN':
            state = 'REAUTHENTICATE'
        return response(200, {'state': state, 'issuer': session['issuer'], 'subject': session['subject'],
                             'expires': int(session['expires']), 'csrf': session['csrf']})

    def refresh(self, event):
        old = self.read(event)
        if not active(old, self.now()):
            raise Rejected('SESSION_ENDED')
        self.mutation(event, old)
        if old.get('refreshState') == 'IN_FLIGHT':
            if old['lease'] > self.now():
                raise Rejected('REFRESH_IN_PROGRESS', 409)
            self.store.commit((old, dict(old, refreshState='UNCERTAIN')))
            raise Rejected('REAUTHENTICATE')
        if old.get('refreshState') != 'IDLE':
            raise Rejected('REAUTHENTICATE')
        claimed = dict(old, refreshState='IN_FLIGHT', claim=opaque(), lease=self.now() + 25)
        self.store.commit((old, claimed))
        claimed = dict(claimed, version=int(old['version']) + 1)
        try:
            tokens = self.provider.exchange({'grant_type': 'refresh_token', 'refresh_token': old['refresh']})
            claims = self.provider.verify(tokens.get('access_token'))
            if claims['sub'] != old['subject'] or claims['iss'] != old['issuer']:
                raise Rejected('IDENTITY_CHANGED')
            refresh = tokens.get('refresh_token', old['refresh'])
            if not isinstance(refresh, str) or not 1 <= len(refresh) <= 16384:
                raise Rejected('PROVIDER_RESPONSE_INVALID', 503)
            if not active(claimed, self.now()):
                raise Rejected('SESSION_ENDED')
            complete = {k: v for k, v in claimed.items() if k not in ('lease', 'claim')}
            complete.update(refreshState='IDLE', accessExpires=int(claims['exp']), refresh=refresh)
            self.store.commit((claimed, complete))
        except Rejected as error:
            failed = dict(claimed, refreshState='UNCERTAIN')
            if error.status == 401:
                failed.update(status='REVOKED')
                failed.pop('refresh', None)
            self.store.commit((claimed, failed))
            raise
        return response(200, {'state': 'ACTIVE'})

    def logout(self, event):
        item = self.read(event) or self.read(event, FLOW, 'flow:')
        if item:
            self.mutation(event, item)
        else:
            # A missing cookie is safe to clear, but still require same-origin intent.
            self.mutation(event)
        self.cancel(event)
        return response(200, {'state': 'ENDED'}, [set_cookie(SESSION, '', 0), set_cookie(FLOW, '', 0)])

    def authorize(self, event):
        item = self.read(event)
        now = self.now()
        if not active(item, now) or item['accessExpires'] <= now or not item.get('owner'):
            return {'isAuthorized': False}
        if event.get('requestContext', {}).get('http', {}).get('method') == 'POST':
            self.mutation(event, item)
        return {'isAuthorized': True, 'context': {'authVersion': 'cookie-v1',
                'issuer': item['issuer'], 'sub': item['subject'], 'owner': 'true',
                'sessionExpires': int(item['expires']), 'accessExpires': int(item['accessExpires'])}}

    def handle(self, event, custom_origin=None):
        # API Gateway supplies domainName independently of client headers.
        context = event.get('requestContext')
        domain = context.get('domainName') if isinstance(context, dict) else None
        if isinstance(domain, str) and domain and domain == urlsplit(self.origin).hostname:
            return self._dispatch(event)
        if custom_origin == CUSTOM_ORIGIN and domain == urlsplit(CUSTOM_ORIGIN).hostname:
            # Keep even a reused service's recovery origin immutable across requests.
            return Sessions(self.store, self.provider, CUSTOM_ORIGIN, self.clock)._dispatch(event)
        if event.get('type') == 'REQUEST':
            return {'isAuthorized': False}
        return response(403, {'code': 'ORIGIN_DENIED'})

    def _dispatch(self, event):
        if event.get('type') == 'REQUEST':
            try:
                return self.authorize(event)
            except Rejected:
                return {'isAuthorized': False}
            except Exception:
                raise RuntimeError('SESSION_STORAGE_UNAVAILABLE') from None
        route = (event.get('requestContext', {}).get('http', {}).get('method'), event.get('rawPath'))
        function = {('POST', '/auth/login'): self.login, ('GET', '/auth/callback'): self.callback,
                    ('GET', '/session'): self.bootstrap, ('POST', '/auth/refresh'): self.refresh,
                    ('POST', '/logout'): self.logout}.get(route)
        if not function:
            return response(404, {'code': 'NOT_FOUND'})
        try:
            return function(event)
        except Rejected as error:
            return response(error.status, {'code': error.code})
        except Conflict:
            return response(409, {'code': 'SESSION_CHANGED'})
        except Exception:
            return response(503, {'code': 'SESSION_UNAVAILABLE'})


def handler(event, _context):
    # Provider URLs are reviewed Terraform configuration, never client input.
    service = Sessions(Store(os.environ['SESSION_TABLE']),
                       Provider(os.environ['COGNITO_DOMAIN'], os.environ['COGNITO_ISSUER'],
                                os.environ['COGNITO_CLIENT_ID']), os.environ['PAGE_URL'])
    return service.handle(event, os.environ.get('CUSTOM_ORIGIN'))
