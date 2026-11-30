# Database Architecture

PostgreSQL 17 (managed). One database, one application schema `app`, plus `procrastinate` schema for the job queue. Tenancy model: shared schema, `organization_id` on every tenant-owned row, enforced by RLS and composite foreign keys ([MULTI_TENANCY.md](MULTI_TENANCY.md), ADR-0003).

## 1. Global conventions

| Topic | Convention |
|---|---|
| Primary keys | `id uuid` generated as **UUIDv7** in the application (time-ordered → good B-tree locality, no enumeration). |
| Tenant column | `organization_id uuid NOT NULL` on every tenant-owned table; every tenant table also has `UNIQUE (organization_id, id)` so children can reference `(organization_id, parent_id)` → **cross-tenant references are impossible at the FK level**. |
| Timestamps | `timestamptz` everywhere, stored and returned in UTC (ISO 8601 with `Z`). Display timezone = user pref → client tz → org tz. **Reporting dates** (`metric_date date`) are in the **ad account's timezone**, because platforms report in account time; the account tz is stored on `ad_accounts`. |
| Audit columns | `created_at`, `updated_at` (trigger), `created_by uuid NULL` (user), `updated_by`. |
| Money | `*_micros bigint` + `currency char(3)` (ISO 4217) on the same row. 1 unit = 1,000,000 micros. `bigint` max ≈ 9.2×10¹⁸ micros = 9.2 trillion units — sufficient. Python uses `int` / `Decimal`, never float. Conversion to/from provider formats in adapters only (ADR-0008). |
| Percentages / ratios | `numeric(9,6)` (e.g., budget change limit 0.200000 = 20%). Derived metrics (CTR, CPA, ROAS) are computed at query time from integer counters, not stored. |
| Enums | PostgreSQL `text` + `CHECK` constraint (easier migrations than native enums). |
| Flexible data | `jsonb` only for (a) immutable snapshots (versions), (b) provider-specific settings validated by Pydantic, (c) agent I/O. Never for data that is filtered/joined frequently. |
| Soft deletion | `deleted_at timestamptz NULL` on user-facing aggregates (clients, campaigns, creatives, strategies, report definitions). Partial unique indexes `WHERE deleted_at IS NULL`. Immutable records (versions, decisions, audit, operations, metrics) are never soft-deleted; they are removed only by retention jobs. |
| Optimistic concurrency | `row_version integer` on mutable aggregates; API uses `If-Match`. |
| Naming | snake_case, plural table names, `fk_`, `ix_`, `uq_`, `ck_` prefixes. |

## 2. Entity decisions (vs. proposed list)

| Proposed entity | Decision |
|---|---|
| organizations, users, memberships | Kept. `user_identities` added (IdP linkage, multiple IdPs per user). `invitations` added. |
| roles, permissions | `roles` + `role_permissions` kept (system roles seeded; custom roles later). **Permissions are code constants**, not a table — a DB table would invite drift between code checks and data. |
| clients, client_memberships | Kept. |
| business_profiles, brand_profiles | Kept, both **versioned** (`*_versions` rows hold content; parent row points to current). |
| marketing_strategies | Kept + `strategy_versions`. |
| integrations | Split into `integrations` (connection metadata) and `integration_credentials` (ciphertext only, stricter grants). `oauth_states` added. |
| ad_accounts | Kept; carries `client_id` assignment. |
| campaigns, ad_groups, ads | Kept as **live mirror** of the current published/draft tree. The authoritative *intended* configuration is the immutable `campaign_versions.spec` snapshot. `external_entity_refs` maps internal ids ↔ platform ids. |
| creatives, creative_versions, creative_assets | Kept. |
| approvals | Split into `approval_requests` + `approval_decisions` (append-only) + `approval_policies`. |
| optimization_rules | Renamed `optimization_policies` (a policy holds limits + allowed actions + mode; "rules" implied an if/then engine that we do not want users to author in MVP). |
| optimization_actions | Kept; plus `optimization_runs`. |
| performance_metrics | `performance_metrics_daily`, partitioned monthly. Hourly grain deferred. |
| conversion_events | **Not stored in MVP.** Storing raw conversion events means processing end-customer personal data (GDPR controller/processor complexity). MVP stores conversion **metrics** by `conversion_action` from platform reports. A `conversion_actions` catalogue is added. Raw event forwarding is post-MVP (Q-09). |
| reports | `report_definitions` + `reports` (generated instances). |
| subscriptions, invoices | Kept as mirrors of the billing provider; `plans`, `usage_records` added. |
| ai_agents | `agent_definitions` (versioned prompts/config). |
| agent_runs, workflow_runs | Kept + `workflow_steps`, `agent_run_events`, `llm_calls`. |
| notifications, audit_logs | Kept. |
| *(new)* | `ad_operations`, `ad_operation_attempts`, `kill_switches`, `sync_cursors`, `sync_runs`, `processed_events`, `knowledge_sources`. |

