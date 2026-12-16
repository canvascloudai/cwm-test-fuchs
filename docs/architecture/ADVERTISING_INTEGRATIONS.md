# Advertising Integration Architecture

Feasibility evidence and verification dates: [ADVERTISING_API_FEASIBILITY.md](ADVERTISING_API_FEASIBILITY.md). This document defines the abstraction; it does **not** claim any platform capability beyond what that report confirms.

## 1. Layering

```mermaid
flowchart TB
  subgraph Domain
    CMP[campaigns<br/>normalized model]
    OPT[optimization]
    PRF[performance]
    INT[integrations]
  end
  GW["ad_operations gateway<br/>(intent ledger, idempotency, locks, reconciliation)"]
  subgraph Port["providers.ads (port)"]
    IF["AdProvider protocol<br/>+ capability descriptor"]
    MAP["Mappers: normalized ↔ provider DTOs"]
    ERR["Error normaliser"]
    RL["Rate limiter (Redis token buckets)"]
  end
  subgraph Adapters
    GA["GoogleAdsProvider<br/>(google-ads Python client, gRPC)"]
    MA["MetaAdsProvider<br/>(Graph API over HTTPS)"]
    TA["TikTokAdsProvider<br/>(Business API v1.3 over HTTPS)"]
    MK["MockProvider<br/>(stateful fake, contract-tested)"]
  end
  CMP --> GW
  OPT --> GW
  GW --> IF
  PRF --> IF
  INT --> IF
  IF --> MAP --> GA & MA & TA & MK
  IF --> RL
  GA & MA & TA --> ERR
```

* Domain modules speak only the normalized model and the `AdProvider` protocol.
* Mutations reach adapters **only through the gateway** (ADR-0009). `performance` and `integrations` call read operations directly.
* Each adapter is pinned to a provider API version (config), owns DTO mapping and error translation, and exposes a capability descriptor.

## 2. Provider port

```python
class AdProvider(Protocol):
    provider: ProviderKey                          # google_ads | meta_ads | tiktok_ads
    api_version: str                               # e.g. "v26", "v27.0", "v1.3"

    def capabilities(self) -> ProviderCapabilities: ...

    # --- OAuth / connection (called by integrations) ---
    def build_authorize_url(self, state: str, pkce: PkceChallenge | None, redirect_uri: str) -> str: ...
    async def exchange_code(self, code: str, verifier: str | None, redirect_uri: str) -> ProviderTokenSet: ...
    async def refresh(self, creds: ProviderTokenSet) -> ProviderTokenSet: ...          # NotSupported for non-expiring tokens
    async def revoke(self, creds: ProviderTokenSet) -> None: ...
    async def introspect(self, s: ProviderSession) -> GrantInfo: ...                  # scopes / assets granted

    # --- Account discovery & authorization ---
    async def list_accessible_accounts(self, s: ProviderSession) -> list[DiscoveredAccount]: ...
    async def get_account(self, s: ProviderSession, account: AccountRef) -> AccountInfo: ... # currency, tz, status

    # --- Read structure ---
    async def get_campaigns(self, s, account, filter: CampaignFilter) -> Page[ExtCampaign]: ...
    async def get_ad_groups(self, s, account, campaign_ext_id) -> Page[ExtAdGroup]: ...
    async def get_ads(self, s, account, ad_group_ext_id) -> Page[ExtAd]: ...
    async def find_by_reference(self, s, account, entity_type, adpilot_tag) -> ExtEntity | None: ...  # reconciliation

    # --- Mutations (gateway only) ---
    async def execute(self, s, account, op: AdOperation) -> OperationResult: ...
    #   op.type ∈ capabilities().supported_operations; payload = provider-agnostic, adapter maps it

    # --- Creative upload ---
    async def upload_image(self, s, account, asset: AssetStream) -> ExtAssetRef: ...
    async def upload_video(self, s, account, asset: AssetStream) -> ExtAssetRef: ...       # may be async on platform

    # --- Reporting ---
    async def fetch_performance(self, s, account, req: ReportRequest) -> AsyncIterator[MetricRow]: ...
    async def fetch_conversion_actions(self, s, account) -> list[ExtConversionAction]: ...

    # --- Targeting & reference data (read-only helpers for Campaign Agent) ---
    async def search_targeting(self, s, account, kind: TargetingKind, query: str) -> list[TargetingOption]: ...
```

