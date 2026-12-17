"""Run the isolated consumer smoke against exact release packages and served assets."""
import argparse
from io import BytesIO
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from ..core import LAMBDAS
from .compatibility import EXTENDED_CHECKS, FIXTURE_PATHS, hex_digest
from .core import digest, encoded, require, strict_json
from .mode_control import static
from .probe import exercise, fixture_hashes


PROSPECTIVE_CHECKS = set(EXTENDED_CHECKS)


PACKAGES = {'page': (LAMBDAS['page'][2], set(LAMBDAS['page'][3])),
            'session': ('infra/page/session', {'session_handler.py', 'session_store.py'})}


def bounded(path, limit, checksum):
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit and digest(raw) == checksum, 'PROSPECTIVE_INPUT_CHANGED')
    return raw


def extract_package(raw, directory, names):
    directory.mkdir(parents=True, exist_ok=True)
    with ZipFile(BytesIO(raw)) as archive:
        require(all(archive.namelist().count(name) == 1 for name in names), 'PROSPECTIVE_PACKAGE_INVALID')
        for name in names:
            info = archive.getinfo(name)
            require(info.file_size <= static.MAX_ASSET_BYTES, 'PROSPECTIVE_PACKAGE_INVALID')
            (directory / name).write_bytes(archive.read(info))


def prepare(directory, inputs, identity):
    revision = identity['revision']
    require(hex_digest(revision, 40), 'PROSPECTIVE_REVISION_INVALID')
    pointer = static.validate_pointer(identity['pointer'])
    served = {name: bounded(inputs / name, static.MAX_ASSET_BYTES, sha)
              for name, sha in pointer['hashes'].items()}
    for key, (location, names) in PACKAGES.items():
        raw = bounded(inputs / (key + '.zip'), 64_000_000, identity['packages'][key])
        extract_package(raw, directory / location, names)
    page = directory / PACKAGES['page'][0]
    embedded = strict_json((page / 'embedded-release.json').read_bytes())
    require(embedded['apiContract'] == 'job-agent-page-api-v1'
            and set(embedded['files']) == PACKAGES['page'][1] - {'handler.py', 'frontend_static.py', 'embedded-release.json'}
            and all(digest((page / name).read_bytes()) == sha for name, sha in embedded['files'].items()),
            'PROSPECTIVE_EMBEDDED_ASSETS_CHANGED')
    for file in FIXTURE_PATHS[:2]:
        path = directory / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(subprocess.check_output(['git', 'show', f'{revision}:{file}'], timeout=10))
    return served


def freeze(store, inputs, revision, ci_run):
    """Describe exact bytes using original CI sources, without exporting private S3 objects."""
    from ..core import changes

    latest, _ = store.json('last.json')
    selected = changes(latest['revision'], revision)
    if not selected:
        return None
    pointer, tag = store.json('frontend/pointer.json')
    static.validate_pointer(pointer)
    require(tag, 'PROSPECTIVE_POINTER_UNAVAILABLE')
    packages, sources = {}, {}
    for key in PACKAGES:
        if key in selected:
            raw = (inputs / (key + '.zip')).read_bytes()
            packages[key] = digest(raw)
            sources[key] = dict(revision=revision, run=ci_run)
        else:
            record = latest['artifacts'][key]
            path = record['key']
            require(re.fullmatch(r'runs/[a-f0-9]{40}/' + key + r'\.zip', path),
                    'PROSPECTIVE_PACKAGE_LINEAGE_UNAVAILABLE')
            sources[key] = dict(object_key=path)
            packages[key] = record['sha256']
    require(store.json('frontend/pointer.json') == (pointer, tag), 'PROSPECTIVE_POINTER_CHANGED')
    return dict(identity=dict(revision=revision, pointer=pointer, pointer_etag=tag, packages=packages, sources=sources),
                sources=sources)


def materialize_unchanged(identity, directory, fetch):
    """Read only the recorded immutable paths and check the bound ZIP bytes before saving."""
    for name in PACKAGES:
        source = identity['sources'][name]
        if 'object_key' not in source:
            continue
        key = source['object_key']
        require(re.fullmatch(r'runs/[a-f0-9]{40}/' + name + r'\.zip', key),
                'PROSPECTIVE_PACKAGE_LINEAGE_UNAVAILABLE')
        body = fetch('release/' + key)
        try:
            raw = body.read(64_000_001)
        finally:
            body.close()
        require(0 < len(raw) <= 64_000_000 and digest(raw) == identity['packages'][name],
                'PROSPECTIVE_INPUT_CHANGED')
        with (directory / (name + '.zip')).open('xb') as out:
            out.write(raw)


