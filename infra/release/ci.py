"""Build non-secret release artifacts in CI; never access AWS."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import urllib.request
from .core import *
from .migration_policy import verify_new_migrations
from .authority import verify_authority


def github(path, token=None, method='GET', value=None):
    require(path.startswith('/repos/'+REPOSITORY+'/'), 'GITHUB_PATH_INVALID')
    headers = {'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'}
    if token:
        headers['Authorization'] = 'Bearer '+token
    request = urllib.request.Request('https://api.github.com'+path, headers=headers,
                                     data=encoded(value) if value is not None else None, method=method)
    with urllib.request.urlopen(request, timeout=30) as r:
        return json.load(r)


def baseline(token):
    for d in github('/repos/'+REPOSITORY+'/deployments?environment=production&task=job-agent-release&per_page=100', token):
        statuses = github('/repos/'+REPOSITORY+f'/deployments/{d["id"]}/statuses?per_page=100', token)
        if any(s['state'] == 'success' for s in statuses):
            return sha(d['sha'])
    return sha(os.environ['RELEASE_BASELINE_SHA'])


def build(output):
    revision = sha(git('rev-parse', 'HEAD'))
    try:
        base = baseline(os.environ.get('GH_TOKEN'))
        selected = changes(base, revision)
    except Exception:
        # Classification uncertainty never omits a required runtime artifact.
        base, selected = None, ['java', 'page', 'session', 'worker', 'ingress', 'infrastructure']
    if os.environ.get('GITHUB_EVENT_NAME') == 'pull_request':
        event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
        migration_base = sha(git('merge-base', sha(event['pull_request']['base']['sha']), revision))
    else:
        require(base is not None, 'MIGRATION_BASELINE_UNAVAILABLE')
        migration_base = base
    verify_new_migrations(migration_base, git)
    verify_authority(migration_base, git, os.environ.get("RELEASE_AUTHORITY_APPROVAL"))
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    for key in ('page', 'worker', 'ingress'):
        if key in selected:
            package('.', key, output/(key+'.zip'))
            files[key+'.zip'] = digest((output/(key+'.zip')).read_bytes())
    image_id = None
    if 'java' in selected:
        tag = 'job-agent:ci-'+revision
        subprocess.run(['docker', 'buildx', 'build', '--platform', 'linux/amd64', '--load', '-t', tag, '.'], check=True)
        image_id = subprocess.check_output(['docker', 'image', 'inspect', tag, '--format', '{{.Id}}']).decode().strip()
        subprocess.run(['docker', 'save', '-o', str(output/'java-image.tar'), tag], check=True)
        files['java-image.tar'] = digest((output/'java-image.tar').read_bytes())
    (output/'candidate.json').write_bytes(encoded({'revision': revision, 'ci_run': int(os.environ.get('GITHUB_RUN_ID', '0')),
        'baseline': base, 'components': selected, 'files': files, 'image_id': image_id}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=Path('.release-ci'))
    build(parser.parse_args().output)
