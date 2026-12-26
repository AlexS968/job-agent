# B2c-1 provisions dormant connection transport. Operator-owned parameter values stay outside Terraform.
locals {
  telegram_bot_token_parameter_name      = "/job-agent/telegram/bot-token"
  telegram_webhook_secret_parameter_name = "/job-agent/telegram/webhook-secret"
  telegram_admission_parameter_name      = "/job-agent/telegram/admission"
  telegram_bot_token_parameter_arn       = "arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:parameter${local.telegram_bot_token_parameter_name}"
  telegram_webhook_secret_parameter_arn  = "arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:parameter${local.telegram_webhook_secret_parameter_name}"
  telegram_admission_parameter_arn       = "arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:parameter${local.telegram_admission_parameter_name}"
  telegram_ingress_function_name         = "${var.name_prefix}-telegram-ingress"
  telegram_worker_function_name          = "${var.name_prefix}-telegram-worker"
}

data "archive_file" "telegram_ingress" {
  count       = var.enable_telegram_resources && !contains(keys(var.release_archive_paths), "ingress") ? 1 : 0
  type        = "zip"
  output_path = "${path.module}/.telegram-ingress.zip"
  source {
    content  = file("${path.module}/../telegram/telegram_ingress.py")
    filename = "telegram_ingress.py"
  }
  source {
    content  = file("${path.module}/../telegram/telegram_shared.py")
    filename = "telegram_shared.py"
  }
}

data "archive_file" "telegram_worker" {
  count       = var.enable_telegram_resources && !contains(keys(var.release_archive_paths), "worker") ? 1 : 0
  type        = "zip"
  output_path = "${path.module}/.telegram-worker.zip"
  source {
    content  = file("${path.module}/../telegram/telegram_worker.py")
    filename = "telegram_worker.py"
  }
  source {
    content  = file("${path.module}/../telegram/telegram_shared.py")
    filename = "telegram_shared.py"
  }
  source {
    content  = file("${path.module}/../telegram/telegram_http.py")
    filename = "telegram_http.py"
  }
  source {
    content  = file("${path.module}/../telegram/telegram_messages.py")
    filename = "telegram_messages.py"
  }
  source {
    content  = file("${path.module}/../telegram/telegram_browsing.py")
    filename = "telegram_browsing.py"
  }
  source {
    content  = file("${path.module}/../telegram/telegram_digest.py")
    filename = "telegram_digest.py"
  }
  source {
    content  = file("${path.module}/../telegram/telegram_decisions.py")
    filename = "telegram_decisions.py"
  }
}

resource "aws_sqs_queue" "telegram_dlq" {
  count                       = var.enable_telegram_resources ? 1 : 0
  name                        = "${var.name_prefix}-telegram-dlq.fifo"
  fifo_queue                  = true
  content_based_deduplication = false
  message_retention_seconds   = 1209600
  sqs_managed_sse_enabled     = true
}

resource "aws_sqs_queue" "telegram_source" {
  count                       = var.enable_telegram_resources ? 1 : 0
  name                        = "${var.name_prefix}-telegram.fifo"
  fifo_queue                  = true
  content_based_deduplication = false
  message_retention_seconds   = 345600
  visibility_timeout_seconds  = 360
  receive_wait_time_seconds   = 10
  sqs_managed_sse_enabled     = true
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.telegram_dlq[0].arn
    maxReceiveCount     = 6
  })
}

resource "aws_sqs_queue_redrive_allow_policy" "telegram" {
  count     = var.enable_telegram_resources ? 1 : 0
  queue_url = aws_sqs_queue.telegram_dlq[0].id
  redrive_allow_policy = jsonencode({
    redrivePermission = "byQueue"
    sourceQueueArns   = [aws_sqs_queue.telegram_source[0].arn]
  })
}

