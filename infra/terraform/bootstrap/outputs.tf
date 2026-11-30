output "state_bucket" {
  value = aws_s3_bucket.state.id
}

output "state_kms_key_arn" {
  value = aws_kms_key.state.arn
}

output "github_oidc_provider_arn" {
  value = local.oidc_arn
}

output "terraform_plan_role_arn" {
  value = aws_iam_role.terraform_plan.arn
}

output "terraform_apply_staging_role_arn" {
  value = aws_iam_role.terraform_apply_staging.arn
}
