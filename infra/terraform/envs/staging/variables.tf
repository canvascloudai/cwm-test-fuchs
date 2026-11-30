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

variable "github_repository" {
  type    = string
  default = "matuspalencik123456789-stack/fuchs"
}

variable "domain_name" {
  description = "Base domain for staging; app.<domain> and auth.<domain> are created."
  type        = string
}

variable "route53_zone_id" {
  description = "Public hosted zone that contains domain_name (for ACM validation and records)."
  type        = string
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
