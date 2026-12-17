"""Exact, owner-approved production admission in the private release store."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from .attestation_intake import DeploymentReader, deployment_snapshot
from .compatibility import CompatibilityVerifier, hex_digest, settings
from .core import digest, encoded, require, strict_json
from .store import S3Store

KEY = 'admission/registry.json'
INITIALIZATION = 'admission/initialization.json'
WORKFLOW_REF = 'AlexS968/job-agent/.github/workflows/frontend-admission.yml@refs/heads/main'
TABLE_LIMIT = 128


def identity(pair):
    return pair['candidate'], pair['backend']


def validate_pair(pair):
    require(isinstance(pair, dict) and set(pair) == {'candidate', 'backend', 'archive_sha256', 'probe_sha'}
            and all(hex_digest(pair[key], length) for key, length in
                    [('candidate', 64), ('backend', 40), ('archive_sha256', 64), ('probe_sha', 40)]),
            'ADMISSION_PAIR_INVALID')


def registry(store):
    data, tag = store.json(KEY)
    if data is None and tag is None:
        return [], None, None
    require(isinstance(data, dict) and set(data) == {'records', 'operation'} and hex_digest(data['operation'])
            and isinstance(data['records'], list) and len(data['records']) <= TABLE_LIMIT and tag,
            'ADMISSION_REGISTRY_INVALID')
    records = data['records']
    for row in records:
        require(isinstance(row, dict) and set(row) == {'pair', 'revoked', 'evidence'}
                and type(row['revoked']) is bool, 'ADMISSION_REGISTRY_INVALID')
        validate_pair(row['pair'])
        evidence = row['evidence']
        require(row['revoked'] or (isinstance(evidence, dict) and hex_digest(evidence.get('proof'))
                                  and isinstance(evidence.get('a5_etag'), str) and evidence['a5_etag']),
                'ADMISSION_REGISTRY_INVALID')
    require(len({identity(row['pair']) for row in records}) == len(records), 'ADMISSION_REGISTRY_INVALID')
    return records, data['operation'], tag


def production_policy(store):
    records, _, tag = registry(store)
    require(tag, 'ADMISSION_REGISTRY_NOT_INITIALIZED')
    admitted = [row for row in records if not row['revoked']]
    return {'environment': 'production', 'production_pairs': [row['pair'] for row in admitted],
            'registry_evidence': {row['pair']['candidate'] + ':' + row['pair']['backend']: row['evidence']
                                  for row in admitted}}


def plan(store, action, pair, controller, prove):
    validate_pair(pair)
    require(action in ('migrate', 'initialize', 'admit', 'revoke') and hex_digest(controller, 40), 'ADMISSION_REQUEST_INVALID')
    records, _, tag = registry(store)
    current = next((row for row in records if identity(row['pair']) == identity(pair)), None)
    if action == 'migrate':
        legacy = strict_json(Path(__file__).with_name('production-policy.json').read_bytes())
        require(tag is None and legacy == {'environment': 'production', 'production_pairs': [pair]},
                'ADMISSION_MIGRATION_INVALID')
    elif action == 'initialize':
        require(tag is None, 'ADMISSION_ALREADY_INITIALIZED')
    else:
        require(tag, 'ADMISSION_REGISTRY_NOT_INITIALIZED')
    if action == 'revoke':
        require(current and current['pair'] == pair and current['revoked'] is False, 'ADMISSION_REVOCATION_STALE')
    evidence = None if action == 'revoke' else prove(pair)
    if action in ('admit', 'initialize'):
        require(evidence.get('schema') == 4, 'ADMISSION_EXTENDED_EVIDENCE_REQUIRED')
    operation = dict(action=action, pair=pair, controller=controller, prior_etag=tag, evidence=evidence)
    if action in ('migrate', 'initialize'):
        pin, _ = store.json(INITIALIZATION)
        require(pin is None or pin == {'approval': digest(encoded(operation))}, 'ADMISSION_ALREADY_INITIALIZED')
    return operation


def apply(store, operation, approval, controller, prove):
    require(operation['controller'] == controller and approval == digest(encoded(operation)),
            'ADMISSION_APPROVAL_INVALID')
    owner = digest(('admission:' + approval).encode())[:40]
    record = 'admission/operations/' + approval + '.json'
    previous, _ = store.json(record)
    _, last, _ = registry(store)
    if previous is not None:
        require(previous['operation'] == operation, 'ADMISSION_OUTCOME_UNKNOWN')
        active, active_etag = store.json('active.json')
        if active is None:
            require(last == approval, 'ADMISSION_APPROVAL_STALE')
            return
        require((active, active_etag) == (previous['lock'], previous['lock_etag']),
                'ADMISSION_LOCK_REPLACED')
        fresh = None
    else:
        require(plan(store, operation['action'], operation['pair'], controller, prove) == operation,
                'ADMISSION_APPROVAL_STALE')
        fresh = store.acquire(owner, unique=True)
    lock, tag = store.require_owner(owner)
    intent = {'operation': operation, 'lock': lock, 'lock_etag': tag}
    try:
        records, last, registry_tag = registry(store)
        previous, _ = store.json(record)
        if previous is not None:
            require(previous == intent, 'ADMISSION_LOCK_REPLACED')
        if last == approval:
            require(previous == intent, 'ADMISSION_OUTCOME_UNKNOWN')
        else:
            require(plan(store, operation['action'], operation['pair'], controller, prove) == operation,
                    'ADMISSION_APPROVAL_STALE')
            pair = operation['pair']
            records = [row for row in records if identity(row['pair']) != identity(pair)]
            records.append({'pair': pair, 'revoked': operation['action'] == 'revoke', 'evidence': operation['evidence']})
            require(len(records) <= TABLE_LIMIT, 'ADMISSION_REGISTRY_LIMIT')
            store.immutable(record, encoded(intent))
            if operation['action'] in ('migrate', 'initialize'):
                store.immutable(INITIALIZATION, encoded({'approval': approval}))
            require(store.require_owner(owner) == (lock, tag), 'ADMISSION_LOCK_REPLACED')
            expected = {'records': records, 'operation': approval}
            updated = store.put(KEY, encoded(expected), tag=registry_tag, create=registry_tag is None)
            require(store.json(KEY) == (expected, updated), 'ADMISSION_OUTCOME_UNKNOWN')
    except Exception:
        if fresh and store.json(record) == (None, None):
            store.release_if_owned(owner, expected_tag=tag)
        raise
    require(store.require_owner(owner) == (lock, tag), 'ADMISSION_LOCK_REPLACED')
    store.release_if_owned(owner, expected_tag=tag)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('plan', 'apply'))
    parser.add_argument('--action', choices=('migrate', 'initialize', 'admit', 'revoke'))
    parser.add_argument('--pair', type=strict_json)
    args = parser.parse_args()
    controller = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    if args.command == 'apply':
        require(os.environ.get('GITHUB_REPOSITORY') == 'AlexS968/job-agent'
                and os.environ.get('GITHUB_REPOSITORY_ID') == '1414298987'
                and os.environ.get('GITHUB_REF') == 'refs/heads/main'
                and os.environ.get('GITHUB_WORKFLOW_REF') == WORKFLOW_REF
                and os.environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
                and os.environ.get('GITHUB_SHA') == os.environ.get('GITHUB_WORKFLOW_SHA') == controller,
                'UNTRUSTED_ADMISSION_WORKFLOW')
    import boto3
    from botocore.config import Config
    client = boto3.client('s3', region_name='us-east-1', config=Config(retries={'total_max_attempts': 1}))
    bucket = os.environ['RELEASE_BUCKET']
    store = S3Store(client, bucket)
    key = os.environ['FRONTEND_COMPATIBILITY_PUBLIC_KEY']
    workflow = settings(os.environ)[1]
    def prove(pair):
        receipt, tag, journal = deployment_snapshot(DeploymentReader(client, bucket))
        single_pair = {'environment': 'production', 'production_pairs': [pair]}
        verifier = CompatibilityVerifier(store, key, single_pair, workflow)
        # Read the expected served hashes from the exact signed slot specified in the plan input.
        hashes = strict_json(os.environ['ADMISSION_SERVED_HASHES'])
        proof = verifier(pair['candidate'], pair['archive_sha256'], receipt, tag, hashes)
        require(proof['pair']['journal_sha256'] == digest(encoded(journal)), 'ADMISSION_JOURNAL_CHANGED')
        return dict(a5_etag=tag, proof=digest(encoded(proof)), hashes=hashes, schema=proof['schema'])
    if args.command == 'plan':
        operation = plan(store, args.action, args.pair, controller, prove)
        print(json.dumps({'operation': operation, 'approval': digest(encoded(operation))}))
    else:
        operation = strict_json(os.environ['OPERATION'])
        if operation['evidence']:
            os.environ['ADMISSION_SERVED_HASHES'] = encoded(operation['evidence']['hashes']).decode()
        apply(store, operation, os.environ['APPROVAL'], controller, prove)


if __name__ == '__main__':
    main()
