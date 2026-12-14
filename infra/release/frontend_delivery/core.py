"""Bounded candidate validation and conditional delivery, without executing candidate code."""
import hashlib
from html.parser import HTMLParser
import io
import json
from pathlib import PurePosixPath
import re
import stat
import zipfile

MAX_ARCHIVE = 8_000_000
MAX_EXPANDED = 16_000_000
REPOSITORY = 'AlexS968/job-agent-frontend'
REPOSITORY_ID = '1496282955'
WORKFLOW = '.github/workflows/ci.yml'


class DeliveryError(Exception):
    """Constant, safe failure category."""


def require(condition, category):
    if not condition:
        raise DeliveryError(category)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def strict_json(value):
    def unique(pairs):
        result = {}
        for key, item in pairs:
            require(key not in result, 'DUPLICATE_JSON_KEY')
            result[key] = item
        return result
    return json.loads(value, object_pairs_hook=unique)


class HtmlContract(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts, self.styles, self.mounts = [], [], 0

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        self.mounts += attrs.get('id') == 'root'
        if tag == 'script':
            require(attrs.get('type') == 'module' and attrs.get('src'), 'HTML_SCRIPT_INVALID')
            self.scripts.append(attrs['src'])
        if tag == 'link':
            require(attrs.get('rel') == 'stylesheet', 'HTML_LINK_INVALID')
            self.styles.append(attrs.get('href'))


def validate_run(run):
    require(run.get('repository_id') == REPOSITORY_ID and run.get('repository') == REPOSITORY,
            'RUN_REPOSITORY_INVALID')
    require(run.get('workflow') == WORKFLOW and run.get('branch') == 'main'
            and run.get('event') == 'push' and run.get('conclusion') == 'success', 'RUN_NOT_ELIGIBLE')
    require(re.fullmatch('[a-f0-9]{40}', run.get('revision', '')), 'REVISION_INVALID')
    require(all(re.fullmatch('[1-9][0-9]*', run.get(key, '')) for key in ('run_id', 'run_attempt')),
            'RUN_ID_INVALID')
    require(run.get('frontend_ci') == 'success' and run.get('sonar') == 'success', 'CHECKS_NOT_SUCCESSFUL')


def validate_archive(data, run):
    validate_run(run)
    require(len(data) <= MAX_ARCHIVE, 'ARCHIVE_TOO_LARGE')
    require(run.get('archive_sha256') == digest(data), 'ARCHIVE_DIGEST_MISMATCH')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        require(len(entries) == 6 and len({entry.filename for entry in entries}) == 6, 'ARCHIVE_LAYOUT_INVALID')
        require(sum(entry.file_size for entry in entries) <= MAX_EXPANDED, 'EXPANDED_LIMIT')
        for entry in entries:
            parts = PurePosixPath(entry.filename).parts
            require(parts and not entry.filename.startswith('/') and '\\' not in entry.filename
                    and all(part not in ('.', '..') for part in parts), 'ARCHIVE_PATH_INVALID')
            mode = entry.external_attr >> 16
            require(not entry.is_dir() and not stat.S_ISLNK(mode) and not entry.flag_bits & 1,
                    'ARCHIVE_TYPE_INVALID')
        content = {entry.filename: archive.read(entry) for entry in entries}
    require('candidate.json' in content and 'candidate.sha256' in content, 'METADATA_MISSING')
    require(content['candidate.sha256'].decode().strip() == digest(content['candidate.json']), 'METADATA_DIGEST_MISMATCH')
    candidate = strict_json(content['candidate.json'])
    require(candidate['schema'] == 1 and candidate['staticContract'] == 'job-agent-static-v1', 'CONTRACT_INVALID')
    for key, expected in [('repository', run['repository']), ('repositoryId', run['repository_id']),
                          ('workflow', run['workflow']), ('revision', run['revision']),
                          ('runId', run['run_id']), ('runAttempt', run['run_attempt'])]:
        require(candidate.get(key) == expected, 'PROVENANCE_MISMATCH')
    files = candidate['files']
    require(len(files) == 4 and len({file['path'] for file in files}) == 4, 'FILES_INVALID')
    checksums = ''.join(f"{file['sha256']}  {file['path']}\n" for file in files).encode()
    require(digest(checksums) == candidate['bundleSha256'], 'BUNDLE_DIGEST_MISMATCH')
    require(set(content) == {'candidate.json', 'candidate.sha256'} | {'dist/' + file['path'] for file in files},
            'UNLISTED_FILES')
    for file in files:
        value = content['dist/' + file['path']]
        require(len(value) == file['size'] and digest(value) == file['sha256'], 'FILE_DIGEST_MISMATCH')
    manifest = strict_json(content['dist/.vite/manifest.json'])
    require(set(manifest) == {'index.html'}, 'SPLIT_BUNDLE_UNSUPPORTED')
    entry = manifest['index.html']
    require(entry.get('isEntry') is True and len(entry.get('css', [])) == 1
            and all(not entry.get(key) for key in ('imports', 'dynamicImports', 'assets')), 'SPLIT_BUNDLE_UNSUPPORTED')
    script, css = entry['file'], entry['css'][0]
    require(re.fullmatch(r'assets/[A-Za-z0-9_-]+\.js', script)
            and re.fullmatch(r'assets/[A-Za-z0-9_-]+\.css', css), 'ASSET_NAME_INVALID')
    require({file['path'] for file in files} == {'index.html', '.vite/manifest.json', script, css}, 'FILES_INVALID')
    parser = HtmlContract()
    parser.feed(content['dist/index.html'].decode('utf-8'))
    require(parser.mounts == 1 and parser.scripts == ['./' + script] and parser.styles == ['./' + css], 'HTML_CONTRACT_INVALID')
    candidate['id'] = digest((candidate['revision'] + ':' + candidate['bundleSha256']).encode())
    return candidate, content, script, css


class Delivery:
    def __init__(self, store, policy, compatibility):
        self.store, self.policy, self.compatibility = store, policy, compatibility

    def context(self):
        backend, backend_tag = self.store.json('backend.json')
        pointer, pointer_tag = self.store.json('pointer.json')
        require(backend and pointer, 'BASELINE_MISSING')
        return {'backend': backend, 'backend_tag': backend_tag, 'pointer': pointer, 'pointer_tag': pointer_tag}

    def allowed(self, candidate, context):
        if self.policy['environment'] == 'rehearsal':
            return
        require(self.policy['environment'] == 'production', 'POLICY_INVALID')
        # Only backend-controlled exact pair admission can authorize production.
        pair = {'candidate': candidate['id'], 'backend': context['backend']['revision']}
        require(pair in self.policy['production_pairs'], 'PRODUCTION_PAIR_NOT_APPROVED')

    def admit_state(self, state):
        require(state['environment'] == self.policy['environment']
                and state['policy'] == digest(encoded(self.policy)), 'POLICY_CHANGED')
        self.allowed(state['candidate'], state['context'])

    def discover(self, data, run, retry=False):
        candidate, content, script, css = validate_archive(data, run)
        key = 'candidates/' + candidate['id'] + '.json'
        previous, tag = self.store.json(key)
        if previous is not None:
            require(previous['environment'] == self.policy['environment'], 'ENVIRONMENT_MISMATCH')
        if previous is not None and not retry:
            return previous, False
        require(not previous or previous['phase'] not in ('switching', 'switched', 'complete'), 'RECONCILE_BEFORE_RETRY')
        context = self.context()
        self.allowed(candidate, context)
        state = {'candidate': candidate, 'environment': self.policy['environment'], 'policy': digest(encoded(self.policy)),
                 'context': context, 'attempt': 1 + (previous['attempt'] if previous else 0),
                 'phase': 'preparing', 'previous_attempt': previous}
        tag = self.store.put(key, encoded(state), tag=tag, create=previous is None)
        try:
            receipt = self.compatibility(candidate, context['backend'])
            require(receipt.get('passed') is True and receipt.get('candidate') == candidate['id']
                    and receipt.get('backend') == context['backend'], 'COMPATIBILITY_FAILED')
            if self.policy['environment'] == 'production':
                require(receipt.get('scope') == 'connected-api', 'PRODUCTION_COMPATIBILITY_MISSING')
            version = candidate['id']
            html = content['dist/index.html'].replace(('./' + script).encode(), ('/app.js?v=' + version).encode())
            html = html.replace(('./' + css).encode(), ('/style.css?v=' + version).encode())
            served = {'index.html': html, 'app.js': content['dist/' + script], 'style.css': content['dist/' + css]}
            for name, value in served.items():
                self.store.immutable('versions/' + version + '/' + name, value)
            state.update(phase='prepared', compatibility=receipt,
                         served_hashes={name: digest(value) for name, value in served.items()})
            state['approval'] = digest(encoded(state))
            self.store.put(key, encoded(state), tag=tag)
            return state, True
        except Exception:
            state['phase'] = 'preparation_failed'
            self.store.put(key, encoded(state), tag=tag)
            raise

    def promote(self, candidate_id, approval, verify):
        key = 'candidates/' + candidate_id + '.json'
        state, tag = self.store.json(key)
        require(state and state['phase'] == 'prepared' and state['approval'] == approval, 'APPROVAL_MISMATCH')
        self.admit_state(state)
        require(self.context() == state['context'], 'PREPARATION_STALE_RECHECK_AND_APPROVE')
        owner = digest(('frontend:' + approval).encode())[:40]
        self.store.acquire(owner)
        # A failed pre-mutation recheck can release only this owner's lock.
        try:
            require(self.context() == state['context'], 'PREPARATION_STALE_RECHECK_AND_APPROVE')
        except Exception:
            self.store.release(owner)
            raise
        state.update(phase='switching', lock=owner)
        tag = self.store.put(key, encoded(state), tag=tag)
        pointer = {'version': candidate_id, 'hashes': state['served_hashes']}
        pointer_tag = self.store.put('pointer.json', encoded(pointer), tag=state['context']['pointer_tag'])
        state.update(phase='switched', promoted_pointer_tag=pointer_tag)
        tag = self.store.put(key, encoded(state), tag=tag)
        verify(pointer)
        state['phase'] = 'complete'
        self.store.put(key, encoded(state), tag=tag)
        self.store.release(owner)
        return state

    def reconcile(self, candidate_id, verify):
        key = 'candidates/' + candidate_id + '.json'
        state, tag = self.store.json(key)
        require(state and state['phase'] in ('switching', 'switched', 'complete'), 'NOT_RECONCILABLE')
        self.admit_state(state)
        pointer, pointer_tag = self.store.json('pointer.json')
        require(pointer and pointer['version'] == candidate_id and pointer['hashes'] == state['served_hashes'],
                'SWITCH_OUTCOME_REQUIRES_REVIEW')
        require(self.context()['backend'] == state['context']['backend'], 'BACKEND_CHANGED')
        verify(pointer)
        state.update(phase='complete', promoted_pointer_tag=pointer_tag)
        self.store.put(key, encoded(state), tag=tag)
        self.store.release(state['lock'])
        return state

    def cancel(self, candidate_id):
        key = 'candidates/' + candidate_id + '.json'
        state, tag = self.store.json(key)
        require(state and state['phase'] in ('preparing', 'prepared', 'preparation_failed'), 'CANNOT_CANCEL_SWITCH')
        state['phase'] = 'cancelled'
        self.store.put(key, encoded(state), tag=tag)

    def rollback_request(self, candidate_id):
        state, _ = self.store.json('candidates/' + candidate_id + '.json')
        require(state and state['phase'] == 'complete', 'ROLLBACK_NOT_READY')
        self.admit_state(state)
        return digest(encoded({'action': 'rollback', 'candidate': candidate_id, 'context': self.context(),
                               'target': state['context']['pointer']}))

    def rollback(self, candidate_id, approval, verify):
        require(self.rollback_request(candidate_id) == approval, 'ROLLBACK_APPROVAL_MISMATCH')
        key = 'candidates/' + candidate_id + '.json'
        state, tag = self.store.json(key)
        require(state and state['phase'] == 'complete', 'ROLLBACK_APPROVAL_MISMATCH')
        context = self.context()
        require(context['backend'] == state['context']['backend'] and context['pointer']['version'] == candidate_id
                and context['pointer_tag'] == state['promoted_pointer_tag'], 'ROLLBACK_STALE')
        owner = digest(('rollback:' + approval).encode())[:40]
        self.store.acquire(owner)
        try:
            require(self.context() == context, 'ROLLBACK_STALE')
        except Exception:
            self.store.release(owner)
            raise
        self.store.put('pointer.json', encoded(state['context']['pointer']), tag=context['pointer_tag'])
        verify(state['context']['pointer'])
        state['phase'] = 'restored'
        self.store.put(key, encoded(state), tag=tag)
        self.store.release(owner)


class StaticReader:
    def __init__(self, store, csp):
        self.store, self.csp = store, csp

    def read(self, route, version=None):
        require(route in ('/', '/app.js', '/style.css'), 'STATIC_ROUTE_INVALID')
        if route == '/':
            pointer, _ = self.store.json('pointer.json')
            require(pointer is not None, 'STATIC_UNAVAILABLE')
            version = pointer['version']
        require(isinstance(version, str) and re.fullmatch('[a-f0-9]{64}', version), 'STATIC_VERSION_INVALID')
        name = 'index.html' if route == '/' else route[1:]
        data, _ = self.store.get('versions/' + version + '/' + name)
        require(data is not None, 'STATIC_VERSION_UNAVAILABLE')
        mime = {'index.html': 'text/html; charset=utf-8', 'app.js': 'text/javascript; charset=utf-8',
                'style.css': 'text/css; charset=utf-8'}[name]
        return data, {'Content-Type': mime, 'Cache-Control': 'no-store' if route == '/' else 'public, max-age=31536000, immutable',
                      'Content-Security-Policy': self.csp, 'X-Frontend-Version': version}
