resource "aws_sqs_queue" "vacancy_dlq" {
  count                     = var.enable_sqs ? 1 : 0
  name                      = "${var.name_prefix}-vacancy-dlq"
  message_retention_seconds = 604800
  sqs_managed_sse_enabled   = true
  tags                      = { Name = "${var.name_prefix}-vacancy-dlq" }
}

resource "aws_sqs_queue" "vacancy" {
  count                      = var.enable_sqs ? 1 : 0
  name                       = "${var.name_prefix}-vacancy"
  message_retention_seconds  = 345600
  visibility_timeout_seconds = 120
  receive_wait_time_seconds  = 10
  sqs_managed_sse_enabled    = true
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.vacancy_dlq[0].arn
    maxReceiveCount     = 3
  })
  tags = { Name = "${var.name_prefix}-vacancy" }
}

resource "aws_sqs_queue_redrive_allow_policy" "vacancy" {
  count     = var.enable_sqs ? 1 : 0
  queue_url = aws_sqs_queue.vacancy_dlq[0].id
  redrive_allow_policy = jsonencode({
    redrivePermission = "byQueue"
    sourceQueueArns   = [aws_sqs_queue.vacancy[0].arn]
  })
}

resource "aws_sqs_queue_policy" "vacancy_tls" {
  count     = var.enable_sqs ? 1 : 0
  queue_url = aws_sqs_queue.vacancy[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "sqs:*"
      Resource  = aws_sqs_queue.vacancy[0].arn
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

resource "aws_sqs_queue_policy" "vacancy_dlq_tls" {
  count     = var.enable_sqs ? 1 : 0
  queue_url = aws_sqs_queue.vacancy_dlq[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "sqs:*"
      Resource  = aws_sqs_queue.vacancy_dlq[0].arn
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

resource "aws_iam_role" "sqs_producer" {
  count = var.enable_sqs ? 1 : 0
  name  = "${var.name_prefix}-sqs-producer"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "sqs_producer" {
  count = var.enable_sqs ? 1 : 0
  name  = "${var.name_prefix}-send-vacancy"
  role  = aws_iam_role.sqs_producer[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["sqs:SendMessage"]
      Resource = aws_sqs_queue.vacancy[0].arn
    }]
  })
}

resource "aws_iam_role" "sqs_consumer" {
  count              = var.enable_sqs ? 1 : 0
  name               = "${var.name_prefix}-sqs-consumer"
  assume_role_policy = aws_iam_role.sqs_producer[0].assume_role_policy
}

resource "aws_iam_role_policy" "sqs_consumer" {
  count = var.enable_sqs ? 1 : 0
  name  = "${var.name_prefix}-receive-vacancy"
  role  = aws_iam_role.sqs_consumer[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["sqs:ReceiveMessage", "sqs:DeleteMessage"]
      Resource = aws_sqs_queue.vacancy[0].arn
    }]
  })
}

resource "aws_ecs_task_definition" "sqs_producer" {
  count                    = var.enable_sqs ? 1 : 0
  family                   = "${var.name_prefix}-sqs-produce"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.sqs_producer[0].arn
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }
  container_definitions = jsonencode([{
    name      = "job-agent"
    image     = "${aws_ecr_repository.app.repository_url}@${var.image_digest}"
    essential = true
    command   = ["--mode=sqs-produce", "--limit=20"]
    environment = concat(local.common_environment, [
      { name = "DB_USER", value = "job_agent_app" },
      { name = "SPRING_PROFILES_ACTIVE", value = "cloud-app" },
      { name = "JOBAGENT_SQS_ENABLED", value = "true" },
      { name = "JOBAGENT_SQS_QUEUEURL", value = aws_sqs_queue.vacancy[0].id }
    ])
    secrets          = [{ name = "DB_PASSWORD", valueFrom = "${var.app_db_secret_arn}:password::" }]
    logConfiguration = local.log_configuration
    stopTimeout      = 120
  }])
  depends_on = [aws_iam_role_policy.execution, aws_iam_role_policy.sqs_producer]
}

