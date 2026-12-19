"""Read-only static serving shared by the page package and delivery verifier."""
import hashlib
import json
import re

MAX_ASSET_BYTES = 2_000_000
MIME = {'index.html': 'text/html; charset=utf-8', 'app.js': 'text/javascript; charset=utf-8',
        'style.css': 'text/css; charset=utf-8'}


class StaticError(ValueError):
    pass


def require(condition, category):
    if not condition:
        raise StaticError(category)


def valid_version(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value) is not None


def validate_pointer(pointer):
    require(isinstance(pointer, dict) and set(pointer) == {'version', 'hashes'}
            and valid_version(pointer['version']) and isinstance(pointer['hashes'], dict)
            and set(pointer['hashes']) == set(MIME)
            and all(valid_version(value) for value in pointer['hashes'].values()), 'STATIC_POINTER_INVALID')
    return pointer


class StaticReader:
    def __init__(self, store, csp):
        self.store, self.csp = store, csp

    def pointer(self):
        try:
            pointer, tag = self.store.json('pointer.json')
        except (ValueError, UnicodeError) as error:
            raise StaticError('STATIC_POINTER_INVALID') from error
        require(pointer is not None and tag, 'STATIC_UNAVAILABLE')
        return validate_pointer(pointer), tag

    def read(self, route, version=None):
        require(route in ('/', '/app.js', '/style.css'), 'STATIC_ROUTE_INVALID')
        pointer = None
        if route == '/':
            pointer, _ = self.pointer()
            version = pointer['version']
        require(valid_version(version), 'STATIC_VERSION_INVALID')
        name = 'index.html' if route == '/' else route[1:]
        data, _ = self.store.get(f'versions/{version}/{name}')
        require(data is not None, 'STATIC_VERSION_UNAVAILABLE')
        require(len(data) > 0, 'STATIC_ASSET_EMPTY')
        require(len(data) <= MAX_ASSET_BYTES, 'STATIC_ASSET_TOO_LARGE')
        if pointer:
            require(hashlib.sha256(data).hexdigest() == pointer['hashes'][name], 'STATIC_ASSET_MISMATCH')
        return data, {'Content-Type': MIME[name],
                      'Cache-Control': 'no-store' if route == '/' else 'public, max-age=31536000, immutable',
                      'Content-Security-Policy': self.csp, 'X-Frontend-Version': version}


class StaticS3:
    """Fixed-prefix read transport. Writes and listing are outside the handler."""
    def __init__(self, client, bucket):
        self.client, self.bucket = client, bucket

    def get(self, key):
        require(key == 'pointer.json' or re.fullmatch(r'versions/[a-f0-9]{64}/(index.html|app\.js|style\.css)', key),
                'STATIC_KEY_INVALID')
        try:
            response = self.client.get_object(Bucket=self.bucket, Key='release/frontend/' + key)
        except Exception as error:
            if getattr(error, 'response', {}).get('Error', {}).get('Code') in ('NoSuchKey', '404'):
                return None, None
            raise
        body = response['Body']
        try:
            limit = 4096 if key == 'pointer.json' else MAX_ASSET_BYTES
            data = body.read(limit + 1)
            require(len(data) <= limit, 'STATIC_ASSET_TOO_LARGE')
            return data, response['ETag']
        finally:
            body.close()

    def json(self, key):
        data, tag = self.get(key)
        return (json.loads(data) if data is not None else None), tag
