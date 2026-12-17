"""Protected configuration-only page serving mode change, with Lambda CAS."""
import argparse
import hashlib
from importlib import import_module
import json
import os
import re
import subprocess
import time

from .compatibility import CompatibilityVerifier, admit, settings
from .core import DeliveryError, encoded, digest, require
from .store import S3Store
from .workflow_entry import BACKEND_ID, BACKEND_REPOSITORY, REF

static = import_module('infra.page.lambda.frontend_static')
FUNCTION = 'job-agent-p5a-vacancies'
WORKFLOW_REF = f'{BACKEND_REPOSITORY}/.github/workflows/frontend-serving-mode.yml@{REF}'
MODE = 'FRONTEND_SERVING_MODE'
BUCKET = 'FRONTEND_RELEASE_BUCKET'
RECEIPT = 'FRONTEND_MODE_RECEIPT'


def env(config):
    environment = config.get('Environment', {})
    require(not environment.get('Error'), 'PAGE_CONFIGURATION_UNAVAILABLE')
    return environment.get('Variables', {})


def configuration(client):
    config = client.get_function_configuration(FunctionName=FUNCTION)
    require(config.get('FunctionName') == FUNCTION and config.get('RevisionId')
            and config.get('CodeSha256') and config.get('State') == 'Active'
            and config.get('LastUpdateStatus') == 'Successful', 'PAGE_CONFIGURATION_UNAVAILABLE')
    return config


def config_identity(config):
    return {'revision': config['RevisionId'], 'package': config['CodeSha256'],
            'mode': env(config).get(MODE, 'embedded')}


def remote_identity(store, policy, compatibility):
    reader = static.StaticReader(store, '')
    pointer, pointer_tag = reader.pointer()
    backend, backend_tag = store.json('backend.json')
    require(backend and backend_tag, 'REMOTE_PAIR_NOT_APPROVED')
    archive = admit(policy, pointer['version'], backend, reason='REMOTE_PAIR_NOT_APPROVED')['archive_sha256']
    proof = compatibility(pointer['version'], archive, backend, backend_tag, pointer['hashes'])
    require(proof.get('scope') == 'connected-api' and proof.get('passed') is True, 'PRODUCTION_COMPATIBILITY_MISSING')
    for name in static.MIME:
        data, _ = store.get(f"versions/{pointer['version']}/{name}")
        require(data is not None and len(data) <= static.MAX_ASSET_BYTES
                and hashlib.sha256(data).hexdigest() == pointer['hashes'][name], 'REMOTE_ASSET_MISMATCH')
        data.decode('utf-8')
    return {'pointer': pointer, 'pointer_tag': pointer_tag, 'backend': backend, 'backend_tag': backend_tag,
            'policy_sha256': digest(encoded(policy)), 'compatibility_sha256': digest(encoded(proof))}


def plan(client, controller, mode, store=None, policy=None, compatibility=None):
    require(mode in ('remote', 'embedded') and re.fullmatch('[a-f0-9]{40}', controller), 'MODE_REQUEST_INVALID')
    before = config_identity(configuration(client))
    result = {'mode': mode, 'controller_sha': controller, 'function': FUNCTION, 'before': before,
              'recovery_target': {'mode': 'embedded', 'package': before['package']}}
    if mode == 'remote':
        result.update(bucket=store.bucket, remote=remote_identity(store, policy, compatibility))
    return result


def confirmed(client, request, token, desired=None, wait=time.sleep):
    # A transport error may follow a committed configuration update.
    for _ in range(20):
        config = client.get_function_configuration(FunctionName=FUNCTION)
        variables = env(config)
        if config.get('LastUpdateStatus') != 'InProgress':
            require(config.get('State') == 'Active' and config.get('LastUpdateStatus') == 'Successful'
                    and config.get('CodeSha256') == request['before']['package']
                    and variables.get(RECEIPT) == token and variables.get(MODE) == request['mode']
                    and variables.get(BUCKET) == request.get('bucket')
                    and (desired is None or variables == desired), 'MODE_UPDATE_UNCONFIRMED')
            return config
        wait(1)
    raise DeliveryError('MODE_UPDATE_UNCONFIRMED')


