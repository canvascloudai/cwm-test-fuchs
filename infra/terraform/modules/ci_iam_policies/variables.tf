variable "account_id" {
  type = string
}

variable "partition" {
  type    = string
  default = "aws"
}

variable "region" {
  type = string
}

variable "oidc_provider_arn" {
  type = string
}

variable "branch_subject" {
  description = "Exact OIDC sub of the trusted protected branch (modules/github_oidc_subjects)."
  type        = string
  validation {
    condition     = !strcontains(var.branch_subject, "*") && strcontains(var.branch_subject, ":ref:refs/heads/")
    error_message = "branch_subject must be one exact branch subject."
  }
}

variable "environment_subject" {
  type = string
  validation {
    condition     = !strcontains(var.environment_subject, "*") && strcontains(var.environment_subject, ":environment:")
    error_message = "environment_subject must be one exact environment subject."
  }
}

variable "state_bucket_name" {
  type = string
}

variable "staging_state_key" {
  type = string
}

variable "state_kms_key_arn" {
  type = string
}

variable "staging_route53_zone_id" {
  type = string
}

variable "boundary_name" {
  type    = string
  default = "adpilot-staging-boundary"
}
