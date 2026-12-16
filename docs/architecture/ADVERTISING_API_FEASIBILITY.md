# Advertising API Feasibility Report

**Verification date: 2026-11-30.** Sources are the platforms' official documentation (and, for TikTok, the official SDK repository because the documentation portal is JavaScript-rendered and could not be read by automated fetch). Every statement carries a tag:

* **[Confirmed]** read in official documentation on the verification date.
* **[Requires approval]** available only after platform review/approval.
* **[Restricted]** account, regional, allow-list or tier restrictions apply.
* **[Investigate]** not verified; must be confirmed before implementation.
* **[Mock]** to be mocked during early development.

No endpoints, scopes or capabilities beyond those cited are assumed.

---

## 1. Google Ads API

Sources:
* Access levels — https://developers.google.com/google-ads/api/docs/api-policy/access-levels
* Developer token (sunset notice) — https://developers.google.com/google-ads/api/docs/api-policy/developer-token
* Quotas — https://developers.google.com/google-ads/api/docs/best-practices/quotas
* Versions & sunset — https://developers.google.com/google-ads/api/docs/sunset-dates
* Required Minimum Functionality — https://developers.google.com/google-ads/api/docs/api-policy/rmf
* OAuth overview — https://developers.google.com/google-ads/api/docs/oauth/overview
* User authentication — https://developers.google.com/google-ads/api/docs/oauth/user-authentication
* First call — https://developers.google.com/google-ads/api/docs/get-started/make-first-call
* Conversions overview — https://developers.google.com/google-ads/api/docs/conversions/overview
* (Onboarding guide URL returned 404 on the verification date.)

### 1.1 Access model — material change in 2026

* **Developer tokens were sunset on 2026-09-09.** Access levels are now granted to the **Google Cloud project** that owns the OAuth client (or service account), not to a developer token. Sending a developer token header is optional and ignored; Google states it will be rejected in a future major version. **[Confirmed]**
* No developer token or manager account is needed to start; a manager account is only needed to manage multiple accounts through the API. **[Confirmed]**
* Known issue: projects upgraded after 2026-09-09 may receive `AUTHORIZATION_ERROR` on production calls; from v25 a Test-level project calling production gets `CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION`. Free-trial or suspended billing on the Cloud project has caused rejections. **[Confirmed — operational risk]**

| Access level | Accounts | Daily operations (sliding 24 h) | How obtained |
|---|---|---|---|
| Test | Test accounts only | 15,000 | Enabling the API **[Confirmed]** |
| Explorer | Test + production | 2,880 production / 15,000 test; restricts account creation/linking, user mgmt, planning services, billing, multi-party approvals | Apply in Cloud Console; may be auto-granted **[Requires approval]** |
| Basic | Test + production | 15,000 | Apply; **brand verification prerequisite** **[Requires approval]** |
| Standard | Test + production | Unlimited | Manual audit (~10 business days); **RMF compliance required** **[Requires approval]** |

### 1.2 Quotas and limits **[Confirmed]**
* Exceeding quota → `RESOURCE_EXHAUSTED` (gRPC 8 / HTTP 429); failed requests still count.
* Max 10,000 mutate operations per request.
* A `Search`/`SearchStream` request counts as one operation; page-token follow-ups not counted.
* Rate limits exist per hour but no general QPS figure is published → adaptive backoff required. **[Investigate exact behaviour in testing]**
* Account budget changes: at least 12 h between changes (billing/account budget service — not used by ADPILOT; we manage campaign budgets).

### 1.3 Versions **[Confirmed]**
* Latest: **v26** (released 2026-10-14, sunset Nov 2027); minors v26.1, v26.2 released, v26.3 planned Dec 2026. v23 sunsets Feb 2027, v24 May 2027, v25 Aug 2027.
* Majors live ~12 months; at most five majors available; plan **≤ 2 upgrades per year**. New integrations should start on v26.

