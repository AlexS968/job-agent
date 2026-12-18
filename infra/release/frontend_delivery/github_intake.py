"""Pinned, GET-only GitHub Actions intake. No AWS, schedule or production approval."""
import argparse
from email.utils import parsedate_to_datetime
import errno
from http.client import HTTPException, IncompleteRead, RemoteDisconnected
import json
import math
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import time
import zipfile
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from .core import MAX_ARCHIVE, REPOSITORY, REPOSITORY_ID, WORKFLOW, Delivery, DeliveryError, digest, require, validate_archive
from .discovery import evidence, poll
from .store import LocalStore
from .tests.support import compatible, seed

WORKFLOW_ID = 453649146
MAX_JSON = 2_000_000
CHECKS_ATTEMPTS = 3
CHECKS_RETRY_BUDGET = 75
CHECKS_TIMEOUT = 30
TRANSIENT_HTTP_STATUS = {408, 429, 500, 502, 503, 504}
TRANSIENT_NETWORK_ERRNO = {errno.ECONNABORTED, errno.ECONNREFUSED, errno.ECONNRESET,
                           errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EPIPE}


class NoChecksRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def header_delay(value, *, epoch=False):
    """Interpret a bounded HTTP retry/reset value; never expose its contents."""
    if not isinstance(value, str) or not 1 <= len(value) <= 128:
        raise ValueError('invalid retry hint')
    if re.fullmatch(r'[0-9]{1,12}', value):
        seconds = int(value) - time.time() if epoch else int(value)
    elif not epoch:
        parsed = parsedate_to_datetime(value)
        if parsed is None or parsed.tzinfo is None:
            raise ValueError('invalid retry date')
        seconds = parsed.timestamp() - time.time()
    else:
        raise ValueError('invalid reset time')
    return max(0, math.ceil(seconds))


def http_retry(status, headers, backoff):
    headers = headers or {}
    retry_after = headers.get('Retry-After')
    primary_limit = headers.get('X-RateLimit-Remaining') == '0'
    rate_limit = status == 429 or (status == 403 and (primary_limit or retry_after is not None))
    if not rate_limit and status not in TRANSIENT_HTTP_STATUS:
        return 'http_status', None
    category = 'rate_limit' if rate_limit else 'http_status'
    try:
        delays = [backoff]
        if retry_after is not None:
            delays.append(header_delay(retry_after))
        if rate_limit and primary_limit and headers.get('X-RateLimit-Reset') is not None:
            delays.append(header_delay(headers['X-RateLimit-Reset'], epoch=True))
        elif rate_limit and retry_after is None:
            # With no usable retry hint, give the limiter time rather than hammering it.
            delays.append(60)
    except (ValueError, TypeError, OverflowError, OSError):
        return category, None
    return category, max(delays)


def network_retry(error, backoff):
    reason = error.reason if isinstance(error, URLError) else error
    if isinstance(reason, TimeoutError):
        return 'timeout', backoff
    if isinstance(reason, ssl.SSLError):
        return 'tls_error', None
    if isinstance(reason, socket.gaierror):
        return 'dns_error', backoff if reason.errno == socket.EAI_AGAIN else None
    if isinstance(reason, (IncompleteRead, RemoteDisconnected, ConnectionError)):
        return 'connection_error', backoff
    if isinstance(reason, OSError) and reason.errno in TRANSIENT_NETWORK_ERRNO:
        return 'connection_error', backoff
    return ('protocol_error' if isinstance(reason, HTTPException) else 'transport_error'), None


def checks_diagnostic(attempt, category, status, delay):
    result = {'attempt': attempt, 'category': category, 'retry': delay is not None}
    if type(status) is int and 100 <= status <= 599:
        result['http_status'] = status
    if delay is not None:
        result['retry_delay_seconds'] = delay
    print('GITHUB_CHECKS_DIAGNOSTIC ' + json.dumps(result, sort_keys=True), file=sys.stderr)


