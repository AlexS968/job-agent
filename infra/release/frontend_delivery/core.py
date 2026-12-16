"""Bounded candidate validation and conditional delivery, without executing candidate code."""
import hashlib
from importlib import import_module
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


class CompatibilityRejected(DeliveryError):
    """Confirmed absent, invalid or changed compatibility evidence."""


def require_compatibility(condition, category):
    if not condition:
        raise CompatibilityRejected(category)


class WriteRejected(DeliveryError):
    """The conditional request was rejected and did not write."""


class WriteUnknown(DeliveryError):
    """The store cannot confirm whether a request wrote."""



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


def served_assets(candidate, content, script, css):
    version = candidate['id']
    html = content['dist/index.html'].replace(('./' + script).encode(), ('/app.js?v=' + version).encode())
    html = html.replace(('./' + css).encode(), ('/style.css?v=' + version).encode())
    served = {'index.html': html, 'app.js': content['dist/' + script], 'style.css': content['dist/' + css]}
    for value in served.values():
        require(len(value) <= _StaticModule.MAX_ASSET_BYTES, 'STATIC_ASSET_TOO_LARGE')
    return served


class Delivery:
    def __init__(self, store, policy, compatibility, controller_sha=None, *, mode_reader=None):
        self.mode_reader = mode_reader
        require(controller_sha is None or re.fullmatch('[a-f0-9]{40}', controller_sha), 'CONTROLLER_SHA_INVALID')
        self.store, self.policy, self.compatibility = store, policy, compatibility
        self.controller_sha = controller_sha

    def _binding(self, action):
        require(self.controller_sha or self.policy['environment'] == 'rehearsal', 'CONTROLLER_BINDING_REQUIRED')
        return {'controller_sha': self.controller_sha, 'action': action} if self.controller_sha else {}

    def _promotion_plan(self, state):
        return {key: state[key] for key in ('candidate', 'policy', 'environment', 'context',
                                             'attempt', 'compatibility', 'served_hashes', 'artifact', 'binding')}

    def _check_promotion(self, state, approval, match_controller=True):
        if not self._binding('promote'):
            return
        binding = state.get('binding') or {}
        controller = binding.get('controller_sha', '')
        require(binding.get('action') == 'promote' and re.fullmatch('[a-f0-9]{40}', controller)
                and (not match_controller or controller == self.controller_sha), 'PROMOTION_BINDING_MISMATCH')
        require(state.get('artifact') and approval == state.get('approval')
                and approval == digest(encoded(self._promotion_plan(state))), 'PROMOTION_BINDING_MISMATCH')

    def context(self, *, rollback=False):
        serving = self.mode_reader() if self.mode_reader else None
        if self.mode_reader and not rollback:
            require(serving.get('mode') == 'remote', 'REMOTE_MODE_REQUIRED')
        backend, backend_tag = self.store.json('backend.json')
        pointer, pointer_tag = self.store.json('pointer.json')
        require(backend and pointer, 'BASELINE_MISSING')
        context = {'backend': backend, 'backend_tag': backend_tag, 'pointer': pointer, 'pointer_tag': pointer_tag}
        if self.mode_reader:
            context['serving'] = serving
        return context

    def check_serving(self, context):
        if self.mode_reader:
            require(self.mode_reader() == context.get('serving'), 'SERVING_MODE_CHANGED')

    def publish_assets(self, pointer):
        staged = {}
        for name, expected in pointer['hashes'].items():
            suffix = pointer['version'] + '/' + name
            data, _ = self.store.get('candidates/assets/' + suffix)
            require(data is not None and digest(data) == expected, 'STAGED_ASSET_MISMATCH')
            staged[suffix] = data
        for suffix, data in staged.items():
            self.store.immutable('versions/' + suffix, data)

    def verify_assets(self, pointer):
        for name, expected in pointer['hashes'].items():
            data, _ = self.store.get('versions/' + pointer['version'] + '/' + name)
            require(data is not None and digest(data) == expected, 'PUBLISHED_ASSET_MISMATCH')

    def allowed(self, candidate, context, archive=None):
        if self.policy['environment'] == 'rehearsal':
            return
        from .compatibility import admit

        admit(self.policy, candidate['id'], context['backend'], archive)

    def verify_evidence(self, candidate, context, archive, hashes):
        if self.policy['environment'] == 'production':
            require_compatibility(archive, 'PRODUCTION_COMPATIBILITY_MISSING')
            receipt = self.compatibility(candidate['id'], archive, context['backend'], context['backend_tag'], hashes)
            require_compatibility(receipt.get('scope') == 'connected-api' and receipt.get('passed') is True,
                    'PRODUCTION_COMPATIBILITY_MISSING')
            return receipt
        receipt = self.compatibility(candidate, context['backend'])
        require(receipt.get('passed') is True and receipt.get('candidate') == candidate['id']
                and receipt.get('backend') == context['backend'], 'COMPATIBILITY_FAILED')
        return receipt

    def recheck_evidence(self, state, context):
        if self.policy['environment'] == 'production':
            receipt = self.verify_evidence(state['candidate'], context,
                                           (state.get('artifact') or {}).get('archive_sha256'), state['served_hashes'])
            require_compatibility(receipt == state['compatibility'], 'PRODUCTION_COMPATIBILITY_CHANGED')

    def admit_state(self, state):
        require(state['environment'] == self.policy['environment']
                and state['policy'] == digest(encoded(self.policy)), 'POLICY_CHANGED')
        self.allowed(state['candidate'], state['context'], (state.get('artifact') or {}).get('archive_sha256'))

    def discover(self, data, run, retry=False, expected_attempt=None):
        candidate, content, script, css = validate_archive(data, run)
        key = 'candidates/' + candidate['id'] + '.json'
        previous, tag = self.store.json(key)
        if previous is not None:
            require(previous['environment'] == self.policy['environment'], 'ENVIRONMENT_MISMATCH')
        if previous is not None and not retry:
            return previous, False
        if expected_attempt is not None and (not previous or previous['attempt'] != expected_attempt):
            return previous, False
        require(not previous or previous['phase'] not in ('switching', 'switched', 'complete', 'rolling_back'), 'RECONCILE_BEFORE_RETRY')
        if previous and previous['phase'] in ('switch_rejected', 'restored'):
            owner = (previous.get('rollback') or {}).get('lock', previous.get('lock'))
            lock, _ = self.store.json('active.json')
            require(not owner or (lock or {}).get('release') != owner, 'RECONCILE_BEFORE_RETRY')
        context = self.context()
        self.allowed(candidate, context, run['archive_sha256'])
        binding = self._binding('promote')
        state = {'candidate': candidate, 'environment': self.policy['environment'], 'policy': digest(encoded(self.policy)),
                 'context': context, 'attempt': 1 + (previous['attempt'] if previous else 0),
                 'phase': 'preparing', 'previous_attempt': previous}
        tag = self.store.put(key, encoded(state), tag=tag, create=previous is None)
        try:
            served = served_assets(candidate, content, script, css)
            hashes = {name: digest(value) for name, value in served.items()}
            receipt = self.verify_evidence(candidate, context, run['archive_sha256'], hashes)
            version = candidate['id']
            for name, value in served.items():
                prefix = 'candidates/assets/' if self.policy['environment'] == 'production' else 'versions/'
                self.store.immutable(prefix + version + '/' + name, value)
            state.update(phase='prepared', compatibility=receipt,
                         served_hashes=hashes)
            if binding:
                state.update(binding=binding, artifact={key: run[key] for key in
                             ('archive_sha256', 'artifact_id', 'run_id', 'run_attempt')})
            state['approval'] = digest(encoded(self._promotion_plan(state) if binding else state))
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
        self._check_promotion(state, approval)
        require(self.context() == state['context'], 'PREPARATION_STALE_RECHECK_AND_APPROVE')
        owner = digest(('frontend:' + approval).encode())[:40]
        production = self.policy['environment'] == 'production'
        if production:
            self.store.acquire(owner, unique=True)
        else:
            self.store.acquire(owner)
        lock_identity = self.store.require_owner(owner)
        try:
            context = self.context()
            require(context == state['context'], 'PREPARATION_STALE_RECHECK_AND_APPROVE')
            self.recheck_evidence(state, context)
        except Exception:
            self._release_before_intent(key, owner, lock_identity[1])
            raise
        state.update(phase='switching', lock=owner, pointer_write_started=False)
        if production:
            require(lock_identity[0].get('acquisition'), 'PROMOTION_LOCK_CONTINUITY_UNKNOWN')
            state['lock_identity'] = {'object': lock_identity[0], 'etag': lock_identity[1]}
        try:
            tag = self.store.put(key, encoded(state), tag=tag)
        except WriteRejected:
            self._release_before_intent(key, owner, lock_identity[1])
            raise
        return self._finish_promotion(key, state, tag, context, verify)

    def _release_before_intent(self, key, owner, tag=None):
        observed, _ = self.store.json(key)
        if not observed or owner not in (observed.get('lock'), (observed.get('rollback') or {}).get('lock')):
            self.store.release_if_owned(owner, expected_tag=tag)

    def _finish_promotion(self, key, state, tag, context, verify):
        self._check_backend(state, context)
        self.check_serving(state['context'])
        owner = state['lock']
        expected_lock = state.get('lock_identity')
        lock, lock_tag = self.store.require_owner(owner)
        if expected_lock is not None:
            require(expected_lock == {'object': lock, 'etag': lock_tag}, 'PROMOTION_LOCK_REPLACED')
        elif self.policy['environment'] == 'production':
            raise DeliveryError('PROMOTION_LOCK_CONTINUITY_UNKNOWN')
        pointer = {'version': state['candidate']['id'], 'hashes': state['served_hashes']}
        pointer_tag = context['pointer_tag']
        if state['phase'] == 'switching' and context == state['context']:
            try:
                self.recheck_evidence(state, context)
                self.check_serving(state['context'])
                if self.policy['environment'] == 'production':
                    self.publish_assets(pointer)
                    self.verify_assets(pointer)
            except CompatibilityRejected:
                self._reject_before_pointer_write(key, state, tag)
                raise
            if state.get('pointer_write_started') is False:
                # The CAS arbitrates between a safe rejection and permission to issue the pointer write.
                state = {**state, 'pointer_write_started': True}
                tag = self.store.put(key, encoded(state), tag=tag)
            require(self.store.require_owner(owner) == (lock, lock_tag), 'PROMOTION_LOCK_REPLACED')
            try:
                self.check_serving(state['context'])
                pointer_tag = self.store.put('pointer.json', encoded(pointer), tag=pointer_tag)
            except WriteRejected:
                current, _ = self.store.json(key)
                observed, _ = self.store.json('pointer.json')
                # A concurrent recovery can have completed the same switch.
                if current != state or observed == pointer:
                    raise
                state['phase'] = 'switch_rejected'
                self.store.put(key, encoded(state), tag=tag)
                self.store.release_if_owned(owner, expected_tag=lock_tag)
                raise
        else:
            require(context['pointer'] == pointer
                    and (state['phase'] == 'switching' or pointer_tag == state['promoted_pointer_tag']),
                    'SWITCH_OUTCOME_REQUIRES_REVIEW')
            if self.policy['environment'] == 'production' and state['phase'] == 'switching':
                require(state.get('pointer_write_started') is True, 'SWITCH_OUTCOME_REQUIRES_REVIEW')
        if state['phase'] == 'switching':
            state.update(phase='switched', promoted_pointer_tag=pointer_tag)
            tag = self.store.put(key, encoded(state), tag=tag)
        verify(pointer)
        require(self.store.json('pointer.json') == (pointer, pointer_tag)
                and self.store.require_owner(owner) == (lock, lock_tag), 'SWITCH_OUTCOME_REQUIRES_REVIEW')
        self.check_serving(state['context'])
        state['phase'] = 'complete'
        self.store.put(key, encoded(state), tag=tag)
        self.store.release_if_owned(owner, expected_tag=lock_tag)
        return state

    def _reject_before_pointer_write(self, key, state, tag):
        if state.get('pointer_write_started') is not False:
            return
        owner = state['lock']
        lock, lock_tag = self.store.json('active.json')
        if (lock or {}).get('release') != owner or not lock_tag:
            return
        if self.policy['environment'] == 'production' and state.get('lock_identity') != {'object': lock, 'etag': lock_tag}:
            return
        context = state['context']
        if self.store.json('pointer.json') != (context['pointer'], context['pointer_tag']):
            return
        rejected = {**state, 'phase': 'switch_rejected', 'rejection_reason': 'COMPATIBILITY_UNAVAILABLE'}
        try:
            self.store.put(key, encoded(rejected), tag=tag)
        except (WriteRejected, WriteUnknown):
            # A concurrent reconciler can have claimed the pointer write, or this rejection committed.
            if self.store.json(key)[0] != rejected:
                return
        self.store.release_if_owned(owner, expected_tag=lock_tag)

    def _check_backend(self, state, context):
        require(all(context[field] == state['context'][field] for field in ('backend', 'backend_tag')),
                'BACKEND_CHANGED')

    def reconcile(self, candidate_id, verify, approval=None):
        key = 'candidates/' + candidate_id + '.json'
        state, tag = self.store.json(key)
        require(state and state['phase'] in ('switching', 'switched', 'complete', 'switch_rejected'),
                'NOT_RECONCILABLE')
        self.admit_state(state)
        self._check_promotion(state, approval)
        if state['phase'] in ('complete', 'switch_rejected'):
            lock = state.get('lock_identity')
            if lock or self.policy['environment'] != 'production':
                self.store.release_if_owned(state['lock'], expected_tag=lock['etag'] if lock else None)
            return state
        return self._finish_promotion(key, state, tag, self.context(), verify)

    def cancel(self, candidate_id):
        key = 'candidates/' + candidate_id + '.json'
        state, tag = self.store.json(key)
        require(state and state['phase'] in ('preparing', 'prepared', 'preparation_failed'), 'CANNOT_CANCEL_SWITCH')
        state['phase'] = 'cancelled'
        self.store.put(key, encoded(state), tag=tag)

    def _embedded_lock(self, state, context):
        serving = context.get('serving', {})
        original = state['context'].get('serving', {})
        owner = digest(('frontend:' + state['approval']).encode())[:40]
        require(self.mode_reader and serving.get('mode') == 'embedded' and serving.get('revision')
                and re.fullmatch('[a-f0-9]{64}', serving.get('receipt', ''))
                and original.get('mode') == 'remote' and serving.get('package')
                and serving['package'] == original.get('package') and state.get('lock') == owner
                and state.get('pointer_write_started') is True, 'EMBEDDED_RECOVERY_UNCONFIRMED')
        lock, etag = self.store.require_owner(owner)
        identity = {'object': lock, 'etag': etag}
        require(lock.get('acquisition') and state.get('lock_identity') == identity, 'PROMOTION_LOCK_REPLACED')
        return identity

    def _rollback_plan(self, candidate_id, state, context):
        self._check_backend(state, context)
        require(context['pointer'] == {'version': candidate_id, 'hashes': state['served_hashes']}
                and context['pointer_tag'] == state.get('promoted_pointer_tag', context['pointer_tag']),
                'ROLLBACK_STALE')
        self._check_promotion(state, state['approval'], match_controller=False)
        target = state['context']['pointer']
        require(target['version'] != candidate_id, 'ROLLBACK_TARGET_INVALID')
        plan = {'action': 'rollback', 'candidate': candidate_id, 'promotion': state['approval'],
                'context': context, 'target': target, **self._binding('rollback')}
        if context.get('serving', {}).get('mode') == 'embedded':
            require(state['phase'] in ('switching', 'switched') and candidate_id == state['candidate']['id'],
                    'EMBEDDED_ROLLBACK_NOT_PENDING')
            plan['retained_lock'] = self._embedded_lock(state, context)
            self.verify_assets(target)
        return plan

    def rollback_request(self, candidate_id):
        state, _ = self.store.json('candidates/' + candidate_id + '.json')
        require(state and state['phase'] in ('switching', 'switched', 'complete'), 'ROLLBACK_NOT_READY')
        self.admit_state(state)
        return digest(encoded(self._rollback_plan(candidate_id, state, self.context(rollback=True))))

    def rollback(self, candidate_id, approval, verify):
        key = 'candidates/' + candidate_id + '.json'
        state, tag = self.store.json(key)
        require(state and state['phase'] in ('switching', 'switched', 'complete'), 'ROLLBACK_APPROVAL_MISMATCH')
        self.admit_state(state)
        plan = self._rollback_plan(candidate_id, state, self.context(rollback=True))
        require(digest(encoded(plan)) == approval, 'ROLLBACK_APPROVAL_MISMATCH')
        retained = state['phase'] != 'complete'
        owner = state['lock'] if retained else digest(('rollback:' + approval).encode())[:40]
        if retained:
            lock, tag_at_read = self.store.require_owner(owner)
            if state.get('lock_identity'):
                require(state['lock_identity'] == {'object': lock, 'etag': tag_at_read}, 'PROMOTION_LOCK_REPLACED')
        else:
            self.store.acquire(owner)
        try:
            context = self.context(rollback=True)
            require(context == plan['context'], 'ROLLBACK_STALE')
        except Exception:
            if not retained:
                self._release_before_intent(key, owner)
            raise
        state.update(phase='rolling_back', rollback={'plan': plan, 'approval': approval, 'lock': owner})
        try:
            tag = self.store.put(key, encoded(state), tag=tag)
        except WriteRejected:
            if not retained:
                self._release_before_intent(key, owner)
            raise
        return self._finish_rollback(key, state, tag, context, verify)

    def reconcile_rollback(self, candidate_id, verify, approval=None):
        key = 'candidates/' + candidate_id + '.json'
        state, tag = self.store.json(key)
        require(state and state['phase'] in ('rolling_back', 'restored'), 'ROLLBACK_NOT_RECONCILABLE')
        self.admit_state(state)
        require(state.get('rollback'), 'ROLLBACK_NOT_RECONCILABLE')
        binding = self._binding('rollback')
        if binding:
            intent = state['rollback']
            plan = intent['plan']
            require(all(plan.get(key) == value for key, value in binding.items())
                    and approval == intent['approval'] == digest(encoded(plan)), 'ROLLBACK_BINDING_MISMATCH')
        if state['phase'] == 'restored':
            owner = state['rollback']['lock']
            acquisition = state.get('lock_identity') if owner == state.get('lock') else None
            if 'retained_lock' in state['rollback']['plan']:
                current, _ = self.store.json('active.json')
                if current is None:
                    return state
                context = self.context(rollback=True)
                self._verify_embedded_restore(state, context)
                require(context['pointer_tag'] == state['restored_pointer_tag'], 'ROLLBACK_STALE')
            self.store.release_if_owned(owner, expected_tag=acquisition['etag'] if acquisition else None)
            return state
        return self._finish_rollback(key, state, tag, self.context(rollback=True), verify)

    def _verify_embedded_restore(self, state, context):
        intent = state['rollback']
        plan = intent['plan']
        self._check_backend(state, context)
        self._check_promotion(state, state['approval'], match_controller=False)
        require(plan['candidate'] == state['candidate']['id'] and plan['promotion'] == state['approval']
                and plan['target'] == state['context']['pointer'] and intent['lock'] == state['lock']
                and context['backend'] == plan['context']['backend']
                and context['backend_tag'] == plan['context']['backend_tag']
                and plan['retained_lock'] == self._embedded_lock(state, plan['context'])
                and context['serving'] == plan['context']['serving']
                and context['pointer'] == plan['target'], 'ROLLBACK_STALE')
        self.verify_assets(plan['target'])

    def _finish_rollback(self, key, state, tag, context, verify):
        intent = state['rollback']
        plan, owner = intent['plan'], intent['lock']
        require(digest(encoded(plan)) == intent['approval'] and plan['candidate'] == state['candidate']['id']
                and plan['promotion'] == state['approval'] and plan['target'] == state['context']['pointer']
                and key == 'candidates/' + plan['candidate'] + '.json', 'ROLLBACK_INTENT_INVALID')
        self._check_backend(state, context)
        lock, lock_tag = self.store.require_owner(owner)
        if owner == state.get('lock') and state.get('lock_identity'):
            require(state['lock_identity'] == {'object': lock, 'etag': lock_tag}, 'PROMOTION_LOCK_REPLACED')
        target = plan['target']
        if context == plan['context']:
            if self.mode_reader:
                self.verify_assets(target)
            self.check_serving(plan['context'])
            if 'retained_lock' in plan:
                self._check_promotion(state, state['approval'], match_controller=False)
                require(plan['retained_lock'] == self._embedded_lock(state, context)
                        and owner == state['lock'], 'PROMOTION_LOCK_REPLACED')
            pointer_tag = self.store.put('pointer.json', encoded(target), tag=context['pointer_tag'])
        else:
            require(context['pointer'] == target, 'ROLLBACK_STALE')
            pointer_tag = context['pointer_tag']
        if 'retained_lock' in plan:
            self._verify_embedded_restore(state, self.context(rollback=True))
        else:
            verify(target)
        require(self.store.require_owner(owner) == (lock, lock_tag), 'ROLLBACK_LOCK_CHANGED')
        require(self.store.json('pointer.json') == (target, pointer_tag), 'ROLLBACK_STALE')
        self.check_serving(plan['context'])
        state.update(phase='restored', restored_pointer_tag=pointer_tag)
        self.store.put(key, encoded(state), tag=tag)
        self.store.release_if_owned(owner, expected_tag=lock_tag)
        return state


# Use the exact reader shipped with the page Lambda. Keep the delivery error API.
_StaticModule = import_module('infra.page.lambda.frontend_static')


class StaticReader(_StaticModule.StaticReader):
    def read(self, route, version=None):
        try:
            return super().read(route, version)
        except _StaticModule.StaticError as error:
            raise DeliveryError(str(error)) from error
