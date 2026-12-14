"""Read-only GitHub evidence normalization; no dispatch, issue or deployment writes."""
from .core import REPOSITORY, REPOSITORY_ID, WORKFLOW, require


def evidence(run, jobs, checks, artifact, expected_workflow_id):
    require(str(run['repository']['id']) == REPOSITORY_ID and run['repository']['full_name'] == REPOSITORY,
            'DISCOVERY_REPOSITORY_INVALID')
    require(run['workflow_id'] == expected_workflow_id and run['path'] == WORKFLOW
            and run['status'] == 'completed' and run['event'] == 'push'
            and run['head_branch'] == 'main' and run['conclusion'] == 'success', 'DISCOVERY_RUN_INVALID')
    require(len([job for job in jobs if job['name'] == 'Frontend CI'
                 and job['conclusion'] == 'success' and job['run_id'] == run['id']
                 and job['run_attempt'] == run['run_attempt']]) == 1, 'DISCOVERY_JOB_INVALID')
    require(any(check['name'] == 'SonarCloud Code Analysis' and check['conclusion'] == 'success'
                and check['head_sha'] == run['head_sha'] and check['app']['slug'] == 'sonarqubecloud'
                for check in checks), 'DISCOVERY_SONAR_INVALID')
    expected_name = f"frontend-candidate-{run['head_sha']}-{run['id']}-{run['run_attempt']}"
    require(artifact['name'] == expected_name and not artifact['expired']
            and artifact['workflow_run']['id'] == run['id']
            and artifact['workflow_run']['head_sha'] == run['head_sha']
            and artifact['size_in_bytes'] <= 8_000_000, 'DISCOVERY_ARTIFACT_INVALID')
    require(artifact['digest'].startswith('sha256:'), 'DISCOVERY_DIGEST_MISSING')
    return {'repository': REPOSITORY, 'repository_id': REPOSITORY_ID, 'workflow': WORKFLOW,
            'revision': run['head_sha'], 'run_id': str(run['id']), 'run_attempt': str(run['run_attempt']),
            'branch': 'main', 'event': 'push', 'conclusion': 'success', 'frontend_ci': 'success',
            'sonar': 'success', 'archive_sha256': artifact['digest'][7:], 'artifact_id': artifact['id']}


def poll(read, download, delivery, workflow_id):
    """Dependencies are read-only transports; the durable journal deduplicates polls."""
    runs = read('runs', workflow_id)
    results = []
    for run in runs[:20]:
        if run.get('conclusion') != 'success' or run.get('event') != 'push' or run.get('head_branch') != 'main':
            continue
        for artifact in read('artifacts', run['id'])[:20]:
            if not artifact['name'].startswith('frontend-candidate-'):
                continue
            proof = evidence(run, read('jobs', run['id']), read('checks', run['head_sha']), artifact, workflow_id)
            state, announced = delivery.discover(download(artifact['id']), proof)
            results.append({'candidate': state['candidate']['id'], 'new_approval': announced,
                            'approval': state.get('approval'), 'phase': state['phase']})
            return results  # One bounded archive download per scheduled poll.
    return results