## 3. Entity catalogue

Types abbreviated: `uuid`, `text`, `tstz`=timestamptz, `int`, `bigint`, `bool`, `jsonb`, `num`=numeric. Every tenant table implicitly has `organization_id uuid NOT NULL REFERENCES organizations`, `created_at`, `updated_at`, and `UNIQUE(organization_id,id)`; listed FKs are composite with `organization_id`.

### 3.1 Identity & tenancy

**organizations** — tenant root. *Not tenant-scoped by RLS on itself; visible only via membership.*
| Field | Type | Notes |
|---|---|---|
| id | uuid PK | |
| slug | text UNIQUE | URL slug |
| name | text | |
| status | text | `active, trialing, suspended, pending_deletion, deleted` |
| default_timezone | text | IANA tz |
| default_currency | char(3) | |
| data_region | text | `eu` (MVP single region) |
| settings | jsonb | SoD policy, approval defaults (validated) |
| deletion_requested_at | tstz NULL | 30-day grace |
Indexes: `uq_slug`. Retention: until deletion + 30 d grace, then hard-delete cascade (audit logs retained per §5 in anonymised form).

**users** — global (a person may belong to many orgs). PK `id`. Fields: `email citext` (unique among active), `display_name`, `locale`, `timezone`, `status (active, deactivated)`, `last_login_at`. Retention: deactivated + anonymised 30 d after last membership removal unless legal hold.

**user_identities** — `id`, `user_id FK`, `issuer text`, `subject text`, `UNIQUE(issuer, subject)`. Never trust email for linking without verified-email claim.

**memberships** — tenant. `id`, `user_id FK users`, `role_id FK roles`, `status (active, suspended)`, `UNIQUE(organization_id, user_id)`. Index `(user_id)`.

**invitations** — tenant. `email citext`, `role_id`, `client_grants jsonb`, `token_hash bytea` (SHA-256 of random token), `expires_at`, `accepted_at`, `invited_by`. Retention: 90 d after expiry.

**roles** — `organization_id NULL` for system roles (RLS policy permits `organization_id IS NULL OR = current`). `key text`, `scope text CHECK (scope IN ('org','client'))`, `is_system bool`.

**role_permissions** — `(role_id, permission text)` PK. Permission strings validated against code catalogue at startup.

**client_memberships** — tenant. `user_id`, `client_id`, `role_id (scope=client)`, `UNIQUE(organization_id, client_id, user_id)`. Index `(organization_id, user_id)`.

### 3.2 Clients & intelligence

**clients** — tenant, soft-delete. `name`, `legal_name`, `website_url`, `industry`, `markets text[]` (ISO 3166), `languages text[]`, `currency char(3)`, `timezone`, `status (active, paused, archived)`, `monthly_spend_cap_micros bigint NULL`, `total_spend_cap_micros bigint NULL`, `row_version`, `deleted_at`. Index `(organization_id, status) WHERE deleted_at IS NULL`, trigram index on name (search).

**knowledge_sources** — tenant. `client_id`, `kind (url, upload, manual)`, `uri`, `object_key`, `content_sha256`, `fetched_at`, `status`, `extracted_text_key` (object storage). Retention: while client exists.

**business_profiles** / **brand_profiles** — tenant. Parent row: `client_id UNIQUE`, `current_version_id`. **business_profile_versions** / **brand_profile_versions**: `profile_id`, `version int`, `content jsonb` (Pydantic-validated schema), `source (agent, human)`, `agent_run_id NULL`, `created_by`, `UNIQUE(profile_id, version)`. Immutable.

### 3.3 Strategy & creatives

**marketing_strategies** — tenant, soft-delete. `client_id`, `name`, `status (draft, accepted, archived)`, `current_version_id`, `period_start date`, `period_end date`.
**strategy_versions** — immutable. `strategy_id`, `version`, `content jsonb` (goals, KPIs, channel mix, `budget_allocations[{channel, amount_micros, currency}]`), `agent_run_id NULL`.