def public_checks(endpoint):
    require(re.fullmatch(r'repos/' + re.escape(REPOSITORY)
                         + r'/commits/[a-f0-9]{40}/check-runs\?filter=latest&per_page=100', endpoint),
            'GITHUB_ENDPOINT_INVALID')
    request = Request('https://api.github.com/' + endpoint, method='GET', headers={
        'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'job-agent-public-checks',
    })
    # A fresh opener excludes ambient auth handlers and credential-bearing proxies.
    opener = build_opener(ProxyHandler({}), NoChecksRedirect())
    deadline = time.monotonic() + CHECKS_RETRY_BUDGET
    for attempt in range(1, CHECKS_ATTEMPTS + 1):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            checks_diagnostic(attempt, 'retry_budget', None, None)
            raise DeliveryError('GITHUB_TRANSPORT_UNAVAILABLE') from None
        status = None
        backoff = 2 ** attempt
        try:
            with opener.open(request, timeout=min(CHECKS_TIMEOUT, remaining)) as response:
                status = response.status
                if status != 200:
                    category, delay = http_retry(status, response.headers, backoff)
                else:
                    raw = response.read(MAX_JSON + 1)
                    break
        except HTTPError as error:
            status = error.code
            try:
                category, delay = http_retry(status, error.headers, backoff)
            finally:
                error.close()
        except (OSError, HTTPException) as error:
            category, delay = network_retry(error, backoff)
        if attempt == CHECKS_ATTEMPTS or delay is None or delay >= deadline - time.monotonic():
            checks_diagnostic(attempt, category, status, None)
            code = 'GITHUB_GET_FAILED' if category in ('http_status', 'rate_limit') else 'GITHUB_TRANSPORT_UNAVAILABLE'
            raise DeliveryError(code) from None
        checks_diagnostic(attempt, category, status, delay)
        time.sleep(delay)
    require(len(raw) <= MAX_JSON, 'GITHUB_JSON_LIMIT')
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError):
        raise DeliveryError('GITHUB_JSON_INVALID') from None


