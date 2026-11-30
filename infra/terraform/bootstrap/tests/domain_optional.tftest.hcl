# Bootstrap must work without a domain: the whole stack is planned (mocked provider, no AWS
# credentials, nothing created) with and without a staging hosted zone.
mock_provider "aws" {
  override_during = plan
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012", arn = "arn:aws:iam::123456789012:user/test", user_id = "TEST" }
  }
  mock_data "aws_partition" {
    defaults = { partition = "aws", dns_suffix = "amazonaws.com" }
  }
  mock_resource "aws_kms_key" {
    defaults = { arn = "arn:aws:kms:eu-central-1:123456789012:key/state", key_id = "state" }
  }
  mock_resource "aws_iam_openid_connect_provider" {
    defaults = { arn = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com" }
  }
  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/adpilot/mock" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/adpilot/mock" }
  }
}

variables {
  state_bucket_name = "adpilot-tfstate-123456789012"
  trusted_branch    = "main"
  # staging_route53_zone_id deliberately NOT set: owning a domain is not a bootstrap prerequisite
}

run "bootstrap_without_a_domain" {
  command = plan
  assert {
    condition     = var.staging_route53_zone_id == ""
    error_message = "The zone id must default to empty."
  }
  assert {
    condition     = alltrue([for k, doc in output.policy_documents : !strcontains(doc, "route53")])
    error_message = "Without a zone, no bootstrap IAM document may grant any Route 53 access."
  }
  assert {
    condition     = strcontains(output.policy_documents.trust_plan, "repo:matuspalencik123456789-stack@271151704/fuchs@1477607508:ref:refs/heads/main")
    error_message = "The rest of bootstrap (exact OIDC trust) is unaffected."
  }
}

run "bootstrap_with_a_zone" {
  command = plan
  variables {
    staging_route53_zone_id = "Z0123456789ABCDEFGHIJ"
  }
  assert {
    condition     = strcontains(output.policy_documents.plan_read, "arn:aws:route53:::hostedzone/Z0123456789ABCDEFGHIJ") && !strcontains(output.policy_documents.plan_read, "ChangeResourceRecordSets")
    error_message = "Plan role: read-only access to exactly the given zone."
  }
  assert {
    condition     = strcontains(output.policy_documents.apply_resources, "arn:aws:route53:::hostedzone/Z0123456789ABCDEFGHIJ") && strcontains(output.policy_documents.apply_resources, "route53:ChangeResourceRecordSets")
    error_message = "Apply role: record changes on exactly the given zone."
  }
  assert {
    condition     = !strcontains(output.policy_documents.plan_read, "hostedzone/*") && !strcontains(output.policy_documents.apply_resources, "hostedzone/*")
    error_message = "Never a wildcard hosted zone."
  }
}
