"""Keep provider credentials in the scheduled task's execution boundary, never the task role."""
from pathlib import Path
import re
import unittest
from test_scheduler_pass_roles import resource

ROOT = Path(__file__).resolve().parents[1]


def verify_scope(source):
    task = resource(source, "aws_ecs_task_definition", "batch_pipeline")
    execution = resource(source, "aws_iam_role_policy", "batch_execution")
    application = resource(source, "aws_iam_role_policy", "batch_pipeline")
    secret = re.search(r'name\s*=\s*"BRIGHTDATA_API_TOKEN"\s*,\s*valueFrom\s*=\s*"\$\{(var\.[a-z_]+)\}:api_key::"', task)
    if not secret:
        raise AssertionError("Provider token is not injected through an existing JSON secret")
    reference = secret.group(1)
    if reference not in execution or reference in application:
        raise AssertionError("Secret retrieval must be scoped to the execution role")
    if not re.search(r'var\.enable_linkedin_enrichment\s*\?\s*\['+re.escape(reference)+r'\]', execution):
        raise AssertionError("Provider secret grant must be gated by explicit enablement")


class EnrichmentSecretScopeTest(unittest.TestCase):
    def test_injected_provider_secret_has_only_conditional_execution_access(self):
        verify_scope((ROOT / "sqs.tf").read_text())

    def test_removed_execution_permission_or_task_role_access_is_detected(self):
        source = (ROOT / "sqs.tf").read_text()
        execution = resource(source, "aws_iam_role_policy", "batch_execution")
        invalid = source.replace(execution, execution.replace("var.brightdata_api_key_secret_arn", "var.unrelated_secret_arn"))
        with self.assertRaises(AssertionError):
            verify_scope(invalid)
        application = resource(source, "aws_iam_role_policy", "batch_pipeline")
        invalid = source.replace(application, application.replace('Statement = [{', 'Statement = [{ Effect="Allow", Action=["secretsmanager:GetSecretValue"], Resource=var.brightdata_api_key_secret_arn }, {'))
        with self.assertRaises(AssertionError):
            verify_scope(invalid)
