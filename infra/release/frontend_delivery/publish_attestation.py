"""Publish a verified, signed A9 result into its immutable pair-specific slot."""
import base64
import os

import boto3
from botocore.config import Config
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from .attestation_intake import BackendGitHub, DeploymentReader
from .compatibility import receipt_key, settings, signing_revision
from .core import encoded, require, strict_json
from .seal_compatibility import seal_verified
from .store import S3Store


def main():
    pins = strict_json(os.environ['PINS'])
    revision = signing_revision(os.environ, pins['probe_sha'])
    _, workflow = settings(os.environ)
    private = load_pem_private_key(os.environ.pop('FRONTEND_SIGNING_KEY').encode(), password=None)
    public = private.public_key().public_bytes_raw()
    require(public == base64.b64decode(os.environ['FRONTEND_COMPATIBILITY_PUBLIC_KEY'], validate=True),
            'UNEXPECTED_SIGNING_KEY')
    client = boto3.client('s3', region_name='us-east-1', config=Config(retries={'total_max_attempts': 1}))
    bucket = os.environ['RELEASE_BUCKET']
    envelope = seal_verified(BackendGitHub(), DeploymentReader(client, bucket), private, revision,
                             workflow, pins['run_id'], pins['attempt'], pins['artifact_id'])
    pair = envelope['receipt']['pair']
    require(pair['archive_sha256'] == pins['archive_sha256'], 'SIGNING_ARCHIVE_CHANGED')
    slot = receipt_key(pair, revision, workflow, public)
    S3Store(client, bucket).immutable(slot, encoded(envelope))
    print(encoded({'candidate': pair['candidate'], 'backend': pair['backend']['revision'],
                   'archive_sha256': pair['archive_sha256'], 'probe_sha': revision}).decode())


if __name__ == '__main__':
    main()
