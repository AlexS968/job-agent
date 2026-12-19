from io import BytesIO
from urllib.error import HTTPError, URLError
import unittest
from unittest.mock import Mock, patch
from infra.page.contract import live
from infra.release.core import digest, ReleaseError


class LiveTest(unittest.TestCase):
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