### 1.4 Required Minimum Functionality (RMF) **[Confirmed]**
* **Applies only to projects with Standard access.** Basic/Explorer are exempt.
* A *full-service* tool (third parties manage accounts — ADPILOT's category) must implement creation, management and reporting RMF items, e.g.: create campaign, geo & language targeting, ≥ 1 conversion tracking type, set budget, create ad group, add keywords, negative keywords, match types, bidding options; edit campaign settings, pause/enable/remove campaigns/ads/keywords; reports at customer, campaign, ad group ad, keyword view, search term view and bidding strategy levels.
* Tool changes must be notified (screenshots/mockups) ≥ 2 weeks before taking effect.
* **Implication**: MVP targets **Basic** access (15,000 ops/day per project is ample for early tenants if reporting uses `SearchStream`). Standard access + RMF scope becomes a roadmap item when growth exceeds Basic limits; the Google adapter's feature set is designed so the RMF list is reachable (keywords, negatives, search term reports are in the normalized model's Google extension).

### 1.5 OAuth **[Confirmed]**
* Scope: `https://www.googleapis.com/auth/adwords`.
* Access tokens expire after 1 h; request offline access for a refresh token. Generating a refresh token now requires the authorising user to **authenticate with a passkey** → onboarding UX must warn users. Refresh-token lifetime not stated **[Investigate]** (Google OAuth general rules apply, e.g., revocation, unused-token expiry).
* `login-customer-id` header must be the manager account id when accessing a client via a manager; omitted when authenticating directly to the client account.
* Recommended flows: multi-user OAuth for tools serving other users (ADPILOT) **[Confirmed]**.

### 1.6 Campaign management and reporting
* Campaign, budget, ad group, ad, keyword, asset management via mutate services and GAQL reporting: **[Confirmed in RMF list as expected capabilities]**; per-campaign-type creation support (Performance Max, Demand Gen, Video) **[Investigate per type in v26]**.
* `validate_only` request option for dry runs **[Investigate — expected, verify per service]**.

### 1.7 Conversion tracking **[Confirmed]**
* Since **2026-06-15**, `UploadClickConversions` fails with `CUSTOMER_NOT_ALLOWLISTED_FOR_THIS_FEATURE` for projects without prior upload activity (Dec 2025–Jun 2026). New integrations for offline click conversions, enhanced conversions for leads and store sales must use the **Data Manager API**. **[Restricted]**
* Customer Match via `UserDataService`/`OfflineUserDataJobService` restricted for new adopters since 2026-04-01 → Data Manager API. **[Restricted]**
* Reading conversion actions and conversion metrics in reports: available. **[Confirmed — reporting]**
* **Decision**: MVP reads conversion metrics only; uploads are post-MVP via Data Manager API (separate feasibility study).

---

## 2. Meta Marketing API

Sources:
* Overview — https://developers.facebook.com/docs/marketing-api/overview
* Authorization — https://developers.facebook.com/docs/marketing-api/get-started/authorization
* Permissions reference — https://developers.facebook.com/docs/permissions
* Access levels — https://developers.facebook.com/docs/graph-api/overview/access-levels
* Rate limiting — https://developers.facebook.com/docs/marketing-api/overview/rate-limiting
* Insights — https://developers.facebook.com/docs/marketing-api/insights
* Insights best practices — https://developers.facebook.com/documentation/ads-commerce/marketing-api/insights/best-practices
* Changelog — https://developers.facebook.com/docs/graph-api/changelog
* Conversions API — https://developers.facebook.com/docs/marketing-api/conversions-api
* Facebook Login for Business — https://developers.facebook.com/docs/facebook-login/facebook-login-for-business
* System users — https://developers.facebook.com/docs/marketing-api/system-users

