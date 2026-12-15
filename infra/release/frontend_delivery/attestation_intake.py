"""Read-only intake for the isolated backend probe and its publication report."""
from io import BytesIO
import re
import subprocess
from zipfile import ZipFile

from .compatibility import INVALID, WORKFLOW_PATH, WORKFLOW_REF, backend_identity, reduced_deployment, timestamp, verify_deployment, verify_report
from .core import digest, encoded, require, strict_json
from .github_intake import GitHub, collection
from .workflow_entry import BACKEND_ID, BACKEND_REPOSITORY

REPORT_LIMIT = 8192
JOURNAL_LIMIT = 2_000_000
ARTIFACT_LIMIT = 32768
MARKER = 'JOB_AGENT_COMPATIBILITY_ARTIFACT '
PROBE_JOB = 'Run isolated connected probe'
JOB_NAME = 'Publish connected probe report'


class DeploymentReader:
    """Only the fixed A5 receipt and its exact backend journal are readable here."""
    def __init__(self, client, bucket):
        self.client, self.bucket = client, bucket

    def json(self, name):
        require(name == 'frontend/backend.json' or re.fullmatch(r'runs/[a-f0-9]{40}/journal[.]json', name), INVALID)
        result = self.client.get_object(Bucket=self.bucket, Key='release/' + name)
        limit = REPORT_LIMIT if name == 'frontend/backend.json' else JOURNAL_LIMIT
        body = result['Body']
        try:
            raw = body.read(limit + 1)
        finally:
            body.close()
        require(len(raw) <= limit, INVALID)
        return strict_json(raw), result['ETag']


class BackendGitHub(GitHub):
    @staticmethod
    def command(endpoint):
        require(endpoint.startswith('repos/' + BACKEND_REPOSITORY + '/')
                and re.fullmatch(r'[A-Za-z0-9_/.?=&-]+', endpoint) and '..' not in endpoint, INVALID)
        return ['gh', 'api', '--hostname', 'github.com', '--method', 'GET', endpoint]

    def read_bytes(self, endpoint, limit):
        result = subprocess.run(self.command(endpoint), capture_output=True, timeout=30, check=False)
        require(result.returncode == 0 and len(result.stdout) <= limit, INVALID)
        return result.stdout


def positive(value):
    return type(value) is int and value > 0


def receipt_report(client, revision, workflow_id, run_id, attempt, artifact_id):
    require(all(positive(value) for value in (workflow_id, run_id, attempt, artifact_id)), INVALID)
    prefix = 'repos/' + BACKEND_REPOSITORY + '/actions/'
    workflow = client.get(prefix + f'workflows/{workflow_id}')
    require(workflow.get('id') == workflow_id and workflow.get('path') == WORKFLOW_PATH, INVALID)
    run = client.get(prefix + f'runs/{run_id}/attempts/{attempt}')
    require(run.get('id') == run_id and run.get('run_attempt') == attempt and run.get('workflow_id') == workflow_id
            and run.get('head_sha') == revision and run.get('head_branch') == 'main'
            and run.get('event') == 'workflow_dispatch' and run.get('status') == 'completed'
            and run.get('conclusion') == 'success' and str(run.get('repository', {}).get('id')) == BACKEND_ID
            and str(run.get('head_repository', {}).get('id')) == BACKEND_ID, INVALID)
    jobs = collection(client.get(prefix + f'runs/{run_id}/attempts/{attempt}/jobs?per_page=100'), 'jobs')
    def successful(name):
        matches = [item for item in jobs if item.get('name') == name]
        require(len(matches) == 1, INVALID)
        job = matches[0]
        require(positive(job.get('id')) and job.get('run_id') == run_id and job.get('head_sha') == revision
                and job.get('status') == 'completed' and job.get('conclusion') == 'success', INVALID)
        return job

    probe_job, job = successful(PROBE_JOB), successful(JOB_NAME)
    # GitHub's artifact lineage has no attempt number. The pinned publication job emits
    # this marker from its upload result, after the isolated browser job and with no candidate execution.
    logs = client.read_bytes(prefix + f'jobs/{job["id"]}/logs', 1_000_000).decode()
    markers = [line[line.index(MARKER) + len(MARKER):] for line in logs.splitlines() if MARKER in line]
    require(len(markers) == 1, INVALID)
    marker = strict_json(markers[0])
    artifact = client.get(prefix + f'artifacts/{artifact_id}')
    lineage = artifact.get('workflow_run', {})
    raw_sha = artifact.get('digest')
    require(artifact.get('id') == artifact_id and artifact.get('expired') is False
            and artifact.get('name') == f'connected-probe-{run_id}-{attempt}'
            and lineage.get('id') == run_id and lineage.get('head_sha') == revision
            and str(lineage.get('repository_id')) == BACKEND_ID
            and str(lineage.get('head_repository_id')) == BACKEND_ID
            and marker == {'artifact_id': artifact_id, 'digest': raw_sha, 'run_id': run_id, 'attempt': attempt},
            INVALID)
    raw = client.read_bytes(prefix + f'artifacts/{artifact_id}/zip', ARTIFACT_LIMIT)
    require(raw_sha == 'sha256:' + digest(raw) and len(raw) == artifact.get('size_in_bytes'), INVALID)
    with ZipFile(BytesIO(raw)) as zipped:
        entries = zipped.infolist()
        require(len(entries) == 1 and entries[0].filename == 'report.json'
                and 0 < entries[0].file_size <= REPORT_LIMIT, INVALID)
        report = strict_json(zipped.read(entries[0]))
    verify_report(report, report.get('pair'), revision, workflow_id)
    execution = report['execution']
    require(execution['workflow_ref'] == WORKFLOW_REF and execution['run_id'] == run_id
            and execution['attempt'] == attempt
            and timestamp(run['run_started_at']) <= timestamp(probe_job['started_at'])
            <= timestamp(execution['created_at']) <= timestamp(probe_job['completed_at'])
            <= timestamp(job['started_at']) <= timestamp(job['completed_at']), INVALID)
    return report, {'artifact_id': artifact_id, 'artifact_sha256': digest(raw), 'job_id': job['id'],
                    'probe_job_id': probe_job['id']}


def deployment_snapshot(store):
    path = 'frontend/backend.json'
    receipt, tag = store.json(path)
    require(isinstance(receipt, dict), INVALID)
    identity = backend_identity(receipt, tag)
    journal, _ = store.json(f"runs/{identity['revision']}/journal.json")
    require(isinstance(journal, dict), INVALID)
    verify_deployment(receipt, tag, journal)
    require(store.json(path) == (receipt, tag), INVALID)
    return receipt, tag, journal


def freeze(store, directory):
    receipt, tag, journal = deployment_snapshot(store)
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    document = reduced_deployment(receipt, tag, journal)
    with (directory / 'deployment.json').open('xb') as output:
        output.write(encoded(document) + b'\n')
    return digest(encoded(document))
