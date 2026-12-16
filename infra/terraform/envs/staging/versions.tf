terraform {
  required_version = ">= 1.11, < 2.0" # ephemeral values + write-only arguments, S3-native locking
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.0" }
    random = { source = "hashicorp/random", version = "~> 3.7" }
  }
  # Partial configuration: bucket/key/region/kms_key_id come from backend.hcl
  # (see backend.hcl.example). Locking uses an S3 lock file (no DynamoDB table needed).
  backend "s3" {
    use_lockfile = true
    encrypt      = true
  }
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.aws_account_id]
  default_tags {
    tags = local.tags
  }
}
