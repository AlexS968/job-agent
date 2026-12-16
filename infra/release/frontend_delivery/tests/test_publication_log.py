"""Offline publication log transport checks with real HTTP response parsing."""
from http.client import HTTPResponse
from io import BufferedReader, BytesIO
import os
import unittest
from unittest.mock import Mock, patch

from .. import attestation_intake as intake
from ..core import DeliveryError


def response(status=200, headers=b'', body=b''):
    socket = Mock()
    socket.makefile.return_value = BufferedReader(BytesIO(
        b'HTTP/1.1 %d Test\r\n' % status + headers + b'\r\n' + body))
    result = HTTPResponse(socket)
    result.begin()
    return result


class PublicationLogTest(unittest.TestCase):
    def setUp(self):
        token = patch.dict(os.environ, GH_TOKEN='synthetic-token')
        token.start()
        self.addCleanup(token.stop)
        transport = patch.object(intake, 'HTTPSConnection')
        self.connect = transport.start()
        self.addCleanup(transport.stop)
        self.client = intake.BackendGitHub()

    def test_only_first_request_has_credentials(self):
        first, second, last = Mock(), Mock(), Mock()
        self.connect.side_effect = [first, second, last]
        first.getresponse.return_value = response(302, b'Location: https://logs.invalid/log?sig=test\r\n')
        second.getresponse.return_value = response(307, b'Location: /next\r\n')
        last.getresponse.return_value = response(body=b'publication')
        self.assertEqual('publication', self.client.publication_log(42))
        for call, conn, host, path in zip(self.connect.call_args_list, (first, second, last),
                                         ('api.github.com', 'logs.invalid', 'logs.invalid'),
                                         ('/repos/AlexS968/job-agent/actions/jobs/42/logs', '/log?sig=test', '/next')):
            self.assertEqual((host,), call.args)
            self.assertTrue(0 < call.kwargs['timeout'] <= 30)
            self.assertEqual(('GET', path), conn.request.call_args.args)
            headers = conn.request.call_args.kwargs['headers']
            if conn is first:
                self.assertEqual('Bearer synthetic-token', headers['Authorization'])
            else:
                self.assertNotIn('Authorization', headers)
            conn.close.assert_called_once()

    def test_rejects_invalid_identity_before_network(self):
        for job in (0, True, '42', '../other'):
            with self.assertRaises(DeliveryError):
                self.client.publication_log(job)
        del os.environ['GH_TOKEN']
        with self.assertRaises(DeliveryError):
            self.client.publication_log(42)
        self.connect.assert_not_called()

    def test_http_timeout_and_malformed_responses_fail_closed(self):
        for failure in (response(403), response(500), response(206), response(302),
                        response(302, b'Location: http://logs.invalid/\r\n'),
                        response(302, b'Location: https://user@logs.invalid/\r\n'),
                        response(200, b'Content-Length: 9\r\n', b'short'),
                        response(200, b'Content-Length: bad\r\n', b'log'),
                        response(body=b'\xff'), TimeoutError('sensitive-url')):
            with self.subTest(failure=type(failure)), self.assertRaisesRegex(DeliveryError, '^' + intake.INVALID + '$'):
                self.connect.return_value.getresponse.side_effect = [failure]
                self.client.publication_log(42)

    def test_redirect_limit(self):
        self.connect.return_value.getresponse.side_effect = [
            response(302, b'Location: /loop\r\n') for _ in range(5)]
        with self.assertRaises(DeliveryError):
            self.client.publication_log(42)
        self.assertEqual(5, self.connect.call_count)

    def test_chunked_log_at_limit_requires_complete_ending(self):
        chunk = b'f4240\r\n' + b'x' * 1_000_000 + b'\r\n'
        get = self.connect.return_value.getresponse
        headers = b'Transfer-Encoding: chunked\r\n'
        get.return_value = response(200, headers, chunk + b'0\r\n\r\n')
        self.assertEqual(1_000_000, len(self.client.publication_log(42)))
        for tail in (b'', b'1\r\ny\r\n0\r\n\r\n'):
            get.return_value = response(200, headers, chunk + tail)
            with self.assertRaises(DeliveryError):
                self.client.publication_log(42)

    def test_limit_with_and_without_content_length(self):
        body = b'x' * 1_000_000
        for declared in (False, True):
            with self.subTest(declared=declared):
                get = self.connect.return_value.getresponse
                get.return_value = response(200, b'Content-Length: 1000000\r\n' if declared else b'', body)
                self.assertEqual(1_000_000, len(self.client.publication_log(42)))
                get.return_value = response(200, b'Content-Length: 1000001\r\n' if declared else b'', body + b'x')
                with self.assertRaises(DeliveryError):
                    self.client.publication_log(42)