resource "aws_sqs_queue_policy" "telegram_source_tls" {
  count     = var.enable_telegram_resources ? 1 : 0
  queue_url = aws_sqs_queue.telegram_source[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "sqs:*"
      Resource  = aws_sqs_queue.telegram_source[0].arn
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

resource "aws_sqs_queue_policy" "telegram_dlq_tls" {
  count     = var.enable_telegram_resources ? 1 : 0
  queue_url = aws_sqs_queue.telegram_dlq[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "sqs:*"
      Resource  = aws_sqs_queue.telegram_dlq[0].arn
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

resource "aws_cloudwatch_log_group" "telegram_ingress" {
  count             = var.enable_telegram_resources ? 1 : 0
  name              = "/aws/lambda/${local.telegram_ingress_function_name}"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "telegram_worker" {
  count             = var.enable_telegram_resources ? 1 : 0
  name              = "/aws/lambda/${local.telegram_worker_function_name}"
  retention_in_days = 14
}

resource "aws_iam_role" "telegram_ingress" {
  count = var.enable_telegram_resources ? 1 : 0
  name  = "${var.name_prefix}-telegram-ingress"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy" "telegram_ingress" {
  count = var.enable_telegram_resources ? 1 : 0
  name  = "telegram-ingress-only"
  role  = aws_iam_role.telegram_ingress[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ssm:GetParameters"], Resource = [local.telegram_webhook_secret_parameter_arn, local.telegram_admission_parameter_arn] },
      { Effect = "Allow", Action = ["sqs:SendMessage"], Resource = aws_sqs_queue.telegram_source[0].arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.telegram_ingress[0].arn}:*" }
    ]
  })
}

resource "aws_iam_role" "telegram_worker" {
  count = var.enable_telegram_resources ? 1 : 0
  name  = "${var.name_prefix}-telegram-worker"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy" "telegram_worker" {
  count = var.enable_telegram_resources ? 1 : 0
  name  = "telegram-worker-only"
  role  = aws_iam_role.telegram_worker[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ssm:GetParameter"], Resource = local.telegram_bot_token_parameter_arn },
      { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = var.telegram_worker_secret_arn },
      { Effect = "Allow", Action = ["rds-data:ExecuteStatement"], Resource = aws_rds_cluster.db.arn },
      { Effect = "Allow", Action = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility"], Resource = aws_sqs_queue.telegram_source[0].arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.telegram_worker[0].arn}:*" }
    ]
  })
}

resource "aws_lambda_function" "telegram_ingress" {
  count                          = var.enable_telegram_resources ? 1 : 0
  reserved_concurrent_executions = var.release_telegram_ingress_concurrency
  function_name                  = local.telegram_ingress_function_name
  role                           = aws_iam_role.telegram_ingress[0].arn
  filename                       = contains(keys(var.release_archive_paths), "ingress") ? var.release_archive_paths["ingress"] : data.archive_file.telegram_ingress[0].output_path
  source_code_hash               = contains(keys(var.release_archive_paths), "ingress") ? filebase64sha256(var.release_archive_paths["ingress"]) : data.archive_file.telegram_ingress[0].output_base64sha256
  handler                        = "telegram_ingress.lambda_handler"
  runtime                        = "python3.12"
  timeout                        = 15
  memory_size                    = 128
  environment {
    variables = {
      TELEGRAM_BOT_ID                   = var.telegram_bot_id
      TELEGRAM_WEBHOOK_SECRET_PARAMETER = local.telegram_webhook_secret_parameter_name
      TELEGRAM_ADMISSION_PARAMETER      = local.telegram_admission_parameter_name
      TELEGRAM_QUEUE_URL                = aws_sqs_queue.telegram_source[0].id
    }
  }
  depends_on = [aws_iam_role_policy.telegram_ingress, aws_cloudwatch_log_group.telegram_ingress, aws_lambda_function.telegram_worker]
}

resource "aws_lambda_function" "telegram_worker" {
  count            = var.enable_telegram_resources ? 1 : 0
  function_name    = local.telegram_worker_function_name
  role             = aws_iam_role.telegram_worker[0].arn
  filename         = contains(keys(var.release_archive_paths), "worker") ? var.release_archive_paths["worker"] : data.archive_file.telegram_worker[0].output_path
  source_code_hash = contains(keys(var.release_archive_paths), "worker") ? filebase64sha256(var.release_archive_paths["worker"]) : data.archive_file.telegram_worker[0].output_base64sha256
  handler          = "telegram_worker.lambda_handler"
  runtime          = "python3.12"
  timeout          = 60
  memory_size      = 256
  environment {
    variables = {
      TELEGRAM_BOT_ID              = var.telegram_bot_id
      TELEGRAM_BOT_TOKEN_PARAMETER = local.telegram_bot_token_parameter_name
      TELEGRAM_CLUSTER_ARN         = aws_rds_cluster.db.arn
      TELEGRAM_DATABASE            = "job_agent"
      TELEGRAM_WEBSITE_URL         = local.website_url
      TELEGRAM_WORKER_SECRET_ARN   = var.telegram_worker_secret_arn
      TELEGRAM_QUEUE_URL           = aws_sqs_queue.telegram_source[0].id
    }
  }
  lifecycle {
    precondition {
      condition     = try(split(":", var.telegram_worker_secret_arn)[4], "") == data.aws_caller_identity.current.account_id
      error_message = "The worker credential ARN must belong to the current reviewed AWS account."
    }
  }
  # Do not publish new links before the Session package supports their origin.
  depends_on = [aws_iam_role_policy.telegram_worker, aws_cloudwatch_log_group.telegram_worker, aws_lambda_function.page_session]
}

resource "aws_apigatewayv2_integration" "telegram_ingress" {
  count                  = var.enable_telegram_resources ? 1 : 0
  api_id                 = aws_apigatewayv2_api.page[0].id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.telegram_ingress[0].invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "telegram_webhook" {
  count              = var.enable_telegram_transport ? 1 : 0
  api_id             = aws_apigatewayv2_api.page[0].id
  route_key          = "POST /telegram/webhook"
  target             = "integrations/${aws_apigatewayv2_integration.telegram_ingress[0].id}"
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "telegram_ingress" {
  count          = var.enable_telegram_transport ? 1 : 0
  statement_id   = "AllowTelegramWebhookHttpApi"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.telegram_ingress[0].function_name
  principal      = "apigateway.amazonaws.com"
  source_account = data.aws_caller_identity.current.account_id
  source_arn     = "${aws_apigatewayv2_api.page[0].execution_arn}/$default/POST/telegram/webhook"
}

resource "aws_lambda_event_source_mapping" "telegram_worker" {
  count                   = var.enable_telegram_resources ? 1 : 0
  event_source_arn        = aws_sqs_queue.telegram_source[0].arn
  function_name           = aws_lambda_function.telegram_worker[0].arn
  batch_size              = 1
  function_response_types = ["ReportBatchItemFailures"]
  enabled                 = var.enable_telegram_transport && var.release_telegram_mapping_enabled
  scaling_config {
    maximum_concurrency = 2
  }
  depends_on = [aws_iam_role_policy.telegram_worker, aws_sqs_queue_policy.telegram_source_tls, aws_lambda_function.telegram_worker]
}

resource "aws_cloudwatch_metric_alarm" "telegram_dlq_visible" {
  count               = var.enable_telegram_resources ? 1 : 0
  alarm_name          = "${var.name_prefix}-telegram-dlq-visible"
  alarm_description   = "Telegram DLQ has visible messages; inspect the retained receipt and queue state."
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.telegram_dlq[0].name }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "notBreaching"
}

resource "aws_cloudwatch_metric_alarm" "telegram_source_age" {
  count               = var.enable_telegram_resources ? 1 : 0
  alarm_name          = "${var.name_prefix}-telegram-source-age"
  alarm_description   = "Telegram source backlog exceeds ten minutes; inspect activation and worker state."
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateAgeOfOldestMessage"
  dimensions          = { QueueName = aws_sqs_queue.telegram_source[0].name }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 2
  comparison_operator = "GreaterThanThreshold"
  threshold           = 600
  treat_missing_data  = "notBreaching"
}

resource "aws_cloudwatch_metric_alarm" "telegram_api_5xx" {
  count               = var.enable_telegram_resources ? 1 : 0
  alarm_name          = "${var.name_prefix}-telegram-api-5xx"
  alarm_description   = "Existing HTTP API stage returned a server error; this may include website routes."
  namespace           = "AWS/ApiGateway"
  metric_name         = "5xx"
  dimensions          = { ApiId = aws_apigatewayv2_api.page[0].id, Stage = aws_apigatewayv2_stage.page[0].name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "notBreaching"
}
