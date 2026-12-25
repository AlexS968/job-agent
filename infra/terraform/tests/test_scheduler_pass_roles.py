"""Guard the scheduled ECS task roles against a stale Scheduler PassRole policy."""

from __future__ import annotations

from pathlib import Path
import re
import unittest


TERRAFORM = Path(__file__).resolve().parents[1]
ROLE_ARN = r"aws_iam_role\.[a-z_]+\[0\]\.arn"


def resource(source: str, kind: str, name: str) -> str:
    match = re.search(
        rf'^resource "{re.escape(kind)}" "{re.escape(name)}" \{{(.*?)^\}}',
        source,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        raise AssertionError(f"Missing {kind}.{name} resource")
    return match.group(1)


def scheduled_roles(task_source: str) -> set[str]:
    task = resource(task_source, "aws_ecs_task_definition", "batch_pipeline")
    execution = re.search(
        rf"^\s*execution_role_arn\s*=\s*var\.enable_scheduled_batch\s*\?\s*({ROLE_ARN})\s*:",
        task,
        re.MULTILINE,
    )
    task_role = re.search(rf"^\s*task_role_arn\s*=\s*({ROLE_ARN})", task, re.MULTILINE)
    if not execution or not task_role:
        raise AssertionError("Scheduled task roles could not be identified")
    return {execution.group(1), task_role.group(1)}


def pass_roles(policy_source: str) -> set[str]:
    policy = resource(policy_source, "aws_iam_role_policy", "batch_scheduler")
    statement = re.search(
        r'Action\s*=\s*\["iam:PassRole"\]\s*'
        r'Resource\s*=\s*\[([^\n]+)\]\s*'
        r'Condition\s*=\s*\{\s*StringEquals\s*=\s*\{\s*'
        r'"iam:PassedToService"\s*=\s*"ecs-tasks.amazonaws.com"',
        policy,
    )
    if not statement:
        raise AssertionError("Scheduler PassRole statement or ECS service condition is missing")
    roles = re.findall(ROLE_ARN, statement.group(1))
    if len(roles) != 2 or len(set(roles)) != 2:
        raise AssertionError("Scheduler must pass exactly two distinct roles")
    return set(roles)


def hcl_tokens(source: str) -> list[str]:
    # Ignore formatting outside strings while preserving exact IAM action and resource literals.
    return re.findall(r'"(?:\\.|[^"\\])*"|[A-Za-z0-9_]+|[^\s]', source)


class SchedulerPassRolesTest(unittest.TestCase):
    def test_scheduler_policy_matches_scheduled_task_roles(self):
        task_source = (TERRAFORM / "sqs.tf").read_text()
        policy_source = (TERRAFORM / "scheduled_batch.tf").read_text()
        self.assertEqual(scheduled_roles(task_source), pass_roles(policy_source))

    def test_previous_evaluation_execution_role_mismatch_is_detected(self):
        task_source = (TERRAFORM / "sqs.tf").read_text()
        policy_source = (TERRAFORM / "scheduled_batch.tf").read_text()
        stale = policy_source.replace(
            "aws_iam_role.batch_execution[0].arn",
            "aws_iam_role.sqs_evaluation_execution[0].arn",
        )
        self.assertNotEqual(scheduled_roles(task_source), pass_roles(stale))

    def test_broadened_pass_role_service_is_rejected(self):
        policy_source = (TERRAFORM / "scheduled_batch.tf").read_text()
        broadened = policy_source.replace('"ecs-tasks.amazonaws.com"', '"scheduler.amazonaws.com"')
        with self.assertRaisesRegex(AssertionError, "ECS service condition"):
            pass_roles(broadened)

    def test_only_unified_schedule_can_launch_collection(self):
        batch = resource((TERRAFORM / "scheduled_batch.tf").read_text(), "aws_scheduler_schedule", "batch")
        standalone = resource((TERRAFORM / "gmail_cutover.tf").read_text(), "aws_scheduler_schedule", "gmail_cutover")
        self.assertRegex(batch, r'schedule_expression\s*=\s*"cron\(0 19 \? \* MON-FRI \*\)"')
        self.assertRegex(batch, r'schedule_expression_timezone\s*=\s*"Europe/Berlin"')
        self.assertRegex(batch, r'task_count\s*=\s*1\b')
        self.assertRegex(batch, r'maximum_retry_attempts\s*=\s*0\b')
        self.assertNotIn("JOBAGENT_GMAIL_OAUTH_JSON", batch)
        self.assertIn('["--mode=scheduled-batch"]', batch)
        self.assertRegex(standalone, r'state\s*=\s*"DISABLED"')
        self.assertIn("dead_letter_config { arn = aws_sqs_queue.batch_launch_dlq[0].arn }", batch)

    def test_gmail_secret_injection_is_scoped_to_execution_role(self):
        source = (TERRAFORM / "sqs.tf").read_text()
        task = resource(source, "aws_ecs_task_definition", "batch_pipeline")
        execution = resource(source, "aws_iam_role_policy", "batch_execution")
        application = resource(source, "aws_iam_role_policy", "batch_pipeline")
        self.assertIn('role  = aws_iam_role.batch_execution[0].id', execution)
        self.assertRegex(execution, r'"secretsmanager:GetSecretValue"\]\s+Resource = concat\(\[[^\]]+var.gmail_modify_secret_arn\]')
        self.assertIn('{ name = "JOBAGENT_GMAIL_OAUTH_JSON", valueFrom = var.gmail_modify_secret_arn }', task)
        self.assert_batch_application_policy(application, (TERRAFORM / "variables.tf").read_text())
        self.assertNotIn("JOBAGENT_REPORT_", task)

    def assert_batch_application_policy(self, application, variables):
        # Compare the complete policy to deny additional statements, wildcard actions/resources,
        # removal of SQS permissions, or an unconditional Secrets Manager grant.
        expected = """
          count = var.enable_batch_pipeline ? 1 : 0
          name = "${var.name_prefix}-batch-sqs"
          role = aws_iam_role.batch_pipeline[0].id
          policy = jsonencode({
            Version = "2012-10-17"
            Statement = concat([{
              Effect = "Allow"
              Action = ["sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
              Resource = aws_sqs_queue.vacancy[0].arn
            }], var.llm_secret_arn == null ? [] : [{
              Effect = "Allow"
              Action = ["secretsmanager:GetSecretValue"]
              Resource = var.llm_secret_arn
            }])
          })
        """
        self.assertEqual(hcl_tokens(expected), hcl_tokens(application))
        secret = re.search(r'^variable "llm_secret_arn" \{(.*?)^\}', variables, re.MULTILINE | re.DOTALL)
        self.assertIsNotNone(secret, "Missing exact LLM secret ARN variable")
        self.assertRegex(secret.group(1), re.compile(r'^\s*default\s*=\s*null\s*$', re.MULTILINE))
        condition = ('var.llm_secret_arn == null ? true : '
                     'can(regex("^arn:aws:secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:[A-Za-z0-9/_+=.@-]+$", var.llm_secret_arn))')
        self.assertRegex(secret.group(1), re.compile(r'^\s*condition\s*=\s*' + re.escape(condition) + r'\s*$', re.MULTILINE))

    def test_application_policy_rejects_broadened_or_missing_permissions(self):
        application = resource((TERRAFORM / "sqs.tf").read_text(), "aws_iam_role_policy", "batch_pipeline")
        variables = (TERRAFORM / "variables.tf").read_text()
        for original, altered in (
            ('["secretsmanager:GetSecretValue"]', '["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]'),
            ('"secretsmanager:GetSecretValue"', '"secretsmanager:*"'),
            ('Resource = var.llm_secret_arn', 'Resource = "*"'),
            ('Resource = var.llm_secret_arn', 'Resource = [var.llm_secret_arn, var.gmail_modify_secret_arn]'),
            ('var.llm_secret_arn == null ? [] : ', ''),
            ('"sqs:DeleteMessage", ', ''),
            ('Resource = var.llm_secret_arn', 'Resource = var.llm_secret_arn\n    }, { Effect = "Allow", Action = ["*"], Resource = "*"'),
        ):
            with self.subTest(altered=altered):
                self.assertIn(original, application)
                with self.assertRaises(AssertionError):
                    self.assert_batch_application_policy(application.replace(original, altered), variables)
        with self.assertRaises(AssertionError):
            self.assert_batch_application_policy(application, variables.replace('[A-Za-z0-9/_+=.@-]+$', '.*$'))

    def test_email_resources_are_gone_and_failure_logs_remain(self):
        source = "\n".join(file.read_text() for file in TERRAFORM.glob("*.tf"))
        self.assertNotRegex(source, r'aws_sns_|(?i:sns:Publish)')
        failures = resource(source, "aws_cloudwatch_event_target", "batch_task_failed")
        self.assertIn("aws_cloudwatch_log_group.batch_task_failures[0].arn", failures)
        self.assertIn("aws_cloudwatch_log_resource_policy.batch_task_failures", failures)


if __name__ == "__main__":
    unittest.main()