class GitHub:
    """Fixed-repository GETs with anonymous public checks and authenticated Actions."""
    @staticmethod
    def command(endpoint):
        require(endpoint.startswith('repos/' + REPOSITORY + '/') and '..' not in endpoint
                and '\n' not in endpoint and '\r' not in endpoint, 'GITHUB_ENDPOINT_INVALID')
        return ['gh', 'api', '--hostname', 'github.com', '--method', 'GET', endpoint]

    def get(self, endpoint):
        if '/check-runs' in endpoint:
            return public_checks(endpoint)
        try:
            result = subprocess.run(self.command(endpoint), capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise DeliveryError('GITHUB_TRANSPORT_UNAVAILABLE') from None
        require(result.returncode == 0, 'GITHUB_GET_FAILED')
        require(len(result.stdout) <= MAX_JSON, 'GITHUB_JSON_LIMIT')
        try:
            return json.loads(result.stdout)
        except (ValueError, UnicodeError):
            raise DeliveryError('GITHUB_JSON_INVALID') from None

    def download(self, artifact_id, destination):
        require(type(artifact_id) is int and artifact_id > 0, 'ARTIFACT_ID_INVALID')
        endpoint = f'repos/{REPOSITORY}/actions/artifacts/{artifact_id}/zip'
        try:
            with destination.open('xb') as output:
                result = subprocess.run(self.command(endpoint), stdout=output, stderr=subprocess.PIPE,
                                        timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise DeliveryError('GITHUB_DOWNLOAD_UNAVAILABLE') from None
        require(result.returncode == 0, 'GITHUB_DOWNLOAD_FAILED')
        require(destination.stat().st_size <= MAX_ARCHIVE, 'ARCHIVE_TOO_LARGE')
        return destination.read_bytes()


def collection(payload, field):
    require(isinstance(payload, dict) and isinstance(payload.get(field), list), 'GITHUB_COLLECTION_INVALID')
    require(payload.get('total_count') == len(payload[field]) and len(payload[field]) <= 100,
            'GITHUB_COLLECTION_INCOMPLETE')
    return payload[field]


def snapshot(client, run_id, artifact_id, revision, archive_sha256):
    require(type(run_id) is int and run_id > 0 and type(artifact_id) is int and artifact_id > 0, 'REQUEST_ID_INVALID')
    require(re.fullmatch('[a-f0-9]{40}', revision) and re.fullmatch('[a-f0-9]{64}', archive_sha256), 'PIN_INVALID')
    prefix = 'repos/' + REPOSITORY + '/'
    workflow = client.get(prefix + 'actions/workflows/ci.yml')
    require(workflow.get('id') == WORKFLOW_ID and workflow.get('path') == WORKFLOW
            and workflow.get('state') == 'active', 'WORKFLOW_IDENTITY_INVALID')
    run = client.get(prefix + f'actions/runs/{run_id}')
    require(run.get('id') == run_id and run.get('head_sha') == revision, 'RUN_PIN_MISMATCH')
    require(str(run.get('head_repository', {}).get('id')) == REPOSITORY_ID, 'HEAD_REPOSITORY_INVALID')
    attempt = run.get('run_attempt')
    require(type(attempt) is int and attempt > 0, 'RUN_ATTEMPT_INVALID')
    jobs = collection(client.get(prefix + f'actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100'), 'jobs')
    require(all(job.get('status') == 'completed' and job.get('head_sha') == revision for job in jobs), 'JOB_STATE_INVALID')
    checks = collection(client.get(prefix + f'commits/{revision}/check-runs?filter=latest&per_page=100'), 'check_runs')
    sonar = [check for check in checks if check.get('name') == 'SonarCloud Code Analysis'
             and check.get('app', {}).get('slug') == 'sonarqubecloud']
    require(len(sonar) == 1 and sonar[0].get('status') == 'completed'
            and sonar[0].get('head_sha') == revision and sonar[0].get('conclusion') == 'success', 'SONAR_NOT_SUCCESSFUL')
    artifact = client.get(prefix + f'actions/artifacts/{artifact_id}')
    require(artifact.get('id') == artifact_id and artifact.get('digest') == 'sha256:' + archive_sha256,
            'ARTIFACT_PIN_MISMATCH')
    lineage = artifact.get('workflow_run', {})
    require(str(lineage.get('repository_id')) == REPOSITORY_ID
            and str(lineage.get('head_repository_id')) == REPOSITORY_ID
            and lineage.get('head_branch') == 'main', 'ARTIFACT_REPOSITORY_INVALID')
    proof = evidence(run, jobs, checks, artifact, WORKFLOW_ID)
    return {'workflow': workflow, 'run': run, 'jobs': jobs, 'checks': checks, 'artifact': artifact, 'proof': proof}


def verify(client, run_id, artifact_id, revision, archive_sha256, output):
    os.umask(0o077)
    output.mkdir(parents=True, exist_ok=False)
    try:
        data = snapshot(client, run_id, artifact_id, revision, archive_sha256)
        raw = client.download(artifact_id, output / 'original.zip')
        require(len(raw) == data['artifact']['size_in_bytes'], 'ARTIFACT_SIZE_MISMATCH')
        candidate, _, _, _ = validate_archive(raw, data['proof'])
        with zipfile.ZipFile(output / 'original.zip') as archive:
            entries = [{'path': item.filename, 'size': item.file_size, 'directory': item.is_dir()}
                       for item in archive.infolist()]
        # Isolated journal exercise only. No real API compatibility is claimed.
        store = LocalStore(output / 'rehearsal.db')
        seed(store)
        delivery = Delivery(store, {'environment': 'rehearsal'}, compatible)
        def read(kind, identity):
            return {'runs': [data['run']], 'jobs': data['jobs'], 'checks': data['checks'],
                    'artifacts': [data['artifact']]}[kind]
        first = poll(read, lambda identity: raw, delivery, WORKFLOW_ID)[0]
        second = poll(read, lambda identity: raw, delivery, WORKFLOW_ID)[0]
        require(first['new_approval'] and not second['new_approval'], 'DUPLICATE_DISCOVERY_FAILED')
        policy = json.loads(Path(__file__).with_name('production-policy.json').read_text())
        require(policy == {'environment': 'production', 'production_pairs': []}, 'PRODUCTION_POLICY_NOT_EMPTY')
        production_store = LocalStore(output / 'production-denial-test.db')
        seed(production_store)
        production = Delivery(production_store, policy, compatible)
        try:
            production.discover(raw, data['proof'])
        except DeliveryError as error:
            require(str(error) == 'PRODUCTION_PAIR_NOT_APPROVED', 'UNEXPECTED_PRODUCTION_REJECTION')
        else:
            raise DeliveryError('FOUNDATION_PRODUCTION_ADMITTED')
        receipt = {'result': 'PASS', 'source_revision': revision, 'run_id': run_id, 'run_attempt': data['run']['run_attempt'],
                   'workflow_id': WORKFLOW_ID, 'artifact_id': artifact_id, 'archive_sha256': digest(raw),
                   'archive_bytes': len(raw), 'zip_entries': entries, 'candidate_id': candidate['id'],
                   'application_stage': candidate['applicationStage'], 'first_local_preparation': first['new_approval'],
                   'repeat_local_preparation': second['new_approval'], 'production': 'PRODUCTION_PAIR_NOT_APPROVED',
                   'credential_transport': 'local gh credential context; GET-only operations',
                   'not_proven': ['future backend workflow identity/access', 'credential itself restricted to read-only scopes',
                                  'live API compatibility', 'AWS/S3/production approval/switch'],
                   'validator_changed': False, 'archive_repacked': False}
        (output / 'metadata.json').write_text(json.dumps(data, indent=2) + '\n')
        (output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
        return receipt
    except Exception:
        (output / 'failed.txt').write_text('Intake failed closed. Preserve this directory; use a new output for an explicit retry.\n')
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', type=int, required=True)
    parser.add_argument('--artifact-id', type=int, required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--archive-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = verify(GitHub(), args.run_id, args.artifact_id, args.revision, args.archive_sha256, args.output)
    except DeliveryError as error:
        print(str(error))
        raise SystemExit(1) from None
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
