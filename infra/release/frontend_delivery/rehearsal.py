"""Local-only full delivery rehearsal over HTTP; never instantiates an AWS client."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from .core import Delivery, DeliveryError, StaticReader, digest
from .discovery import poll
from .store import LocalStore
from .tests.support import archive, compatible, seed, transport


def run(candidate_directory, output):
    output.mkdir(parents=True, exist_ok=False)
    store = LocalStore(output / 'objects.db')
    seed(store)
    reader = StaticReader(store, "default-src 'self'; script-src 'self'; style-src 'self'")
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            route = urlsplit(self.path)
            try:
                value, headers = reader.read(route.path, parse_qs(route.query).get('v', [None])[0])
                self.send_response(200)
                for name, content in headers.items():
                    self.send_header(name, content)
                self.end_headers()
                self.wfile.write(value)
            except DeliveryError:
                self.send_response(503)
                self.end_headers()

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    steps = []
    def fetch(route):
        with urlopen(base + route, timeout=5) as response:
            return response.read(), dict(response.headers)

    def verify(pointer):
        version = pointer['version']
        for route in ['/', '/app.js', '/style.css']:
            body, headers = fetch(route if route == '/' else route + '?v=' + version)
            assert headers['X-Frontend-Version'] == version
            name = 'index.html' if route == '/' else route[1:]
            assert digest(body) == pointer['hashes'][name]
            assert headers['Content-Security-Policy'] == reader.csp
            if route == '/':
                assert headers['Cache-Control'] == 'no-store'
    try:
        bundle = archive(candidate_directory)
        delivery = Delivery(store, {'environment': 'rehearsal'}, compatible)
        read, download = transport(bundle)
        before, _ = fetch('/')
        first = poll(read, download, delivery, 77)[0]
        assert first['new_approval'] and first['phase'] == 'prepared'
        steps.append('automatic discovery: one preparation/approval identity')
        assert not poll(read, download, delivery, 77)[0]['new_approval']
        steps.append('repeat discovery: no duplicate approval')
        assert fetch('/')[0] == before
        steps.append('before approval: previous site remains served')
        try:
            delivery.promote(first['candidate'], 'not-approved', verify)
            raise AssertionError('missing approval accepted')
        except DeliveryError:
            pass
        steps.append('missing/wrong test approval rejected')
        delivery.promote(first['candidate'], first['approval'], verify)
        after, headers = fetch('/')
        assert after != before and first['candidate'] == headers['X-Frontend-Version']
        assert ('/app.js?v=' + first['candidate']).encode() in after
        steps.append('approved test switch: exact HTML/JS/CSS hashes verified over localhost HTTP')
        old_script, _ = fetch('/app.js?v=' + '0' * 64)
        assert old_script == b'// previous'
        steps.append('open previous-version assets remain available')
        approval = delivery.rollback_request(first['candidate'])
        delivery.rollback(first['candidate'], approval, verify)
        assert fetch('/')[0] == before
        steps.append('separate test rollback approval: exact previous version restored')
        assert store.get('active.json')[0] is None
        result = {'scope': 'local static delivery rehearsal; synthetic GitHub and deployed-backend evidence',
                  'candidate': first['candidate'], 'frontend_revision': bundle[1]['head_sha'], 'steps': steps,
                  'result': 'PASS', 'aws_calls': 0, 'production_changes': 0,
                  'not_proven': ['live GitHub cross-repository access', 'S3 adapter/IAM', 'live API compatibility',
                                 'existing API handler integration/embedded recovery', 'protected-environment enforcement']}
        (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, indent=2))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate-directory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(args.candidate_directory, args.output)