`ProviderSession` is created by `integrations.with_credentials()` inside the worker; it holds decrypted tokens in memory only, plus account context (e.g., Google `login-customer-id`).

### Operation types (normalized)

`create_campaign`, `update_campaign`, `set_campaign_status`, `create_budget` (Google shared budget), `update_budget`, `create_ad_group`, `update_ad_group`, `set_ad_group_status`, `upload_image`, `upload_video`, `create_creative` (Meta ad creative), `create_ad`, `update_ad`, `set_ad_status`, `add_negative_keywords` (Google), `update_bid_target`, `remove_entity` (restricted; not used by optimization).

## 3. Capability descriptor and matrix

```python
class ProviderCapabilities(BaseModel):
    objectives: set[NormalizedObjective]
    campaign_types: set[str]                      # provider-native names for display
    budget_levels: set[Literal["campaign", "ad_group"]]
    budget_kinds: set[Literal["daily", "lifetime"]]
    supported_operations: set[OperationType]
    creative_formats: dict[str, FormatSpec]       # char limits, aspect ratios, durations, file limits
    targeting_kinds: set[TargetingKind]
    metrics: set[MetricKey]
    reporting_mode: Literal["sync_stream", "async_job", "sync_and_async"]
    requires_special_ad_category: bool
    status: Literal["available", "requires_approval", "mocked"]
```

**Capability matrix (MVP intent; evidence column refers to the feasibility report).** "Planned" = intended ADPILOT support once access is granted; "Out" = not supported in MVP.

| Capability | Google Ads | Meta Ads | TikTok Ads |
|---|---|---|---|
| OAuth connect | Planned — OAuth 2.0, scope `adwords` [Confirmed] | Planned — Facebook Login for Business (config_id) [Confirmed] | Planned — advertiser authorization URL + auth_code [Confirmed via SDK/search; portal unverified] |
| Token refresh | Refresh token (access tokens 1 h) [Confirmed] | Business-integration system user token (default non-expiring) or user token [Confirmed] | Long-term token, no refresh; invalid on revoke [Confirmed via search summary, needs portal check] |
| Account discovery | Accessible customers + manager hierarchy [Investigate exact service] | Business/ad accounts via Business Manager API (`business_management`) [Confirmed permission] | `/oauth2/advertiser/get/` [Confirmed in official SDK] |
| Read campaigns/ad groups/ads | Planned (GAQL) | Planned | Planned (`/campaign/get/`, `/adgroup/get/`, `/ad/get/`) |
| Create campaign | Planned — Search, Performance Max (MVP); Display/Demand Gen later; Video [Investigate] | Planned — campaign/ad set/ad/creative | Planned — `/campaign/create/` etc. |
| Update / status changes | Planned | Planned (1 edit per object per 30 s default; 4 budget changes/hour per ad set) [Confirmed] | Planned — `/campaign/status/update/` etc. |
| Budget management | Campaign budgets (shared or not) | Campaign (CBO) or ad set budgets | Campaign or ad group budgets (`budget_mode`) |
| Image upload | Planned (asset service) [Investigate details] | Planned (ad images) [Investigate endpoint details] | Planned `/file/image/ad/upload/` [Confirmed in SDK] |
| Video upload | YouTube-hosted video assets for video formats [Investigate] | Planned (ad videos; async processing) [Investigate] | Planned `/file/video/ad/upload/` [Confirmed in SDK] |
| Keywords / negatives | Planned (RMF-mandatory for Standard) | n/a | n/a (search ads out of MVP) |
| Reporting | Sync stream (GAQL `SearchStream`) | Sync + async jobs (Insights) [Confirmed] | Sync `/report/integrated/get/` + async `/report/task/*` [Confirmed in SDK] |
| Conversion actions (read) | Planned | Planned | Planned (pixel/event read) [Investigate] |
| Conversion upload | **Out** (Data Manager API for new integrations) [Confirmed restriction] | **Out** (Conversions API post-MVP) | **Out** (Events API post-MVP) |
| Audience upload (customer lists) | **Out** (Customer Match restricted to Data Manager API for new adopters) | **Out** | **Out** |
| Special ad categories | n/a (policy-based) | Required declaration for regulated categories [Investigate exact field] | [Investigate] |
| Sandbox / test accounts | Test accounts with Test access [Confirmed] | Dev-tier app on own ad account [Confirmed tier] | Sandbox environment [Investigate] |

