"""One-time operations. Invoke only from the protected bootstrap job."""
import argparse
import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile

from .attestation_intake import DeploymentReader, deployment_snapshot
from .compatibility import CompatibilityVerifier, settings, verify_deployment
from .core import digest, encoded, require, served_assets, validate_archive
from .github_intake import GitHub, snapshot
from .mode_control import FUNCTION, config_identity, configuration, remote_identity
from .store import S3Store

DEPLOYED = '6c89251038cbd31297f3228f1a64d8b5b419ea11'
FEEDBACK = 'job-agent-p5a-vacancy-feedback'


def candidate(directory, pins):
    github = GitHub()
    detail = snapshot(github, int(pins['run_id']), int(pins['artifact_id']),
                      pins['revision'], pins['archive_sha256'])
    raw = github.download(detail['artifact']['id'], directory / 'original.zip')
    require(len(raw) == detail['artifact']['size_in_bytes'], 'ARTIFACT_SIZE_MISMATCH')
    proof = detail['proof']
    files = validate_archive(raw, proof)
    (directory / 'run.json').write_bytes(encoded(proof))
    return files[0]['id'], served_assets(*files)


def observe(store, page):
    """Prove the completed, current deployment before extending its journal."""
    journal, tag = store.journal(DEPLOYED)
    manifest, _ = store.json(f'runs/{DEPLOYED}/manifest.json')
    latest, _ = store.json('last.json')
    require(latest['revision'] == manifest['revision'] == journal['revision'] == DEPLOYED
            and journal['phase'] == 'complete' and journal['acl_verified'] is True
            and journal['operations']['apply']['status'] == 'done'
            and journal['approval']['revision'] == DEPLOYED
            and journal['approval']['manifest_sha256'] == digest(encoded(manifest))
            and latest['artifacts'] == manifest['artifacts'], 'BOOTSTRAP_DEPLOYMENT_MISMATCH')
    primary = configuration(page)
    feedback = page.get_function_configuration(FunctionName=FEEDBACK)
    expected = base64.b64encode(bytes.fromhex(manifest['artifacts']['page']['sha256'])).decode()
    require(config_identity(primary)['mode'] == 'embedded' and feedback['FunctionName'] == FEEDBACK
            and feedback['State'] == 'Active' and feedback['LastUpdateStatus'] == 'Successful'
            and primary['CodeSha256'] == feedback['CodeSha256'] == expected, 'BOOTSTRAP_PAGE_MISMATCH')
    return journal, tag, manifest


def initialize(store, page, check_lock):
    journal, tag, manifest = observe(store, page)
    operations = journal['operations']
    op = operations.get('frontend_backend_receipt')
    if op and op.get('status') == 'done':
        verify_deployment(*store.json('frontend/backend.json'), journal)
        return
    original = {**journal, 'operations': {k: v for k, v in operations.items() if k != 'frontend_backend_receipt'}}
    verification = {'status': 'verified_and_restored', 'revision': DEPLOYED, 'ci_run': manifest['ci_run'],
                    'manifest_sha256': journal['approval']['manifest_sha256']}
    receipt = {'revision': DEPLOYED, 'apiContract': 'job-agent-page-api-v1', 'verification': {
        'key': f'release/runs/{DEPLOYED}/journal.json',
        'record': '/operations/frontend_backend_receipt/verification', 'sha256': digest(encoded(verification))}}
    intent = {'status': 'intent', 'prior_etag': None, 'receipt': receipt, 'verification': verification,
              'completed_journal_sha256': digest(encoded(original))}
    if op is None:
        require(store.get('frontend/backend.json') == (None, None), 'BACKEND_RECEIPT_ALREADY_EXISTS')
        check_lock()
        operations['frontend_backend_receipt'] = intent
        tag = store.record(DEPLOYED, journal, tag)
    else:
        require(op == intent, 'BOOTSTRAP_INTENT_CHANGED')
    check_lock()
    if store.get('frontend/backend.json') == (None, None):
        store.put('frontend/backend.json', encoded(receipt), create=True)
    observed, etag = store.json('frontend/backend.json')
    require(observed == receipt and etag, 'BACKEND_RECEIPT_CHANGED')
    check_lock()
    operations['frontend_backend_receipt'] = dict(intent, status='done', result={'etag': etag})
    store.record(DEPLOYED, journal, tag)
    verify_deployment(*store.json('frontend/backend.json'), store.journal(DEPLOYED)[0])


