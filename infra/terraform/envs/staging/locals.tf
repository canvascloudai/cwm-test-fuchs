data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  name       = "adpilot-${var.environment}"
  account_id = data.aws_caller_identity.current.account_id
  partition  = data.aws_partition.current.partition
  app_host   = "app.${var.domain_name}"
  auth_host  = "auth.${var.domain_name}"
  app_url    = "https://${local.app_host}"
  issuer     = "https://${local.auth_host}/realms/adpilot"

  migrate_image_tag = coalesce(var.migrate_image_tag, var.app_image_tag)

  tags = {
    Project     = "adpilot"
    Environment = var.environment
    ManagedBy   = "terraform"
    Repository  = var.github_repository
    CostCenter  = "adpilot-${var.environment}"
  }
}