## 4. Normalized campaign model

Platform-neutral, but **not** lowest-common-denominator: common fields are typed; platform-specific settings live in a typed, provider-discriminated extension.

```python
class CampaignSpec(BaseModel):
    provider: ProviderKey
    ad_account_id: UUID
    name: str                                  # adapter appends reference tag
    objective: NormalizedObjective             # AWARENESS | TRAFFIC | ENGAGEMENT | LEADS | APP_PROMOTION | SALES
    schedule: Schedule                         # start/end in account tz
    budget: Budget                             # level (campaign|ad_group), kind (daily|lifetime), amount_micros, currency
    bidding: BiddingSpec                       # strategy enum + target_cpa_micros / target_roas (numeric) / bid caps
    geo: GeoTargeting                          # ISO country codes + platform geo ids
    languages: list[str]
    ad_groups: list[AdGroupSpec]
    tracking: TrackingSpec                     # conversion action refs, URL params (UTM)
    compliance: ComplianceDeclarations         # special ad categories, AI-generated content flags
    ext: GoogleCampaignExt | MetaCampaignExt | TikTokCampaignExt   # discriminated by provider

class AdGroupSpec(BaseModel):
    key: str                                   # stable key inside the version (for diffing)
    name: str
    budget: Budget | None
    targeting: AudienceTargeting               # age, gender, interests, custom audiences refs, placements
    ext: GoogleAdGroupExt | MetaAdSetExt | TikTokAdGroupExt   # e.g. keywords (Google), optimization_goal (Meta), placement (TikTok)
    ads: list[AdSpec]

class AdSpec(BaseModel):
    key: str
    name: str
    creative_version_id: UUID
    final_url: HttpUrl
    ext: GoogleAdExt | MetaAdExt | TikTokAdExt
```

### Objective mapping (illustrative; exact enum values pinned per API version in Phase 2)

| Normalized | Google Ads | Meta (ODAX objectives) | TikTok |
|---|---|---|---|
| AWARENESS | Display/Video reach-oriented campaign types | Awareness | Reach |
| TRAFFIC | Search / PMax with click goals | Traffic | Traffic |
| ENGAGEMENT | Video/Demand Gen | Engagement | Video views / community interaction |
| LEADS | Search/PMax with lead conversion goals | Leads | Lead generation |
| APP_PROMOTION | App campaigns | App promotion | App promotion (`APP_PROMOTION` confirmed in SDK sample) |
| SALES | Search / PMax with purchase conversions | Sales | Web conversions / product sales |

Enum values are **not invented here**; Phase 2 generates the mapping table from each pinned API version's enums and covers it with contract tests. Any normalized value without a valid target is rejected by `validate()` with a capability error rather than silently approximated.

### Safe mapping process

1. **Validate** spec against `ProviderCapabilities` (objective, budget level/kind, formats, targeting kinds).
2. **Map** to provider DTOs via pure functions (`to_google(spec) -> list[GoogleMutateOperation]`), unit-tested with golden files per API version.
3. **Pre-flight**: provider validation endpoints where available (Google `validate_only` [Investigate for every service], otherwise local rules).
4. **Plan** ordered operations; parents created **PAUSED**, children created, then activation as the final operation(s).
5. **Diff** for updates: compare previous published version spec to new version spec by `key`; generate minimal update ops; destructive changes (remove ad group) require explicit confirmation flag in the version.
6. **Read-back** after each confirmed op where cheap (or batched at end) to verify platform state equals intended state; mismatches recorded as drift.

## 5. Identity and reference tagging (for reconciliation)

