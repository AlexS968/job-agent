from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
from urllib.error import HTTPError, URLError
import unittest
from unittest.mock import Mock, patch
from infra.page.contract import live
from infra.release.core import digest, ReleaseError


class LiveTest(unittest.TestCase):
    def test_revision_marker_is_exact_and_unique(self):
        marker = b'<meta name="job-agent-frontend-revision" content="'+b'a'*40+b'">'
        self.assertEqual('a'*40, live.published_revision(b'<head>'+marker+b'</head>'))
        for html in (b'<head></head>', marker+marker, marker.replace(b'a'*40, b'../main'),
                     marker+b'<meta name="job-agent-frontend-revision" content="bad">'):
            with self.subTest(html=html), self.assertRaisesRegex(ReleaseError, 'FRONTEND_REVISION_UNVERIFIED'):
                live.published_revision(html)

    def test_cli_writes_revision_for_the_exact_downloaded_pointer(self):
        marker = b'<meta name="job-agent-frontend-revision" content="'+b'b'*40+b'">'
        assets = {'index.html':marker,'app.js':b'js','style.css':b'css'}
        pointer = {'version':'a'*64,'hashes':{name:digest(raw) for name,raw in assets.items()}}
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)/'frontend'
            args = ['live','--origin','https://example.test','--output',str(output)]
            with patch.object(sys,'argv',args), patch.object(live,'read_site',return_value=(pointer,assets)):
                live.main()
            self.assertEqual(pointer,json.loads((output/'pointer.json').read_bytes()))
            self.assertEqual('b'*40,(output/'revision.txt').read_text().strip())
            self.assertEqual(assets['index.html'],(output/'index.html').read_bytes())
            missing=Path(name)/'missing';args[-1]=str(missing)
            with patch.object(sys,'argv',args), patch.object(live,'read_site',return_value=(pointer,{'index.html':b'html'})):
                with self.assertRaisesRegex(ReleaseError,'FRONTEND_REVISION_UNVERIFIED'):
                    live.main()
            self.assertFalse(missing.exists())

    def test_real_smoke_checks_retry_full_read_and_hashes(self):
        version='a'*64
        assets={'index.html':b'html','app.js':b'js','style.css':b'css'}
        pointer={'version':version,'hashes':{key:digest(value) for key,value in assets.items()}}
        seen=[]
        def request(req,timeout):
            path=req.full_url.split('example.test',1)[1];seen.append(path)
            if len(seen)==1:raise URLError('transient')
            if path in ('/vacancies','/vacancies?view=skills&action=inventory','/source-report','/market-analysis'):
                raise HTTPError(req.full_url,403,'denied',{},None)
            name={'/':'index.html','/config':'config'}.get(path,path.split('?')[0][1:])
            raw=assets[name] if name!='config' else b'{"feedbackEnabled":true}'
            result=BytesIO(raw);result.status=200
            result.headers={'X-Frontend-Version':version,'Content-Security-Policy':live.CSP,'Cache-Control':'no-store' if path=='/' else 'public, max-age=31536000, immutable'}
            return result
        with patch.object(live,'build_opener',return_value=Mock(open=request)),patch.object(live.time,'sleep') as delay:
            self.assertEqual((pointer,assets), live.read_site('https://example.test',pointer,smoke=True))
            delay.assert_called_once_with(2)
        self.assertEqual(2,seen.count('/')-1)

    def test_definite_failure_remains_failure_after_three_attempts(self):
        probe=Mock(side_effect=ReleaseError('PROBE_FAILED'))
        with patch.object(live.time,'sleep'),self.assertRaisesRegex(ReleaseError,'PROBE_FAILED'):
            live.retry_read(probe)
        self.assertEqual(3,probe.call_count)

    def test_authorization_or_pointer_violation_is_never_retried_to_success(self):
        for reason in ('PUBLIC_API_AUTHORIZATION_FAILED','FRONTEND_POINTER_CHANGED'):
            probe=Mock(side_effect=[ReleaseError(reason), True])
            with patch.object(live.time,'sleep') as delay,self.assertRaisesRegex(ReleaseError,reason):
                live.retry_read(probe)
            probe.assert_called_once();delay.assert_not_called()

    def test_icon_fetch_is_versioned_and_hash_bound(self):
        version = 'a' * 64
        html = f'<link rel="icon" type="image/svg+xml" sizes="any" href="/?asset=favicon&amp;v={version}">'.encode()
        assets = {'index.html':html, 'app.js':b'js', 'style.css':b'css', 'favicon.svg':b'icon'}
        pointer = {'version':version, 'hashes':{k:digest(v) for k,v in assets.items()}}
        paths = {'/':'index.html', '/app.js?v='+version:'app.js', '/style.css?v='+version:'style.css',
                 '/?asset=favicon&v='+version:'favicon.svg'}

        def request(req, timeout):
            name = paths[req.full_url.removeprefix('https://example.test')]
            result = BytesIO(assets[name])
            result.status = 200
            result.headers = {'X-Frontend-Version':version, 'Content-Security-Policy':live.CSP,
                              'Cache-Control':'no-store' if name == 'index.html' else 'public, max-age=31536000, immutable'}
            if name == 'favicon.svg':
                result.headers.update({'Content-Type':'image/svg+xml', 'X-Content-Type-Options':'nosniff',
                                       'Content-Security-Policy':"default-src 'none'; sandbox"})
            return result

        with patch.object(live, 'build_opener', return_value=Mock(open=request)):
            self.assertEqual((pointer, assets), live.read_site_once('https://example.test', pointer))
            assets['favicon.svg'] = b'changed'
            with self.assertRaisesRegex(ReleaseError, 'FRONTEND_POINTER_CHANGED'):
                live.read_site_once('https://example.test', pointer)

    def test_connected_inputs_must_match_declared_inventory(self):
        from infra.page.contract.probe import load_assets
        version = 'a' * 64
        html = f'<link rel="icon" type="image/svg+xml" sizes="any" href="/?asset=favicon&amp;v={version}">'.encode()
        assets = {'index.html':html, 'app.js':b'js', 'style.css':b'css', 'favicon.svg':b'icon'}
        pointer = {'version':version, 'hashes':{k:digest(v) for k,v in assets.items()}}
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for k,v in assets.items():
                (folder/k).write_bytes(v)
            (folder/'release.json').write_text(json.dumps({'pointer':pointer}))
            self.assertEqual(assets, load_assets(folder, version))
            (folder/'extra').touch()
            with self.assertRaisesRegex(ReleaseError, 'INVENTORY'):
                load_assets(folder, version)
            (folder/'extra').unlink()
            (folder/'favicon.svg').unlink()
            with self.assertRaisesRegex(ReleaseError, 'INVENTORY'):
                load_assets(folder, version)
