"""Backend-owned frontend delivery jobs for the disabled A6 workflow."""
import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.request import HTTPRedirectHandler, build_opener

from .core import MAX_EXPANDED, REPOSITORY, Delivery, DeliveryError, digest, require, served_assets, validate_archive
from .github_intake import GitHub, WORKFLOW_ID, snapshot
from .store import S3Store

BACKEND_REPOSITORY = 'AlexS968/job-agent'
BACKEND_ID = '1414298987'
REF = 'refs/heads/main'
WORKFLOW_PATH = '.github/workflows/frontend-delivery.yml'
WORKFLOW_REF = f'{BACKEND_REPOSITORY}/{WORKFLOW_PATH}@{REF}'


def trusted_job(environ, phase, checkout):
    events = ('schedule', 'workflow_dispatch')
    if phase == 'prepare' and not environ.get('FRONTEND_MANUAL_PINS'):
        events = ('schedule',)
    require(environ.get('GITHUB_REPOSITORY') == BACKEND_REPOSITORY
            and environ.get('GITHUB_REPOSITORY_ID') == BACKEND_ID
            and environ.get('GITHUB_REF') == REF
            and environ.get('GITHUB_WORKFLOW_REF') == WORKFLOW_REF
            and environ.get('GITHUB_EVENT_NAME') in events, 'UNTRUSTED_FRONTEND_WORKFLOW')
    require(re.fullmatch('[a-f0-9]{40}', checkout)
            and checkout == environ.get('GITHUB_WORKFLOW_SHA') == environ.get('GITHUB_SHA'),
            'CONTROLLER_CHECKOUT_MISMATCH')
    return checkout


@dataclass(frozen=True)
class Request:
    action: str
    controller_sha: str
    candidate: str
    artifact_sha256: str
    attempt: int
    approval: str
    target: str

    def validate(self):
        require(isinstance(self.controller_sha, str) and re.fullmatch('[a-f0-9]{40}', self.controller_sha)
                and all(isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value)
                        for value in (self.candidate, self.artifact_sha256, self.approval))
                and type(self.attempt) is int and self.attempt > 0
                and ((self.action in ('promote', 'recover-embedded') and self.target == '')
                     or (self.action == 'rollback' and isinstance(self.target, str)
                         and re.fullmatch('[a-f0-9]{64}', self.target))), 'APPROVAL_REQUEST_INVALID')
        return self


def parse_request(raw):
    try:
        return Request(**json.loads(raw)).validate()
    except (TypeError, ValueError):
        raise DeliveryError('APPROVAL_REQUEST_INVALID') from None


def request_for(delivery, action, state, approval, target=''):
    return Request(action, delivery.controller_sha, state['candidate']['id'],
                   state['artifact']['archive_sha256'], state['attempt'], approval, target).validate()


def prepare_archive(delivery, raw, proof, retry=None):
    if retry is not None:
        candidate, _, _, _ = validate_archive(raw, proof)
        if candidate['id'] != retry['candidate']:
            return None
    state, fresh = delivery.discover(raw, proof, retry=retry is not None,
                                     expected_attempt=retry['attempt'] if retry else None)
    if not fresh:
        return None
    return request_for(delivery, 'promote', state, state['approval'])


def automatic_prepare(client, delivery, directory, retry=None):
    prefix = 'repos/' + REPOSITORY + '/'
    if retry:
        # Owner pins a consumed attempt as well as a specific run/artifact for explicit retries.
        detail = snapshot(client, retry['run_id'], retry['artifact_id'],
                          retry['revision'], retry['archive_sha256'])
        candidates = [detail]
    else:
        response = client.get(prefix + f'actions/workflows/{WORKFLOW_ID}/runs?branch=main&event=push&status=success&per_page=20')
        runs = response['workflow_runs']
        require(isinstance(runs, list), 'GITHUB_COLLECTION_INVALID')
        candidates = (detail for run in runs[:20] for detail in matching_artifacts(client, prefix, run))
    for detail in candidates:
        artifact = detail['artifact']
        raw = client.download(artifact['id'], directory / 'original.zip')
        require(len(raw) == artifact['size_in_bytes'], 'ARTIFACT_SIZE_MISMATCH')
        return prepare_discovered(delivery, raw, detail['proof'], retry)
    return None


