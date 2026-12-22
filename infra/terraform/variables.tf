variable "aws_region" {
  description = "Approved deployment region."
  type        = string
  default     = "us-east-1"
  validation {
    condition     = var.aws_region == "us-east-1"
    error_message = "Phase 5A is reviewed only for us-east-1."
  }
}

variable "enable_vacancy_page" {
  description = "Opt in to the owner-only read page and Aurora Data API. Defaults off."
  type        = bool
  default     = false
}

variable "enable_data_api" {
  description = "Separate reviewed prerequisite: enable Data API before creating the dedicated reader role."
  type        = bool
  default     = false
}

variable "enable_telegram_resources" {
  description = "Provision dormant Telegram connection infrastructure; disabling it later destroys retained queues and logs."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_telegram_resources || (var.enable_vacancy_page && var.enable_data_api)
    error_message = "Telegram resources require the existing vacancy page API and Aurora Data API."
  }
}

variable "enable_telegram_transport" {
  description = "Activate only the Telegram webhook route, invoke permission and existing worker mapping."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_telegram_transport || var.enable_telegram_resources
    error_message = "Telegram transport activation requires provisioned resources."
  }
}

variable "telegram_bot_id" {
  description = "Independently verified canonical numeric bot ID; never use a fabricated value."
  type        = string
  default     = null
  validation {
    condition = !var.enable_telegram_resources || (
      can(regex("^[1-9][0-9]{0,18}$", var.telegram_bot_id)) &&
      try(tonumber(coalesce(var.telegram_bot_id, "0")), 0) <= 9223372036854775807
    )
    error_message = "Provisioned Telegram resources require a verified positive signed-64-bit bot ID without leading zeros."
  }
}

variable "telegram_worker_secret_arn" {
  description = "Reviewed dedicated worker DB credential ARN; no secret value enters Terraform."
  type        = string
  default     = null
  validation {
    condition = !var.enable_telegram_resources || can(regex(
      "^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:[A-Za-z0-9/_+=.@-]+-[A-Za-z0-9]{6}$",
      var.telegram_worker_secret_arn
    ))
    error_message = "Provisioned Telegram resources require a us-east-1 Secrets Manager worker secret ARN."
  }
}

variable "page_access_enabled" {
  description = "Remove the protected read route on rollback without deleting the protected Cognito pool."
  type        = bool
  default     = true
}

variable "page_auth_domain_prefix" {
  description = "Globally unique Cognito classic hosted-UI prefix; set in ignored tfvars."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_vacancy_page || (var.page_auth_domain_prefix != null && can(regex("^[a-z][a-z0-9-]{5,50}$", var.page_auth_domain_prefix)))
    error_message = "Enabled vacancy page needs a unique Cognito domain prefix."
  }
}

variable "page_reader_secret_arn" {
  description = "Existing Secrets Manager secret for a dedicated SELECT-only database role. No value enters Terraform."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_vacancy_page || (var.page_reader_secret_arn != null && can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.page_reader_secret_arn)))
    error_message = "Enabled vacancy page needs a dedicated reader secret ARN."
  }
}

variable "enable_vacancy_feedback" {
  description = "Opt in to the owner-only feedback write route after its dedicated database role and secret are reviewed."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_vacancy_feedback || (var.enable_vacancy_page && var.page_access_enabled && var.enable_data_api)
    error_message = "Feedback requires the protected page and Data API."
  }
}

variable "enable_account_foundation" {
  description = "Activate owner account/grant checks only after V34, verified owner bootstrap and narrow function grants."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_account_foundation || (var.enable_vacancy_page && var.enable_vacancy_feedback)
    error_message = "Account checks require the protected vacancy page and feedback route."
  }
}

variable "page_feedback_secret_arn" {
  description = "Existing Secrets Manager secret for the INSERT-only feedback database role; values stay outside Terraform."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_vacancy_feedback || (var.page_feedback_secret_arn != null && can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.page_feedback_secret_arn)))
    error_message = "Enabled feedback requires its dedicated writer secret ARN."
  }
}

variable "availability_zones" {
  description = "Two account-mapped us-east-1 AZ names that support Aurora PostgreSQL 17.11 db.serverless."
  type        = list(string)
  validation {
    condition     = length(var.availability_zones) == 2 && length(distinct(var.availability_zones)) == 2 && alltrue([for az in var.availability_zones : startswith(az, "us-east-1")])
    error_message = "Supply two distinct supported us-east-1 availability zones."
  }
}

