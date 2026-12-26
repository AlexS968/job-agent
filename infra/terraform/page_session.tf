# Sessions never use the database roles or wake Aurora.
resource "aws_dynamodb_table" "page_sessions" {
  count        = var.enable_vacancy_page ? 1 : 0
  name         = "${var.name_prefix}-page-sessions"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  attribute {
    name = "pk"
    type = "S"
  }
  ttl {
    attribute_name = "ttl"
    enabled        = true
  }
  server_side_encryption {
    enabled = true
  }
}

resource "aws_cloudwatch_log_group" "page_session" {
  count             = var.enable_vacancy_page ? 1 : 0
  name              = "/aws/lambda/${var.name_prefix}-page-session"
  retention_in_days = 14
}

resource "aws_iam_role" "page_session" {
  count = var.enable_vacancy_page ? 1 : 0
  name  = "${var.name_prefix}-page-session"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "page_session" {
  count = var.enable_vacancy_page ? 1 : 0
  role  = aws_iam_role.page_session[0].id
  name  = "session-items-only"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      # Transaction authorization is based on its constituent item operations.
      { Effect = "Allow", Action = ["dynamodb:GetItem", "dynamodb:PutItem"], Resource = aws_dynamodb_table.page_sessions[0].arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.page_session[0].arn}:*" }
    ]
  })
}

resource "aws_lambda_function" "page_session" {
  count            = var.enable_vacancy_page ? 1 : 0
  function_name    = "${var.name_prefix}-page-session"
  role             = aws_iam_role.page_session[0].arn
  filename         = contains(keys(var.release_archive_paths), "session") ? var.release_archive_paths["session"] : "${path.module}/../page/session/.session.zip"
  source_code_hash = filebase64sha256(contains(keys(var.release_archive_paths), "session") ? var.release_archive_paths["session"] : "${path.module}/../page/session/.session.zip")
  handler          = "session_handler.handler"
  runtime          = "python3.12"
  architectures    = ["x86_64"]
  memory_size      = 256
  timeout          = 30
  environment {
    variables = merge({
      SESSION_TABLE     = aws_dynamodb_table.page_sessions[0].name
      COGNITO_CLIENT_ID = aws_cognito_user_pool_client.page[0].id
      COGNITO_DOMAIN    = "https://${aws_cognito_user_pool_domain.page[0].domain}.auth.${var.aws_region}.amazoncognito.com"
      COGNITO_ISSUER    = "https://cognito-idp.${var.aws_region}.amazonaws.com/${aws_cognito_user_pool.page[0].id}"
      PAGE_URL          = aws_apigatewayv2_api.page[0].api_endpoint
    }, var.custom_domain_primary ? { CUSTOM_ORIGIN = local.jobs_origin } : {})
  }
  depends_on = [aws_iam_role_policy.page_session, aws_cloudwatch_log_group.page_session]
}

resource "aws_apigatewayv2_integration" "page_session" {
  count                  = var.enable_vacancy_page ? 1 : 0
  api_id                 = aws_apigatewayv2_api.page[0].id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.page_session[0].invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "page_session" {
  for_each = var.enable_vacancy_page ? toset([
    "POST /auth/login", "GET /auth/callback", "GET /session", "POST /auth/refresh", "POST /logout"
  ]) : toset([])
  api_id    = aws_apigatewayv2_api.page[0].id
  route_key = each.value
  target    = "integrations/${aws_apigatewayv2_integration.page_session[0].id}"
}

resource "aws_lambda_permission" "page_session_routes" {
  for_each      = var.enable_vacancy_page ? toset(["POST/auth/login", "GET/auth/callback", "GET/session", "POST/auth/refresh", "POST/logout"]) : toset([])
  statement_id  = "Gateway-${replace(each.value, "/", "-")}"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.page_session[0].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.page[0].execution_arn}/*/${each.value}"
}

resource "aws_lambda_permission" "page_session_authorizer" {
  count         = var.enable_vacancy_page ? 1 : 0
  statement_id  = "GatewayAuthorizer"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.page_session[0].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.page[0].execution_arn}/authorizers/${aws_apigatewayv2_authorizer.page[0].id}"
}
