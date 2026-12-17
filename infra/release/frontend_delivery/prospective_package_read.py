"""Trusted pre-browser read of exact private objects, with process-only credentials."""
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, build_opener

from ..core import LAMBDAS, ReleaseError, package
from .core import digest, require
from .prospective_probe import PACKAGES, materialize_unchanged
from .workflow_entry import NoRedirect


def reconstruct_page(key, output, expected):
    """Reuse a reconstructed page only when it is identical to the deployed ZIP."""
    revision = key.split('/')[1]
    _, _, location, names = LAMBDAS['page']
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        source = root / location
        source.mkdir(parents=True)
        for name in names:
            data = subprocess.run(['git', 'show', f'{revision}:{location}/{name}'],
                                  capture_output=True, timeout=10)
            if data.returncode:
                return False
            (source / name).write_bytes(data.stdout)
        zip_path = root / 'page.zip'
        try:
            package(root, 'page', zip_path)
        except (ReleaseError, ValueError, OSError):
            return False
        raw = zip_path.read_bytes()
        if digest(raw) != expected:
            return False
        with output.open('xb') as destination:
            destination.write(raw)
        return True


def fetch_unchanged(identity, directory):
    paths = []
    remaining = dict(identity['sources'])
    for name in PACKAGES:
        source = identity['sources'][name]
        if 'object_key' in source:
            path = source['object_key']
            require(re.fullmatch(r'runs/[a-f0-9]{40}/' + name + r'\.zip', path),
                    'PROSPECTIVE_PACKAGE_LINEAGE_UNAVAILABLE')
            if name == 'page' and reconstruct_page(path, directory / 'page.zip', identity['packages'][name]):
                remaining[name] = {}
            else:
                paths.append('release/' + path)
    if not paths:
        return
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config
    bucket = os.environ['RELEASE_BUCKET']
    role = os.environ['PACKAGE_READER_ARN']
    require(role == 'arn:aws:iam::212857059160:role/job-agent-release-prospective-package-read',
            'PROSPECTIVE_READER_INVALID')
    request = Request(os.environ['ACTIONS_ID_TOKEN_REQUEST_URL'] + '&audience=sts.amazonaws.com',
                      headers={'Authorization': 'Bearer ' + os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']})
    with build_opener(NoRedirect()).open(request, timeout=10) as response:
        token = json.loads(response.read(16385))['value']
    session_policy = dict(Version='2012-10-17', Statement=[dict(
        Effect='Allow', Action='s3:GetObject', Resource=['arn:aws:s3:::' + bucket + '/' + path for path in paths])])
    config = Config(region_name='us-east-1', retries={'total_max_attempts': 1}, connect_timeout=5, read_timeout=20)
    sts = boto3.client('sts', config=config.merge(Config(signature_version=UNSIGNED)))
    creds = sts.assume_role_with_web_identity(RoleArn=role, RoleSessionName='prospective-package-read',
        WebIdentityToken=token, DurationSeconds=900, Policy=json.dumps(session_policy))['Credentials']
    s3 = boto3.client('s3', config=config, aws_access_key_id=creds['AccessKeyId'],
        aws_secret_access_key=creds['SecretAccessKey'], aws_session_token=creds['SessionToken'])
    materialize_unchanged({**identity, 'sources': remaining}, directory, lambda key: s3.get_object(Bucket=bucket, Key=key)['Body'])