variable "name_prefix" {
  description = "Short deployment name; must not identify a person."
  type        = string
  default     = "job-agent-p5a"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,20}$", var.name_prefix))
    error_message = "Use a short lowercase resource prefix."
  }
}

variable "enable_runtime" {
  description = "Create one-off ECS task definitions only after image, database roles and secrets are ready."
  type        = bool
  default     = false
}

variable "enable_linkedin_intake" {
  description = "Register a manual Gmail read-only intake task; no schedule or mailbox writes."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_linkedin_intake || var.enable_runtime
    error_message = "LinkedIn intake requires the reviewed application runtime."
  }
}

variable "gmail_oauth_secret_arn" {
  description = "Existing private Secrets Manager JSON with client_id, client_secret and refresh_token; never enter values in Terraform."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_linkedin_intake || (var.gmail_oauth_secret_arn != null && can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.gmail_oauth_secret_arn)))
    error_message = "Enabled LinkedIn intake requires a private Gmail OAuth secret ARN."
  }
}

variable "enable_bootstrap" {
  description = "Temporarily register the one-off DB bootstrap task and narrowly scoped IAM role; disable after grant finalization."
  type        = bool
  default     = false
}

variable "bootstrap_image_digest" {
  description = "Reviewed linux/amd64 bootstrap image manifest digest in the existing ECR repository."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_bootstrap || (var.bootstrap_image_digest != null && can(regex("^sha256:[0-9a-f]{64}$", var.bootstrap_image_digest)))
    error_message = "Bootstrap requires a reviewed ECR sha256 image digest."
  }
}

variable "image_digest" {
  description = "Immutable linux/amd64 ECR image digest, including sha256: prefix."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_runtime || (var.image_digest != null && can(regex("^sha256:[0-9a-f]{64}$", var.image_digest)))
    error_message = "Runtime requires a reviewed ECR sha256 image digest."
  }
}

variable "app_db_secret_arn" {
  description = "ARN of an existing Secrets Manager JSON secret with password for job_agent_app. No value enters Terraform."
  type        = string
  default     = null
  validation {
    condition     = !(var.enable_runtime || var.enable_restore_drill) || (var.app_db_secret_arn != null && can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.app_db_secret_arn)))
    error_message = "Runtime or restore drill requires an existing us-east-1 application DB secret ARN."
  }
}

variable "migration_db_secret_arn" {
  description = "ARN of an existing Secrets Manager JSON secret with password for job_agent_migrator."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_runtime || (var.migration_db_secret_arn != null && can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.migration_db_secret_arn)))
    error_message = "Runtime requires an existing us-east-1 migration DB secret ARN."
  }
}

variable "enable_restore_drill" {
  description = "Temporarily restore a separate cluster for a reviewed, time-bounded PITR drill."
  type        = bool
  default     = false
}

variable "enable_sqs" {
  description = "Register the gated standard queue, DLQ and one-off producer/consumer tasks after review."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_sqs || var.enable_runtime
    error_message = "SQS tasks require the reviewed runtime image and application DB secret."
  }
}

variable "enable_sqs_evaluation" {
  description = "Register a separate one-off rules-v1 evaluation consumer for reviewed use."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_sqs_evaluation || var.enable_sqs
    error_message = "SQS evaluation requires the deployed SQS queue and runtime."
  }
}

variable "enable_batch_pipeline" {
  description = "Register one bounded import, SQS delivery, evaluation and shortlist task after review."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_batch_pipeline || var.enable_sqs_evaluation
    error_message = "Batch pipeline requires the reviewed SQS evaluation task and profile secret."
  }
}

variable "enable_scheduled_batch" {
  description = "Prepare the weekday collection scheduler, launch DLQ and CloudWatch diagnostics."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_scheduled_batch || (var.enable_batch_pipeline && var.enable_vacancy_page && var.page_access_enabled && var.prepare_gmail_cutover)
    error_message = "Scheduled collection requires the batch task, prepared Gmail cutover and an accessible protected vacancy page."
  }
}

variable "enable_recurring_batch" {
  description = "Explicit owner gate for recurring weekday collection."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_recurring_batch || var.enable_scheduled_batch
    error_message = "Recurring execution requires prepared schedule resources."
  }
}

variable "enable_source_discovery" {
  description = "Explicitly enable bounded Tavily Basic discovery in the existing scheduled batch after account billing review."
  type        = bool
  default     = false
  validation {
    condition     = !var.enable_source_discovery || (var.enable_scheduled_batch && var.tavily_api_key_secret_arn != null && var.source_discovery_reviewed_on != null)
    error_message = "Source discovery requires the scheduled batch, private Tavily key ARN and billing-review date."
  }
}

