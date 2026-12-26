variable "custom_domain_primary" {
  description = "Set false only for staged installation using the deployed Session package."
  type        = bool
  default     = true
  nullable    = false
}

locals {
  jobs_host   = "jobs.alexsablin.dev"
  jobs_origin = "https://${local.jobs_host}"
  website_url = var.enable_vacancy_page ? "${var.custom_domain_primary ? local.jobs_origin : aws_apigatewayv2_api.page[0].api_endpoint}/" : null
}

resource "aws_acm_certificate" "jobs" {
  count             = var.enable_vacancy_page ? 1 : 0
  domain_name       = local.jobs_host
  validation_method = "DNS"
}

# The owner maintains the validation CNAME in Porkbun, including for renewal.
resource "aws_acm_certificate_validation" "jobs" {
  count           = var.enable_vacancy_page ? 1 : 0
  certificate_arn = aws_acm_certificate.jobs[0].arn

  timeouts {
    create = "45m"
  }
}

resource "aws_apigatewayv2_domain_name" "jobs" {
  count       = var.enable_vacancy_page ? 1 : 0
  domain_name = local.jobs_host

  domain_name_configuration {
    certificate_arn = aws_acm_certificate_validation.jobs[0].certificate_arn
    endpoint_type   = "REGIONAL"
    security_policy = "TLS_1_2"
  }
}

resource "aws_apigatewayv2_api_mapping" "jobs" {
  count       = var.enable_vacancy_page ? 1 : 0
  api_id      = aws_apigatewayv2_api.page[0].id
  domain_name = aws_apigatewayv2_domain_name.jobs[0].domain_name
  stage       = aws_apigatewayv2_stage.page[0].name
}