**creatives** — tenant, soft-delete. `client_id`, `name`, `concept`, `status (draft, ready, archived)`, `current_version_id`.
**creative_versions** — immutable. `creative_id`, `version`, `format (single_image, video, carousel, responsive_search, text)`, `content jsonb` (headlines, descriptions, primary text, CTA, landing URL, asset refs), `content_hash bytea`, `compliance_status`, `agent_run_id NULL`.
**creative_assets** — tenant. `client_id`, `kind (image, video, logo, font)`, `object_key`, `mime_type`, `bytes bigint`, `width`, `height`, `duration_ms`, `sha256 bytea`, `status (uploading, scanning, ready, rejected)`, `rejection_reason`, `origin (upload, ai_generated)`, `generation_metadata jsonb` (model, prompt hash — for AI-content labelling). `UNIQUE(organization_id, client_id, sha256)` for dedupe. Retention: while referenced; unreferenced + archived 180 d → delete.

### 3.4 Integrations

**integrations** — tenant. `provider (google_ads, meta_ads, tiktok_ads)`, `display_name`, `status (connected, degraded, reauth_required, revoked)`, `connected_by`, `granted_scopes text[]`, `provider_user_ref text` (e.g., Meta business id, Google user id — non-secret), `last_health_check_at`, `last_error jsonb`. Index `(organization_id, provider)`.

**integration_credentials** — tenant, **restricted grant** (only `integrations` repository role reads ciphertext). `integration_id UNIQUE`, `ciphertext bytea`, `encrypted_data_key bytea`, `kms_key_id text`, `token_expires_at tstz NULL`, `refresh_expires_at tstz NULL`, `rotated_at`. Retention: deleted immediately on disconnect/revoke (crypto-shred by deleting data key).

**oauth_states** — tenant. `state_hash bytea UNIQUE`, `provider`, `user_id`, `pkce_verifier_enc bytea NULL`, `redirect_after text`, `expires_at`, `consumed_at`. Retention: 24 h.

**ad_accounts** — tenant. `integration_id`, `provider`, `external_account_id text`, `name`, `currency char(3)`, `timezone text`, `status (discovered, assigned, unassigned, disabled, access_lost)`, `client_id NULL FK clients`, `manager_ref text NULL` (Google login-customer-id / Meta business id / TikTok BC id), `capabilities jsonb` (cached capability probe), `UNIQUE(organization_id, provider, external_account_id)`. Index `(organization_id, client_id)`. **The same external account may be connected by two different orgs** (agency switch) — allowed; isolation is per org.

### 3.5 Campaigns

**campaigns** — tenant, soft-delete. `client_id`, `ad_account_id NULL` (required before validation), `provider`, `name`, `objective` (normalized enum), `status` (lifecycle, see CAMPAIGN_LIFECYCLE.md), `current_version_id`, `approved_version_id NULL`, `published_version_id NULL`, `external_ref_id NULL`, `strategy_version_id NULL`, `start_date`, `end_date`, `row_version`, `deleted_at`. Indexes `(organization_id, client_id, status)`, `(organization_id, provider, status)`.

**campaign_versions** — immutable. `campaign_id`, `version int`, `spec jsonb` (full normalized tree: campaign settings, budgets, ad groups, targeting, ads with creative_version refs), `content_hash bytea` (SHA-256 of canonical JSON of `spec` + referenced creative content hashes), `material_hash bytea` (hash of approval-relevant subset), `created_by`, `created_via (human, agent, sync_import)`, `validation_result jsonb`, `compliance_result jsonb`, `UNIQUE(campaign_id, version)`. Retention: life of campaign + 24 months after archive (contractual evidence).

**ad_groups** — tenant. Live mirror: `campaign_id`, `name`, `status`, `daily_budget_micros NULL`, `bid_strategy jsonb`, `targeting jsonb`, `external_ref_id NULL`. (Meta "ad set", TikTok "ad group", Google "ad group" — campaign-level vs ad-set-level budgets handled by `budget_level` on the version spec.)

**ads** — tenant. `ad_group_id`, `creative_version_id`, `name`, `status`, `external_ref_id NULL`.

**external_entity_refs** — tenant. `provider`, `ad_account_id`, `entity_type (campaign, budget, ad_group, ad, creative, asset)`, `internal_id uuid`, `external_id text`, `adpilot_tag text` (stable reference embedded in external name/label for reconciliation), `UNIQUE(organization_id, provider, ad_account_id, entity_type, external_id)`, `UNIQUE(organization_id, entity_type, internal_id, ad_account_id)`.

