# Open Questions and Unresolved Decisions

Each item states the default the architecture currently assumes, so work can proceed; the owner must confirm or change it by the deadline.

| ID | Question | Current default / assumption | Impact if changed | Owner | Decide by |
|---|---|---|---|---|---|
| Q-01 | **Production IdP vendor**: managed (Auth0, Zitadel Cloud, WorkOS, Cognito) vs self-hosted Keycloak | Managed OIDC provider with EU data residency, SSO federation for Enterprise; Keycloak in local/CI. Selection criteria: EU residency, SAML/OIDC federation, MFA/passkeys, back-channel logout, pricing at 5k MAU, export of users | Low (standard OIDC; claims normalisation adapter) | CTO | M0 week 2 |
| Q-02 | **Gwenflow requirement**: is there a business reason (existing expertise, partner, contract) to use Gwenflow? | Not adopted; ADK only (ADR-0006). Gwenflow is alpha, overlaps ADK, and its durability depends on Temporal | Medium: second agent framework conventions | Product + CTO | M0 week 1 |
| Q-03 | ADK 2.x: custom `BaseLlm` subclass with tool calling + structured output via our router; `output_schema` together with tools behaviour | Feasible (to verify in spike) | High: if not feasible, use ADK's LiteLLM connector with our router as a LiteLLM custom provider, or fall back to a thin in-house agent loop | Backend lead | M0 end |
| Q-04 | Procrastinate semantics: per-account `lock`, `queueing_lock`, abort of running jobs, periodic tasks HA, throughput at our volume | Sufficient (spike) | Medium: switch queue layer to Dramatiq/Celery + outbox, workflow engine unchanged | Backend lead | M0 end |
| Q-05 | External client approvers: membership of role `org_member` with no org perms vs dedicated "guest" membership type and separate login experience | Org membership with restricted role + client_approver client role | Low–Medium (UX, seat counting) | Product | M3 start |
| Q-06 | Client-level isolation in RLS (not only org-level) for regulated customers | App-layer only (L1/L2 + tests) | Medium (policies on all tables, performance) | CTO | Before first Enterprise deal |
| Q-07 | Legal review of retention periods (audit 6 y, invoices 10 y, ops ledger 24 m + archive), processor/controller roles, DPA template | As in DATABASE_ARCHITECTURE.md §5 | Low (config) | Legal | Before beta |
| Q-08 | Model providers' data processing terms: zero data retention eligibility, EU processing endpoints for OpenAI and Gemini (Gemini API vs Vertex AI) | Use business API terms with no training; prefer EU endpoints; Vertex AI EU for Gemini if residency required | Medium (Vertex requires GCP project & auth) | CTO + Legal | M1 |
| Q-09 | Conversion data: server-side forwarding (Meta CAPI, TikTok Events API, Google Data Manager API) and offline conversions — in scope post-MVP? | Out of MVP; requires DPIA and separate feasibility | High (end-customer PII, new data flows) | Product | After M8 |
| Q-10 | Meta token strategy: non-expiring business-integration system user tokens vs 60-day expiring tokens with re-issue | Prefer expiring if re-issue can be automated without user interaction; else non-expiring + strict controls | Low | Backend lead | M6 |
| Q-11 | Billing provider (Stripe + Stripe Tax vs Paddle MoR) and plan prices/limits | Stripe proposed; plan table in BILLING_ARCHITECTURE.md is a draft | Low (port abstraction) | Founder/Finance | M9 start |
| Q-12 | Launch markets and UI languages (affects TikTok regional availability, compliance rule packs, i18n) | EU first; UI en + de + sk/cs | Medium | Product | M1 |
| Q-13 | Error tracking: Sentry (EU) vs Grafana-only | Grafana-only in MVP, revisit at beta | Low | DevOps | M2 |
| Q-14 | Cloud provider: AWS (proposed) vs GCP | AWS eu-central-1 (ADR-0013) | Medium (IaC rewrite; app is cloud-agnostic via ports) | CTO | M0 week 1 |
| Q-15 | Google Ads campaign types in MVP (Search + Performance Max) and whether Video/Demand Gen creation is feasible in v26 | Search + PMax first | Low–Medium | Product + Backend | M5 start |
| Q-16 | TikTok: developer access, rate limits, sandbox, regional restrictions (portal not machine-readable) | Mocked until verified by a human with portal access | High for TikTok timeline | Founder/Ops | Before M10 |
| Q-17 | Approval expiry default (7 days) and whether client approval is mandatory by default | 7 days; client approval optional per client policy | Low | Product | M3 |
| Q-18 | Do agencies need to manage clients' Business Center/MCC structures from ADPILOT (account creation, linking)? | No (out of scope; Explorer access excludes account creation anyway) | Medium | Product | M4 |
| Q-19 | AI-generated content disclosure obligations (EU AI Act transparency, platform labels) | Store provenance metadata; set platform AI-labels where APIs support it; compliance agent rule | Medium (legal) | Legal | M2 |
| Q-20 | Google refresh token now requires passkey authentication by authorising user — onboarding impact | Document in connect flow; support article | Low | Product | M4 |

## Challenged requirements (recorded transparently)

1. **"Google ADK and Gwenflow working together"** — rejected for MVP; see ADR-0006, Q-02.
2. **"Orchestrator Agent" as autonomous coordinator** — replaced by deterministic workflow engine + intent-router agent; see AI_AGENT_ARCHITECTURE.md §1.
3. **`conversion_events` table** — not stored in MVP (data protection); metrics only.
4. **Keycloak** — kept for local/CI; production self-hosting deferred (ops burden) pending Q-01.
5. **MinIO** — local/CI only; managed S3 in production.
6. **TikTok parity at launch** — not feasible to commit before access and limits are verified.