### 2.1 Permissions and access **[Confirmed]**
* Managing **other businesses'** ad accounts (ADPILOT's case) requires **Advanced Access** to `ads_read` and/or `ads_management`, obtained per permission via **App Review**; **Business Verification** is required for Advanced Access; Advanced Access apps undergo an annual Data Use Checkup. **[Requires approval]**
* `ads_management`: read and manage ad accounts the app owns or has been granted; dependencies `pages_read_engagement`, `pages_show_list`.
* `ads_read`: Ads Insights API reporting (also Server-Side/Conversions API access).
* `business_management`: Business Manager API (manage business assets such as ad accounts); dependencies `pages_read_engagement`, `pages_show_list`.
* `pages_manage_ads` (manage ads associated with a Page) — needed for page-backed ad creatives **[Investigate exact need in App Review]**.
* App Review screencasts must show the full login flow and the app displaying impressions, conversions, spend, clicks and reach. → **The ADPILOT analytics screens must exist before submission.**
* **Tier renaming**: "Ads Management Standard Access" is now the **Marketing API Access Tier**; Standard Access → **Limited Access** (default, development only, "not for production apps running for live advertisers"); Advanced Access → **Full Access**. Full Access requires **≥ 500 successful Marketing API calls in the last 15 days and error rate < 15%** over the last 500 calls. **[Requires approval]**
  * Practical consequence: build call volume against our own and pilot ad accounts during development to qualify.
* Limited vs Full: heavy vs light rate limiting; 1+1 vs 10+1 system users; limited vs full Business Manager API access.

### 2.2 Authentication **[Confirmed]**
* **Facebook Login for Business** is the preferred method for tech providers; the dialog uses a `config_id` (configuration defines token type, assets, permissions). Serving businesses you do not own requires Advanced Access via App Review; `public_profile` Advanced Access needed before going live.
* **Business integration system user access tokens**: default never expire; authorization-code grant only; access is explicitly delegated to the assets the client selected; option to issue tokens that expire in 60 days (`set_token_expires_in_60_days`). User access tokens are tied to a person and are short-lived by default.
* **Decision**: use FLfB with business-integration system user tokens; opt into 60-day expiring tokens if operationally feasible (better security; requires refresh/re-issue flow) — **[Investigate refresh mechanics]**.

### 2.3 Rate limits **[Confirmed]**
* Marketing API has its own rate limiting (excluded from Graph API limits).
* Ad-account score: read = 1 point, write = 3 points; development tier max 60 (300 s block), Full access max 9,000 (60 s block); errors 17/613 with subcodes.
* Mutations: ≤ 100 QPS per app per ad account; **one edit per object per 30 s** by default; **ad set budget changes ≤ 4 per hour per ad set**; account spend-limit changes ≤ 10/day.
* Business Use Case quotas per ad account per hour (e.g., `ads_management` = 100,000 (Full) or 300 (Dev) + 40 × active ads; `ads_insights` = 190,000 or 600 + 400 × active ads − 0.001 × user errors).
* Headers to drive adaptive throttling: `X-Ad-Account-Usage`, `X-Business-Use-Case-Usage`, `X-FB-Ads-Insights-Throttle`.
* **Implications for optimization guardrails**: budget changes per ad set must be ≤ 4/h (platform) — ADPILOT's own cooldown (default 24 h) is stricter.

### 2.4 Insights **[Confirmed]**
* Edge on ad account, campaign, ad set, ad; fields, breakdowns, time ranges, attribution windows.
* **Async jobs**: POST → `report_run_id` → poll `async_status`/`async_percent_completion` → GET results; jobs may take up to an hour.
* Metrics refresh ~every 15 min and stabilise after 28 days → ADPILOT restatement window = 28 days for Meta.
* Since 2025-06-10 the API mirrors Ads Manager attribution settings (`use_unified_attribution_setting` / `action_report_time` disregarded).
* Reach not returned for breakdown queries with start date > 13 months old (async exceptions limited).
* Long-term lookback limit (e.g., 37 months) **not stated** on fetched pages **[Investigate]**.

### 2.5 Versions **[Confirmed]**
* Latest **v27.0** (2026-11-04). v26.0 (2026-07-29), v25.0 (2026-02-18). Marketing API v24.0 available until 2026-10-06 (expired). Marketing API **version auto-upgrade** was announced for 2026-07-29.
* Cadence derived from table: roughly every 3–6 months; Graph versions available ~2 years. Marketing API windows are shorter — **pin and monitor**.

