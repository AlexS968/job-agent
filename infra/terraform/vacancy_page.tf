locals {
  embedded_page_manifest = jsondecode(file("${path.module}/../page/lambda/embedded-release.json"))
  embedded_page_assets = toset([
    "index.html", "app.js", "style.css", "read-recovery.js", "browser-session.js", "brand-icon.png.base64"
  ])
}

data "archive_file" "vacancy_page" {
  count       = var.enable_vacancy_page && !contains(keys(var.release_archive_paths), "page") ? 1 : 0
  type        = "zip"
  output_path = "${path.module}/.vacancy-page.zip"

  lifecycle {
    precondition {
      condition = (
        can(regex("^[0-9a-f]{40}$", local.embedded_page_manifest.sourceRevision)) &&
        local.embedded_page_manifest.apiContract == "job-agent-page-api-v1" &&
        toset(keys(local.embedded_page_manifest.files)) == local.embedded_page_assets &&
        alltrue([
          for name in local.embedded_page_assets :
          filesha256("${path.module}/../page/lambda/${name}") == lookup(local.embedded_page_manifest.files, name, "")
        ])
      )
      error_message = "The embedded page manifest does not match the assets in the page archive."
    }
  }
  source {
    content  = file("${path.module}/../page/lambda/handler.py")
    filename = "handler.py"
  }
  source {
    content  = file("${path.module}/../page/lambda/frontend_static.py")
    filename = "frontend_static.py"
  }
  source {
    content  = file("${path.module}/../page/lambda/embedded-release.json")
    filename = "embedded-release.json"
  }
  source {
    content  = file("${path.module}/../page/lambda/index.html")
    filename = "index.html"
  }
  source {
    content  = file("${path.module}/../page/lambda/read-recovery.js")
    filename = "read-recovery.js"
  }
  source {
    content  = file("${path.module}/../page/lambda/browser-session.js")
    filename = "browser-session.js"
  }
  source {
    content  = file("${path.module}/../page/lambda/app.js")
    filename = "app.js"
  }
  source {
    content  = file("${path.module}/../page/lambda/brand-icon.png.base64")
    filename = "brand-icon.png.base64"
  }
  source {
    content  = file("${path.module}/../page/lambda/style.css")
    filename = "style.css"
  }
}

resource "aws_cognito_user_pool" "page" {
  count                    = var.enable_vacancy_page ? 1 : 0
  name                     = "${var.name_prefix}-owner-page"
  user_pool_tier           = "LITE"
  mfa_configuration        = "ON"
  auto_verified_attributes = ["email"]
  username_attributes      = ["email"]
  deletion_protection      = "ACTIVE"

  software_token_mfa_configuration {
    enabled = true
  }
  admin_create_user_config {
    allow_admin_create_user_only = true
  }
  password_policy {
    minimum_length    = 14
    require_lowercase = true
    require_uppercase = true
    require_numbers   = true
    require_symbols   = true
  }
}

resource "aws_cognito_user_group" "owner" {
  count        = var.enable_vacancy_page ? 1 : 0
  name         = "job-agent-owner"
  user_pool_id = aws_cognito_user_pool.page[0].id
}

resource "aws_cognito_user_pool_domain" "page" {
  count        = var.enable_vacancy_page ? 1 : 0
  domain       = var.page_auth_domain_prefix
  user_pool_id = aws_cognito_user_pool.page[0].id
}

resource "aws_apigatewayv2_api" "page" {
  count         = var.enable_vacancy_page ? 1 : 0
  name          = "${var.name_prefix}-vacancies"
  protocol_type = "HTTP"
}

