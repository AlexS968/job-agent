"""Private S3 evidence and a single durable production-release lock. No TTL."""
import json
from botocore.exceptions import ClientError
from .core import ReleaseError, encoded, require, sha


class Store:
    def __init__(self, client, bucket, prefix='release/'):
        require(prefix == 'release/', 'PREFIX_INVALID')
        self.client, self.bucket, self.prefix = client, bucket, prefix

    def get(self, name):
        try:
            r = self.client.get_object(Bucket=self.bucket, Key=self.prefix + name)
            return r['Body'].read(), r['ETag']
        except ClientError as error:
            if error.response['Error']['Code'] in ('NoSuchKey', '404'):
                return None, None
            raise ReleaseError('EVIDENCE_READ_FAILED') from None

    def put(self, name, data, etag=None, create=False):
        args = {'Bucket': self.bucket, 'Key': self.prefix + name, 'Body': data,
                'ServerSideEncryption': 'AES256'}
        if create:
            args['IfNoneMatch'] = '*'
        elif etag is not None:
            args['IfMatch'] = etag
        try:
            return self.client.put_object(**args)['ETag']
        except ClientError:
            raise ReleaseError('JOURNAL_CONFLICT_OR_WRITE_UNCERTAIN') from None

    def json(self, name):
        data, etag = self.get(name)
        return (json.loads(data) if data is not None else None), etag

    def acquire(self, release):
        sha(release)
        value, etag = self.json('active.json')
        if value is not None:
            require(value['release'] == release, 'UNRESOLVED_PRIOR_RELEASE')
            return
        self.put('active.json', encoded({'release': release}), create=True)

    def journal(self, release):
        return self.json(f'runs/{sha(release)}/journal.json')

    def record(self, release, value, etag=None):
        return self.put(f'runs/{sha(release)}/journal.json', encoded(value), etag, create=etag is None)

    def finish(self, release):
        active, etag = self.json('active.json')
        if active is None:
            journal, _ = self.journal(release)
            require(journal and journal['phase'] in ('complete','restored','abandoned'), 'LOCK_OWNER_MISMATCH')
            return  # Conditional deletion succeeded before a runner/response loss.
        require(active['release'] == release, 'LOCK_OWNER_MISMATCH')
        # IfMatch prevents an obsolete completion from deleting another release's lock.
        self.client.delete_object(Bucket=self.bucket, Key=self.prefix+'active.json', IfMatch=etag)