resource "aws_ecs_task_definition" "sqs_consumer" {
  count                    = var.enable_sqs ? 1 : 0
  family                   = "${var.name_prefix}-sqs-consume"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.sqs_consumer[0].arn
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }
  container_definitions = jsonencode([{
    name      = "job-agent"
    image     = "${aws_ecr_repository.app.repository_url}@${var.image_digest}"
    essential = true
    command   = ["--mode=sqs-consume", "--limit=20"]
    environment = concat(local.common_environment, [
      { name = "DB_USER", value = "job_agent_app" },
      { name = "SPRING_PROFILES_ACTIVE", value = "cloud-app" },
      { name = "JOBAGENT_SQS_ENABLED", value = "true" },
      { name = "JOBAGENT_SQS_QUEUEURL", value = aws_sqs_queue.vacancy[0].id }
    ])
    secrets          = [{ name = "DB_PASSWORD", valueFrom = "${var.app_db_secret_arn}:password::" }]
    logConfiguration = local.log_configuration
    stopTimeout      = 120
  }])
  depends_on = [aws_iam_role_policy.execution, aws_iam_role_policy.sqs_consumer]
}

resource "aws_iam_role" "sqs_evaluation_execution" {
  count              = var.enable_sqs_evaluation ? 1 : 0
  name               = "${var.name_prefix}-sqs-evaluation-execution"
  assume_role_policy = aws_iam_role.execution.assume_role_policy
}

resource "aws_iam_role_policy" "sqs_evaluation_execution" {
  count = var.enable_sqs_evaluation ? 1 : 0
  name  = "${var.name_prefix}-sqs-evaluation-pull-logs-secrets"
  role  = aws_iam_role.sqs_evaluation_execution[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*"
      },
      {
        Effect   = "Allow", Action = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"]
        Resource = aws_ecr_repository.app.arn
      },
      {
        Effect   = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.task.arn}:*"
      },
      {
        Effect   = "Allow", Action = ["secretsmanager:GetSecretValue"]
        Resource = [var.app_db_secret_arn, var.evaluation_profile_secret_arn]
      }
    ]
  })
}

resource "aws_ecs_task_definition" "sqs_evaluation" {
  count                    = var.enable_sqs_evaluation ? 1 : 0
  family                   = "${var.name_prefix}-sqs-evaluate"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = aws_iam_role.sqs_evaluation_execution[0].arn
  task_role_arn            = aws_iam_role.sqs_consumer[0].arn
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }
  container_definitions = jsonencode([{
    name      = "job-agent"
    image     = "${aws_ecr_repository.app.repository_url}@${var.image_digest}"
    essential = true
    command   = ["--mode=sqs-evaluate", "--limit=1"]
    environment = concat(local.common_environment, [
      { name = "DB_USER", value = "job_agent_app" },
      { name = "SPRING_PROFILES_ACTIVE", value = "cloud-app" },
      { name = "JOBAGENT_SQS_ENABLED", value = "true" },
      { name = "JOBAGENT_SQS_QUEUEURL", value = aws_sqs_queue.vacancy[0].id }
    ])
    secrets = [
      { name = "DB_PASSWORD", valueFrom = "${var.app_db_secret_arn}:password::" },
      { name = "JOBAGENT_EVALUATION_PROFILE_JSON", valueFrom = var.evaluation_profile_secret_arn }
    ]
    logConfiguration = local.log_configuration
    stopTimeout      = 120
  }])
  depends_on = [aws_iam_role_policy.sqs_evaluation_execution, aws_iam_role_policy.sqs_consumer]
}

resource "aws_iam_role" "batch_pipeline" {
  count              = var.enable_batch_pipeline ? 1 : 0
  name               = "${var.name_prefix}-batch-pipeline"
  assume_role_policy = aws_iam_role.execution.assume_role_policy
}

resource "aws_iam_role_policy" "batch_pipeline" {
  count = var.enable_batch_pipeline ? 1 : 0
  name  = "${var.name_prefix}-batch-sqs"
  role  = aws_iam_role.batch_pipeline[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat([{
      Effect   = "Allow"
      Action   = ["sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
      Resource = aws_sqs_queue.vacancy[0].arn
      }], var.llm_secret_arn == null ? [] : [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = var.llm_secret_arn
    }])
  })
}

resource "aws_iam_role" "batch_execution" {
  count              = var.enable_scheduled_batch ? 1 : 0
  name               = "${var.name_prefix}-batch-execution"
  assume_role_policy = aws_iam_role.execution.assume_role_policy
}

resource "aws_iam_role_policy" "batch_execution" {
  count = var.enable_scheduled_batch ? 1 : 0
  name  = "${var.name_prefix}-batch-pull-logs-private-profiles"
  role  = aws_iam_role.batch_execution[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*"
      },
      {
        Effect   = "Allow", Action = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"]
        Resource = aws_ecr_repository.app.arn
      },
      {
        Effect   = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.task.arn}:*"
      },
      {
        Effect = "Allow", Action = ["secretsmanager:GetSecretValue"]
        Resource = concat([var.app_db_secret_arn, var.evaluation_profile_secret_arn,
          var.scheduled_de_profile_secret_arn, var.scheduled_at_profile_secret_arn, var.gmail_modify_secret_arn],
          var.enable_source_discovery ? [var.tavily_api_key_secret_arn] : [],
        var.enable_linkedin_enrichment ? [var.brightdata_api_key_secret_arn] : [])
      }
    ]
  })
}