resource "aws_cognito_user_pool_client" "page" {
  count                         = var.enable_vacancy_page ? 1 : 0
  name                          = "${var.name_prefix}-browser"
  user_pool_id                  = aws_cognito_user_pool.page[0].id
  generate_secret               = false
  prevent_user_existence_errors = "ENABLED"
  supported_identity_providers  = ["COGNITO"]
  # Hosted code+PKCE and /oauth2/token refresh work without paid-tier rotation.
  explicit_auth_flows                  = ["ALLOW_USER_SRP_AUTH"]
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid"]
  callback_urls                        = ["${aws_apigatewayv2_api.page[0].api_endpoint}/auth/callback"]
  logout_urls                          = ["${aws_apigatewayv2_api.page[0].api_endpoint}/"]
  access_token_validity                = 1
  id_token_validity                    = 1
  refresh_token_validity               = 1
  refresh_token_rotation {
    feature                    = "DISABLED"
    retry_grace_period_seconds = 0
  }
  token_validity_units {
    access_token  = "hours"
    id_token      = "hours"
    refresh_token = "days"
  }
}

resource "aws_cloudwatch_log_group" "vacancy_page" {
  count             = var.enable_vacancy_page ? 1 : 0
  name              = "/aws/lambda/${var.name_prefix}-vacancies"
  retention_in_days = 7
}

resource "aws_iam_role" "vacancy_page" {
  count = var.enable_vacancy_page ? 1 : 0
  name  = "${var.name_prefix}-vacancy-reader"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy" "vacancy_page" {
  count = var.enable_vacancy_page ? 1 : 0
  name  = "read-current-vacancies"
  role  = aws_iam_role.vacancy_page[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["rds-data:ExecuteStatement"], Resource = aws_rds_cluster.db.arn },
      { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = var.page_reader_secret_arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.vacancy_page[0].arn}:*" }
    ]
  })
}

resource "aws_lambda_function" "vacancy_page" {
  count            = var.enable_vacancy_page ? 1 : 0
  function_name    = "${var.name_prefix}-vacancies"
  role             = aws_iam_role.vacancy_page[0].arn
  filename         = contains(keys(var.release_archive_paths), "page") ? var.release_archive_paths["page"] : data.archive_file.vacancy_page[0].output_path
  source_code_hash = contains(keys(var.release_archive_paths), "page") ? filebase64sha256(var.release_archive_paths["page"]) : data.archive_file.vacancy_page[0].output_base64sha256
  handler          = "handler.handler"
  runtime          = "python3.12"
  timeout          = 30
  memory_size      = 128
  environment {
    variables = {
      DB_CLUSTER_ARN             = aws_rds_cluster.db.arn
      DB_READER_SECRET_ARN       = var.page_reader_secret_arn
      COGNITO_ISSUER             = "https://cognito-idp.${var.aws_region}.amazonaws.com/${aws_cognito_user_pool.page[0].id}"
      COGNITO_CLIENT_ID          = aws_cognito_user_pool_client.page[0].id
      COGNITO_DOMAIN             = "https://${aws_cognito_user_pool_domain.page[0].domain}.auth.${var.aws_region}.amazoncognito.com"
      PAGE_URL                   = "${aws_apigatewayv2_api.page[0].api_endpoint}/"
      PAGE_FEEDBACK_ENABLED      = tostring(var.enable_vacancy_feedback)
      ACCOUNT_FOUNDATION_ENABLED = tostring(var.enable_account_foundation)
      LEGACY_FEEDBACK_OWNER_SUB  = var.legacy_feedback_owner_sub
    }
  }
  # These three keys belong to the separately approved mode controller.
  lifecycle {
    ignore_changes = [
      environment[0].variables["FRONTEND_SERVING_MODE"],
      environment[0].variables["FRONTEND_RELEASE_BUCKET"],
      environment[0].variables["FRONTEND_MODE_RECEIPT"]
    ]
  }
  depends_on = [aws_iam_role_policy.vacancy_page, aws_cloudwatch_log_group.vacancy_page]
}