Most ad platform mutate APIs do not accept a client-supplied idempotency key [Investigate per platform; assume none]. ADPILOT therefore embeds a stable reference tag in created entities, e.g. name suffix `[adp:7f3a9c]` (6–8 chars of the operation's idempotency key hash), and where supported a label/tag field. Reconciliation searches by tag before retrying an operation whose outcome is UNKNOWN. Users editing names on the platform may remove the tag; then reconciliation falls back to (parent id + exact payload match + creation time window) and, if still ambiguous, marks the operation `unknown` for human resolution rather than risk duplicates.

## 6. API version management

* Each adapter declares `SUPPORTED_VERSIONS` and a configured `ACTIVE_VERSION` per environment.
* Google Ads: majors ~every 6 months, ~12-month lifespan, start on latest (v26 as of 2026-11-30) [Confirmed]. Plan **two upgrades per year**.
* Meta: Marketing API v27.0 latest (2026-11-04) [Confirmed]; versions are retired on a published schedule; Meta announced Marketing API version **auto-upgrade** (from 2026-07-29) [Confirmed] → we still pin explicitly and monitor deprecation headers/changelog.
* TikTok: v1.3 is the version used by the official SDK [Confirmed via SDK]; deprecation policy [Investigate].
* A `provider_versions` health dashboard shows active version and sunset date; alerts at T-90/T-30 days.
* Upgrade procedure: new adapter version behind config flag → contract tests against recorded fixtures + sandbox/test accounts → canary on internal org → rollout.

## 7. Error handling

Normalized error kinds:

| Kind | Examples | Gateway behaviour |
|---|---|---|
| `AUTH_EXPIRED` | expired/revoked token | Refresh once (if refreshable), else integration `reauth_required`, op → `failed` (retryable after reconnect) |
| `PERMISSION_DENIED` | account access removed, missing scope, project not approved for production | Integration `degraded`; op `failed`; notify admin |
| `RATE_LIMITED` | Google `RESOURCE_EXHAUSTED`; Meta codes 17/613/80000-series; TikTok throttle codes [Investigate codes] | Respect retry hints/usage headers; reschedule with backoff; never count as failure |
| `VALIDATION` | policy violations, invalid field | Non-retryable; op `failed` with mapped field path; campaign → `PUBLISH_FAILED` |
| `POLICY_REJECTED` | ad disapproved after creation | Not an op failure; status sync marks ad `disapproved`; notify |
| `TRANSIENT` | 5xx, timeouts, connection reset | If request may have reached the platform → `unknown` → reconcile before retry; else retry |
| `CONFLICT` | concurrent edit limits (Meta 1 edit/30 s per object) | Delay and retry |
| `QUOTA_EXHAUSTED` | daily operations limit (Google Explorer/Basic) | Pause the provider queue for the org/project until window frees; alert |

Raw provider errors are stored (redacted) in `ad_operation_attempts` and the provider request id is logged for support tickets.

## 8. Rate limiting

* Redis token buckets keyed by `(provider, app/project, ad_account)` plus provider-global buckets.
* Google: daily operation budget per Cloud project tracked locally (sliding 24 h) to avoid hitting 2,880 (Explorer) / 15,000 (Basic) [Confirmed limits]; reports via `SearchStream` count as one operation per query [Confirmed].
* Meta: adaptive limiter driven by `X-Ad-Account-Usage`, `X-Business-Use-Case-Usage`, `X-FB-Ads-Insights-Throttle` headers [Confirmed]; write calls cost 3× read [Confirmed].
* TikTok: conservative static limits until documented limits are verified [Investigate].
* Sync jobs yield to mutation jobs for the same account (priority).

## 9. Per-provider connection specifics

| | Google Ads | Meta | TikTok |
|---|---|---|---|
| App registration | Google Cloud project owns OAuth client; access level attached to project; brand verification for Basic/Standard [Confirmed] | Meta app linked to ADPILOT's business portfolio; Business Verification; App Review for Advanced Access to `ads_management`, `ads_read`, `business_management` (+ pages permissions as dependencies) [Confirmed] | TikTok for Business developer account + developer app with selected scopes [Investigate review process] |
| Who authorises | Agency user with access to the client's Google Ads account or manager (MCC) account | Agency user who is admin in the client's business portfolio / ad account (selects assets in FLfB dialog) | Advertiser (or agency's Business Center) approves authorization URL |
| Stored credential | Refresh token (encrypted) + `login-customer-id` per account when accessed via manager | System user access token for client business (encrypted) | Long-term access token (encrypted) + advertiser ids |
| Manager/agency structures | Manager account hierarchy (login-customer-id header) [Confirmed] | Business portfolios, partner access | Business Center (`/bc/*` endpoints exist) [Confirmed in SDK] |