variable "tavily_api_key_secret_arn" {
  description = "ARN of an existing private Secrets Manager secret containing only the Tavily API key."
  type        = string
  default     = null
  validation {
    condition     = var.tavily_api_key_secret_arn == null || can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.tavily_api_key_secret_arn))
    error_message = "The Tavily key secret ARN must be a reviewed us-east-1 Secrets Manager ARN."
  }
}

variable "source_discovery_reviewed_on" {
  description = "UTC date when the owner checked Researcher, PAYGO disabled, available credits and current Basic pricing."
  type        = string
  default     = null
  validation {
    condition     = var.source_discovery_reviewed_on == null || can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}$", var.source_discovery_reviewed_on))
    error_message = "The source discovery review date must use YYYY-MM-DD."
  }
}

variable "evaluation_profile_secret_arn" {
  description = "ARN of an existing private Secrets Manager secret containing only the profile JSON."
  type        = string
  default     = null
  validation {
    condition = !var.enable_sqs_evaluation || (var.evaluation_profile_secret_arn != null &&
    can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.evaluation_profile_secret_arn)))
    error_message = "SQS evaluation requires a reviewed us-east-1 profile secret ARN."
  }
}

variable "scheduled_de_profile_secret_arn" {
  description = "Private alex-de/v1 profile JSON secret ARN for the scheduled task. Supply through ignored local tfvars."
  type        = string
  default     = null
  validation {
    condition = !var.enable_scheduled_batch || (var.scheduled_de_profile_secret_arn != null &&
    can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.scheduled_de_profile_secret_arn)))
    error_message = "Scheduled batch requires a reviewed DE profile secret ARN."
  }
}

variable "scheduled_at_profile_secret_arn" {
  description = "Private alex-at/v1 profile JSON secret ARN for the scheduled task. Supply through ignored local tfvars."
  type        = string
  default     = null
  validation {
    condition = !var.enable_scheduled_batch || (var.scheduled_at_profile_secret_arn != null &&
    can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.scheduled_at_profile_secret_arn)))
    error_message = "Scheduled batch requires a reviewed AT profile secret ARN."
  }
}

variable "restore_drill_id" {
  description = "Unique lowercase identifier for one restore drill; never reuse it."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_restore_drill || (var.restore_drill_id != null && can(regex("^[a-z][a-z0-9]{3,11}$", var.restore_drill_id)))
    error_message = "Enabled restore drill requires a unique 4-12 character lowercase alphanumeric ID."
  }
}

variable "restore_time_utc" {
  description = "Explicit UTC point within the source cluster's observed restorable interval."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_restore_drill || (var.restore_time_utc != null && can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", var.restore_time_utc)))
    error_message = "Enabled restore drill requires an explicit UTC timestamp such as 2026-11-01T12:00:00Z."
  }
}

variable "restore_verifier_image_digest" {
  description = "Reviewed linux/amd64 digest of the isolated read-only verifier image."
  type        = string
  default     = null
  validation {
    condition     = !var.enable_restore_drill || (var.restore_verifier_image_digest != null && can(regex("^sha256:[0-9a-f]{64}$", var.restore_verifier_image_digest)))
    error_message = "Enabled restore drill requires a reviewed verifier image digest."
  }
}

variable "restore_expected_agent_runs" {
  description = "Read-only source reference count recorded immediately before the selected restore point."
  type        = number
  default     = null
  validation {
    condition     = !var.enable_restore_drill || (var.restore_expected_agent_runs != null && var.restore_expected_agent_runs >= 0 && floor(var.restore_expected_agent_runs) == var.restore_expected_agent_runs)
    error_message = "Enabled restore drill requires a nonnegative integer source reference count."
  }
}

variable "prepare_gmail_cutover" {
  type    = bool
  default = false
  validation {
    condition     = !var.prepare_gmail_cutover || var.enable_linkedin_intake
    error_message = "Prepare and verify the read-only intake first."
  }
}

variable "gmail_modify_secret_arn" {
  type    = string
  default = null
  validation {
    condition     = !var.prepare_gmail_cutover || (can(regex("^arn:aws:secretsmanager:us-east-1:[0-9]{12}:secret:", var.gmail_modify_secret_arn)) && var.gmail_modify_secret_arn != var.gmail_oauth_secret_arn)
    error_message = "Cutover needs a separate reviewed Gmail modify credential."
  }
}

