# Manual stored-only task. No schedule or provider/mail credentials.
resource "aws_iam_role" "stored_reassessment_execution" {
  count = var.enable_runtime && var.enable_scheduled_batch ? 1 : 0
  name  = "${var.name_prefix}-stored-reassessment-execution"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "stored_reassessment_execution" {
  count = var.enable_runtime && var.enable_scheduled_batch ? 1 : 0
  role  = aws_iam_role.stored_reassessment_execution[0].id
  name  = "stored-db-profiles-pull-logs"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
      { Effect = "Allow", Action = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"], Resource = aws_ecr_repository.app.arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.task.arn}:*" },
      { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = [var.app_db_secret_arn, var.scheduled_de_profile_secret_arn, var.scheduled_at_profile_secret_arn] }
    ]
  })
}

resource "aws_ecs_task_definition" "stored_reassessment" {
  count                    = var.enable_runtime && var.enable_scheduled_batch ? 1 : 0
  family                   = "${var.name_prefix}-stored-reassessment"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = aws_iam_role.stored_reassessment_execution[0].arn
  task_role_arn            = aws_iam_role.task.arn
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }
  container_definitions = jsonencode([{
    name      = "job-agent"
    image     = "${aws_ecr_repository.app.repository_url}@${var.image_digest}"
    essential = true
    # No unbounded/default work: missing explicit selector/bounds fails pre-startup.
    command = ["--mode=evaluate-rules"]
    environment = concat(local.common_environment, [
      { name = "DB_USER", value = "job_agent_app" },
      { name = "SPRING_PROFILES_ACTIVE", value = "cloud-app" },
      { name = "JOBAGENT_SQS_ENABLED", value = "false" },
      { name = "JOBAGENT_SCHEDULED_ENABLED", value = "false" },
      { name = "JOBAGENT_GMAIL_CUTOVER", value = "false" },
      { name = "JOBAGENT_LINKEDIN_ENRICHMENT_ENABLED", value = "false" },
      { name = "JOBAGENT_DISCOVERY_ENABLED", value = "false" }
    ])
    secrets = [
      { name = "DB_PASSWORD", valueFrom = "${var.app_db_secret_arn}:password::" },
      { name = "JOBAGENT_SCHEDULED_DE_PROFILE_JSON", valueFrom = var.scheduled_de_profile_secret_arn },
      { name = "JOBAGENT_SCHEDULED_AT_PROFILE_JSON", valueFrom = var.scheduled_at_profile_secret_arn }
    ]
    logConfiguration = local.log_configuration
    stopTimeout      = 30
  }])
  depends_on = [aws_iam_role_policy.stored_reassessment_execution]
}

output "stored_reassessment_task_definition_arn" {
  value = var.enable_runtime && var.enable_scheduled_batch ? aws_ecs_task_definition.stored_reassessment[0].arn : null
}

output "stored_reassessment_execution_role_arn" {
  value = var.enable_runtime && var.enable_scheduled_batch ? aws_iam_role.stored_reassessment_execution[0].arn : null
}

output "stored_reassessment_task_role_arn" {
  value = var.enable_runtime && var.enable_scheduled_batch ? aws_iam_role.task.arn : null
}
