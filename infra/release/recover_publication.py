"""Owner-operated exact-release publication reconciliation; never deploys or pushes."""
import argparse
import json
from .controller import Controller, error_category
from .core import *
from .resolve import resolve


def recover(revision, ci_run, controller_revision, controller_ci_run, token):
    sha(revision); sha(controller_revision)
    require(git('rev-parse', 'HEAD') == controller_revision, 'RECOVERY_CHECKOUT_MISMATCH')
    status = git('status', '--porcelain', '-z', '--untracked-files=all', '--', 'infra/release')
    # Imports may create bytecode before this guard. Ignore only untracked cache
    # bytecode, never tracked changes, extra source files or other untracked data.
    dirty = []
    for entry in status.split('\0'):
        if not entry:
            continue
        path = Path(entry[3:])
        if (entry.startswith('?? ') and path.parts[:2] == ('infra', 'release') and
                path.parent.name == '__pycache__' and path.suffix == '.pyc'):
            continue
        dirty.append(entry)
    require(not dirty, 'RECOVERY_CONTROLLER_NOT_COMMITTED')
    # Both application and recovery controller must have successful exact-main CI.
    resolve(controller_revision, controller_ci_run, token)
    resolve(revision, ci_run, token)
    require(git('merge-base', revision, controller_revision) == revision, 'RECOVERY_CONTROLLER_NOT_DESCENDANT')
    controller = Controller(revision, ci_run)
    return controller.reconcile_publication(controller_revision, controller_ci_run)


def main():
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--ci-run', required=True, type=int)
    parser.add_argument('--controller-revision', required=True)
    parser.add_argument('--controller-ci-run', required=True, type=int)
    args = parser.parse_args()
    try:
        result = recover(args.revision, args.ci_run, args.controller_revision,
                         args.controller_ci_run, os.environ.get('GH_TOKEN'))
    except Exception as error:
        print('::error::'+error_category(error)+' — publication reconciliation stopped; no automatic retry')
        raise SystemExit(1) from None
    print(json.dumps({'revision': args.revision, 'status': 'PUBLICATION_RECONCILED',
                      'image_digest': result['digest'], 'deployment_started': False}))


if __name__ == '__main__':
    main()
