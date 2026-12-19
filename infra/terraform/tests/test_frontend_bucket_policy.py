"""Evaluate the real Terraform policy with synthetic account and bucket inputs."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from infra.release.core import ReleaseError, plan_scope

TERRAFORM = Path(__file__).resolve().parents[1]
STAGED = json.loads((Path(__file__).with_name('fixtures') / 'frontend_bucket_policy_staged.json').read_text())


def policy_module():
    storage = (TERRAFORM / 'storage.tf').read_text()
    resource = storage.split('resource "aws_s3_bucket_policy" "private_tls" {', 1)[1].split('\n}', 1)[0]
    if 'policy     = jsonencode(local.private_bucket_policy)' not in resource:
        raise AssertionError('The real bucket policy must use the evaluated policy expression')
    locals_block = 'locals {' + storage.split('locals {', 1)[1].split('\n}', 1)[0] + '\n}'
    # Substitute only the two AWS-derived inputs. Terraform evaluates the actual
    # HCL policy and stage selection without a provider, backend or AWS calls.
    locals_block = locals_block.replace('aws_s3_bucket.private.arn', 'var.synthetic_bucket_arn')
    locals_block = locals_block.replace('data.aws_caller_identity.current.account_id', 'var.synthetic_account_id')
    variables = (TERRAFORM / 'variables.tf').read_text()
    stage = 'variable "frontend_bucket_policy_stage" {' + variables.split('variable "frontend_bucket_policy_stage" {', 1)[1].split('\n}', 1)[0] + '\n}'
    return '\n'.join((locals_block, stage,
        'variable "synthetic_bucket_arn" { default = "arn:aws:s3:::job-agent-test-private" }',
        'variable "synthetic_account_id" { default = "123456789012" }')) + '\n'


def evaluate(stage=None):
    with tempfile.TemporaryDirectory() as name:
        (Path(name) / 'main.tf').write_text(policy_module())
        command = ['terraform', 'console', '-no-color']
        if stage is not None:
            command.append('-var=frontend_bucket_policy_stage=' + stage)
        result = subprocess.run(command, cwd=name, input='jsonencode(local.private_bucket_policy)\n',
                                text=True, capture_output=True, timeout=20,
                                env={**os.environ, 'CHECKPOINT_DISABLE': '1', 'TF_IN_AUTOMATION': '1'})
    return result


def rendered(stage=None):
    result = evaluate(stage)
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(json.loads(result.stdout))


class FrontendBucketPolicyTest(unittest.TestCase):
    def test_exact_staged_and_final_documents(self):
        self.assertEqual(16, len(STAGED['Statement']))
        self.assertEqual(STAGED, rendered())
        self.assertEqual(STAGED, rendered('staged'))
        final = copy.deepcopy(STAGED)
        for statement in final['Statement']:
            if statement['Sid'] in ('DenyVersionWritesOutsidePromotion', 'DenyPointerWritesOutsidePromotion'):
                statement['Condition']['ArnNotEquals']['aws:PrincipalArn'] = 'arn:aws:iam::123456789012:role/job-agent-frontend-deploy'
        self.assertEqual(final, rendered('final'))

    def test_invalid_stage_is_rejected(self):
        result = evaluate('unreviewed')
        self.assertNotEqual(0, result.returncode)
        self.assertIn('The frontend bucket policy stage must be staged or final', result.stderr)

    def test_production_plan_guard_still_rejects_bucket_policy_update(self):
        resource = {'address': 'aws_s3_bucket_policy.private_tls', 'type': 'aws_s3_bucket_policy',
                    'mode': 'managed', 'change': {'actions': ['update']}}
        plan = {'configuration': {'root_module': {'resources': []}}, 'resource_changes': [resource]}
        with self.assertRaisesRegex(ReleaseError, 'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED'):
            plan_scope(plan, {'components': ['infrastructure']})
        resource['change']['actions'] = ['no-op']
        self.assertEqual([], plan_scope(plan, {'components': ['infrastructure']}))