def apply(client, controller, request, approval, store=None, policy=None, compatibility=None, wait=time.sleep,
          refresh_admission=None):
    require(isinstance(request, dict) and request.get('mode') in ('embedded', 'remote')
            and request.get('controller_sha') == controller and request.get('function') == FUNCTION
            and approval == digest(encoded(request)), 'MODE_APPROVAL_MISMATCH')
    mode = request['mode']
    # Remote mode shares the durable lock with the existing release controllers.
    # Emergency embedded mode depends only on the Lambda API.
    owner = digest(('frontend-mode:' + approval).encode())[:40]
    fresh_tag = store.acquire(owner) if mode == 'remote' else None
    try:
        current = configuration(client)
    except Exception:
        if fresh_tag is not None:
            store.release_if_owned(owner, expected_tag=fresh_tag)
        raise
    release = False
    try:
        if refresh_admission and mode == 'remote':
            release = fresh_tag is not None
            policy = refresh_admission()
            compatibility.policy = policy
            release = False
        observed = config_identity(current)
        variables = env(current)
        if variables.get(RECEIPT) == approval:
            release = False
            if mode == 'remote':
                require(store.bucket == request['bucket']
                        and remote_identity(store, policy, compatibility) == request['remote'], 'MODE_APPROVAL_STALE')
            result = confirmed(client, request, approval, wait=wait)
            release = True
            return result
        release = True
        require(observed == request['before']
                and request['recovery_target'] == {'mode': 'embedded', 'package': observed['package']},
                'MODE_APPROVAL_STALE')
        if mode == 'remote':
            require(store.bucket == request['bucket']
                    and remote_identity(store, policy, compatibility) == request['remote'], 'MODE_APPROVAL_STALE')
        desired = {**variables, MODE: mode, RECEIPT: approval}
        if mode == 'remote':
            desired[BUCKET] = request['bucket']
        else:
            desired.pop(BUCKET, None)
        release = False
        try:
            client.update_function_configuration(FunctionName=FUNCTION, RevisionId=observed['revision'],
                                                 Environment={'Variables': desired})
        except Exception as error:
            code = getattr(error, 'response', {}).get('Error', {}).get('Code')
            if code == 'PreconditionFailedException':
                release = True
                raise DeliveryError('MODE_APPROVAL_STALE') from error
            # Read back the owned receipt and code identity even if the SDK lost the response.
        result = confirmed(client, request, approval, desired, wait)
        release = True
        return result
    finally:
        if mode == 'remote' and release:
            store.release_if_owned(owner)


def verify_job(controller, environ):
    require(environ.get('GITHUB_REPOSITORY') == BACKEND_REPOSITORY
            and environ.get('GITHUB_REPOSITORY_ID') == BACKEND_ID and environ.get('GITHUB_REF') == REF
            and environ.get('GITHUB_WORKFLOW_REF') == WORKFLOW_REF
            and environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and controller == environ.get('GITHUB_SHA') == environ.get('GITHUB_WORKFLOW_SHA'),
            'UNTRUSTED_FRONTEND_MODE_WORKFLOW')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('plan', 'summarize', 'preflight', 'apply'))
    parser.add_argument('--mode', choices=('remote', 'embedded'))
    args = parser.parse_args()
    controller = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    if args.action != 'plan':
        verify_job(controller, os.environ)
        request = json.loads(os.environ['OPERATION'])
        approval = os.environ['APPROVAL']
        require(request.get('controller_sha') == controller and request.get('mode') in ('embedded', 'remote')
                and request.get('function') == FUNCTION and approval == digest(encoded(request)),
                'MODE_APPROVAL_MISMATCH')
        if args.action == 'summarize':
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
                summary.write('### Requested serving mode\n\n```json\n'
                              + json.dumps(request, indent=2) + '\n```\n')
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
                output.write(f"mode={request['mode']}\n")
            return
    else:
        require(args.mode is not None, 'MODE_REQUEST_INVALID')

    mode = args.mode if args.action == 'plan' else request['mode']
    if args.action == 'apply':
        require(os.environ.get('VALIDATED_MODE') == mode, 'MODE_APPROVAL_MISMATCH')
    import boto3
    from botocore.config import Config
    config = Config(retries={'total_max_attempts': 1}, connect_timeout=5, read_timeout=10)
    store = policy = compatibility = None
    if mode == 'remote':
        store = S3Store(boto3.client('s3', region_name='us-east-1', config=config), os.environ['RELEASE_BUCKET'])
        from .admission_registry import production_policy

        policy = production_policy(store)

        compatibility = CompatibilityVerifier(store, os.environ.get('FRONTEND_COMPATIBILITY_PUBLIC_KEY'), policy, settings(os.environ)[1])

    if args.action == 'preflight':
        require(mode == 'remote' and store.bucket == request.get('bucket')
                and remote_identity(store, policy, compatibility) == request.get('remote'), 'MODE_APPROVAL_STALE')
        return
    client = boto3.client('lambda', region_name='us-east-1', config=config)
    if args.action == 'plan':
        result = plan(client, controller, mode, store, policy, compatibility)
        print(json.dumps({'operation': result, 'approval': digest(encoded(result))}))
    else:
        apply(client, controller, request, approval, store, policy, compatibility,
              refresh_admission=(lambda: production_policy(store)) if mode == 'remote' else None)
        if mode == 'remote':
            from .workflow_entry import site_verifier
            site_verifier(os.environ.get('FRONTEND_SITE_ORIGIN'))(request['remote']['pointer'])
        print('Frontend serving mode confirmed')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Never leak Lambda environment or provider responses into job logs.
        code = str(error) if isinstance(error, DeliveryError) and re.fullmatch('[A-Z_]+', str(error)) else 'MODE_CONTROL_FAILED'
        raise SystemExit(code) from None
