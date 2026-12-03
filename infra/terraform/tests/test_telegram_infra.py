"""Offline contract checks for the gated Telegram infrastructure."""

import pathlib
import re
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
TELEGRAM = (ROOT / "telegram.tf").read_text()
VARIABLES = (ROOT / "variables.tf").read_text()
STAGE = (ROOT / "vacancy_page.tf").read_text()
OUTPUTS = (ROOT / "outputs.tf").read_text()


def block(kind, name, source=TELEGRAM, subtype=None):
    if kind == "variable":
        pattern = rf'variable "{name}" \{{'
    else:
        type_pattern = re.escape(subtype) if subtype else '[^"]+'
        pattern = rf'{kind} "{type_pattern}" "{name}" \{{'
    match = re.search(pattern, source)
    if not match:
        raise AssertionError(f"missing {kind} {name}")
    depth = 1
    index = match.end()
    while depth:
        depth += (source[index] == "{") - (source[index] == "}")
        index += 1
    return source[match.end():index - 1]


class TelegramInfraTest(unittest.TestCase):
    def test_flags_and_dependencies(self):
        for name in ("enable_telegram_resources", "enable_telegram_transport"):
            value = block("variable", name, VARIABLES)
            self.assertIn("type", value)
            self.assertRegex(value, r"default\s+= false")
        self.assertIn("!var.enable_telegram_transport || var.enable_telegram_resources", VARIABLES)
        self.assertIn("!var.enable_telegram_resources || (var.enable_vacancy_page && var.enable_data_api)", VARIABLES)
        self.assertIn('^[1-9][0-9]{0,18}$', VARIABLES)
        self.assertIn("9223372036854775807", VARIABLES)
        self.assertIn("secretsmanager:us-east-1", VARIABLES)
        self.assertIn("data.aws_caller_identity.current.account_id", block("resource", "telegram_worker", subtype="aws_lambda_function"))

    def test_gates_and_website_stage(self):
        for kind, name in (
            ("data", "telegram_ingress"), ("data", "telegram_worker"),
            ("resource", "telegram_source"), ("resource", "telegram_dlq"),
            ("resource", "telegram_ingress"), ("resource", "telegram_worker"),
            ("resource", "telegram_dlq_visible"), ("resource", "telegram_source_age"),
            ("resource", "telegram_api_5xx"),
        ):
            self.assertIn("var.enable_telegram_resources ? 1 : 0", block(kind, name))
        self.assertIn("var.enable_telegram_resources ? 1 : 0", block("resource", "telegram_worker"))
        self.assertIn("var.enable_telegram_transport ? 1 : 0", block("resource", "telegram_webhook", subtype="aws_apigatewayv2_route"))
        self.assertIn("var.enable_telegram_transport ? 1 : 0", block("resource", "telegram_ingress", subtype="aws_lambda_permission"))
        mapping = block("resource", "telegram_worker", subtype="aws_lambda_event_source_mapping")
        self.assertIn("enabled", mapping)
        self.assertIn("var.enable_telegram_transport", mapping)
        stage = block("resource", "page", STAGE, subtype="aws_apigatewayv2_stage")
        self.assertRegex(stage, r"default_route_settings\s*\{[^}]*throttling_burst_limit = 10[^}]*throttling_rate_limit\s+= 2")
        self.assertIn("var.enable_telegram_transport ? [aws_apigatewayv2_route.telegram_webhook[0].route_key] : []", stage)
        self.assertIn("throttling_burst_limit = 5", stage)
        self.assertIn("throttling_rate_limit  = 2", stage)

    def test_route_lambdas_and_runtime_environment(self):
        route = block("resource", "telegram_webhook")
        self.assertIn('POST /telegram/webhook', route)
        self.assertIn('authorization_type = "NONE"', route)
        permission = block("resource", "telegram_ingress", subtype="aws_lambda_permission")
        self.assertIn('source_account', permission)
        self.assertIn('/$default/POST/telegram/webhook', permission)
        for name, handler, timeout, memory in (("telegram_ingress", "telegram_ingress.lambda_handler", 15, 128), ("telegram_worker", "telegram_worker.lambda_handler", 60, 256)):
            function = block("resource", name, subtype="aws_lambda_function")
            self.assertIn(f'handler          = "{handler}"', function)
            self.assertIn('runtime          = "python3.12"', function)
            self.assertIn(f'timeout          = {timeout}', function)
            self.assertIn(f'memory_size      = {memory}', function)
        ingress = block("resource", "telegram_ingress", subtype="aws_lambda_function")
        worker = block("resource", "telegram_worker", subtype="aws_lambda_function")
        for key in ("TELEGRAM_BOT_ID", "TELEGRAM_WEBHOOK_SECRET_PARAMETER", "TELEGRAM_ADMISSION_PARAMETER", "TELEGRAM_QUEUE_URL"):
            self.assertIn(key, ingress)
        for key in ("TELEGRAM_BOT_ID", "TELEGRAM_BOT_TOKEN_PARAMETER", "TELEGRAM_CLUSTER_ARN", "TELEGRAM_DATABASE", "TELEGRAM_WORKER_SECRET_ARN", "TELEGRAM_QUEUE_URL"):
            self.assertIn(key, worker)
        for name in ("bot-token", "webhook-secret", "admission"):
            self.assertIn(f'/job-agent/telegram/{name}', TELEGRAM)
        self.assertNotIn('resource "aws_ssm_parameter"', TELEGRAM)

    def test_iam_queues_mapping_alarms_and_outputs(self):
        ingress = block("resource", "telegram_ingress", subtype="aws_iam_role_policy")
        worker = block("resource", "telegram_worker", subtype="aws_iam_role_policy")
        self.assertIn('ssm:GetParameters', ingress)
        self.assertIn('sqs:SendMessage', ingress)
        for forbidden in ('secretsmanager:', 'rds-data:', 'telegram_bot_token_parameter_arn'):
            self.assertNotIn(forbidden, ingress)
        for allowed in ('ssm:GetParameter', 'secretsmanager:GetSecretValue', 'rds-data:ExecuteStatement', 'sqs:ReceiveMessage', 'sqs:DeleteMessage', 'sqs:GetQueueAttributes', 'sqs:ChangeMessageVisibility'):
            self.assertIn(allowed, worker)
        self.assertNotIn('telegram_webhook_secret_parameter_arn', worker)
        self.assertNotIn('telegram_admission_parameter_arn', worker)
        for name, retention in (("telegram_source", 345600), ("telegram_dlq", 1209600)):
            queue = block("resource", name, subtype="aws_sqs_queue")
            self.assertIn('fifo_queue', queue)
            self.assertIn('content_based_deduplication = false', queue)
            self.assertIn('sqs_managed_sse_enabled', queue)
            self.assertIn(f'message_retention_seconds', queue)
            self.assertIn(str(retention), queue)
        self.assertRegex(TELEGRAM, r'visibility_timeout_seconds\s+= 360')
        self.assertIn('maxReceiveCount     = 6', TELEGRAM)
        self.assertIn('redrivePermission = "byQueue"', TELEGRAM)
        self.assertEqual(2, TELEGRAM.count('Sid       = "DenyInsecureTransport"'))
        self.assertRegex(TELEGRAM, r'batch_size\s+= 1')
        self.assertIn('maximum_concurrency = 2', TELEGRAM)
        self.assertIn('ReportBatchItemFailures', TELEGRAM)
        self.assertIn('aws_iam_role_policy.telegram_worker', TELEGRAM)
        for metric in ('ApproximateNumberOfMessagesVisible', 'ApproximateAgeOfOldestMessage', 'metric_name         = "5xx"'):
            self.assertIn(metric, TELEGRAM)
        self.assertEqual(3, TELEGRAM.count('treat_missing_data  = "notBreaching"'))
        self.assertNotIn('alarm_actions', TELEGRAM)
        for output in ('telegram_webhook_url', 'telegram_source_queue_url', 'telegram_dlq_url', 'telegram_worker_mapping_id', 'telegram_parameter_names', 'telegram_parameter_arns'):
            self.assertIn(f'output "{output}"', OUTPUTS)


if __name__ == "__main__":
    unittest.main()
