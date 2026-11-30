# Role assumed by the deploy workflow (GitHub OIDC, environment "staging"): push images and
# run the one-off migrate / db-bootstrap tasks. Service updates are done by Terraform
# (apply role from ../../bootstrap), so the task definitions stay the single source of truth.
data "aws_iam_openid_connect_provider" "github" {
  url = "https://token.actions.githubusercontent.com"
}

data "aws_iam_policy_document" "deploy_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [data.aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repository}:environment:${var.environment}"]
    }
  }
}

resource "aws_iam_role" "deploy" {
  name                 = "${local.name}-gha-deploy"
  path                 = "/adpilot/"
  assume_role_policy   = data.aws_iam_policy_document.deploy_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "deploy" {
  statement {
    sid       = "EcrLogin"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    sid = "EcrPush"
    actions = ["ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:CompleteLayerUpload",
      "ecr:DescribeImages", "ecr:GetDownloadUrlForLayer", "ecr:InitiateLayerUpload", "ecr:PutImage",
    "ecr:UploadLayerPart"]
    resources = [for r in aws_ecr_repository.this : r.arn]
  }
  statement {
    sid       = "EcrKms"
    actions   = ["kms:GenerateDataKey", "kms:Decrypt"]
    resources = [aws_kms_key.data.arn]
  }
  statement {
    sid     = "RunOneOffTasks"
    actions = ["ecs:RunTask"]
    resources = [
      "arn:${local.partition}:ecs:${var.region}:${local.account_id}:task-definition/${module.migrate.task_definition_family}:*",
      "arn:${local.partition}:ecs:${var.region}:${local.account_id}:task-definition/${module.db_bootstrap.task_definition_family}:*",
    ]
    condition {
      test     = "ArnEquals"
      variable = "ecs:cluster"
      values   = [aws_ecs_cluster.this.arn]
    }
  }
  statement {
    sid       = "ObserveTasks"
    actions   = ["ecs:DescribeTasks", "ecs:DescribeTaskDefinition", "ecs:DescribeServices"]
    resources = ["*"]
  }
  statement {
    sid     = "PassOneOffTaskRoles"
    actions = ["iam:PassRole"]
    resources = [module.migrate.execution_role_arn, module.migrate.task_role_arn,
    module.db_bootstrap.execution_role_arn, module.db_bootstrap.task_role_arn]
  }
  statement {
    sid     = "ReadOneOffTaskLogs"
    actions = ["logs:GetLogEvents", "logs:FilterLogEvents"]
    resources = ["arn:${local.partition}:logs:${var.region}:${local.account_id}:log-group:${module.migrate.log_group_name}:*",
    "arn:${local.partition}:logs:${var.region}:${local.account_id}:log-group:${module.db_bootstrap.log_group_name}:*"]
  }
}

resource "aws_iam_role_policy" "deploy" {
  name   = "deploy"
  role   = aws_iam_role.deploy.id
  policy = data.aws_iam_policy_document.deploy.json
}
