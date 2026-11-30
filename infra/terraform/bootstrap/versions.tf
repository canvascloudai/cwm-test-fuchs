terraform {
  # >= 1.11: S3-native state locking (use_lockfile), ephemeral values, write-only arguments.
  required_version = ">= 1.11, < 2.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
  # Bootstrap keeps LOCAL state on purpose (it creates the remote-state bucket). It is applied
  # by a human administrator only — never by CI. See ../README.md "Bootstrap state".
}

provider "aws" {
  region = var.region
  default_tags {
    tags = {
      Project     = "adpilot"
      Environment = "shared"
      ManagedBy   = "terraform"
      Stack       = "bootstrap"
      Repository  = "${var.github_owner}/${var.github_repository_name}"
    }
  }
}
