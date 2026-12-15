"""Sign only a successful report acquired from the pinned backend workflow."""
import argparse
import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .attestation_intake import BackendGitHub, DeploymentReader, deployment_snapshot, freeze, receipt_report
from .compatibility import DOMAIN, INVALID, settings, signing_revision, subject, receipt_key
from .core import digest, encoded, require
from .probe import fixture_hashes


def seal_verified(client, store, private_key, revision, workflow_id, run_id, attempt, artifact_id):
    require(isinstance(private_key, Ed25519PrivateKey), INVALID)
    report, publication = receipt_report(client, revision, workflow_id, run_id, attempt, artifact_id)
    backend, etag, journal = deployment_snapshot(store)
    pair = report['pair']
    require(subject(pair['candidate'], pair['archive_sha256'], backend, etag, pair['served_hashes'],
                    digest(encoded(journal))) == pair, INVALID)
    require(report['fixtures'] == fixture_hashes(backend['revision']), INVALID)
    document = {'receipt': report, 'publication': publication}
    return {**document, 'signature': base64.b64encode(private_key.sign(DOMAIN + encoded(document))).decode()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='operation', required=True)
    freezer = commands.add_parser('freeze')
    freezer.add_argument('--output', type=Path, required=True)
    signer = commands.add_parser('sign')
    for name in ('run-id', 'attempt', 'artifact-id'):
        signer.add_argument('--' + name, type=int, required=True)
    signer.add_argument('--probe-sha', required=True)
    for name in ('private-key', 'output'):
        signer.add_argument('--' + name, type=Path, required=True)
    options = parser.parse_args()
    import boto3
    from botocore.config import Config
    store = DeploymentReader(boto3.client('s3', region_name='us-east-1', config=Config(
        retries={'total_max_attempts': 1}, connect_timeout=5, read_timeout=10)), os.environ['RELEASE_BUCKET'])
    if options.operation == 'freeze':
        print(freeze(store, options.output))
        return
    revision = signing_revision(os.environ, options.probe_sha)
    _, workflow_id = settings(os.environ)
    key = load_pem_private_key(options.private_key.read_bytes(), password=None)
    envelope = seal_verified(BackendGitHub(), store, key, revision, workflow_id,
                             options.run_id, options.attempt, options.artifact_id)
    with options.output.open('xb') as output:
        output.write(encoded(envelope) + b'\n')
    print(receipt_key(envelope['receipt']['pair'], revision, workflow_id, key.public_key().public_bytes_raw()))


if __name__ == '__main__':
    main()