def bootstrap_pointer(store, page, policy, verifier, version, assets, archive, owner, deployment):
    """Only the retained acquisition may reconcile its immutable first-pointer intent."""
    before = config_identity(configuration(page))
    require(before['mode'] == 'embedded', 'BOOTSTRAP_REQUIRES_EMBEDDED')
    receipt, tag, journal = deployment()
    hashes = {name: digest(raw) for name, raw in assets.items()}
    pointer = {'version': version, 'hashes': hashes}
    proof = verifier(version, archive, receipt, tag, hashes)
    require(proof['pair']['journal_sha256'] == digest(encoded(journal)), 'BOOTSTRAP_JOURNAL_CHANGED')
    intent_key = 'bootstrap/' + owner + '.json'
    existing = store.pointer_exists()
    if not existing:
        store.acquire(owner, unique=True)
    lock, lock_tag = store.require_owner(owner)
    require(lock.get('acquisition'), 'BOOTSTRAP_LOCK_UNCONFIRMED')
    intent = {'lock': lock, 'lock_tag': lock_tag, 'page': before, 'pointer': pointer,
              'backend': receipt, 'backend_tag': tag, 'archive': archive,
              'policy': digest(encoded(policy)), 'proof': digest(encoded(proof))}

    def check_lock():
        require(store.require_owner(owner) == (lock, lock_tag), 'BOOTSTRAP_LOCK_CHANGED')

    def check_inputs():
        check_lock()
        require(config_identity(configuration(page)) == before and deployment() == (receipt, tag, journal)
                and verifier(version, archive, receipt, tag, hashes) == proof, 'BOOTSTRAP_EVIDENCE_CHANGED')

    if existing:
        require(store.json(intent_key)[0] == intent, 'BOOTSTRAP_INTENT_CHANGED')
        observed, expected = store.json('pointer.json')
        require(observed == pointer and expected, 'BOOTSTRAP_POINTER_CHANGED')
    else:
        check_inputs()
        store.immutable(intent_key, encoded(intent))
        for name, raw in assets.items():
            check_lock()
            store.immutable(f'versions/{version}/{name}', raw)
        check_inputs()
        expected = store.put('pointer.json', encoded(pointer), create=True)
    current = remote_identity(store, policy, verifier)
    require(current['pointer_tag'] == expected and current['pointer'] == pointer, 'BOOTSTRAP_READBACK_FAILED')
    check_inputs()
    require(store.json('pointer.json') == (pointer, expected), 'BOOTSTRAP_POINTER_CHANGED')
    check_lock()
    store.release_if_owned(owner, expected_tag=lock_tag)
    require(store.json('active.json') == (None, None), 'BOOTSTRAP_RELEASE_UNCONFIRMED')


def main():
    import boto3
    from botocore.config import Config
    from ..store import Store

    class InitialStore(Store):
        def get(self, name):
            if name == 'frontend/backend.json':
                listing = self.client.list_objects_v2(Bucket=self.bucket, Prefix=self.prefix + name, MaxKeys=1)
                if listing['KeyCount'] == 0 and not listing['IsTruncated']:
                    return None, None
            return super().get(name)

    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['initialize', 'pointer'])
    args = parser.parse_args()
    controller = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    require(os.environ['GITHUB_REPOSITORY_ID'] == '1414298987'
            and os.environ['GITHUB_WORKFLOW_REF'] ==
            'AlexS968/job-agent/.github/workflows/frontend-bootstrap.yml@refs/heads/main'
            and os.environ['GITHUB_SHA'] == controller == os.environ['GITHUB_WORKFLOW_SHA']
            and os.environ['GITHUB_REF'] == 'refs/heads/main'
            and os.environ['GITHUB_EVENT_NAME'] == 'workflow_dispatch', 'UNTRUSTED_BOOTSTRAP')
    config = Config(region_name='us-east-1', retries={'total_max_attempts': 1})
    bucket = os.environ['RELEASE_BUCKET']
    client = boto3.client('s3', config=config)
    page = boto3.client('lambda', config=config)
    store = S3Store(client, bucket)
    pins = json.loads(os.environ['PINS'])
    if args.action == 'initialize':
        require(pins == {'revision': DEPLOYED}, 'INITIALIZATION_PIN_INVALID')
        observe(InitialStore(client, bucket), page)
    if args.action == 'pointer':
        with tempfile.TemporaryDirectory() as folder:
            version, assets = candidate(Path(folder), pins)
        policy = json.loads(Path(__file__).with_name('production-policy.json').read_text())
        verifier = CompatibilityVerifier(store, os.environ['FRONTEND_COMPATIBILITY_PUBLIC_KEY'],
                                         policy, settings(os.environ)[1])
        reader = DeploymentReader(client, bucket)
        owner = digest(encoded(['bootstrap', controller, args.action, os.environ['GITHUB_RUN_ID'], pins]))[:40]
        bootstrap_pointer(store, page, policy, verifier, version, assets, pins['archive_sha256'], owner,
                          lambda: deployment_snapshot(reader))
        return
    owner = digest(encoded(['bootstrap', controller, args.action, os.environ['GITHUB_RUN_ID']]))[:40]
    tag = store.acquire(owner, unique=True)
    if not tag:
        # Explicit rerun of the same protected GitHub run can resume an interrupted intent.
        _, tag = store.require_owner(owner)
    require(tag, 'BOOTSTRAP_LOCK_UNCONFIRMED')

    def check_lock():
        require(store.require_owner(owner)[1] == tag, 'BOOTSTRAP_LOCK_CHANGED')

    # An interrupted initialization retains its lock for explicit reconciliation.
    initialize(InitialStore(client, bucket), page, check_lock)
    check_lock()
    store.release_if_owned(owner, expected_tag=tag)
    require(store.json('active.json') == (None, None), 'BOOTSTRAP_RELEASE_UNCONFIRMED')


if __name__ == '__main__':
    main()