### 2.6 Object model **[Confirmed]**
* Campaign (objective) → Ad set (budget, schedule, bidding, targeting, optimization goal) → Ad (references creative); Ad creatives are immutable once created and stored in the account's creative library.
* Image/video upload endpoints, special ad categories field: **[Investigate]** (not on fetched pages; known from prior platform knowledge but not re-verified).

### 2.7 Conversions API **[Confirmed exists]** — server-side events linked to a dataset; **post-MVP** for ADPILOT.

---

## 3. TikTok API for Business (Marketing API)

Sources:
* API reference index — https://business-api.tiktok.com/portal/docs/api-reference/v1.3 (JS-rendered; body not readable by automated fetch)
* Authorization code — https://business-api.tiktok.com/portal/docs/apply-an-authorization-code/v1.3
* Long-term token — https://business-api.tiktok.com/portal/docs/obtain-a-long-term-access-token/v1.3
* Authorized ad accounts — https://business-api.tiktok.com/portal/docs/get-authorized-ad-accounts/v1.3
* Official SDK — https://github.com/tiktok/tiktok-business-api-sdk (commit `f809c39`, 2026-02-28)

### 3.1 What is confirmed
* **Endpoints present in the official SDK (API v1.3)** **[Confirmed via official SDK]**:
  * OAuth: `/open_api/v1.3/oauth2/access_token/`, `/open_api/v1.3/oauth2/advertiser/get/`
  * Campaigns: `/campaign/create/`, `/campaign/get/`, `/campaign/update/`, `/campaign/status/update/`
  * Ad groups: `/adgroup/create/`, `/adgroup/get/`, `/adgroup/update/`, `/adgroup/status/update/`, `/adgroup/quota/`
  * Ads: `/ad/create/`, `/ad/get/`, `/ad/update/`, `/ad/status/update/`, ACO (`/ad/aco/*`)
  * Creative files: `/file/image/ad/upload/`, `/file/video/ad/upload/`, `/file/video/ad/info/`, `/file/image/ad/info/`
  * Reporting: `/report/integrated/get/` (sync), `/report/task/create|check|cancel/` (async)
  * Advertiser info/balance: `/advertiser/info/`, `/advertiser/balance/get/`
  * Business Center: `/bc/*` (assets, members, partners, billing groups)
  * Pixel/events: `/pixel/*`, `/pixel/track/` (Events API family **[Investigate]**)
  * Targeting tools: `/tool/region/`, `/tool/interest_category/`, `/tool/targeting/search/`, etc.
* SDK sample campaign uses `objective_type`, `budget_mode` (e.g., `BUDGET_MODE_TOTAL`), `budget` as a decimal number → adapter converts micros ↔ decimal in account currency.
* **Authorization flow** (from official portal pages as indexed by search; page bodies not directly readable): developer app provides an advertiser authorization URL; advertiser approves; `auth_code` delivered to redirect URI; `auth_code` valid **1 hour, single use**; exchanged for a **long-term access token that does not expire** but becomes invalid when the advertiser revokes authorization; a revoke endpoint exists; token response lists authorised advertiser ids and scopes. **[Confirmed — secondary reading; re-verify on portal]**

### 3.2 What requires approval or investigation
* Developer registration and app approval process, scope list granted per app **[Requires approval] [Investigate]**.
* Rate limits (QPS per app/advertiser, daily caps) and throttling error codes **[Investigate]** — only an MCP-server limit (6 QPS per tool per user) appeared in search results, which does not apply to the REST API.
* Sandbox environment availability **[Investigate]**.
* Regional restrictions: TikTok advertising availability and API access vary by country; certain markets and ad categories are restricted **[Restricted] [Investigate]** — must be validated for each target market before onboarding clients there.
* Version deprecation policy for v1.3 **[Investigate]**.
* Spark Ads / identity requirements for using organic posts (`/identity/*`, `/tt_video/*` style endpoints exist in SDK) **[Investigate]**.