resource "aws_ecs_task_definition" "batch_pipeline" {
  lifecycle {
    precondition {
      condition     = !var.enable_linkedin_enrichment || (var.enable_scheduled_batch && var.brightdata_api_key_secret_arn != null && var.linkedin_enrichment_since != null && var.brightdata_billing_reviewed_on != null)
      error_message = "Enrichment requires scheduled batch, the private API-key secret ARN, a since instant and billing review date."
    }
  }
  count                    = var.enable_batch_pipeline ? 1 : 0
  family                   = "${var.name_prefix}-batch-pipeline"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = var.enable_scheduled_batch ? aws_iam_role.batch_execution[0].arn : aws_iam_role.sqs_evaluation_execution[0].arn
  task_role_arn            = aws_iam_role.batch_pipeline[0].arn
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }
  container_definitions = jsonencode([{
    name      = "job-agent"
    image     = "${aws_ecr_repository.app.repository_url}@${var.image_digest}"
    essential = true
    command   = ["--mode=batch-pipeline", "--max-events=50", "--duration-seconds=900", "--shortlist-limit=20"]
    environment = concat(local.common_environment, [
      { name = "DB_USER", value = "job_agent_app" },
      { name = "SPRING_PROFILES_ACTIVE", value = "cloud-app" },
      { name = "JOBAGENT_SQS_ENABLED", value = "true" },
      { name = "JOBAGENT_SQS_QUEUEURL", value = aws_sqs_queue.vacancy[0].id }
      ], var.enable_scheduled_batch ? [
      { name = "JOBAGENT_SCHEDULED_ENABLED", value = "true" },
      { name = "JOBAGENT_LLM_SECRET_ARN", value = var.llm_secret_arn != null ? var.llm_secret_arn : "" },
      { name = "JOBAGENT_LINKEDIN_ENRICHMENT_ENABLED", value = tostring(var.enable_linkedin_enrichment) },
      { name = "JOBAGENT_LINKEDIN_ENRICHMENT_SINCE", value = coalesce(var.linkedin_enrichment_since, "disabled") },
      { name = "JOBAGENT_LINKEDIN_ENRICHMENT_BILLING_REVIEWED_ON", value = coalesce(var.brightdata_billing_reviewed_on, "disabled") },
      { name = "JOBAGENT_GMAIL_CUTOVER", value = "true" },
      { name = "JOBAGENT_GMAIL_OVERLAP_SECONDS", value = tostring(var.gmail_overlap_seconds) },
      { name = "JOBAGENT_DISCOVERY_ENABLED", value = tostring(var.enable_source_discovery) },
      { name = "JOBAGENT_DISCOVERY_REVIEWED_ON", value = var.source_discovery_reviewed_on != null ? var.source_discovery_reviewed_on : "" }
    ] : [])
    secrets = concat([
      { name = "DB_PASSWORD", valueFrom = "${var.app_db_secret_arn}:password::" },
      { name = "JOBAGENT_EVALUATION_PROFILE_JSON", valueFrom = var.evaluation_profile_secret_arn }
      ], var.enable_scheduled_batch ? [
      { name = "JOBAGENT_SCHEDULED_DE_PROFILE_JSON", valueFrom = var.scheduled_de_profile_secret_arn },
      { name = "JOBAGENT_SCHEDULED_AT_PROFILE_JSON", valueFrom = var.scheduled_at_profile_secret_arn },
      { name = "JOBAGENT_GMAIL_OAUTH_JSON", valueFrom = var.gmail_modify_secret_arn }
      ] : [], var.enable_source_discovery ? [
      { name = "TAVILY_API_KEY", valueFrom = var.tavily_api_key_secret_arn }
      ] : [], var.enable_linkedin_enrichment ? [
      { name = "BRIGHTDATA_API_TOKEN", valueFrom = "${var.brightdata_api_key_secret_arn}:api_key::" }
    ] : [])
    logConfiguration = local.log_configuration
    stopTimeout      = 120
  }])
  depends_on = [aws_iam_role_policy.sqs_evaluation_execution, aws_iam_role_policy.batch_pipeline,
  aws_iam_role_policy.batch_execution]
}
