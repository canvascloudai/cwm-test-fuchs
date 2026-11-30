data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  oidc_host  = "token.actions.githubusercontent.com"
  oidc_arn = var.create_github_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : (
    "arn:${data.aws_partition.current.partition}:iam::${local.account_id}:oidc-provider/${local.oidc_host}"
  )
}

# ------------------------------------------------------------------ state storage
resource "aws_kms_key" "state" {
  description             = "ADPILOT Terraform state encryption"
  enable_key_rotation     = true
  deletion_window_in_days = 30
}

resource "aws_kms_alias" "state" {
  name          = "alias/adpilot-terraform-state"
  target_key_id = aws_kms_key.state.key_id
}

resource "aws_s3_bucket" "state" {
  bucket = var.state_bucket_name
  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.state.arn
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    id     = "expire-old-state-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = var.noncurrent_state_version_days
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

# AVD-AWS-0345 false positive: the only s3:* statement here is a DENY of non-TLS access.
#trivy:ignore:AVD-AWS-0345
data "aws_iam_policy_document" "state_bucket" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.state.arn, "${aws_s3_bucket.state.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "state" {
  bucket = aws_s3_bucket.state.id
  policy = data.aws_iam_policy_document.state_bucket.json
}

# ------------------------------------------------------------- GitHub Actions OIDC
resource "aws_iam_openid_connect_provider" "github" {
  count          = var.create_github_oidc_provider ? 1 : 0
  url            = "https://${local.oidc_host}"
  client_id_list = ["sts.amazonaws.com"]
  # AWS validates GitHub's certificate chain itself; thumbprints are kept for API compatibility.
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1", "1c58a3a8518e8759bf075b76b750d4f2df264fcd"]
}

data "aws_iam_policy_document" "trust_plan" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.oidc_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:aud"
      values   = ["sts.amazonaws.com"]
    }
    # Plans run on pull requests and on the default branch.
    condition {
      test     = "StringLike"
      variable = "${local.oidc_host}:sub"
      values = [
        "repo:${var.github_repository}:pull_request",
        "repo:${var.github_repository}:ref:refs/heads/main",
      ]
    }
  }
}

data "aws_iam_policy_document" "trust_apply_staging" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.oidc_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:aud"
      values   = ["sts.amazonaws.com"]
    }
    # Only jobs bound to the protected GitHub environment "staging" (required reviewers).
    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:sub"
      values   = ["repo:${var.github_repository}:environment:staging"]
    }
  }
}

data "aws_iam_policy_document" "state_access" {
  statement {
    sid       = "StateBucketList"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]
  }
  statement {
    sid       = "StateObjects"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.state.arn}/*"]
  }
  statement {
    sid       = "StateKey"
    actions   = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey", "kms:DescribeKey"]
    resources = [aws_kms_key.state.arn]
  }
}

resource "aws_iam_policy" "state_access" {
  name   = "adpilot-terraform-state-access"
  path   = "/adpilot/"
  policy = data.aws_iam_policy_document.state_access.json
}

# Plan role: read-only on the account + state access (plans also take the state lock).
resource "aws_iam_role" "terraform_plan" {
  name                 = "adpilot-gha-terraform-plan"
  path                 = "/adpilot/"
  assume_role_policy   = data.aws_iam_policy_document.trust_plan.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "plan_readonly" {
  role       = aws_iam_role.terraform_plan.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/ReadOnlyAccess"
}

resource "aws_iam_role_policy_attachment" "plan_state" {
  role       = aws_iam_role.terraform_plan.name
  policy_arn = aws_iam_policy.state_access.arn
}

# Accepted findings on this policy:
#   AVD-AWS-0345 — s3:* is resource-scoped to arn:aws:s3:::adpilot-* buckets only.
#   AVD-AWS-0342 — iam:PassRole is limited to role/adpilot/* AND iam:PassedToService ∈ {ecs-tasks, vpc-flow-logs}
#                  (the scanner does not evaluate conditions).
# Apply role for staging. Scoped to the services the staging stack uses; IAM writes are
# limited to the /adpilot/ path. Tighten further after the first apply with IAM Access
# Analyzer policy generation from CloudTrail (README "Hardening").
#trivy:ignore:AVD-AWS-0345
#trivy:ignore:AVD-AWS-0342
data "aws_iam_policy_document" "apply_staging" {
  statement {
    sid = "ManageStagingServices"
    actions = [
      "ec2:*", "ecs:*", "ecr:*", "rds:*", "elasticache:*", "kms:*", "secretsmanager:*", "logs:*",
      "cloudwatch:*", "sns:*", "elasticloadbalancing:*", "acm:*", "route53:*", "wafv2:*", "servicediscovery:*",
      "application-autoscaling:*", "budgets:*", "events:*",
    ]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = [var.region, "us-east-1"] # us-east-1 only for global services (budgets, route53, WAF scope)
    }
  }
  statement {
    sid       = "ManageAdpilotBuckets" # S3 limited to the project's buckets
    actions   = ["s3:*"]
    resources = ["arn:${data.aws_partition.current.partition}:s3:::adpilot-*", "arn:${data.aws_partition.current.partition}:s3:::adpilot-*/*"]
  }
  statement {
    sid       = "PassAdpilotRolesToEcsAndFlowLogs"
    actions   = ["iam:PassRole"]
    resources = ["arn:${data.aws_partition.current.partition}:iam::${local.account_id}:role/adpilot/*"]
    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ecs-tasks.amazonaws.com", "vpc-flow-logs.amazonaws.com"]
    }
  }
  statement {
    sid = "ManageAdpilotIam"
    actions = [
      "iam:CreateRole", "iam:DeleteRole", "iam:UpdateRole", "iam:UpdateAssumeRolePolicy", "iam:TagRole",
      "iam:UntagRole", "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:AttachRolePolicy", "iam:DetachRolePolicy",
      "iam:CreatePolicy", "iam:DeletePolicy", "iam:CreatePolicyVersion", "iam:DeletePolicyVersion", "iam:TagPolicy",
      "iam:Get*", "iam:List*",
    ]
    resources = [
      "arn:${data.aws_partition.current.partition}:iam::${local.account_id}:role/adpilot/*",
      "arn:${data.aws_partition.current.partition}:iam::${local.account_id}:policy/adpilot/*",
    ]
  }
  statement {
    sid       = "ServiceLinkedRoles"
    actions   = ["iam:CreateServiceLinkedRole"]
    resources = ["arn:${data.aws_partition.current.partition}:iam::${local.account_id}:role/aws-service-role/*"]
  }
  statement {
    sid       = "ReadIdentity"
    actions   = ["sts:GetCallerIdentity", "iam:GetOpenIDConnectProvider", "iam:ListOpenIDConnectProviders"]
    resources = ["*"]
  }
}

resource "aws_iam_policy" "apply_staging" {
  name   = "adpilot-terraform-apply-staging"
  path   = "/adpilot/"
  policy = data.aws_iam_policy_document.apply_staging.json
}

resource "aws_iam_role" "terraform_apply_staging" {
  name                 = "adpilot-gha-terraform-apply-staging"
  path                 = "/adpilot/"
  assume_role_policy   = data.aws_iam_policy_document.trust_apply_staging.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "apply_staging" {
  role       = aws_iam_role.terraform_apply_staging.name
  policy_arn = aws_iam_policy.apply_staging.arn
}

resource "aws_iam_role_policy_attachment" "apply_state" {
  role       = aws_iam_role.terraform_apply_staging.name
  policy_arn = aws_iam_policy.state_access.arn
}
