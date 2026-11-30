# Implementation Roadmap

Assumed team: 3–5 engineers (2 backend, 1–2 frontend/full-stack, 0.5 DevOps), 1 product/design, founder handling platform approvals. Durations are estimates for planning, not commitments.

## 0. Critical path is external, not technical

Platform approvals gate production value. **Start these in week 1** (see ADVERTISING_API_FEASIBILITY.md §7):

| Track | Lead time (estimate) | Unblocks |
|---|---|---|
| Google Cloud project (paid billing), OAuth consent screen verification, **brand verification**, Explorer → Basic access | Weeks; Standard access audit ~10 business days later | Real Google read (M4) and publish (M5) |
| Meta business portfolio + **Business Verification**, app, FLfB config | Weeks | Meta dev-tier on own accounts (M6) |
| Meta App Review (Advanced Access for `ads_management`, `ads_read`, `business_management`) — needs working UI screencasts | Weeks after UI exists | Meta production for client accounts (M6) |
| Meta Full Access tier (≥ 500 successful calls / 15 days, < 15% errors) | 2–3 weeks of steady read traffic | Production rate limits |
| TikTok developer registration + app review | Unknown (Investigate) | M9 |
| Legal: ToS, DPA, privacy policy, sub-processor list | Weeks | Brand verification, App Review, GA |

## 1. Milestones

| # | Milestone | Scope | Exit criteria |
|---|---|---|---|
| **M0** | Foundation & walking skeleton (4–5 wks) | Repo structure, CI/CD, Compose stack, IaC skeleton (staging), FastAPI app factory, settings, structured logging + OTel, Alembic + roles + RLS helpers, tenancy (orgs, memberships, invitations), identity (OIDC via Keycloak locally), access (roles/permissions/authorize), audit (hash chain), BFF login in Next.js with org selection shell, Procrastinate + workflow engine skeleton (one demo workflow), MockProvider skeleton, `core.security` crypto/KMS envelope, isolation test suite + schema lint; **spikes**: ADK custom `BaseLlm` + structured output + callbacks (Q-03), Procrastinate locks/abort semantics (Q-04) | Two orgs created, members invited, cross-tenant suite green, deploy to staging via pipeline, demo workflow survives worker kill |
| **M1** | Clients & intelligence (3 wks) | Clients CRUD, client memberships, knowledge sources (uploads + SSRF-safe crawl), model router v1 (OpenAI + Gemini, ledger, credits), Business Analyst agent + brand profile, run inspector UI | Analysis workflow produces validated profile with citations; costs recorded; eval suite v1 |
| **M2** | Strategy & creatives (4 wks) | Strategy agent + editor, Creative agent (copy), asset pipeline (scan/re-encode), image generation step, creative versions, format specs for Google/Meta | Creative variants pass format checks 100%; assets scanned |
| **M3** | Campaign model, compliance, approvals — mocked publish (5 wks) | Normalized campaign model, versions + hashing, validation, Compliance reviewer (rules + agent), approvals module (policies, SoD, client approver role), ad_operations gateway + ledger + reconciliation against MockProvider, publish workflow, kill switch | Invariant suites I-2, I-4 green with fault injection; full journey E2E on mock |
| **M4** | Google Ads read integration + analytics (4 wks) | OAuth connect, account discovery & client assignment, structure/status sync, performance sync (GAQL SearchStream), metrics partitions, analytics UI, freshness indicators | Real data from own test/production accounts (Explorer/Basic); quota tracking in place |
| **M5** | Google Ads publishing (3 wks) | Google adapter mutations (Search + Performance Max first), mapping goldens, reconciliation by tag, publish on real accounts (internal agency pilot) | Pilot campaigns published from ADPILOT with zero duplicates; drift detection working |
| **M6** | Meta integration (5 wks) | FLfB + system user tokens, discovery, Insights (sync + async), mutations (campaign/ad set/creative/ad), adaptive rate limiting, App Review submission | App Review approved (external dependency); Full Access tier reached |
| **M7** | Optimization — recommendations (3 wks) | Performance Analyst + Optimization agents, guardrail engine, policies UI, recommendations queue, backtests | Engine property tests green; recommendations reviewed by pilot users |
| **M8** | Optimization — approval & controlled automation (3 wks) | Approval-required mode, controlled automation with CAS preconditions, cooldowns, outcome measurement, DPIA sign-off | Automation pilot on internal accounts for 2 weeks without guardrail breach |
| **M9** | Reporting & billing (4 wks) | Report definitions, Reporting agent, PDF rendering, share links; Stripe billing, entitlements, usage metering, dunning flows | Paid beta possible |
| **M10** | TikTok (4–6 wks, after access) | Adapter (auth, discovery, reporting, mutations), regional checks | Contract tests on sandbox/test advertiser |
| **GA hardening** | (4 wks) | External pentest, load tests, DR drill, SOC2-readiness gap analysis, documentation, support tooling | Pentest criticals/highs fixed; SLOs met for 4 weeks in beta |

Parallelism: frontend shells advance with each backend milestone; M4 can start during M3 (different engineers); App Review preparation overlaps M5/M6.

## 2. Recommended first implementation milestone: M0 "Foundation & walking skeleton"

