"""Verification and admission of connected API evidence from the backend probe."""
import base64
import binascii
import re
from datetime import datetime, timezone

from .core import CompatibilityRejected, DeliveryError, digest, encoded, require, require_compatibility, strict_json

PROBE = 'job-agent-page-connected-v2'
CHECKS = ('owner-read-boundary', 'vacancies-normal-excluded', 'skills-inventory',
          'protected-write-idempotent-retry')
REPORT_CHECKS = (*CHECKS, 'source-report', 'market-analysis', 'embedded-assets')
EXTENDED_CHECKS = (*REPORT_CHECKS, 'vacancy-decision-replay', 'skills-override-replay',
                   'session-lifecycle', 'embedded-authenticated')
MISSING = 'PRODUCTION_COMPATIBILITY_MISSING'
INVALID = 'PRODUCTION_COMPATIBILITY_INVALID'
DOMAIN = b'job-agent/frontend-compatibility/v2\0'
CONTRACT = 'job-agent-page-api-v1'
WORKFLOW_PATH = '.github/workflows/frontend-compatibility.yml'
WORKFLOW_REF = 'AlexS968/job-agent/' + WORKFLOW_PATH + '@refs/heads/main'
FIXTURE_PATHS = ('infra/page/test_handler.py', 'infra/page/test_skills_handler.py',
                 'infra/page/lambda/handler.py', 'infra/page/session/session_handler.py')
PRODUCTION = 'isolated-linux'
SYNTHETIC = 'local-synthetic'


def hex_digest(value, size=64):
    return isinstance(value, str) and re.fullmatch(f'[a-f0-9]{{{size}}}', value) is not None


def admit(policy, version, backend, archive=None, reason='PRODUCTION_PAIR_NOT_APPROVED'):
    pairs = [item for item in policy['production_pairs'] if isinstance(item, dict)
             and item.get('candidate') == version and item.get('backend') == backend.get('revision')]
    require(policy['environment'] == 'production' and len(pairs) == 1, reason)
    pair, = pairs
    require(set(pair) == {'candidate', 'backend', 'archive_sha256', 'probe_sha'}
            and hex_digest(pair['archive_sha256']) and hex_digest(pair['probe_sha'], 40)
            and (archive is None or pair['archive_sha256'] == archive), reason)
    return pair


def backend_identity(receipt, etag):
    require(isinstance(receipt, dict) and set(receipt) == {'revision', 'apiContract', 'verification'}
            and hex_digest(receipt['revision'], 40) and receipt['apiContract'] == CONTRACT
            and isinstance(etag, str) and 0 < len(etag) <= 128, INVALID)
    revision = receipt['revision']
    reference = receipt['verification']
    require(isinstance(reference, dict) and set(reference) == {'record', 'key', 'sha256'}
            and reference['key'] == f'release/runs/{revision}/journal.json'
            and reference['record'] == '/operations/frontend_backend_receipt/verification'
            and hex_digest(reference['sha256']), INVALID)
    return {'revision': revision, 'receipt_sha256': digest(encoded(receipt)), 'receipt_etag': etag}


def verify_deployment(receipt, etag, journal):
    identity = backend_identity(receipt, etag)
    operation = journal.get('operations', {}).get('frontend_backend_receipt', {})
    verification = operation.get('verification', {})
    require(journal.get('phase') == 'complete' and operation.get('status') == 'done'
            and operation.get('receipt') == receipt and operation.get('result', {}).get('etag') == etag
            and verification.get('revision') == identity['revision']
            and verification.get('status') == 'verified_and_restored'
            and digest(encoded(verification)) == receipt['verification']['sha256'], INVALID)
    return identity


def reduced_deployment(receipt, etag, journal):
    verify_deployment(receipt, etag, journal)
    operation = journal['operations']['frontend_backend_receipt']
    require(set(operation['verification']) == {'status', 'revision', 'ci_run', 'manifest_sha256'}, INVALID)
    return {'receipt': receipt, 'etag': etag, 'journal_phase': journal['phase'],
            'operation_status': operation['status'], 'verification': operation['verification'],
            'journal_sha256': digest(encoded(journal))}


def verify_frozen_deployment(frozen, expected_sha256):
    require(hex_digest(expected_sha256) and digest(encoded(frozen)) == expected_sha256, INVALID)
    require(isinstance(frozen, dict) and set(frozen) == {'receipt', 'etag', 'journal_phase',
            'operation_status', 'verification', 'journal_sha256'}
            and frozen['journal_phase'] == 'complete' and frozen['operation_status'] == 'done'
            and hex_digest(frozen['journal_sha256']), INVALID)
    receipt, tag = frozen['receipt'], frozen['etag']
    identity = backend_identity(receipt, tag)
    verification = frozen['verification']
    require(isinstance(verification, dict) and set(verification) == {'status', 'revision', 'ci_run', 'manifest_sha256'}
            and verification['status'] == 'verified_and_restored' and verification['revision'] == identity['revision']
            and digest(encoded(verification)) == receipt['verification']['sha256'], INVALID)
    return identity


def subject(version, archive, backend, etag, hashes, journal_sha256=None):
    require(hex_digest(version) and hex_digest(archive) and isinstance(hashes, dict)
            and set(hashes) == {'index.html', 'app.js', 'style.css'}
            and all(hex_digest(value) for value in hashes.values()), INVALID)
    return {'candidate': version, 'archive_sha256': archive, 'backend': backend_identity(backend, etag),
            'served_hashes': hashes, 'journal_sha256': journal_sha256}


def receipt_key(pair, revision, workflow_id, key_bytes):
    index = {key: value for key, value in pair.items() if key != 'journal_sha256'}
    return f"compatibility/{digest(encoded([PROBE, revision, workflow_id, digest(key_bytes), index]))}.json"


