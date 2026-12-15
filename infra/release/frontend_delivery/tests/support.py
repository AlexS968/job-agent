"""Synthetic transport evidence only; never represents a real GitHub run."""
import io
import json
from pathlib import Path
import zipfile
from ..core import digest, encoded


def archive(candidate_directory=None, revision='a' * 40, stage='foundation', browser=None):
    if candidate_directory:
        root = Path(candidate_directory)
        files = {str(file.relative_to(root)): file.read_bytes() for file in root.rglob('*') if file.is_file()}
        metadata = json.loads(files['candidate.json'])
    else:
        contents = {'index.html': b'<div id="root"></div><script type="module" src="./assets/main.js"></script><link rel="stylesheet" href="./assets/main.css">',
                    'assets/main.js': browser if browser is not None else b'console.log("synthetic version");', 'assets/main.css': b'body {color: navy}',
                    '.vite/manifest.json': encoded({'index.html': {'file': 'assets/main.js', 'isEntry': True, 'css': ['assets/main.css']}})}
        listing = [{'path': key, 'sha256': digest(value), 'size': len(value)} for key, value in sorted(contents.items())]
        metadata = {'schema': 1, 'repository': 'AlexS968/job-agent-frontend', 'repositoryId': '1496282955',
                    'workflow': '.github/workflows/ci.yml', 'revision': revision, 'runId': '42', 'runAttempt': '1',
                    'applicationStage': stage, 'staticContract': 'job-agent-static-v1', 'files': listing,
                    'bundleSha256': digest(''.join(f"{item['sha256']}  {item['path']}\n" for item in listing).encode())}
        files = {'dist/' + key: value for key, value in contents.items()}
        files['candidate.json'] = encoded(metadata)
        files['candidate.sha256'] = (digest(files['candidate.json']) + '\n').encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED) as output:
        for name, value in sorted(files.items()):
            output.writestr(name, value)
    data = buffer.getvalue()
    run = {'repository': {'id': 1496282955, 'full_name': 'AlexS968/job-agent-frontend'}, 'id': int(metadata['runId']),
           'run_attempt': int(metadata['runAttempt']), 'workflow_id': 77, 'path': '.github/workflows/ci.yml',
           'status': 'completed', 'event': 'push', 'head_branch': 'main', 'conclusion': 'success',
           'head_sha': metadata['revision']}
    jobs = [{'name': 'Frontend CI', 'conclusion': 'success', 'run_id': run['id'], 'run_attempt': run['run_attempt']}]
    checks = [{'name': 'SonarCloud Code Analysis', 'conclusion': 'success', 'head_sha': run['head_sha'], 'app': {'slug': 'sonarqubecloud'}}]
    artifact = {'id': 5, 'name': f"frontend-candidate-{run['head_sha']}-{run['id']}-{run['run_attempt']}",
                'expired': False, 'workflow_run': {'id': run['id'], 'head_sha': run['head_sha']},
                'size_in_bytes': len(data), 'digest': 'sha256:' + digest(data)}
    return data, run, jobs, checks, artifact


def seed(store):
    version = '0' * 64
    files = {'index.html': b'<h1>previous synthetic site</h1>', 'app.js': b'// previous', 'style.css': b'/* previous */'}
    for name, value in files.items():
        store.immutable('versions/' + version + '/' + name, value)
    store.put('pointer.json', encoded({'version': version, 'hashes': {key: digest(value) for key, value in files.items()}}), create=True)
    store.put('backend.json', encoded({'revision': 'b' * 40, 'apiContract': 'rehearsal-api-v1'}), create=True)


def compatible(candidate, backend):
    return {'passed': True, 'candidate': candidate['id'], 'backend': backend, 'scope': 'local-static-only'}


def transport(bundle):
    data, run, jobs, checks, artifact = bundle
    def read(kind, identity):
        return {'runs': [run], 'jobs': jobs, 'checks': checks, 'artifacts': [artifact]}[kind]
    return read, lambda identity: data
