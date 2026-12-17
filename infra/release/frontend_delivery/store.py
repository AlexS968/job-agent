"""Conditional object stores. SQLite is local rehearsal only, not application storage."""
import json
import re
import sqlite3
from uuid import uuid4
from .core import MAX_EXPANDED, WriteRejected, WriteUnknown, encoded, require


class Objects:
    def json(self, key):
        data, tag = self.get(key)
        return (json.loads(data) if data is not None else None), tag

    def pointer_exists(self):
        return self.get('pointer.json')[0] is not None

    def immutable(self, key, value):
        try:
            self.put(key, value, create=True)
        except (WriteRejected, WriteUnknown):
            # A duplicate or a lost response must still prove the exact stored bytes.
            pass
        observed, _ = self.get(key)
        require(observed == value, 'IMMUTABLE_CONTENT_MISMATCH')

    def acquire(self, owner, unique=False):
        # Only a confirmed create yields a fresh acquisition ETag.
        value = {'release': owner}
        if unique:
            value['acquisition'] = uuid4().hex
        try:
            return self.put('active.json', encoded(value), create=True)
        except (WriteRejected, WriteUnknown):
            observed, _ = self.json('active.json')
            if (observed or {}).get('release') != owner or (unique and not observed.get('acquisition')):
                raise

    def require_owner(self, owner):
        value, tag = self.json('active.json')
        require((value or {}).get('release') == owner and tag, 'LOCK_OWNER_MISMATCH')
        return value, tag

    def release(self, owner):
        self._release(owner, strict=True)

    def release_if_owned(self, owner, expected_tag=None):
        self._release(owner, strict=False, expected_tag=expected_tag)

    def _release(self, owner, strict, expected_tag=None):
        value, tag = self.json('active.json')
        if value is None or (expected_tag is not None and tag != expected_tag):
            return
        if value.get('release') != owner:
            require(not strict, 'LOCK_OWNER_MISMATCH')
            return
        try:
            self.delete('active.json', tag)
        except (WriteRejected, WriteUnknown):
            observed, _ = self.json('active.json')
            if observed == value:
                raise


class LocalStore(Objects):
    def __init__(self, path):
        self.path = str(path)
        with sqlite3.connect(self.path) as con:
            con.executescript('CREATE TABLE IF NOT EXISTS objects (key TEXT PRIMARY KEY, value BLOB, tag INTEGER);'
                              'CREATE TABLE IF NOT EXISTS sequence (id INTEGER PRIMARY KEY AUTOINCREMENT);')

    def get(self, key):
        with sqlite3.connect(self.path) as con:
            row = con.execute('SELECT value,tag FROM objects WHERE key=?', (key,)).fetchone()
        return (row[0], str(row[1])) if row else (None, None)

    def put(self, key, value, tag=None, create=False):
        with sqlite3.connect(self.path) as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT tag FROM objects WHERE key=?', (key,)).fetchone()
            if not ((create and row is None) or (not create and row is not None and str(row[0]) == tag)):
                raise WriteRejected('OBJECT_CAS_CONFLICT')
            version = con.execute('INSERT INTO sequence DEFAULT VALUES').lastrowid
            con.execute('INSERT OR REPLACE INTO objects VALUES (?,?,?)', (key, value, version))
        return str(version)

    def delete(self, key, tag):
        with sqlite3.connect(self.path) as con:
            if con.execute('DELETE FROM objects WHERE key=? AND tag=?', (key, tag)).rowcount != 1:
                raise WriteRejected('OBJECT_CAS_CONFLICT')


class S3Store(Objects):
    """Conditional release storage with exact-prefix checks for optional keys."""
    def __init__(self, client, bucket):
        self.client, self.bucket = client, bucket

    def pointer_exists(self):
        result = self.client.list_objects_v2(Bucket=self.bucket, Prefix=self.key('pointer.json'), MaxKeys=1)
        return not (result.get('KeyCount') == 0 and result.get('IsTruncated') is False)

    @staticmethod
    def key(name):
        return 'release/active.json' if name == 'active.json' else 'release/frontend/' + name

    def get(self, key):
        if key in ('active.json', 'admission/registry.json', 'admission/initialization.json') or re.fullmatch(r'admission/operations/[a-f0-9]{64}\.json', key) or re.fullmatch(r'candidates/[a-f0-9]{64}\.json', key):
            path = self.key(key)
            result = self.client.list_objects_v2(Bucket=self.bucket, Prefix=path, MaxKeys=1)
            if result.get('KeyCount') == 0 and result.get('IsTruncated') is False:
                return None, None
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self.key(key))
        except Exception as error:
            if getattr(error, 'response', {}).get('Error', {}).get('Code') in ('NoSuchKey', '404'):
                return None, None
            raise
        body = response['Body']
        try:
            data = body.read(MAX_EXPANDED + 1)
            require(len(data) <= MAX_EXPANDED, 'OBJECT_TOO_LARGE')
            return data, response['ETag']
        finally:
            body.close()

    def put(self, key, value, tag=None, create=False):
        require(create or tag is not None, 'UNCONDITIONAL_WRITE_FORBIDDEN')
        args = {'IfNoneMatch': '*'} if create else {'IfMatch': tag}
        result = self._write(self.client.put_object, Bucket=self.bucket, Key=self.key(key), Body=value,
                             ServerSideEncryption='AES256', **args)
        if not result.get('ETag'):
            raise WriteUnknown('OBJECT_WRITE_UNKNOWN')
        return result['ETag']

    def delete(self, key, tag):
        self._write(self.client.delete_object, Bucket=self.bucket, Key=self.key(key), IfMatch=tag)

    @staticmethod
    def _write(operation, **kwargs):
        try:
            return operation(**kwargs)
        except Exception as error:
            response = getattr(error, 'response', {})
            code = response.get('Error', {}).get('Code')
            metadata = response.get('ResponseMetadata', {})
            status = metadata.get('HTTPStatusCode')
            # A final 412 after an SDK retry cannot establish the first request's outcome.
            if metadata.get('RetryAttempts', 0):
                raise WriteUnknown('OBJECT_WRITE_UNKNOWN') from error
            if code in ('PreconditionFailed', 'ConditionalRequestConflict', '412', '409') or status in (412, 409):
                raise WriteRejected('OBJECT_CAS_CONFLICT') from error
            raise WriteUnknown('OBJECT_WRITE_UNKNOWN') from error