### 3.6 Approvals

**approval_policies** — tenant. `scope (org, client)`, `client_id NULL`, `subject_type`, `rules jsonb` (e.g., `{min_agency_approvers:1, min_client_approvers:1, separation_of_duties:true, expires_after_hours:168}`).
**approval_requests** — tenant. `subject_type (campaign_version, optimization_action, report)`, `subject_id`, `subject_version int`, `content_hash bytea`, `policy_snapshot jsonb`, `status (pending, granted, rejected, superseded, expired, cancelled)`, `requested_by`, `expires_at`, `resolved_at`. Index `(organization_id, subject_type, subject_id, status)`. Partial unique: one `pending` per `(subject_type, subject_id)`.
**approval_decisions** — append-only. `request_id`, `decided_by`, `decision (approve, reject)`, `content_hash bytea` (must equal request hash), `comment`, `approver_role_snapshot text`, `ip_hash`, `user_agent_hash`. Retention: subject life + 24 months; every decision is also written to `audit_logs` (6 years), so evidence outlives the row.

### 3.7 Ad operations (mutation ledger)

**ad_operations** — tenant. `plan_id uuid`, `seq int`, `provider`, `ad_account_id`, `operation_type (create_campaign, update_budget, set_status, create_ad_group, upload_asset, create_creative, create_ad, update_bid, …)`, `target_internal_id`, `target_external_id NULL`, `payload jsonb` (normalized, validated), `idempotency_key text`, `authorization_kind (campaign_approval, optimization_approval, guardrail_decision, user_command, kill_switch)` — `user_command` only for spend-reducing/neutral ops (pause, resume of an approved version), checked against the user's permission at execution, `authorization_ref uuid`, `status (pending, sent, confirmed, failed, unknown, needs_human, cancelled)`, `expected_pre_state jsonb` (compare-and-set precondition), `result jsonb`, `error jsonb`, `attempt_count int`, `next_attempt_at`, `executed_at`, `confirmed_at`. `UNIQUE(organization_id, idempotency_key)`. Index `(status, next_attempt_at)`, `(organization_id, ad_account_id, created_at)`. Retention: 24 months online, then archive to object storage (financial evidence).
**ad_operation_attempts** — append-only per attempt: request summary (redacted), provider request id, http status, latency, error class.
**kill_switches** — `scope (global, organization, client, ad_account, policy)`, `scope_id NULL`, `engaged bool`, `reason`, `engaged_by`, `engaged_at`. Global row has `organization_id NULL` (readable by all, writable only by platform operators).

### 3.8 Performance

**performance_metrics_daily** — tenant, **range-partitioned by `metric_date` (monthly)**.
| Field | Type |
|---|---|
| organization_id, client_id, ad_account_id | uuid |
| provider | text |
| level | text (`account, campaign, ad_group, ad`) |
| external_id | text |
| internal_id | uuid NULL (resolved via external_entity_refs) |
| metric_date | date (account tz) |
| currency | char(3) |
| impressions, clicks, reach_estimate | bigint (reach is non-additive; stored per day, never summed in UI) |
| spend_micros | bigint |
| conversions_micro | bigint (conversions ×10⁶; platforms report fractional conversions) |
| conversion_value_micros | bigint |
| video_views, engagements | bigint |
| extra | jsonb (platform-specific metrics) |
| attribution_key | text (e.g., `meta:7d_click_1d_view`, `google:default`) |
| source_sync_run_id | uuid |
| fetched_at | tstz |
PK `(organization_id, ad_account_id, level, external_id, metric_date, attribution_key)` (includes partition key). Index `(organization_id, client_id, metric_date)`. BRIN on `metric_date` optional per partition. Retention: 37 months online (supports YoY + current), then aggregated to monthly and raw partitions detached/archived to Parquet in object storage.

**conversion_actions** — tenant. `ad_account_id`, `external_id`, `name`, `category`, `is_primary bool`.
**sync_cursors** — tenant. `ad_account_id`, `sync_kind (metrics, structure, status)`, `last_success_at`, `watermark_date`, `lookback_days`, `consecutive_failures`.
**sync_runs** — tenant. `ad_account_id`, `kind`, `window_start`, `window_end`, `status`, `rows_upserted`, `raw_payload_key`, `error`. Retention 90 d.

