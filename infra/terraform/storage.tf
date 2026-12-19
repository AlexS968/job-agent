resource "aws_s3_bucket" "private" {
  bucket_prefix = "${var.name_prefix}-private-"
  force_destroy = false

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "private" {
  bucket                  = aws_s3_bucket.private.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# S0 installs these exact deny guardrails outside Terraform. The initial B1
# deployment uses the staged policy; the approved S0 cleanup selects final.
locals {
  frontend_release_root    = "${aws_s3_bucket.private.arn}/release/frontend"
  frontend_role_arn_prefix = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/job-agent-frontend"
  # JSON preserves the staged array versus the final single principal exactly.
  frontend_promotion_principals_json = var.frontend_bucket_policy_stage == "staged" ? jsonencode([
    "${local.frontend_role_arn_prefix}-promotion", "${local.frontend_role_arn_prefix}-deploy"
  ]) : jsonencode("${local.frontend_role_arn_prefix}-deploy")
  private_bucket_policy = {
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "DenyInsecureTransport"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource  = [aws_s3_bucket.private.arn, "${aws_s3_bucket.private.arn}/*"]
        Condition = {
          Bool = {
            "aws:SecureTransport" = "false"
          }
        }
      },
      {
        Sid       = "DenyVersionWritesOutsidePromotion"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.frontend_release_root}/versions/*"
        Condition = {
          ArnNotEquals = {
            "aws:PrincipalArn" = jsondecode(local.frontend_promotion_principals_json)
          }
        }
      },
      {
        Sid       = "DenyVersionWritesWithoutCreateCondition"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.frontend_release_root}/versions/*"
        Condition = {
          Null = {
            "s3:if-none-match" = "true"
          }
        }
      },
      {
        Sid       = "DenyVersionWritesWithWrongCreateCondition"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.frontend_release_root}/versions/*"
        Condition = {
          StringNotEquals = {
            "s3:if-none-match" = "*"
          }
        }
      },
      {
        Sid       = "DenyVersionDeletionAndRecreation"
        Effect    = "Deny"
        Principal = "*"
        Action    = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
        Resource  = "${local.frontend_release_root}/versions/*"
      },
      {
        Sid       = "DenyPointerWritesOutsidePromotion"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.frontend_release_root}/pointer.json"
        Condition = {
          ArnNotEquals = {
            "aws:PrincipalArn" = jsondecode(local.frontend_promotion_principals_json)
          }
        }
      },
      {
        Sid       = "DenyPointerWritesWithoutMatch"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.frontend_release_root}/pointer.json"
        Condition = {
          Null = {
            "s3:if-match" = "true"
          }
        }
      },
      {
        Sid       = "DenyPointerWritesWithUnfencedMatch"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.frontend_release_root}/pointer.json"
        Condition = {
          StringEquals = {
            "s3:if-match" = ["", "*"]
          }
        }
      },
      {
        Sid       = "DenyPointerDeletion"
        Effect    = "Deny"
        Principal = "*"
        Action    = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
        Resource  = "${local.frontend_release_root}/pointer.json"
      },
      {
        Sid       = "DenyStagedWritesOutsidePreparation"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.frontend_release_root}/candidates/assets/*"
        Condition = {
          ArnNotEquals = {
            "aws:PrincipalArn" = "${local.frontend_role_arn_prefix}-preparation"
          }
        }
      },
      {
        Sid       = "DenyStagedWritesWithoutCreateCondition"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.frontend_release_root}/candidates/assets/*"
        Condition = {
          Null = {
            "s3:if-none-match" = "true"
          }
        }
      },
      {
        Sid       = "DenyStagedWritesWithWrongCreateCondition"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${local.frontend_release_root}/candidates/assets/*"
        Condition = {
          StringNotEquals = {
            "s3:if-none-match" = "*"
          }
        }
      },
      {
        Sid       = "DenyStagedDeletionAndRecreation"
        Effect    = "Deny"
        Principal = "*"
        Action    = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
        Resource  = "${local.frontend_release_root}/candidates/assets/*"
      },
      {
        Sid       = "DenyAdmissionDeletion"
        Effect    = "Deny"
        Principal = "*"
        Action    = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
        Resource  = ["${local.frontend_release_root}/admission/registry.json", "${local.frontend_release_root}/admission/initialization.json", "${local.frontend_release_root}/admission/operations/*.json"]
      },
      {
        Sid       = "DenyAdmissionWritesOutsideRole"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = ["${local.frontend_release_root}/admission/registry.json", "${local.frontend_release_root}/admission/initialization.json", "${local.frontend_release_root}/admission/operations/*.json"]
        Condition = {
          ArnNotEquals = {
            "aws:PrincipalArn" = "${local.frontend_role_arn_prefix}-admission"
          }
        }
      },
      {
        Sid       = "DenyAdmissionHistoryOverwrite"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = ["${local.frontend_release_root}/admission/initialization.json", "${local.frontend_release_root}/admission/operations/*.json"]
        Condition = {
          StringNotEquals = {
            "s3:if-none-match" = "*"
          }
        }
      }
    ]
  }
}

resource "aws_s3_bucket_policy" "private_tls" {
  bucket     = aws_s3_bucket.private.id
  depends_on = [aws_s3_bucket_public_access_block.private]
  policy     = jsonencode(local.private_bucket_policy)
}

resource "aws_s3_bucket_ownership_controls" "private" {
  bucket = aws_s3_bucket.private.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "private" {
  bucket = aws_s3_bucket.private.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "private" {
  bucket = aws_s3_bucket.private.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "private" {
  bucket     = aws_s3_bucket.private.id
  depends_on = [aws_s3_bucket_versioning.private]
  rule {
    id     = "bounded-old-versions-and-incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
    noncurrent_version_expiration {
      noncurrent_days = 365
    }
  }
  # Keep the release retention rule installed by the owner-operated bootstrap.
  rule {
    id     = "release-completed-details-30-days"
    status = "Enabled"
    filter {
      and {
        prefix = "release/"
        tags = {
          release-retention = "completed"
        }
      }
    }
    expiration {
      days = 30
    }
    noncurrent_version_expiration {
      noncurrent_days = 1
    }
  }
}

resource "aws_ecr_repository" "app" {
  name                 = var.name_prefix
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false
  image_scanning_configuration {
    scan_on_push = true
  }
  encryption_configuration {
    encryption_type = "AES256"
  }
  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Remove untagged images after 30 days; deployed images remain tagged"
      selection = {
        tagStatus   = "untagged"
        countType   = "sinceImagePushed"
        countUnit   = "days"
        countNumber = 30
      }
      action = { type = "expire" }
    }]
  })
}
