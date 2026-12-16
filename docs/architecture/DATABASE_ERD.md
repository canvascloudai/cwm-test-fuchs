# Database ERD

Diagrams are split by area for readability. All tenant tables carry `organization_id`; relationships between tenant tables are **composite foreign keys** `(organization_id, <parent>_id)`. Field lists show keys and the most important columns only; full definitions are in [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md).

## 1. Identity, tenancy, access, clients

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ MEMBERSHIPS : has
  USERS ||--o{ MEMBERSHIPS : "belongs via"
  USERS ||--o{ USER_IDENTITIES : "authenticates as"
  ROLES ||--o{ MEMBERSHIPS : grants
  ROLES ||--o{ ROLE_PERMISSIONS : contains
  ORGANIZATIONS ||--o{ ROLES : "custom roles (system roles: org null)"
  ORGANIZATIONS ||--o{ INVITATIONS : issues
  ORGANIZATIONS ||--o{ CLIENTS : owns
  CLIENTS ||--o{ CLIENT_MEMBERSHIPS : "grants access"
  USERS ||--o{ CLIENT_MEMBERSHIPS : receives
  ROLES ||--o{ CLIENT_MEMBERSHIPS : "client-scope role"

  ORGANIZATIONS {
    uuid id PK
    text slug UK
    text status
    text default_timezone
    char3 default_currency
  }
  USERS {
    uuid id PK
    citext email
    text status
  }
  USER_IDENTITIES {
    uuid id PK
    uuid user_id FK
    text issuer
    text subject
  }
  MEMBERSHIPS {
    uuid id PK
    uuid organization_id FK
    uuid user_id FK
    uuid role_id FK
    text status
  }
  ROLES {
    uuid id PK
    uuid organization_id "nullable"
    text key
    text scope "org|client"
  }
  ROLE_PERMISSIONS {
    uuid role_id PK
    text permission PK
  }
  INVITATIONS {
    uuid id PK
    uuid organization_id FK
    citext email
    bytea token_hash
    timestamptz expires_at
  }
  CLIENTS {
    uuid id PK
    uuid organization_id FK
    text name
    char3 currency
    text timezone
    bigint monthly_spend_cap_micros
    timestamptz deleted_at
  }
  CLIENT_MEMBERSHIPS {
    uuid id PK
    uuid organization_id FK
    uuid client_id FK
    uuid user_id FK
    uuid role_id FK
  }
```

## 2. Client intelligence, strategy, creatives

```mermaid
erDiagram
  CLIENTS ||--o| BUSINESS_PROFILES : has
  BUSINESS_PROFILES ||--o{ BUSINESS_PROFILE_VERSIONS : versions
  CLIENTS ||--o| BRAND_PROFILES : has
  BRAND_PROFILES ||--o{ BRAND_PROFILE_VERSIONS : versions
  CLIENTS ||--o{ KNOWLEDGE_SOURCES : "analysed from"
  CLIENTS ||--o{ MARKETING_STRATEGIES : has
  MARKETING_STRATEGIES ||--o{ STRATEGY_VERSIONS : versions
  CLIENTS ||--o{ CREATIVES : has
  CREATIVES ||--o{ CREATIVE_VERSIONS : versions
  CLIENTS ||--o{ CREATIVE_ASSETS : stores
  CREATIVE_VERSIONS }o--o{ CREATIVE_ASSETS : "references (by id in content)"

  BUSINESS_PROFILE_VERSIONS {
    uuid id PK
    uuid profile_id FK
    int version
    jsonb content
    uuid agent_run_id "nullable"
  }
  BRAND_PROFILE_VERSIONS {
    uuid id PK
    uuid profile_id FK
    int version
    jsonb content
  }
  STRATEGY_VERSIONS {
    uuid id PK
    uuid strategy_id FK
    int version
    jsonb content "budget allocations in micros"
  }
  CREATIVE_VERSIONS {
    uuid id PK
    uuid creative_id FK
    int version
    text format
    jsonb content
    bytea content_hash
  }
  CREATIVE_ASSETS {
    uuid id PK
    uuid client_id FK
    text kind
    text object_key
    bytea sha256
    text status
  }
```

## 3. Integrations, campaigns, approvals, ad operations

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ INTEGRATIONS : connects
  INTEGRATIONS ||--|| INTEGRATION_CREDENTIALS : "encrypted secret"
  INTEGRATIONS ||--o{ AD_ACCOUNTS : discovers
  CLIENTS ||--o{ AD_ACCOUNTS : "assigned to"
  CLIENTS ||--o{ CAMPAIGNS : has
  AD_ACCOUNTS ||--o{ CAMPAIGNS : "targets"
  CAMPAIGNS ||--o{ CAMPAIGN_VERSIONS : versions
  CAMPAIGNS ||--o{ AD_GROUPS : "live mirror"
  AD_GROUPS ||--o{ ADS : contains
  ADS }o--|| CREATIVE_VERSIONS : uses
  CAMPAIGNS ||--o{ EXTERNAL_ENTITY_REFS : "mapped by"
  CAMPAIGN_VERSIONS ||--o{ APPROVAL_REQUESTS : "subject (polymorphic)"
  APPROVAL_REQUESTS ||--o{ APPROVAL_DECISIONS : records
  APPROVAL_POLICIES ||--o{ APPROVAL_REQUESTS : "snapshotted into"
  AD_ACCOUNTS ||--o{ AD_OPERATIONS : "mutated by"
  AD_OPERATIONS ||--o{ AD_OPERATION_ATTEMPTS : attempts

  AD_ACCOUNTS {
    uuid id PK
    uuid integration_id FK
    uuid client_id FK "nullable until assigned"
    text provider
    text external_account_id
    char3 currency
    text timezone
    text status
  }
  CAMPAIGNS {
    uuid id PK
    uuid client_id FK
    uuid ad_account_id FK
    text status
    uuid current_version_id
    uuid approved_version_id
    uuid published_version_id
  }
  CAMPAIGN_VERSIONS {
    uuid id PK
    uuid campaign_id FK
    int version
    jsonb spec
    bytea content_hash
    bytea material_hash
  }
  APPROVAL_REQUESTS {
    uuid id PK
    text subject_type
    uuid subject_id
    int subject_version
    bytea content_hash
    text status
  }
  APPROVAL_DECISIONS {
    uuid id PK
    uuid request_id FK
    uuid decided_by
    text decision
    bytea content_hash
  }
  AD_OPERATIONS {
    uuid id PK
    uuid plan_id
    int seq
    text operation_type
    text idempotency_key UK
    text authorization_kind
    uuid authorization_ref
    text status
  }
  EXTERNAL_ENTITY_REFS {
    uuid id PK
    text entity_type
    uuid internal_id
    text external_id
    text adpilot_tag
  }
```

## 4. Performance, optimization, reporting

```mermaid
erDiagram
  AD_ACCOUNTS ||--o{ PERFORMANCE_METRICS_DAILY : "reports (partitioned)"
  AD_ACCOUNTS ||--o{ CONVERSION_ACTIONS : defines
  AD_ACCOUNTS ||--o{ SYNC_CURSORS : tracks
  AD_ACCOUNTS ||--o{ SYNC_RUNS : logs
  CLIENTS ||--o{ OPTIMIZATION_POLICIES : governs
  OPTIMIZATION_POLICIES ||--o{ OPTIMIZATION_RUNS : evaluates
  OPTIMIZATION_RUNS ||--o{ OPTIMIZATION_ACTIONS : proposes
  OPTIMIZATION_ACTIONS |o--o| AD_OPERATIONS : "executes via"
  CLIENTS ||--o{ REPORT_DEFINITIONS : schedules
  REPORT_DEFINITIONS ||--o{ REPORTS : generates

  PERFORMANCE_METRICS_DAILY {
    uuid organization_id PK
    uuid ad_account_id PK
    text level PK
    text external_id PK
    date metric_date PK
    text attribution_key PK
    bigint impressions
    bigint clicks
    bigint spend_micros
    bigint conversions_micro
    bigint conversion_value_micros
  }
  OPTIMIZATION_POLICIES {
    uuid id PK
    uuid client_id FK
    text mode
    jsonb limits
    text_arr allowed_actions
    int version
  }
  OPTIMIZATION_ACTIONS {
    uuid id PK
    uuid run_id FK
    text action_type
    text guardrail_decision
    jsonb final_params
    text status
    text idempotency_key UK
  }
  REPORTS {
    uuid id PK
    uuid client_id FK
    date period_start
    date period_end
    text object_key
  }
```

## 5. Billing, AI, workflows, platform

```mermaid
erDiagram
  PLANS ||--o{ SUBSCRIPTIONS : "priced as"
  ORGANIZATIONS ||--o| SUBSCRIPTIONS : has
  ORGANIZATIONS ||--o{ INVOICES : billed
  ORGANIZATIONS ||--o{ USAGE_RECORDS : meters
  ORGANIZATIONS ||--o{ WORKFLOW_RUNS : runs
  WORKFLOW_RUNS ||--o{ WORKFLOW_STEPS : steps
  WORKFLOW_STEPS ||--o{ AGENT_RUNS : "may invoke"
  AGENT_DEFINITIONS ||--o{ AGENT_RUNS : "instance of"
  AGENT_RUNS ||--o{ AGENT_RUN_EVENTS : trace
  AGENT_RUNS ||--o{ LLM_CALLS : "costs"
  ORGANIZATIONS ||--o{ NOTIFICATIONS : delivers
  ORGANIZATIONS ||--o{ AUDIT_LOGS : records
  ORGANIZATIONS ||--o{ KILL_SWITCHES : "scoped (global: org null)"

  SUBSCRIPTIONS {
    uuid id PK
    uuid organization_id FK
    text plan_key FK
    text status
    text provider_subscription_id
  }
  USAGE_RECORDS {
    uuid id PK
    text meter
    bigint quantity
    text idempotency_key UK
  }
  WORKFLOW_RUNS {
    uuid id PK
    text definition_key
    text status
    text idempotency_key
  }
  WORKFLOW_STEPS {
    uuid id PK
    uuid run_id FK
    text step_key
    int attempt
    text status
  }
  AGENT_RUNS {
    uuid id PK
    text agent_key
    int agent_version
    text status
    bigint cost_micros_usd
  }
  LLM_CALLS {
    uuid id PK
    text provider
    text model
    int tokens_in
    int tokens_out
  }
  AUDIT_LOGS {
    uuid id PK
    timestamptz occurred_at
    text actor_type
    text action
    bytea hash
  }
```