### 3.9 Optimization

**optimization_policies** — tenant. `client_id`, `scope (client, campaign)`, `campaign_id NULL`, `mode (recommend_only, approval_required, controlled_automation)`, `limits jsonb` (validated `GuardrailLimits`, money as micros), `allowed_actions text[]`, `evaluation_cron text`, `enabled bool`, `version int`, `approved_by`, `approved_at` (policy changes that loosen limits require `optimization.policy.manage` + audit).
**optimization_runs** — tenant. `policy_id`, `policy_version`, `started_at`, `status`, `metrics_snapshot_key`, `agent_run_ids uuid[]`.
**optimization_actions** — tenant. `run_id`, `campaign_id`, `target (entity type + internal id)`, `action_type`, `proposed jsonb`, `rationale text`, `guardrail_decision (allow, require_approval, deny)`, `guardrail_reasons jsonb`, `final_params jsonb` (after clamping), `status (proposed, awaiting_approval, approved, executing, executed, failed, denied, expired, superseded)`, `ad_operation_id NULL`, `idempotency_key UNIQUE per org`, `outcome jsonb` (measured later).

### 3.10 Reporting, billing, AI, workflows, notifications, audit

**report_definitions** — tenant, soft-delete: `client_id`, `template`, `schedule_cron`, `recipients jsonb`, `sections jsonb`.
**reports** — tenant: `definition_id NULL`, `client_id`, `period_start`, `period_end`, `status`, `object_key` (PDF), `data_snapshot_key`, `narrative_agent_run_id`, `share_token_hash NULL`, `share_expires_at`. Retention 24 months.

**plans** — global: `key (starter, growth, agency_pro, enterprise)`, `entitlements jsonb`, `provider_price_ids jsonb`.
**subscriptions** — tenant: `plan_key`, `status (trialing, active, past_due, unpaid, canceled, incomplete, paused)`, `provider_customer_id`, `provider_subscription_id`, `current_period_start/end`, `cancel_at`, `seats int`.
**invoices** — tenant: mirror: `provider_invoice_id UNIQUE`, `number`, `amount_due_micros`, `amount_paid_micros`, `currency`, `status`, `hosted_url`, `issued_at`. Retention: 10 years (tax law varies; strictest common EU requirement).
**usage_records** — tenant: `meter (ai_credits, clients, seats, storage_gb)`, `quantity bigint`, `period_start`, `idempotency_key UNIQUE`, `source_ref`.

**agent_definitions** — global: `key`, `version`, `prompt_template_ref` (git path + hash), `input_schema jsonb`, `output_schema jsonb`, `task_class`, `allowed_tools text[]`, `status`.
**agent_runs** — tenant: `agent_key`, `agent_version`, `workflow_run_id`, `status (queued, running, succeeded, failed, cancelled)`, `input jsonb`, `output jsonb`, `validation_errors jsonb`, `tokens_in`, `tokens_out`, `cost_micros_usd bigint`, `model_ids text[]`, `trace_id`, `started_at`, `finished_at`. Retention: 180 d full I/O, then I/O stripped (metadata kept 24 months).
**agent_run_events** — tenant: ordered tool calls / model calls summaries for inspection. Retention 90 d.
**llm_calls** — tenant, partitioned monthly: `agent_run_id NULL`, `task`, `provider`, `model`, `tokens_in/out`, `cached_tokens`, `cost_micros_usd`, `latency_ms`, `status`, `fallback_of NULL`. Retention 24 months (billing evidence).

**workflow_runs** — tenant: `definition_key`, `definition_version`, `subject_type`, `subject_id`, `status (pending, running, waiting, paused, succeeded, failed, cancelled)`, `input jsonb`, `context jsonb`, `idempotency_key UNIQUE per org`, `started_by`, `cancel_requested_at`.
**workflow_steps** — tenant: `run_id`, `step_key`, `attempt`, `status`, `output jsonb`, `error jsonb`, `job_id bigint`, `started_at`, `finished_at`, `UNIQUE(run_id, step_key, attempt)`. Retention: 180 d after run end (metadata 24 months).

**notifications** — tenant: `user_id`, `kind`, `payload`, `read_at`, `channel_status jsonb`. Retention 90 d.
**notification_preferences** — tenant: `user_id`, `kind`, `channels text[]`.
**processed_events** — `(handler, event_id)` PK. Retention 30 d.

