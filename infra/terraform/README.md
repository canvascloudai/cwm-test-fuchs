# ADPILOT — AWS infrastructure (Terraform)

**Status (2026-11-30): written and statically verified, NOT applied.** No AWS account access
has been configured, so nothing here has been planned against or deployed to AWS. Verified so far:
`terraform fmt`, `terraform validate` (Terraform 1.13.5, AWS provider 6.74, random 3.9) for every
stack/module, a Trivy IaC misconfiguration scan with 0 open findings (2 documented exceptions), and
local execution of the database SQL as a non-superuser admin (RDS-equivalent privileges).

Decisions: AWS, region **eu-central-1** (Q-14, ADR-0013); Keycloak retained for M1 (Q-01, ADR-0004).

```
infra/terraform/
├── bootstrap/            one-time, per account: state bucket (S3 + KMS), GitHub OIDC provider, CI roles
├── modules/
│   ├── network/          VPC, public/private/data subnets ×2 AZ, NAT, S3 endpoint, flow logs
│   └── ecs_service/      Fargate task definition + service, per-service IAM + log group
└── envs/staging/         the staging environment
```

## What staging contains

| Area | Resources | Notes |
|---|---|---|
| Network | VPC 10.40.0.0/16, 2 AZs, public/private/data tiers, 1 NAT gateway, S3 gateway endpoint, VPC flow logs (REJECT) | Data tier has no internet route. Single NAT = cost trade-off (egress SPOF in staging). |
| Edge | ALB (TLS 1.2/1.3 policy, HTTP→HTTPS, access logs), ACM certificate (DNS-validated), Route 53 `app.` and `auth.` records, WAF (IP reputation, known bad inputs, common rule set, 2000 req/5 min/IP) | The API is **not** routed on the ALB; the browser only talks to the BFF. Keycloak `/admin` and master realm blocked unless `admin_allowed_cidrs` is set. |
| Compute | ECS Fargate cluster; services `web` (0.25 vCPU/0.5 GB), `api` (0.5/1), `worker` (0.5/1, **Fargate Spot**), `keycloak` (1/2); one-off tasks `migrate` and `db-bootstrap`; Service Connect (`web → http://api:8000`) | Read-only root FS for web/api/worker/one-off tasks; deployment circuit breaker with rollback; ECS Exec off. |
| Data | RDS PostgreSQL 17 `db.t4g.small` single-AZ, gp3 20→100 GB, SSL enforced, PITR 7 days, Performance Insights, deletion protection; ElastiCache **Valkey 8** `cache.t4g.micro`, TLS + AUTH | RDS master password managed by RDS in Secrets Manager. |
| Storage | S3 `assets` (versioned) and `raw` (30-day expiry), SSE-KMS, TLS-only, public access blocked; ECR repos (immutable tags, scan on push, KMS) | |
| Security | KMS keys `data` and `credentials` (rotation on); Secrets Manager for every credential; least-privilege IAM per service | API task role can only *encrypt* with the credentials key; worker can decrypt. |
| Observability | CloudWatch log groups per service (KMS, 30 days), RDS logs, Container Insights, alarms (ALB 5xx, unhealthy targets, ECS CPU, RDS CPU/storage/memory, cache memory) → SNS (KMS) → e-mail, monthly AWS Budget | Traces (ADOT → X-Ray/CloudWatch) are a follow-up; `ADP_OTEL_ENABLED=false` in staging for now. |
| CI/CD | GitHub OIDC roles: `terraform-plan` (PRs/main), `terraform-apply-staging` and `gha-deploy` (environment `staging` only) | **No long-lived AWS access keys anywhere.** |

### Secrets never enter Terraform state
Generated credentials use Terraform **ephemeral** `random_password` values written through
**write-only** arguments (`secret_string_wo`, ElastiCache `auth_token_wo`). The RDS master password is
managed by RDS. AI provider keys (`<env>/ai-providers`) are created **empty** and are set by a human only
after Q-08 (AI data-processing review) is resolved.

### Rough monthly cost (estimate, eu-central-1, on-demand, low traffic)
NAT gateway ~35 USD + data · ALB ~20 · WAF ~10 · RDS ~30 + storage ~3 · Valkey ~13 · Fargate ~70
(Keycloak ~35 of it) · Secrets Manager ~4 · KMS ~2 · CloudWatch/Container Insights ~10–20 ·
**≈ 200–230 USD/month.** Not verified against a real bill. Setting `desired_count = 0` stops all
services (RDS, NAT and ALB keep costing). The budget alarm defaults to 300 USD.

## Prerequisites
* An AWS account dedicated to staging (separate from production), admin access for the one-time bootstrap.
* A public Route 53 hosted zone for the staging domain (e.g. `staging.adpilot.example`).
* Terraform ≥ 1.11 (1.13.5 used for verification), AWS CLI v2.
* GitHub repository admin rights (environments, variables).

