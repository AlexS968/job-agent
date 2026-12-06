"""Validate manual/workflow-run candidates from trusted workflow code before OIDC."""
import argparse
import os
from .core import *
from .ci import github


def resolve(revision, run_id, token):
    sha(revision)
    run = github('/repos/'+REPOSITORY+f'/actions/runs/{int(run_id)}', token)
    jobs = github('/repos/'+REPOSITORY+f'/actions/runs/{int(run_id)}/jobs?per_page=100', token)['jobs']
    validate_ci(run, jobs)
    require(run['head_sha']==revision, 'CI_REVISION_MISMATCH')
    main = github('/repos/'+REPOSITORY+'/branches/main', token)['commit']['sha']
    status = github('/repos/'+REPOSITORY+f'/compare/{revision}...{main}', token)['status']
    require(status in ('ahead','identical'), 'NOT_MAIN_HISTORY')
    return revision


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--revision',required=True);p.add_argument('--ci-run',required=True,type=int)
    a=p.parse_args()
    try: resolve(a.revision,a.ci_run,os.environ.get('GH_TOKEN'))
    except Exception:
        print('::error::UNTRUSTED_OR_UNAVAILABLE_RELEASE_IDENTITY');raise SystemExit(1) from None