**audit_logs** — tenant (nullable `organization_id` for platform-level events), partitioned monthly, **INSERT-only** for app role. `id`, `occurred_at`, `actor_type (user, system, agent, platform_operator)`, `actor_id`, `on_behalf_of`, `action`, `resource_type`, `resource_id`, `client_id NULL`, `before jsonb`, `after jsonb` (redacted), `request_id`, `ip_hash`, `prev_hash bytea`, `hash bytea` (per-org hash chain). Retention: 6 years (financial actions, approvals) — see §5.

## 4. Indexing principles

* Every tenant query path starts with `organization_id`; composite indexes lead with it.
* Partial indexes for "active" sets (`WHERE deleted_at IS NULL`, `WHERE status IN (...)`).
* JSONB GIN only where queried (none on version snapshots).
* Job queue indexes managed by Procrastinate.

## 5. Retention policy summary

| Data | Online retention | After |
|---|---|---|
| Audit logs (security, approvals, financial ops) | 6 years | Delete; personal fields pseudonymised after user deletion |
| Invoices | 10 years | Delete |
| Ad operations ledger | 24 months | Archive (object storage, encrypted) to 6 years |
| Campaign versions & approval decisions | Campaign life + 24 months | Delete with campaign (decisions summarised in audit) |
| Performance daily metrics | 37 months | Monthly aggregates kept for life of client; raw archived |
| Raw provider payload snapshots | 30 days (metrics), 90 days (structure) | Delete |
| Agent run I/O | 180 days | Strip I/O, keep metadata 24 months |
| LLM call ledger | 24 months | Delete |
| Workflow step outputs | 180 days | Strip |
| Notifications | 90 days | Delete |
| OAuth states | 24 hours | Delete |
| Credentials | Until disconnect | Crypto-shred |
| Knowledge sources / crawled text | Life of client | Delete with client |
| Organization deletion | 30-day grace | Hard delete all tenant rows + objects; backups expire per backup retention (35 d) |

Retention values are **defaults pending legal review** (OPEN_QUESTIONS Q-07). Implemented by a daily `retention` job per table, operating partition-wise where possible (`DETACH PARTITION` + archive + `DROP`).

## 6. Historical data and versioning

* **Campaign history**: `campaign_versions` (immutable intended state) + `ad_operations` (what was actually sent) + `performance.status drift` events (what changed on the platform outside ADPILOT). Together they answer "who changed what, when, and was it approved".
* **Approval history**: `approval_requests` + `approval_decisions` are never updated except `approval_requests.status` transitions; decisions are append-only.
* **Profile/strategy/creative history**: versioned tables with `current_version_id` pointer.

## 7. Migration strategy

* **Alembic**, autogenerate as a draft only; every migration reviewed. Migrations run as `adpilot_migrator` role (owns tables) in a one-shot task before new app version rolls out.
* **Expand → migrate → contract** for zero-downtime: add nullable columns / new tables (expand); dual-write/backfill in batches via jobs; switch reads; drop old in a later release (contract). No destructive change in the same release that stops using a column.
* Long-running index builds `CREATE INDEX CONCURRENTLY` (separate non-transactional migration).
* RLS policies, grants and partitions are **part of migrations** and covered by tests (`tests/tenant_isolation` asserts every table with `organization_id` has RLS enabled + forced + a policy).
* Partition management: a monthly job creates partitions 3 months ahead (`pg_partman` not required; simple job).
* Seed data (system roles, plans) via idempotent data migrations.
* Every migration tested in CI against a production-like snapshot schema (`alembic upgrade head` + `downgrade -1` on the test DB; downgrade is best-effort, restores are via PITR).

## 8. Database roles

| Role | Used by | Privileges |
|---|---|---|
| `adpilot_migrator` | migrations | owner of schema; not used at runtime |
| `adpilot_app` | api, worker | DML on app tables; **no BYPASSRLS**; INSERT-only on `audit_logs`; no access to `integration_credentials` except via `adpilot_vault` SECURITY DEFINER functions *(or separate role, see MULTI_TENANCY.md)* |
| `adpilot_platform_ops` | admin tooling, retention jobs, global metrics, owner of SECURITY DEFINER functions | **No BYPASSRLS** (not grantable on RDS, ADR-0019): explicit `platform_ops_all` RLS policy on every table; used only in audited platform-operator code paths |
| `adpilot_readonly` | BI / support (break-glass) | SELECT with RLS forced, time-boxed |