resource "aws_apigatewayv2_integration" "page" {
  count                  = var.enable_vacancy_page ? 1 : 0
  api_id                 = aws_apigatewayv2_api.page[0].id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.vacancy_page[0].invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_authorizer" "page" {
  count                             = var.enable_vacancy_page ? 1 : 0
  api_id                            = aws_apigatewayv2_api.page[0].id
  authorizer_type                   = "REQUEST"
  name                              = "owner-session"
  authorizer_uri                    = aws_lambda_function.page_session[0].invoke_arn
  authorizer_payload_format_version = "2.0"
  enable_simple_responses           = true
  authorizer_result_ttl_in_seconds  = 0
  identity_sources                  = ["$request.header.Cookie"]
}

resource "aws_apigatewayv2_route" "page_assets" {
  for_each  = var.enable_vacancy_page ? toset(["/", "/app.js", "/read-recovery.js", "/browser-session.js", "/style.css", "/config"]) : toset([])
  api_id    = aws_apigatewayv2_api.page[0].id
  route_key = "GET ${each.value}"
  target    = "integrations/${aws_apigatewayv2_integration.page[0].id}"
}

resource "aws_apigatewayv2_route" "vacancies" {
  count              = var.enable_vacancy_page && var.page_access_enabled ? 1 : 0
  api_id             = aws_apigatewayv2_api.page[0].id
  route_key          = "GET /vacancies"
  target             = "integrations/${aws_apigatewayv2_integration.page[0].id}"
  authorization_type = "CUSTOM"
  authorizer_id      = aws_apigatewayv2_authorizer.page[0].id
}

resource "aws_apigatewayv2_route" "linkedin_observations" {
  count              = var.enable_vacancy_page && var.page_access_enabled ? 1 : 0
  api_id             = aws_apigatewayv2_api.page[0].id
  route_key          = "GET /linkedin"
  target             = "integrations/${aws_apigatewayv2_integration.page[0].id}"
  authorization_type = "CUSTOM"
  authorizer_id      = aws_apigatewayv2_authorizer.page[0].id
}

resource "aws_apigatewayv2_route" "vacancy_yield" {
  count              = var.enable_vacancy_page && var.page_access_enabled ? 1 : 0
  api_id             = aws_apigatewayv2_api.page[0].id
  route_key          = "GET /yield"
  target             = "integrations/${aws_apigatewayv2_integration.page[0].id}"
  authorization_type = "CUSTOM"
  authorizer_id      = aws_apigatewayv2_authorizer.page[0].id
}

resource "aws_apigatewayv2_route" "vacancy_quality" {
  count              = var.enable_vacancy_page && var.page_access_enabled ? 1 : 0
  api_id             = aws_apigatewayv2_api.page[0].id
  route_key          = "GET /quality"
  target             = "integrations/${aws_apigatewayv2_integration.page[0].id}"
  authorization_type = "CUSTOM"
  authorizer_id      = aws_apigatewayv2_authorizer.page[0].id
}

resource "aws_apigatewayv2_route" "source_report" {
  count              = var.enable_vacancy_page && var.page_access_enabled ? 1 : 0
  api_id             = aws_apigatewayv2_api.page[0].id
  route_key          = "GET /source-report"
  target             = "integrations/${aws_apigatewayv2_integration.page[0].id}"
  authorization_type = "CUSTOM"
  authorizer_id      = aws_apigatewayv2_authorizer.page[0].id
}

resource "aws_apigatewayv2_route" "market_analysis" {
  count              = var.enable_vacancy_page && var.page_access_enabled ? 1 : 0
  api_id             = aws_apigatewayv2_api.page[0].id
  route_key          = "GET /market-analysis"
  target             = "integrations/${aws_apigatewayv2_integration.page[0].id}"
  authorization_type = "CUSTOM"
  authorizer_id      = aws_apigatewayv2_authorizer.page[0].id
}

resource "aws_cloudwatch_log_group" "vacancy_feedback" {
  count             = var.enable_vacancy_feedback ? 1 : 0
  name              = "/aws/lambda/${var.name_prefix}-vacancy-feedback"
  retention_in_days = 7
}

