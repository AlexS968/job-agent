"""Read-only static serving shared by the page package and delivery verifier."""
import hashlib
import json
import re
from xml.etree import ElementTree

MAX_ASSET_BYTES = 2_000_000
ICON = 'favicon.svg'
ICON_LIMIT = 4096
POINTER_LIMIT = 4096
ICON_LINK = '<link rel="icon" type="image/svg+xml" sizes="any" href="/?asset=favicon&amp;v={}">'
POINTER_KEY = 'pointer.json'
ICON_CSP = "default-src 'none'; sandbox"
MIME = {'index.html': 'text/html; charset=utf-8', 'app.js': 'text/javascript; charset=utf-8',
        'style.css': 'text/css; charset=utf-8', ICON: 'image/svg+xml'}
LEGACY = set(MIME) - {ICON}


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
            and set(pointer['hashes']) in (LEGACY, set(MIME))
            and all(valid_version(value) for value in pointer['hashes'].values()), 'STATIC_POINTER_INVALID')
    return pointer


def validate_icon(raw):
    # Only passive geometry. No declarations, entities, scripts, styles or references.
    invalid = 'STATIC_ICON_INVALID'
    require(0 < len(raw) <= ICON_LIMIT and raw.isascii() and raw.startswith(b'<svg ')
            and not any(token in raw for token in (b'<!', b'<?', b'&', b'\0')), invalid)
    try:
        svg = ElementTree.fromstring(raw)
    except ElementTree.ParseError:
        raise StaticError(invalid) from None
    ns = '{http://www.w3.org/2000/svg}'
    require(svg.tag == ns + 'svg' and 0 < len(svg) <= 32 and not svg.text, invalid)
    require(set(svg.attrib) <= {'viewBox', 'width', 'height'} and svg.get('viewBox') == '0 0 64 64', invalid)
    for node in svg:
        require(node.tag in {ns + tag for tag in ('rect', 'circle', 'line', 'path')}
                and not (len(node) or node.text or node.tail), invalid)
        require(set(node.attrib) <= {'x', 'y', 'width', 'height', 'cx', 'cy', 'r', 'fill', 'stroke',
                                     'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'd',
                                     'x1', 'x2', 'y1', 'y2'}, invalid)
    for node in svg.iter():
        for value in node.attrib.values():
            require(re.fullmatch(r'#(?:[a-fA-F0-9]{3}){1,2}|none|round|[0-9MmLlHhVvZz., +\-]+', value), invalid)


def validate_declaration(html, version, expected):
    if not expected:
        require(b'asset=favicon' not in html and b'rel="icon"' not in html, 'STATIC_ICON_MISMATCH')
        return
    declaration = ICON_LINK.format(version).encode()
    require(html.count(declaration) == html.count(b'rel="icon"') == 1, 'STATIC_ICON_MISMATCH')


class StaticReader:
    def __init__(self, store, csp):
        self.store, self.csp = store, csp

    def pointer(self):
        try:
            pointer, tag = self.store.json(POINTER_KEY)
        except (ValueError, UnicodeError) as error:
            raise StaticError('STATIC_POINTER_INVALID') from error
        require(pointer is not None and tag, 'STATIC_UNAVAILABLE')
        return validate_pointer(pointer), tag

    def read(self, route, version=None):
        require(route in ('/', '/app.js', '/style.css', '/favicon.svg'), 'STATIC_ROUTE_INVALID')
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
        if name == ICON:
            validate_icon(data)
        if pointer:
            require(hashlib.sha256(data).hexdigest() == pointer['hashes'][name], 'STATIC_ASSET_MISMATCH')
            validate_declaration(data, version, ICON in pointer['hashes'])
        return data, {'Content-Type': MIME[name],
                      'Cache-Control': 'no-store' if route == '/' else 'public, max-age=31536000, immutable',
                      'Content-Security-Policy': ICON_CSP if name == ICON else self.csp, 'X-Frontend-Version': version}


def object_limit(key):
    if key == POINTER_KEY:
        return POINTER_LIMIT
    if key.endswith('/' + ICON):
        return ICON_LIMIT
    return MAX_ASSET_BYTES


class StaticS3:
    """Fixed-prefix read transport. Writes and listing are outside the handler."""
    def __init__(self, client, bucket):
        self.client, self.bucket = client, bucket

    def get(self, key):
        require(key == POINTER_KEY or re.fullmatch(r'versions/[a-f0-9]{64}/(index\.html|app\.js|style\.css|favicon\.svg)', key),
                'STATIC_KEY_INVALID')
        try:
            response = self.client.get_object(Bucket=self.bucket, Key='release/frontend/' + key)
        except Exception as error:
            if getattr(error, 'response', {}).get('Error', {}).get('Code') in ('NoSuchKey', '404'):
                return None, None
            raise
        body = response['Body']
        try:
            limit = object_limit(key)
            data = body.read(limit + 1)
            require(len(data) <= limit, 'STATIC_ASSET_TOO_LARGE')
            return data, response['ETag']
        finally:
            body.close()

    def json(self, key):
        data, tag = self.get(key)
        return (json.loads(data) if data is not None else None), tag
