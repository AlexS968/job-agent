import unittest
from unittest.mock import Mock

from ..core import WriteRejected, WriteUnknown
from ..store import S3Store


class S3WriteOutcomeTest(unittest.TestCase):
    def test_conditional_rejection_is_distinct_from_unknown_transport(self):
        class ServiceError(Exception):
            def __init__(self, status, code):
                self.response = {'ResponseMetadata': {'HTTPStatusCode': status}, 'Error': {'Code': code}}

        for method in ('put_object', 'delete_object'):
            for failure, expected in ((ServiceError(412, 'PreconditionFailed'), WriteRejected),
                                      (ServiceError(409, 'ConditionalRequestConflict'), WriteRejected),
                                      (ServiceError(503, 'ServiceUnavailable'), WriteUnknown),
                                      (TimeoutError(), WriteUnknown)):
                with self.subTest(method=method, failure=type(failure), expected=expected):
                    client = Mock()
                    getattr(client, method).side_effect = failure
                    store = S3Store(client, 'synthetic')
                    with self.assertRaises(expected):
                        if method == 'put_object':
                            store.put('pointer.json', b'{}', tag='"expected"')
                        else:
                            store.delete('active.json', '"expected"')
                    self.assertEqual(getattr(client, method).call_args.kwargs['IfMatch'], '"expected"')

    def test_missing_put_etag_is_an_unknown_outcome(self):
        client = Mock()
        client.put_object.return_value = {}
        with self.assertRaises(WriteUnknown):
            S3Store(client, 'synthetic').put('pointer.json', b'{}', tag='"expected"')

    def test_rejection_after_sdk_retry_cannot_prove_no_write(self):
        error = RuntimeError()
        error.response = {'Error': {'Code': 'PreconditionFailed'}, 'ResponseMetadata': {'RetryAttempts': 1}}
        client = Mock()
        client.put_object.side_effect = error
        with self.assertRaises(WriteUnknown):
            S3Store(client, 'synthetic').put('pointer.json', b'{}', tag='"expected"')