def prepare_discovered(delivery, raw, proof, retry=None):
    # The first pointer predates A6 journals. Verify the live pair without asking to promote it to itself.
    files = validate_archive(raw, proof)
    candidate = files[0]
    context = delivery.context()
    if context['pointer']['version'] == candidate['id']:
        hashes = {name: digest(value) for name, value in served_assets(*files).items()}
        delivery.allowed(candidate, context, proof['archive_sha256'])
        delivery.verify_evidence(candidate, context, proof['archive_sha256'], hashes)
        require(hashes == context['pointer']['hashes'], 'LIVE_ASSETS_CHANGED')
        delivery.verify_assets(context['pointer'])
        return None
    return prepare_archive(delivery, raw, proof, retry)


def matching_artifacts(client, prefix, run):
    if run.get('conclusion') != 'success' or run.get('head_branch') != 'main' or run.get('event') != 'push':
        return
    artifacts = client.get(prefix + f"actions/runs/{int(run['id'])}/artifacts?per_page=20")['artifacts']
    require(isinstance(artifacts, list), 'GITHUB_COLLECTION_INVALID')
    expected = f"frontend-candidate-{run['head_sha']}-{run['id']}-{run['run_attempt']}"
    for artifact in artifacts[:20]:
        if artifact.get('name') == expected and not artifact.get('expired'):
            pin = artifact.get('digest', '')
            require(pin.startswith('sha256:'), 'DISCOVERY_DIGEST_MISSING')
            detail = snapshot(client, run['id'], artifact['id'], run['head_sha'], pin[7:])
            require(detail['run']['run_attempt'] == run['run_attempt'], 'RUN_ATTEMPT_CHANGED')
            yield detail


def rollback_description(delivery, candidate):
    require(re.fullmatch('[a-f0-9]{64}', candidate), 'APPROVAL_REQUEST_INVALID')
    approval = delivery.rollback_request(candidate)
    state, _ = delivery.store.json(f'candidates/{candidate}.json')
    return request_for(delivery, 'rollback', state, approval, state['context']['pointer']['version'])


def execute(delivery, request, verify):
    request.validate()
    require(request.controller_sha == delivery.controller_sha, 'CONTROLLER_CHECKOUT_MISMATCH')
    state, _ = delivery.store.json(f'candidates/{request.candidate}.json')
    require(state and state.get('artifact') and state.get('binding'), 'APPROVAL_BINDING_REQUIRED')
    target = state['context']['pointer']['version'] if request.action == 'rollback' else ''
    require(request == request_for(delivery, request.action, state, request.approval, target),
            'APPROVAL_REQUEST_MISMATCH')
    if request.action == 'recover-embedded':
        return delivery.recover_embedded(request.candidate, request.approval)
    if request.action == 'promote':
        if state['phase'] in ('switching', 'switched', 'complete', 'switch_rejected'):
            return delivery.reconcile(request.candidate, verify, approval=request.approval)
        return delivery.promote(request.candidate, request.approval, verify)
    if state['phase'] in ('rolling_back', 'restored'):
        return delivery.reconcile_rollback(request.candidate, verify, approval=request.approval)
    return delivery.rollback(request.candidate, request.approval, verify)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "img-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")