resource "aws_iam_role" "vacancy_feedback" {
  count = var.enable_vacancy_feedback ? 1 : 0
  name  = "${var.name_prefix}-vacancy-feedback"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy" "vacancy_feedback" {
  count = var.enable_vacancy_feedback ? 1 : 0
  name  = "write-owner-feedback"
  role  = aws_iam_role.vacancy_feedback[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["rds-data:ExecuteStatement"], Resource = aws_rds_cluster.db.arn },
      { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = var.page_feedback_secret_arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.vacancy_feedback[0].arn}:*" }
    ]
  })
}

resource "aws_lambda_function" "vacancy_feedback" {
  count            = var.enable_vacancy_feedback ? 1 : 0
  function_name    = "${var.name_prefix}-vacancy-feedback"
  role             = aws_iam_role.vacancy_feedback[0].arn
  filename         = contains(keys(var.release_archive_paths), "page") ? var.release_archive_paths["page"] : data.archive_file.vacancy_page[0].output_path
  source_code_hash = contains(keys(var.release_archive_paths), "page") ? filebase64sha256(var.release_archive_paths["page"]) : data.archive_file.vacancy_page[0].output_base64sha256
  handler          = "handler.handler"
  runtime          = "python3.12"
  timeout          = 30
  memory_size      = 128
  environment {
    variables = {
      DB_CLUSTER_ARN             = aws_rds_cluster.db.arn
      COGNITO_ISSUER             = "https://cognito-idp.${var.aws_region}.amazonaws.com/${aws_cognito_user_pool.page[0].id}"
      DB_FEEDBACK_SECRET_ARN     = var.page_feedback_secret_arn
      PAGE_FEEDBACK_ENABLED      = tostring(var.enable_vacancy_feedback)
      ACCOUNT_FOUNDATION_ENABLED = tostring(var.enable_account_foundation)
    }
  }
  depends_on = [aws_iam_role_policy.vacancy_feedback, aws_cloudwatch_log_group.vacancy_feedback]
}

resource "aws_apigatewayv2_integration" "vacancy_feedback" {
  count                  = var.enable_vacancy_feedback ? 1 : 0
  api_id                 = aws_apigatewayv2_api.page[0].id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.vacancy_feedback[0].invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "vacancy_feedback" {
  count              = var.enable_vacancy_feedback ? 1 : 0
  api_id             = aws_apigatewayv2_api.page[0].id
  route_key          = "POST /feedback"
  target             = "integrations/${aws_apigatewayv2_integration.vacancy_feedback[0].id}"
  authorization_type = "CUSTOM"
  authorizer_id      = aws_apigatewayv2_authorizer.page[0].id
}

resource "aws_lambda_permission" "vacancy_feedback" {
  count         = var.enable_vacancy_feedback ? 1 : 0
  statement_id  = "AllowOwnerFeedbackHttpApi"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.vacancy_feedback[0].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.page[0].execution_arn}/*/POST/feedback"
}

resource "aws_apigatewayv2_stage" "page" {
  count       = var.enable_vacancy_page ? 1 : 0
  api_id      = aws_apigatewayv2_api.page[0].id
  name        = "$default"
  auto_deploy = true
  default_route_settings {
    throttling_burst_limit = 10
    throttling_rate_limit  = 2
  }
  dynamic "route_settings" {
    for_each = var.enable_telegram_transport ? [aws_apigatewayv2_route.telegram_webhook[0].route_key] : []
    content {
      route_key              = route_settings.value
      throttling_burst_limit = 5
      throttling_rate_limit  = 2
    }
  }
}

resource "aws_lambda_permission" "page" {
  count         = var.enable_vacancy_page ? 1 : 0
  statement_id  = "AllowVacancyHttpApi"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.vacancy_page[0].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.page[0].execution_arn}/*/*"
}