def verify_origin(report, api):
    """Authenticate readback from the exact successful isolated job and attempt."""
    prefix = 'repos/AlexS968/job-agent/actions/'
    execution = report.get('execution', {})
    run_id, attempt, controller = (execution.get(key) for key in ('run', 'attempt', 'controller'))
    require(type(run_id) is int and run_id > 0 and type(attempt) is int and attempt > 0
            and hex_digest(controller, 40), 'PROSPECTIVE_EXECUTION_INVALID')
    run = api.get(prefix + f'runs/{run_id}/attempts/{attempt}')
    require(run.get('id') == run_id and run.get('run_attempt') == attempt
            and run.get('path') == '.github/workflows/production-release.yml'
            and run.get('event') == 'workflow_run' and str(run.get('repository', {}).get('id')) == '1414298987'
            and run.get('head_branch') == 'main' and run.get('head_sha') == controller,
            'PROSPECTIVE_EXECUTION_INVALID')
    jobs = api.get(prefix + f'runs/{run_id}/attempts/{attempt}/jobs?per_page=100')
    results = [job for job in jobs['jobs'] if job.get('name') == 'Check prospective backend against live React']
    require(len(jobs['jobs']) == jobs['total_count'] and len(results) == 1, 'PROSPECTIVE_EXECUTION_INVALID')
    job = results[0]
    require(job.get('run_id') == run_id and job.get('conclusion') == 'success'
            and job.get('status') == 'completed' and job.get('head_sha') == controller, 'PROSPECTIVE_EXECUTION_INVALID')
    marker = 'JOB_AGENT_PROSPECTIVE_REPORT '
    logs = api.publication_log(job['id'])
    markers = [line.partition(marker)[2] for line in logs.splitlines() if marker in line]
    require(markers == [digest(encoded(report))], 'PROSPECTIVE_REPORT_PROVENANCE_INVALID')


def verify_release_report(report, revision, artifacts, pointer, pointer_etag):
    require(isinstance(report, dict) and report.get('passed') is True
            and report.get('browser_version') and set(report.get('checks', {})) == PROSPECTIVE_CHECKS
            and all(value == 'pass' for value in report['checks'].values()), 'PROSPECTIVE_COMPATIBILITY_FAILED')
    sources = report.get('identity', {}).get('sources')
    require(isinstance(sources, dict) and set(sources) == set(PACKAGES)
            and all(isinstance(value, dict) and (
                (set(value) == {'revision', 'run'} and hex_digest(value['revision'], 40)
                 and type(value['run']) is int and value['run'] > 0)
                or (set(value) == {'object_key'} and isinstance(value['object_key'], str)
                    and re.fullmatch(r'runs/[a-f0-9]{40}/' + key + r'\.zip', value['object_key'])))
                    for key, value in sources.items()), 'PROSPECTIVE_PACKAGE_LINEAGE_UNAVAILABLE')
    expected = dict(revision=revision, pointer=pointer, pointer_etag=pointer_etag, sources=sources,
                    packages={key: artifacts[key]['sha256'] for key in PACKAGES})
    require(report.get('identity') == expected and report.get('fixtures') == fixture_hashes(revision),
            'PROSPECTIVE_RELEASE_INPUT_CHANGED')
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, required=True)
    parser.add_argument('--identity-sha256', required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--chrome', required=True)
    parser.add_argument('--node', default='node')
    options = parser.parse_args()
    require(sys.platform == 'linux' and {name for _, name in socket.if_nameindex()} == {'lo'},
            'PROBE_REQUIRES_LOOPBACK_ONLY_RUNNER')
    identity = strict_json(bounded(options.inputs / 'identity.json', 8192, options.identity_sha256))
    with tempfile.TemporaryDirectory(prefix='prospective-page-') as name:
        directory = Path(name)
        served = prepare(directory, options.inputs, identity)
        browser, status = exercise(directory, identity['pointer']['version'], served, options.chrome, options.node, extended=True)
    report = dict(identity=identity, fixtures=fixture_hashes(identity['revision']), checks=browser['checks'],
                  browser_version=browser['version'], passed=status == 0 and bool(browser['version'])
                  and set(browser['checks']) == PROSPECTIVE_CHECKS and all(
                      value == 'pass' for value in browser['checks'].values()))
    with options.report.open('xb') as output:
        output.write(encoded(report))
    require(report['passed'], 'PROSPECTIVE_COMPATIBILITY_FAILED')


if __name__ == '__main__':
    main()