def site_verifier(origin):
    require(origin and re.fullmatch(r'https://[a-zA-Z0-9][a-zA-Z0-9.-]*', origin), 'SITE_ORIGIN_REQUIRED')
    opener = build_opener(NoRedirect())

    def verify(pointer):
        version = pointer['version']
        require(re.fullmatch('[a-f0-9]{64}', version), 'POINTER_VERSION_INVALID')
        for path, name in (('/', 'index.html'), ('/app.js', 'app.js'), ('/style.css', 'style.css')):
            url = origin + path + (f'?v={version}' if path != '/' else '')
            with opener.open(url, timeout=15) as response:
                body = response.read(MAX_EXPANDED + 1)
                require(response.status == 200 and len(body) <= MAX_EXPANDED
                        and response.headers.get('X-Frontend-Version') == version
                        and (path != '/' or (response.headers.get('Cache-Control') == 'no-store'
                             and response.headers.get('Content-Security-Policy') == CSP))
                        and digest(body) == pointer['hashes'][name], 'SERVED_VERSION_UNVERIFIED')

    return verify


def summarize(request, path):
    with open(path, 'a', encoding='utf-8') as out:
        out.write('### Frontend production approval\n\n')
        for key, value in asdict(request).items():
            out.write(f'- **{key}** `{value if value != "" else "none"}`\n')


def serving_identity(page, bucket):
    from .mode_control import BUCKET, MODE, RECEIPT, configuration, config_identity, env

    current = configuration(page)
    identity = config_identity(current)
    variables = env(current)
    if variables.get(MODE) == 'embedded':
        require(BUCKET not in variables and re.fullmatch('[a-f0-9]{64}', variables.get(RECEIPT, '')),
                'EMBEDDED_RECOVERY_UNCONFIRMED')
        return dict(identity, receipt=variables[RECEIPT])
    require(identity['mode'] == 'remote' and variables.get(BUCKET) == bucket
            and variables.get(RECEIPT), 'REMOTE_MODE_REQUIRED')
    return identity