Why first: every invariant (tenant isolation, audit, idempotent jobs, encrypted credentials) is far cheaper to build in than retrofit, and two technology bets (ADK custom model adapter; Procrastinate semantics) must be validated before agents and publishing are built on them.

**M0 deliverables (definition of done)**
1. Monorepo layout per BACKEND_ARCHITECTURE.md §8, CI pipeline with all static gates.
2. Docker Compose stack: Postgres, Redis, MinIO, Keycloak, Mailpit, OTel LGTM; `make dev` works from clean checkout.
3. Alembic baseline: roles, `app` schema, `organizations`, `users`, `user_identities`, `memberships`, `invitations`, `roles`, `role_permissions`, `clients` (minimal), `client_memberships`, `audit_logs` (partitioned, hash chain), `workflow_runs`, `workflow_steps`, `processed_events`, Procrastinate schema; RLS helper migration function used by all tenant tables.
4. Tenant context: HTTP dependency chain, SQLAlchemy `after_begin` hook, `TenantJob` middleware; fail-closed behaviour tested.
5. `access.authorize` with code-defined permission catalogue + system roles seeded.
6. Next.js BFF: login/logout with Keycloak, session in Redis, `/api` proxy with CSRF/Origin checks, org selector, empty navigation shell with permission gating.
7. Workflow engine v0: start/step/wait/cancel/retry; demo workflow with a fake-LLM agent step via ADK `RouterLlm` adapter; run inspector JSON endpoint.
8. `core.security`: envelope encryption with KMS (LocalStack/KMS-compatible stub locally), SSRF-safe fetch stub with tests.
9. Tenant isolation suite + schema lint running in CI (blocking).
10. Staging environment via Terraform, deployed by pipeline, observability dashboards for API and jobs.
11. Spike reports for Q-03 and Q-04 committed to `docs/architecture/spikes/`.

Explicitly **not** in M0: real ad platform calls, real LLM calls in CI, billing.

## 2a. M0 status (updated 2026-11-30, after Q-14/Q-01 decisions)

**Verdict: M0 functionality is complete and verified locally and in CI; M0 is NOT fully closed** because
the staging environment has not been applied (no AWS account access yet — Q-21).

### Done and verified
| # | Deliverable | Evidence |
|---|---|---|
| 1 | Monorepo + CI gates | `ci.yml`: ruff, mypy --strict, import-linter, OpenAPI drift, ESLint, tsc, vitest, build, browser E2E, secret scan, dependency audits, image builds + Trivy |
| 2 | Compose stack, `make dev` | `infra/compose/` |
| 3 | Baseline schema: RLS (forced) on every tenant table, composite FKs, audit hash chain, workflow tables, Procrastinate | migrations 0001–0004; schema lint tests |
| 4 | Tenant context (HTTP, DB hook, jobs), fail-closed | isolation suite incl. OpenAPI-driven sweep over every org-scoped endpoint |
| 5 | `access.authorize`, system roles | seed-vs-code test |
| 6 | BFF login/logout, Redis sessions, CSRF/Origin, org shell | browser E2E against Keycloak 26.8.2 |
| 7 | Workflow engine: start/step/wait/signal/cancel/retry, **pause/resume** | 89 backend tests incl. SIGKILL crash recovery |
| 8 | Envelope encryption (local provider), SSRF-safe fetch | unit tests |
| 9 | **Nonce-based CSP** | E2E asserts zero violations; negative test confirmed blocking |
| 10 | **Docker image builds in CI** (backend, web, Keycloak) with non-root smoke tests and Trivy gates | `ci.yml` images matrix |
| 11 | **Queue load test** | `spikes/loadtest-queue-2026-11-30.md` (shared 4-vCPU host — re-run on staging) |
| 12 | **RDS-compatible role model** (no BYPASSRLS) | ADR-0019; bootstrap runs as a non-superuser admin in every test run |
| 13 | Fixes found during M0 hardening: first-login race (HTTP 500), timestamptz binding, prerendered 404 under CSP, untracked `public/` in images | regression tests / CI |

### Outstanding (not complete)
| Item | Status | Blocked by |
|---|---|---|
| **Staging on AWS** | Terraform written, `validate` + Trivy IaC scan clean, **never planned or applied**; `deploy-staging.yml` never run | Q-21: AWS account, Route 53 zone, GitHub `staging` environment |
| Load test on staging (Fargate + RDS) | not run | staging |
| AWS KMS key provider in code (credentials encryption) | not implemented (local provider only; production refuses it) | planned with M4 integrations |
| OTel traces on AWS (ADOT → X-Ray) | not implemented; logs/metrics/alarms are in Terraform | follow-up |
| Email delivery of invitations | not implemented (link shown once) | M1/M2 |
| `actionlint` for workflows | not run (tool download not permitted in the build sandbox) | add to CI |
| Keycloak upstream HIGH finding (Guava in 26.8.2) | reported, not gated | upstream patch (Q-22) |

## 3. Release strategy

* Private alpha (internal agency + 2–3 friendly agencies) after M5.
* Paid beta after M9 (Google + Meta, recommendations + approval mode).
* GA after hardening; controlled automation entitlement only for Agency Pro/Enterprise and after DPIA.