def settings(environ):
    workflow = environ.get('FRONTEND_COMPATIBILITY_WORKFLOW_ID', '')
    return environ.get('FRONTEND_COMPATIBILITY_PROBE_SHA'), int(workflow) if workflow.isdecimal() else None


def signing_revision(environ, revision):
    allowed = strict_json(environ.get('FRONTEND_COMPATIBILITY_SIGNING_PROBE_SHAS', '[]'))
    require(isinstance(allowed, list) and all(hex_digest(value, 40) for value in allowed)
            and hex_digest(revision, 40) and allowed.count(revision) == 1, INVALID)
    return revision


def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', value), INVALID)
    return datetime.fromisoformat(value.removesuffix('Z')).replace(tzinfo=timezone.utc)


def record(pair, execution, fixtures, checks, runner_completed=True, schema=2):
    require(isinstance(execution, dict)
            and set(execution) == {'mode', 'controller_sha', 'workflow_ref', 'workflow_id', 'run_id',
                                   'attempt', 'browser_version', 'created_at'}
            and execution['mode'] in (PRODUCTION, SYNTHETIC)
            and hex_digest(execution['controller_sha'], 40)
            and isinstance(execution['browser_version'], str)
            and re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}', execution['browser_version']), INVALID)
    timestamp(execution['created_at'])
    if execution['mode'] == PRODUCTION:
        require(execution['workflow_ref'] == WORKFLOW_REF
                and all(type(execution[key]) is int and execution[key] > 0
                        for key in ('workflow_id', 'run_id', 'attempt')), INVALID)
    else:
        require(all(execution[key] is None for key in ('workflow_ref', 'workflow_id', 'run_id', 'attempt')), INVALID)
    require(isinstance(fixtures, dict) and set(fixtures) == set(FIXTURE_PATHS)
            and all(hex_digest(value) for value in fixtures.values()), INVALID)
    require(type(schema) is int and schema in (2, 3, 4), INVALID)
    expected_checks = {2: CHECKS, 3: REPORT_CHECKS, 4: EXTENDED_CHECKS}[schema]
    require(isinstance(checks, dict) and set(checks) == set(expected_checks)
            and all(value in ('pass', 'fail', 'not_run') for value in checks.values()), INVALID)
    require(type(runner_completed) is bool, INVALID)
    return {'schema': schema, 'scope': 'connected-api', 'probe': PROBE, 'execution': execution,
            'pair': pair, 'fixtures': fixtures, 'checks': checks,
            'runner_completed': runner_completed,
            'passed': runner_completed and all(value == 'pass' for value in checks.values())}


def verify_report(report, pair, expected_revision, workflow_id):
    require(isinstance(report, dict) and isinstance(report.get('execution'), dict), INVALID)
    execution = report['execution']
    require(hex_digest(expected_revision, 40) and type(workflow_id) is int and workflow_id > 0
            and execution.get('mode') == PRODUCTION and execution.get('controller_sha') == expected_revision
            and execution.get('workflow_id') == workflow_id and report.get('passed') is True
            and report.get('runner_completed') is True, INVALID)
    bound = report.get('pair')
    require(isinstance(pair, dict) and isinstance(bound, dict) and hex_digest(bound.get('journal_sha256')), INVALID)
    expected = dict(pair, journal_sha256=pair.get('journal_sha256') or bound['journal_sha256'])
    require(encoded(report) == encoded(record(expected, execution, report.get('fixtures'), report.get('checks'), schema=report.get('schema'))), INVALID)
    return report


class CompatibilityVerifier:
    def __init__(self, store, public_key, policy, workflow_id=None):
        self.store = store
        self.public_key = public_key
        self.policy = policy
        self.workflow_id = workflow_id

    def __call__(self, version, archive, backend, etag, hashes):
        require_compatibility(self.public_key and self.workflow_id, MISSING)
        expected_revision = admit(self.policy, version, backend, archive)['probe_sha']
        pair = subject(version, archive, backend, etag, hashes)
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        try:
            key_bytes = base64.b64decode(self.public_key, validate=True)
            key = Ed25519PublicKey.from_public_bytes(key_bytes)
        except (ValueError, TypeError, binascii.Error):
            raise CompatibilityRejected(INVALID) from None
        raw, _ = self.store.get(receipt_key(pair, expected_revision, self.workflow_id, key_bytes))
        require_compatibility(raw is not None, MISSING)
        require_compatibility(len(raw) <= 8192, INVALID)
        try:
            envelope = strict_json(raw)
            require(isinstance(envelope, dict) and set(envelope) == {'receipt', 'publication', 'signature'}, INVALID)
            receipt = envelope['receipt']
            publication = envelope['publication']
            document = {'receipt': receipt, 'publication': publication}
            key.verify(base64.b64decode(envelope['signature'], validate=True), DOMAIN + encoded(document))
            verify_report(receipt, pair, expected_revision, self.workflow_id)
            require(isinstance(publication, dict) and set(publication) == {'artifact_id', 'artifact_sha256', 'job_id', 'probe_job_id'}
                    and hex_digest(publication['artifact_sha256'])
                    and all(type(publication[name]) is int and publication[name] > 0
                            for name in ('artifact_id', 'job_id', 'probe_job_id')), INVALID)
        except (ValueError, KeyError, TypeError, binascii.Error, InvalidSignature, DeliveryError):
            raise CompatibilityRejected(INVALID) from None
        proof = {**receipt, 'publication': publication}
        if 'registry_evidence' in self.policy:
            approved = self.policy['registry_evidence'].get(version + ':' + backend['revision'], {})
            require_compatibility(approved.get('a5_etag') == etag and approved.get('proof') == digest(encoded(proof)),
                                  'ADMISSION_EVIDENCE_CHANGED')
        return proof