## One-time setup

### 1. Bootstrap the account (local admin credentials, once)
```bash
cd infra/terraform/bootstrap
terraform init
terraform apply -var "state_bucket_name=adpilot-tfstate-<account-id>"
```
Outputs: state bucket, plan/apply role ARNs. Bootstrap keeps **local** state; store `terraform.tfstate`
securely or migrate it into the bucket (add an `s3` backend block with key `bootstrap/terraform.tfstate`
and run `terraform init -migrate-state`).

### 2. Configure GitHub
* Create environment **`staging`** with required reviewers (Settings → Environments).
* Repository variables (Settings → Variables → Actions): `AWS_ACCOUNT_ID`, `TF_STATE_BUCKET`,
  `AWS_TERRAFORM_PLAN_ROLE_ARN`, `AWS_TERRAFORM_APPLY_ROLE_ARN`, `STAGING_DOMAIN`,
  `STAGING_ROUTE53_ZONE_ID`, `STAGING_ALARM_EMAIL`; after step 3 also `AWS_DEPLOY_ROLE_ARN`.
  None of these are secrets.

### 3. Create staging infrastructure (services start at 0 tasks)
```bash
cd infra/terraform/envs/staging
cp backend.hcl.example backend.hcl        # fill in the bucket name
cp terraform.tfvars.example terraform.tfvars
terraform init -backend-config=backend.hcl
terraform plan  -var desired_count=0 -out tfplan
terraform apply tfplan
```
Takes ~15–20 minutes (RDS, ACM validation). Set `AWS_DEPLOY_ROLE_ARN` from the `deploy_role_arn` output.

### 4. First deploy
Run **Actions → deploy-staging** with `run_db_bootstrap = true`. It builds and pushes images, runs the
`db-bootstrap` task (roles, database, Keycloak DB, password sync) and the `migrate` task, then rolls out
the services and smoke-checks `https://app.<domain>/healthz` and the Keycloak realm.
Afterwards set `desired_count` back to 1 (default) — the deploy workflow already applies with the default.

### 5. Create the first staging users
The staging realm has **no users** (none are baked into images). Create them in the Keycloak admin
console from an allow-listed IP (`admin_allowed_cidrs`), with the admin password from Secrets Manager
`adpilot-staging/keycloak-admin`.

## Routine operations
* **Deploy:** Actions → deploy-staging (reviewed). Phase 1 registers the new migration task and runs it;
  phase 2 rolls out the new app images. Schema changes must follow expand → migrate → contract
  (DATABASE_ARCHITECTURE.md §7) because old app tasks run against the new schema during rollout.
* **Plan on PRs:** `terraform` workflow — fmt, validate, Trivy IaC scan always; plan when AWS variables exist.
* **Rotate generated secrets:** bump `secrets_version`, apply, then run deploy-staging with
  `run_db_bootstrap = true` (re-syncs PostgreSQL role passwords) — services pick up new values on rollout.
* **Set AI provider keys (only after Q-08):**
  `aws secretsmanager put-secret-value --secret-id adpilot-staging/ai-providers --secret-string '{"openai_api_key":"…","gemini_api_key":"…"}'`
* **Pause spend:** `terraform apply -var desired_count=0`.

## Destroy staging
```bash
cd infra/terraform/envs/staging
terraform apply -var deletion_protection=false      # lifts RDS + ALB protection
aws s3 rm s3://adpilot-staging-assets-<account-id> --recursive   # versioned bucket must be emptied;
aws s3api delete-objects ...                                     # including old versions (see AWS docs)
terraform destroy
```
RDS writes a final snapshot (`adpilot-staging-final`) — delete it manually when no longer needed.
KMS keys enter a 30-day pending-deletion window; secrets a 7-day recovery window. ECR repositories
with images must be emptied first (`aws ecr batch-delete-image`). The bootstrap stack (state bucket)
has `prevent_destroy` and is intentionally not part of this procedure.

## Known gaps and things to verify on first apply
* Nothing has been applied — expect first-apply fixes (e.g. service quotas, ACM validation timing).
* `db-bootstrap` is tested locally as a non-superuser admin; RDS-specific behaviour (e.g. `rds.force_ssl`,
  role grants on PG 17 in RDS) is verified only on first run.
* The apply role is scoped to the services in use and to `/adpilot/` IAM paths; tighten it further with
  IAM Access Analyzer policy generation from CloudTrail after the first successful apply.
* No interface VPC endpoints (cost); AWS API traffic leaves via NAT.
* Production needs: Multi-AZ RDS, ≥2 tasks per service, one NAT per AZ, Keycloak hosting decision
  (Q-01, before launch), traces (ADOT), backup copies to a second region, separate AWS account.
* `deploy-staging.yml` has never run (it requires the AWS setup above).