### 3.3 Implication
TikTok integration is **feasible in principle** (all core CRUD + reporting endpoints exist), but operational parameters (limits, review, regional rules) are unverified. TikTok is therefore sequenced **after** Google and Meta in the roadmap and **mocked** until a developer app is approved and the portal docs are reviewed by a human with an account.

---

## 4. Feasibility summary matrix

| Capability | Google Ads | Meta | TikTok |
|---|---|---|---|
| OAuth / authorization | Confirmed | Confirmed (FLfB) | Confirmed (secondary) |
| Production access for third-party accounts | Requires approval (Explorer/Basic; brand verification) | Requires approval (App Review, Business Verification, Full Access tier) | Requires approval (Investigate) |
| Campaign CRUD | Confirmed (RMF list) — per-type Investigate | Confirmed (object model) | Confirmed (SDK endpoints) |
| Creative upload | Investigate details | Investigate endpoints | Confirmed (SDK endpoints) |
| Reporting | Confirmed (GAQL, quotas) | Confirmed (Insights, async) | Confirmed (sync/async endpoints) |
| Rate limits documented | Partial (daily ops; no QPS) | Confirmed (detailed) | Investigate |
| Conversion uploads | Restricted → Data Manager API | Exists (CAPI) — post-MVP | Investigate — post-MVP |
| Sandbox / test | Test accounts | Dev tier on own accounts | Investigate |

## 5. AI framework verification

* **Google ADK** — https://pypi.org/project/google-adk/ , https://github.com/google/adk-python , https://adk.dev/ (docs moved from google.github.io/adk-docs): version 2.15.1 (2026-11-25), Apache-2.0, ~bi-weekly releases, 2.0 GA 2026-05-19; callbacks (`before_tool_callback` returning a dict skips tool execution), eval framework (`adk eval`, `AgentEvaluator`), graph workflow runtime (2.0), tool confirmation HITL; in-memory session service is for testing only; LiteLLM and other model connectors. **[Confirmed]** `output_schema` + tools interaction, custom `BaseLlm` subclassing details: **[Investigate in M0 spike]**.
* **Gwenflow** — https://pypi.org/project/gwenflow/ , https://github.com/gwenlake/gwenflow : version 1.6.3 (2026-11-24), MIT, "Development Status 3 – Alpha", 19 GitHub stars / 4 PyPI maintainers at fetch time; agents, tools, Pydantic structured output, DAG flows (code/YAML), OTel; durable execution only via optional Temporal extra with restrictions (no teams/sub-agents/MCP/long-term memory). **[Confirmed]**

## 6. What to mock in early development **[Mock]**

| Item | Why |
|---|---|
| All three providers' **mutations** (MockProvider, stateful) | Production access approvals take weeks; publishing logic, idempotency and reconciliation must be testable now |
| TikTok entirely | Access and limits unverified |
| Meta Insights async job lifecycle | Simulate slow/failed jobs, throttling headers |
| Google `RESOURCE_EXHAUSTED`, partial failures | Exercise quota handling |
| Ad disapprovals and platform-side edits (drift) | Exercise status sync |
| Conversion data | Post-MVP |
| Model providers (deterministic fake LLM with recorded responses) | Fast, free, deterministic tests |

Real **read-only** integrations against our own test/dev ad accounts (Google Test access, Meta Limited access) are used from M4 onward.

## 7. External approval lead-time plan (start immediately)

| Action | Platform | Prerequisites | Owner |
|---|---|---|---|
| Create Google Cloud project with billing (not free trial), OAuth consent screen, **brand verification**, apply Explorer → Basic | Google | Company domain, privacy policy, ToS | Founder/Ops |
| Business portfolio, **Business Verification**, Meta app, Marketing API product, FLfB configuration | Meta | Legal entity documents, website | Founder/Ops |
| App Review for `ads_management`, `ads_read`, `business_management` (+ page permissions) with screencasts | Meta | Working analytics UI (M4/M6) | Product |
| Accumulate ≥ 500 successful calls/15 days at < 15% errors for Full Access tier | Meta | Read integration on own accounts | Engineering |
| TikTok for Business account, developer registration, app creation and review | TikTok | Legal entity | Founder/Ops |