variable "gmail_overlap_seconds" {
  description = "Lookback for late-indexed Gmail alerts when opening a fresh search window."
  type        = number
  default     = 7200
  validation {
    condition     = var.gmail_overlap_seconds >= 0 && var.gmail_overlap_seconds <= 86400 && floor(var.gmail_overlap_seconds) == var.gmail_overlap_seconds
    error_message = "Gmail overlap must be a whole number of seconds between 0 and 86400."
  }
}

# Bright Data acquisition is separately approved and disabled until account billing is reviewed.
variable "enable_linkedin_enrichment" {
  type    = bool
  default = false
}
variable "brightdata_api_key_secret_arn" {
  type    = string
  default = null
  validation {
    condition     = var.brightdata_api_key_secret_arn == null ? true : can(regex("^arn:aws:secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:", var.brightdata_api_key_secret_arn))
    error_message = "Supply only the reviewed Secrets Manager ARN, never the API key."
  }
}
variable "linkedin_enrichment_since" {
  type    = string
  default = null
  validation {
    condition     = var.linkedin_enrichment_since == null ? true : can(formatdate("YYYY-MM-DD", var.linkedin_enrichment_since))
    error_message = "Supply an explicit UTC timestamp for new-alert enrollment."
  }
}
variable "brightdata_billing_reviewed_on" {
  type    = string
  default = null
  validation {
    condition     = var.brightdata_billing_reviewed_on == null ? true : can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}$", var.brightdata_billing_reviewed_on))
    error_message = "Supply the owner-reviewed account entitlement date."
  }
}

variable "legacy_feedback_owner_sub" {
  description = "Explicit existing-owner binding for unattributed historical feedback; empty hides legacy decisions."
  type        = string
  sensitive   = true
  default     = ""
  validation {
    condition     = var.legacy_feedback_owner_sub == "" || can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.legacy_feedback_owner_sub))
    error_message = "Use the reviewed existing Cognito owner subject UUID or leave the legacy binding empty."
  }
}

# Production release controller supplies exact checked ZIPs; local packaging remains default.
variable "release_archive_paths" {
  type        = map(string)
  default     = {}
  description = "Verified local archive paths hydrated from the approved release manifest."
  validation {
    condition     = alltrue([for k in keys(var.release_archive_paths) : contains(["page", "session", "worker", "ingress"], k)])
    error_message = "Unknown release archive component."
  }
}

variable "release_telegram_mapping_enabled" {
  type        = bool
  default     = true
  description = "Recorded original mapping state; temporary release pauses are explicitly restored."
}

variable "release_telegram_ingress_concurrency" {
  type        = number
  default     = -1
  description = "Recorded original ingress reserved concurrency; -1 is unreserved."
}

# Owner-installed IAM maximums, retained during normal release plans.
variable "release_scheduler_boundaries" {
  description = "Reviewed permissions-boundary ARNs for the two existing Scheduler roles."
  type        = map(string)
  default     = {}
  validation {
    condition     = alltrue([for k, v in var.release_scheduler_boundaries : contains(["batch_scheduler", "gmail_scheduler"], k) && can(regex("^arn:aws:iam::[0-9]{12}:policy/job-agent-release-.*-boundary$", v))])
    error_message = "Only the reviewed Scheduler permissions boundaries are supported."
  }
}

variable "frontend_release_bucket" {
  description = "Existing private bucket holding the independent frontend releases."
  type        = string
  default     = ""
  validation {
    condition     = !var.enable_vacancy_page || can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.frontend_release_bucket))
    error_message = "An enabled vacancy page requires the existing frontend release bucket."
  }
}


variable "frontend_bucket_policy_stage" {
  description = "Choose the reviewed S0 staged or final private bucket guardrail policy."
  type        = string
  default     = "staged"
  validation {
    condition     = contains(["staged", "final"], var.frontend_bucket_policy_stage)
    error_message = "The frontend bucket policy stage must be staged or final."
  }
}

variable "llm_secret_arn" {
  description = "Optional exact Secrets Manager ARN for advisory extraction, installed under separately reviewed D2 authority."
  type        = string
  default     = null
  validation {
    condition     = var.llm_secret_arn == null ? true : can(regex("^arn:aws:secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:[A-Za-z0-9/_+=.@-]+$", var.llm_secret_arn))
    error_message = "An exact Secrets Manager secret ARN is required."
  }
}
