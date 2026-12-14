"""Conditional object stores. SQLite is local rehearsal only, not application storage."""
import json
import sqlite3
from .core import MAX_EXPANDED, digest, encoded, require


class Objects:
    def json(self, key):
        data, tag = self.get(key)
        return (json.loads(data) if data is not None else None), tag

    def immutable(self, key, value):
        old, _ = self.get(key)
        if old is None:
            try:
                self.put(key, value, create=True)
            except Exception:
                observed, _ = self.get(key)
                require(observed == value, 'IMMUTABLE_WRITE_UNRESOLVED')
        observed, _ = self.get(key)
        require(observed == value, 'IMMUTABLE_CONTENT_MISMATCH')

    def acquire(self, owner):
        # Same shape and key as the existing backend release lock; never steal it.
        self.put('active.json', encoded({'release': owner}), create=True)

    def release(self, owner):
        value, tag = self.json('active.json')
        if value is not None:
            require(value['release'] == owner, 'LOCK_OWNER_MISMATCH')
            self.delete('active.json', tag)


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
            require((create and row is None) or (not create and row is not None and str(row[0]) == tag), 'OBJECT_CAS_CONFLICT')
            version = con.execute('INSERT INTO sequence DEFAULT VALUES').lastrowid
            con.execute('INSERT OR REPLACE INTO objects VALUES (?,?,?)', (key, value, version))
        return str(version)

    def delete(self, key, tag):
        with sqlite3.connect(self.path) as con:
            require(con.execute('DELETE FROM objects WHERE key=? AND tag=?', (key, tag)).rowcount == 1,
                    'OBJECT_CAS_CONFLICT')


class S3Store(Objects):
    """Prepared adapter, not installed or exercised against AWS in this increment."""
    def __init__(self, client, bucket):
        self.client, self.bucket = client, bucket

    @staticmethod
    def key(name):
        return 'release/active.json' if name == 'active.json' else 'release/frontend/' + name

    def get(self, key):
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
        return self.client.put_object(Bucket=self.bucket, Key=self.key(key), Body=value,
                                      ServerSideEncryption='AES256', **args)['ETag']

    def delete(self, key, tag):
        self.client.delete_object(Bucket=self.bucket, Key=self.key(key), IfMatch=tag)
