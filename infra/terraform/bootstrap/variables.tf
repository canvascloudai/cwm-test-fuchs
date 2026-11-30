variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "github_repository" {
  description = "owner/name of the GitHub repository allowed to assume the CI roles."
  type        = string
  default     = "matuspalencik123456789-stack/fuchs"
}

variable "state_bucket_name" {
  description = "Globally unique S3 bucket name for Terraform state (e.g. adpilot-tfstate-<account-id>)."
  type        = string
}

variable "create_github_oidc_provider" {
  description = "Set false if the account already has the token.actions.githubusercontent.com OIDC provider."
  type        = bool
  default     = true
}

variable "noncurrent_state_version_days" {
  type    = number
  default = 90
}