def configured_delivery(controller_sha):
    import boto3
    from botocore.config import Config

    client = boto3.client('s3', region_name='us-east-1', config=Config(
        retries={'total_max_attempts': 1}, connect_timeout=5, read_timeout=60))

    from .compatibility import CompatibilityVerifier, settings

    from .admission_registry import production_policy

    store = S3Store(client, os.environ['RELEASE_BUCKET'])
    policy = production_policy(store)
    verifier = CompatibilityVerifier(store, os.environ.get('FRONTEND_COMPATIBILITY_PUBLIC_KEY'), policy, settings(os.environ)[1])
    page = boto3.client('lambda', region_name='us-east-1')
    from .attestation_intake import BackendGitHub

    def terminated(writer):
        api = BackendGitHub()
        path = 'repos/AlexS968/job-agent/actions/'
        run = api.get(path + f"runs/{writer['run']}/attempts/{writer['attempt']}")
        return (run.get('id') == writer['run'] and run.get('run_attempt') == writer['attempt']
                and run.get('status') == 'completed' and run.get('path') == WORKFLOW_PATH
                and run.get('head_sha') == writer['controller'] and run.get('head_branch') == 'main'
                and str(run.get('repository', {}).get('id')) == BACKEND_ID)

    writer = None
    if all(os.environ.get(key, '').isdecimal() for key in ('GITHUB_RUN_ID', 'GITHUB_RUN_ATTEMPT')):
        writer = dict(run=int(os.environ['GITHUB_RUN_ID']), attempt=int(os.environ['GITHUB_RUN_ATTEMPT']),
                      controller=controller_sha)
    return Delivery(store, policy, verifier, controller_sha, mode_reader=lambda: serving_identity(page, store.bucket),
                    current_policy=lambda: production_policy(store), writer=writer, terminated_writer=terminated)



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=('prepare', 'execute', 'describe-rollback', 'describe-embedded-recovery', 'summarize-rollback'))
    parser.add_argument('--candidate')
    args = parser.parse_args()
    checkout = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    if args.phase == 'describe-embedded-recovery':
        delivery = configured_delivery(checkout)
        candidate = args.candidate or ''
        require(re.fullmatch('[a-f0-9]{64}', candidate), 'APPROVAL_REQUEST_INVALID')
        state, _ = delivery.store.json(f'candidates/{candidate}.json')
        approval = delivery.embedded_recovery_request(candidate)
        print(json.dumps(asdict(request_for(delivery, 'recover-embedded', state, approval)), separators=(',', ':')))
        return
    if args.phase == 'describe-rollback':
        request = rollback_description(configured_delivery(checkout), args.candidate or '')
        print(json.dumps(asdict(request), separators=(',', ':')))
        return
    trusted_job(os.environ, 'execute' if args.phase == 'summarize-rollback' else args.phase, checkout)
    if args.phase == 'summarize-rollback':
        require(os.environ['GITHUB_EVENT_NAME'] == 'workflow_dispatch', 'APPROVAL_ACTION_MISMATCH')
        request = parse_request(os.environ['OPERATION'])
        require(request.action in ('rollback', 'recover-embedded') and request.controller_sha == checkout, 'APPROVAL_REQUEST_MISMATCH')
        summarize(request, os.environ['GITHUB_STEP_SUMMARY'])
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as out:
            out.write('operation=' + json.dumps(asdict(request), separators=(',', ':')) + '\n')
        return
    delivery = configured_delivery(checkout)
    if args.phase == 'execute':
        request = parse_request(os.environ['OPERATION'])
        expected = ('promote',) if os.environ.get('PREPARED_OPERATION') == 'true' or os.environ['GITHUB_EVENT_NAME'] == 'schedule' else ('rollback', 'recover-embedded')
        require(request.action in expected, 'APPROVAL_ACTION_MISMATCH')
        execute(delivery, request, site_verifier(os.environ.get('FRONTEND_SITE_ORIGIN')))
        return
    retry = json.loads(os.environ['FRONTEND_EXPLICIT_RETRY']) if os.environ.get('FRONTEND_EXPLICIT_RETRY') else None
    if retry is not None:
        require(isinstance(retry, dict) and set(retry) == {'candidate', 'attempt', 'run_id', 'artifact_id',
                'revision', 'archive_sha256'} and type(retry['attempt']) is int and retry['attempt'] > 0
                and isinstance(retry['candidate'], str) and re.fullmatch('[a-f0-9]{64}', retry['candidate'])
                and isinstance(retry['revision'], str) and re.fullmatch('[a-f0-9]{40}', retry['revision'])
                and isinstance(retry['archive_sha256'], str) and re.fullmatch('[a-f0-9]{64}', retry['archive_sha256']),
                'RETRY_REQUEST_INVALID')
    with tempfile.TemporaryDirectory() as directory:
        if os.environ['GITHUB_EVENT_NAME'] == 'workflow_dispatch':
            pins = json.loads(os.environ['FRONTEND_MANUAL_PINS'])
            require(set(pins) in ({'run_id', 'artifact_id', 'revision', 'archive_sha256'},
                                  {'run_id', 'artifact_id', 'revision', 'archive_sha256', 'candidate', 'attempt'}),
                    'MANUAL_PINS_INVALID')
            github = GitHub()
            detail = snapshot(github, pins['run_id'], pins['artifact_id'], pins['revision'], pins['archive_sha256'])
            raw = github.download(pins['artifact_id'], Path(directory) / 'original.zip')
            require(len(raw) == detail['artifact']['size_in_bytes'], 'ARTIFACT_SIZE_MISMATCH')
            request = prepare_discovered(delivery, raw, detail['proof'], pins if 'attempt' in pins else None)
        else:
            request = automatic_prepare(GitHub(), delivery, Path(directory), retry)
    if request:
        summarize(request, os.environ['GITHUB_STEP_SUMMARY'])
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as out:
            out.write('operation=' + json.dumps(asdict(request), separators=(',', ':')) + '\n')


if __name__ == '__main__':
    try:
        main()
    except DeliveryError as error:
        raise SystemExit(str(error)) from None
