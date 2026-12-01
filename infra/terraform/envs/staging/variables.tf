variable "aws_account_id" {
  description = "Guard rail: Terraform refuses to run against any other account."
  type        = string
}

variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "environment" {
  type    = string
  default = "staging"
}

# GitHub identity for the OIDC trust of the deploy role (see ../../modules/github_oidc_subjects).
# Numeric ids make the subject immutable (repo/owner renames cannot be re-registered by others).
variable "github_owner" {
  type    = string
  default = "matuspalencik123456789-stack"
}

variable "github_owner_id" {
  type    = string
  default = "271151704"
}

variable "github_repository_name" {
  type    = string
  default = "fuchs"
}

variable "github_repository_id" {
  type    = string
  default = "1477607508"
}

variable "github_subject_format" {
  description = "\"immutable\" (repositories created after 2026-07-15) or \"legacy\"; must match the token GitHub actually issues."
  type        = string
  default     = "immutable"
}

variable "trusted_branch" {
  description = "The single protected branch allowed to deploy (no default: must be chosen deliberately, see README)."
  type        = string
}

# Both REQUIRED (no default, empty rejected): staging cannot be planned or deployed without a
# real, publicly delegated domain and its hosted zone. (Bootstrap, by contrast, works without one.)
variable "domain_name" {
  description = "Base domain for staging; app.<domain> and auth.<domain> are created."
  type        = string
  validation {
    condition     = can(regex("^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}$", var.domain_name))
    error_message = "domain_name must be a real lower-case DNS name such as staging.example.com."
  }
}

variable "route53_zone_id" {
  description = "Public hosted zone that contains domain_name (for ACM validation and records)."
  type        = string
  validation {
    condition     = can(regex("^Z[A-Z0-9]{3,31}$", var.route53_zone_id))
    error_message = "route53_zone_id must be the bare id of the real public hosted zone (e.g. Z0123456789ABCDEFGHIJ)."
  }
}

variable "app_image_tag" {
  description = "Image tag (git SHA) for api, worker and web."
  type        = string
  default     = "bootstrap"
}

variable "migrate_image_tag" {
  description = "Backend image tag used by the migration task (set ahead of app_image_tag during deploys)."
  type        = string
  default     = null
}

variable "keycloak_image_tag" {
  type    = string
  default = "bootstrap"
}

variable "desired_count" {
  description = "Tasks per long-running service. 0 = everything stopped (cost saving)."
  type        = number
  default     = 1
}

variable "cpu_architecture" {
  type    = string
  default = "X86_64"
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.small"
}

variable "db_allocated_storage_gb" {
  type    = number
  default = 20
}

variable "db_max_allocated_storage_gb" {
  type    = number
  default = 100
}

variable "db_multi_az" {
  description = "false for staging (cost); production must be true."
  type        = bool
  default     = false
}

variable "db_backup_retention_days" {
  type    = number
  default = 7
}

variable "deletion_protection" {
  description = "Protects RDS and the ALB. Set false only to destroy the environment."
  type        = bool
  default     = true
}

variable "cache_node_type" {
  type    = string
  default = "cache.t4g.micro"
}

variable "secrets_version" {
  description = "Bump to rotate every generated secret (DB app roles, Redis, Keycloak, session key)."
  type        = number
  default     = 1
}

variable "admin_allowed_cidrs" {
  description = "CIDRs allowed to reach the Keycloak admin console. Empty = admin console blocked at the ALB."
  type        = list(string)
  default     = []
}

variable "enable_waf" {
  type    = bool
  default = true
}

variable "container_insights" {
  description = "ECS Container Insights: disabled | enabled | enhanced (cost increases left to right)."
  type        = string
  default     = "enabled"
}

variable "log_retention_days" {
  type    = number
  default = 30
}

variable "alarm_email" {
  description = "Optional e-mail subscribed to alarms and budget notifications (confirm the subscription mail)."
  type        = string
  default     = ""
}

variable "monthly_budget_usd" {
  type    = number
  default = 300
}
