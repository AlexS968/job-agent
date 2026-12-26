"""Verify React-only delivery using the extracted Lambda package."""
import importlib.util
from importlib import import_module
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit
import zipfile

from infra.release.core import package, encoded, digest

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "img-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")

ROOT = Path(__file__).resolve().parents[3]


class ServiceError(RuntimeError):
    def __init__(self, code):
        self.response = {'Error': {'Code': code}}


class FixtureS3:
    def __init__(self, store):
        self.store, self.denied, self.reads = store, False, []

    def get_object(self, *, Bucket, Key):
        self.reads.append(Key)
        assert Bucket == 'synthetic-release-bucket' and Key.startswith('release/frontend/')
        if self.denied:
            raise ServiceError('AccessDenied')
        data = self.store.get(Key.removeprefix('release/frontend/'))
        if data is None:
            raise ServiceError('NoSuchKey')
        return {'Body': io.BytesIO(data), 'ETag': digest(data)}


class IconContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.static = import_module('infra.page.lambda.frontend_static')
        cls.icon = Path(__file__).with_name('fixtures').joinpath('favicon.svg').read_bytes()

    def test_standalone_brand_icon_snapshot(self):
        self.assertEqual('38da4268ba96fc8e77ae486e6ed97923ccd6a8d6780d863fa8c680c8eb57dfa1',
                         digest(self.icon))
        self.static.validate_icon(self.icon)

    def test_only_three_or_six_hex_digits_are_supported(self):
        for color in (b'#fff', b'#153e75', b'#f0a04b', b'#ABCDEF'):
            with self.subTest(color=color):
                self.static.validate_icon(self.icon.replace(b'#fff', color))
        for color in (b'#ff', b'#ffff', b'#12345', b'#1234567', b'#12345678', b'#ffg'):
            with self.subTest(color=color), self.assertRaisesRegex(self.static.StaticError, 'STATIC_ICON_INVALID'):
                self.static.validate_icon(self.icon.replace(b'#fff', color))

    def test_object_limits(self):
        prefix = 'versions/' + 'a' * 64 + '/'
        for key, limit in [('pointer.json', 4096), (prefix + 'favicon.svg', 4096),
                           (prefix + 'app.js', 2_000_000)]:
            with self.subTest(key=key):
                self.assertEqual(limit, self.static.object_limit(key))


class RemotePageTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.store = {}
        self.s3 = FixtureS3(self.store)
        self.variables = {'FRONTEND_RELEASE_BUCKET': 'synthetic-release-bucket'}
        archive = self.directory / 'page.zip'
        package(ROOT, 'page', archive)
        self.files = self.directory / 'page'
        with zipfile.ZipFile(archive) as source:
            self.assertCountEqual(['handler.py', 'frontend_static.py'], source.namelist())
            source.extractall(self.files)
        spec = importlib.util.spec_from_file_location('fixture_page', self.files / 'handler.py')
        self.handler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.handler)
        self.version = '1' * 64
        self.remote = {'index.html': (f'<link rel="stylesheet" href="/style.css?v={self.version}">'
                                      f'<script src="/app.js?v={self.version}"></script>').encode(),
                       'app.js': b'console.log("fixture")', 'style.css': b'body{color:navy}'}
        for name, value in self.remote.items():
            self.store[f'versions/{self.version}/{name}'] = value
        self.pointer = {'version': self.version, 'hashes': {k: digest(v) for k, v in self.remote.items()}}
        self.store['pointer.json'] = encoded(self.pointer)

    def invoke(self, route, method='GET'):
        import sys
        spec = importlib.util.spec_from_file_location('frontend_static', self.files / 'frontend_static.py')
        static = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(static)
        path = urlsplit(route)
        event = {'rawPath': path.path, 'rawQueryString': path.query,
                 'queryStringParameters': dict(parse_qsl(path.query, keep_blank_values=True)),
                 'requestContext': {'http': {'method': method}}}
        with patch.dict(sys.modules, {'frontend_static': static}), \
                patch.dict('os.environ', self.variables, clear=True), \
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
        with patch.dict('os.environ', {**self.variables, 'COGNITO_ISSUER': issuer,
                        'DB_CLUSTER_ARN': 'fixture-cluster', 'DB_READER_SECRET_ARN': 'fixture-reader'}, clear=True), \
                patch.object(self.handler.boto3, 'client', return_value=db) as client:
            response = self.handler.handler(claims, None)
        self.assertEqual(200, response['statusCode'])
        self.assertEqual(1, len(json.loads(response['body'])['items']))
        client.assert_called_once_with('rds-data')

    def test_only_remote_assets_are_served(self):
        for route, name in (('/', 'index.html'), ('/app.js', 'app.js'), ('/style.css', 'style.css')):
            served = self.invoke(route if route == '/' else f'{route}?v={self.version}')
            self.assertEqual(200, served['statusCode'])
            self.assertEqual(self.version, served['headers']['X-Frontend-Version'])
            self.assertEqual(CSP, served['headers']['Content-Security-Policy'])
            self.assertEqual(self.remote[name], served['body'].encode())
            content_type = {'index.html':'text/html; charset=utf-8', 'app.js':'text/javascript; charset=utf-8',
                            'style.css':'text/css; charset=utf-8'}[name]
            self.assertEqual(content_type, served['headers']['Content-Type'])
            self.assertEqual('no-store' if route == '/' else 'public, max-age=31536000, immutable',
                             served['headers']['Cache-Control'])
        for route in ('/app.js', '/style.css', '/read-recovery.js', '/browser-session.js'):
            self.assertEqual(404, self.invoke(route)['statusCode'])
        self.assertEqual(self.remote['index.html'], self.invoke('/?asset=brand-icon')['body'].encode())
        self.assertEqual(self.remote['index.html'], self.invoke('/?code=x&state=y')['body'].encode())
        self.assertEqual(404, self.invoke('/app.js?v=' + 'f' * 64)['statusCode'])
        self.assertEqual(404, self.invoke('/app.js?v=../invalid')['statusCode'])

    def test_empty_immutable_assets_are_never_cached_as_success(self):
        for route, name in (('/', 'index.html'), ('/app.js', 'app.js'), ('/style.css', 'style.css')):
            with self.subTest(asset=name):
                key = f'versions/{self.version}/{name}'
                original = self.store[key]
                self.store[key] = b''
                # Even a pointer with the matching empty HTML hash must fail closed.
                self.pointer['hashes'][name] = digest(b'')
                self.store['pointer.json'] = encoded(self.pointer)
                path = route if route == '/' else f'{route}?v={self.version}'
                response = self.invoke(path)
                self.assertEqual(503, response['statusCode'])
                self.assertEqual('no-store', response['headers']['Cache-Control'])
                self.store[key] = original
                self.pointer['hashes'][name] = digest(original)
                self.store['pointer.json'] = encoded(self.pointer)
                self.assertEqual(200, self.invoke(path)['statusCode'])
        self.assert_owner_session()

    def test_storage_failure_is_not_an_api_outage(self):
        self.s3.denied = True
        self.assertEqual(503, self.invoke('/')['statusCode'])
        self.assertEqual(503, self.invoke('/app.js?v=' + self.version)['statusCode'])
        self.assert_owner_session()

    def test_missing_unreadable_or_invalid_pointer_never_falls_back(self):
        del self.store['pointer.json']
        self.assertEqual(503, self.invoke('/')['statusCode'])
        self.store['pointer.json'] = b'{malformed'
        self.assertEqual(503, self.invoke('/')['statusCode'])
        self.store['pointer.json'] = encoded({'version': '../invalid'})
        self.assertEqual(503, self.invoke('/')['statusCode'])

    def test_internal_smoke_uses_reader_and_cannot_be_requested_through_http(self):
        from unittest.mock import Mock
        db = Mock()
        db.execute_statement.return_value = {"records": [[{"longValue": 1}]]}
        with patch.dict('os.environ', {"DB_CLUSTER_ARN": "fixture-cluster",
                        "DB_READER_SECRET_ARN": "fixture-reader"}, clear=True), \
                patch.object(self.handler.boto3, "client", return_value=db):
            self.assertEqual({"ok": True}, self.handler.handler({"releaseProbe": "database"}, None))
            db.execute_statement.assert_called_once_with(resourceArn="fixture-cluster",
                secretArn="fixture-reader", database="job_agent", sql="SELECT 1")
            db.execute_statement.reset_mock()
            response = self.handler.handler({"rawPath": "/releaseProbe", "releaseProbe": "database",
                "requestContext": {"http": {"method": "GET"}}}, None)
            self.assertEqual(404, response["statusCode"])
            db.execute_statement.assert_not_called()
            db.execute_statement.side_effect = RuntimeError("private synthetic error")
            self.assertEqual({"ok": False}, self.handler.handler({"releaseProbe": "database"}, None))

    def test_retained_icon_is_independent_of_current_pointer(self):
        old = 'b' * 64
        icon = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64"/></svg>'
        self.store[f'versions/{old}/favicon.svg'] = icon
        response = self.invoke('/?asset=favicon&v=' + old)
        self.assertEqual(200, response['statusCode'])
        self.assertEqual(icon, response['body'].encode())
        self.assertEqual([f'release/frontend/versions/{old}/favicon.svg'], self.s3.reads)
        headers = response['headers']
        self.assertEqual(old, headers['X-Frontend-Version'])
        self.assertEqual('image/svg+xml', headers['Content-Type'])
        self.assertEqual("default-src 'none'; sandbox", headers['Content-Security-Policy'])
        self.assertEqual('public, max-age=31536000, immutable', headers['Cache-Control'])
        self.assertEqual(404, self.invoke('/?asset=favicon&v=' + self.version)['statusCode'])

    def test_invalid_favicon_selection_never_reads_storage(self):
        valid = 'asset=favicon&v=' + self.version
        for query in ('asset=favicon', 'asset=favicon&v=', 'asset=favicon&v=../x',
                      'asset=app.js&v=' + self.version, valid + '&extra=x', valid + '&asset=favicon',
                      valid + '&v=' + self.version, 'v=&' + valid, valid + '0', 'asset=favicon&v=' + 'A' * 64):
            with self.subTest(query=query):
                self.assertEqual(404, self.invoke('/?' + query)['statusCode'])
        self.assertEqual([], self.s3.reads)

    def test_unsafe_or_oversized_svg_is_not_served(self):
        for body in (b'<script/>', b'<image href="https://invalid.test"/>', b'<path onclick="x"/>',
                     b'<rect fill="url(x)"/>', b'<?xml-stylesheet href="x"?>', b'x' * 4097, b'<bad'):
            self.store[f'versions/{self.version}/favicon.svg'] = (
                b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">' + body + b'</svg>')
            result = self.invoke('/?asset=favicon&v=' + self.version)
            self.assertEqual(503, result['statusCode'])
            self.assertEqual('no-store', result['headers']['Cache-Control'])

    def test_icon_declaration_is_exact_and_unique_even_with_matching_html_hash(self):
        link = f'<link rel="icon" type="image/svg+xml" sizes="any" href="/?asset=favicon&amp;v={self.version}">'.encode()
        stale = link.replace(self.version.encode(), b'2' * 64)
        for html in (link + link, link + stale, stale, b'<head></head>', b'/?asset=favicon&amp;v=' + self.version.encode()):
            with self.subTest(html=html):
                self.store[f'versions/{self.version}/index.html'] = html
                self.pointer['hashes'].update({'index.html': digest(html), 'favicon.svg': 'a' * 64})
                self.store['pointer.json'] = encoded(self.pointer)
                result = self.invoke('/')
                self.assertEqual(503, result['statusCode'])
                self.assertEqual('no-store', result['headers']['Cache-Control'])

    def test_four_file_root_and_invalid_pointer_inventories(self):
        html = f'<link rel="icon" type="image/svg+xml" sizes="any" href="/?asset=favicon&amp;v={self.version}">'.encode()
        self.store[f'versions/{self.version}/index.html'] = html
        hashes = dict(self.pointer['hashes'], **{'index.html': digest(html), 'favicon.svg': 'a' * 64})
        for names, status in ((hashes, 200), (dict(hashes, extra='a' * 64), 503),
                              ({k:v for k,v in hashes.items() if k != 'style.css'}, 503),
                              ({k:v for k,v in hashes.items() if k != 'favicon.svg'}, 503)):
            self.store['pointer.json'] = encoded({'version': self.version, 'hashes': names})
            self.assertEqual(status, self.invoke('/')['statusCode'])
