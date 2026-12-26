"""Fetch and verify only public same-origin frontend assets and API boundaries."""
import argparse
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from infra.release.core import digest, encoded, require, ReleaseError

MAX_ASSET_BYTES = 2_000_000
ICON = 'favicon.svg'
ICON_LIMIT = 4096
ICON_CSP = "default-src 'none'; sandbox"
ICON_PATH = '/?asset=favicon&v='
ICON_LINK = '<link rel="icon" type="image/svg+xml" sizes="any" href="{}">'
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "img-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def retry_read(check):
    """Only use for read-only checks; never replay a production mutation."""
    for attempt in range(3):
        try:
            return check()
        except Exception as error:
            if attempt == 2 or (isinstance(error, ReleaseError) and str(error) in (
                    'PUBLIC_API_AUTHORIZATION_FAILED', 'FRONTEND_POINTER_CHANGED', 'SITE_ORIGIN_REQUIRED')):
                raise
            time.sleep(2 ** (attempt + 1))


def read_site(origin, expected=None, *, smoke=False):
    return retry_read(lambda: read_site_once(origin, expected, smoke=smoke))


def favicon_path(html, version):
    path = ICON_PATH + version
    declaration = ICON_LINK.format(path.replace('&', '&amp;')).encode()
    if b'asset=favicon' not in html and b'rel="icon"' not in html:
        return None
    require(html.count(declaration) == html.count(b'rel="icon"') == 1, 'INVALID_ICON_DECLARATION')
    return path


def read_icon(get, path, version):
    raw, headers = get(path)
    require(headers.get('X-Frontend-Version') == version and
            headers.get('Content-Type') == 'image/svg+xml' and
            headers.get('X-Content-Type-Options') == 'nosniff' and
            headers.get('Content-Security-Policy') == ICON_CSP and
            headers.get('Cache-Control') == 'public, max-age=31536000, immutable'
            and len(raw) <= ICON_LIMIT, 'SERVED_ICON_INVALID')
    return raw


def read_site_once(origin, expected=None, *, smoke=False):
    require(re.fullmatch(r'https://[a-zA-Z0-9][a-zA-Z0-9.-]*', origin or ''), 'SITE_ORIGIN_REQUIRED')
    opener = build_opener(NoRedirect())

    def get(path):
        with opener.open(Request(origin + path, method='GET'), timeout=15) as result:
            raw = result.read(MAX_ASSET_BYTES + 1)
            require(result.status == 200 and 0 < len(raw) <= MAX_ASSET_BYTES, 'SERVED_ASSET_UNAVAILABLE')
            return raw, result.headers

    html, headers = get('/')
    version = headers.get('X-Frontend-Version')
    require(re.fullmatch('[a-f0-9]{64}', version or '') and headers.get('Cache-Control') == 'no-store'
            and headers.get('Content-Security-Policy') == CSP, 'SERVED_VERSION_UNVERIFIED')
    assets = {'index.html': html}
    for path in ('/app.js', '/style.css'):
        raw, headers = get(path + '?v=' + version)
        require(headers.get('X-Frontend-Version') == version and
                headers.get('Cache-Control') == 'public, max-age=31536000, immutable',
                'SERVED_VERSION_UNVERIFIED')
        assets[path[1:]] = raw
    icon = favicon_path(html, version)
    if icon:
        assets[ICON] = read_icon(get, icon, version)
    pointer = {'version': version, 'hashes': {k: digest(v) for k, v in assets.items()}}
    require(expected is None or pointer == expected, 'FRONTEND_POINTER_CHANGED')
    latest_html, latest_headers = get('/')
    require(latest_headers.get('X-Frontend-Version') == version and latest_html == html,
            'FRONTEND_POINTER_CHANGED')
    if smoke:
        config, _ = get('/config')
        result = json.loads(config)
        require(isinstance(result, dict) and type(result.get('feedbackEnabled')) is bool, 'PAGE_CONFIG_INVALID')
        for path in ('/vacancies', '/vacancies?view=skills&action=inventory', '/source-report', '/market-analysis'):
            try:
                with opener.open(Request(origin + path, method='GET'), timeout=15):
                    require(False, 'PUBLIC_API_AUTHORIZATION_FAILED')
            except HTTPError as error:
                try:
                    if error.code in (408, 429, 500, 502, 503, 504):
                        raise ReleaseError('PUBLIC_API_TEMPORARILY_UNAVAILABLE') from None
                    require(error.code in (401, 403), 'PUBLIC_API_AUTHORIZATION_FAILED')
                finally:
                    error.close()
    return pointer, assets


def published_revision(html):
    marker = rb'<meta name="job-agent-frontend-revision" content="([a-f0-9]{40})">'
    revisions = re.findall(marker, html)
    require(len(revisions) == 1 and html.count(b'job-agent-frontend-revision') == 1,
            'FRONTEND_REVISION_UNVERIFIED')
    return revisions[0].decode('ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    pointer, assets = read_site(args.origin, smoke=args.smoke)
    revision = published_revision(assets['index.html'])
    args.output.mkdir(parents=True, exist_ok=False)
    for name, value in assets.items():
        (args.output / name).write_bytes(value)
    (args.output / 'pointer.json').write_bytes(encoded(pointer))
    (args.output / 'revision.txt').write_text(revision + '\n', encoding='ascii')


if __name__ == '__main__':
    main()
