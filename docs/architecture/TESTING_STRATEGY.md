# Testing Strategy

## 1. Pyramid and gates

| Layer | Scope | Tools | Gate |
|---|---|---|---|
| Unit | Pure domain logic: state machines, guardrail engine, mappers, money math, hash canonicalisation, validators | pytest, Hypothesis (property tests), Vitest | Every PR |
| Integration | Services + repositories against real Postgres/Redis/MinIO (testcontainers or Compose) incl. RLS, migrations, job execution | pytest + testcontainers | Every PR |
| Tenant isolation | Cross-tenant suite (§4) | pytest | Every PR, **blocking** |
| Contract | Provider adapters vs recorded fixtures per pinned API version; OpenAPI drift; frontend client types | pytest + VCR-style cassettes (scrubbed), oasdiff | Every PR |
| Agent evals | Per-agent golden sets, rubric judges, deterministic checks | ADK eval + pytest harness | Nightly + on prompt/model change (blocking for that change) |
| E2E | User journeys through web + api + worker with MockProvider and fake LLM | Playwright | Every PR (smoke) / nightly (full) |
| Sandbox integration | Real platform test/dev accounts (read + safe mutations on test accounts) | pytest marked `sandbox` | Nightly on staging |
| Security | SAST, dependency audit, secret scan, image scan, DAST (ZAP baseline) on staging | Semgrep, Bandit, pip-audit, npm audit, gitleaks, Trivy, ZAP | PR (static) / weekly (DAST) |
| Performance | Load tests for API hot paths and sync ingestion | k6 / Locust | Before GA and major releases |
| Resilience | Fault injection on ad ops (timeouts after send, 5xx, rate limits), worker kill mid-step | pytest + toxiproxy / fake provider fault modes | Nightly |

Coverage targets: domain/guardrails/ad_operations ≥ 95% branch; overall backend ≥ 80%; coverage is a signal, not the gate — the blocking gates are the invariant suites below.

## 2. Invariant test suites (map to SYSTEM_OVERVIEW invariants)

| Invariant | Suite |
|---|---|
| I-1 Tenant isolation | §4 |
| I-2 Publish only approved hash | `test_publish_preconditions.py`: tamper spec after approval, swap creative asset, revoke approver, expired approval, SoD violations → publish refused at API and worker |
| I-3 No agent mutation | Static test: agent tool registry contains no tool whose facade function is annotated `@mutating`; runtime test: injected prompts cannot trigger gateway calls |
| I-4 No duplicate mutations | Fault-injection: crash after SENT, timeout after platform success, duplicate job delivery, double click with same/different idempotency keys → exactly one platform entity / one budget change |
| I-5 No floats for money | Lint rule (ruff custom / semgrep) forbidding `float` in money modules; property tests on micros conversions per currency exponent |
| I-6 Audit completeness | For each mutating endpoint/job, assert an audit row in same transaction; hash chain verification test |
| I-7 No ad spend handling | Absence test: no billing-related provider operations in adapters' supported operation set |
| I-8 Credentials never exposed | Tests that API responses, logs (captured), agent contexts and job payloads never contain token patterns |

## 3. Guardrail engine testing

* Table-driven tests for every rule and reason code.
* Property tests: for random policies and proposals, (a) decisions are deterministic, (b) `ALLOW` implies all limits hold on `final_params`, (c) clamping never increases magnitude, (d) budgets are integers in micros and multiples of currency minor unit.
* Backtests: replay historical anonymised metric series + recorded proposals; compare decisions across engine versions (regression report in PR).

## 4. Tenant isolation suite

1. **Schema lint** (runs against migrated DB): every table with `organization_id` → RLS enabled + forced + policy present; every FK referencing a tenant table is composite with `organization_id`; app role lacks BYPASSRLS; `audit_logs` has no UPDATE/DELETE grant.
2. **Endpoint sweep**: enumerate OpenAPI paths; for each, create resources in org A and B; call every A-authenticated route with B's ids (path, query, body references) → expect 404/403/422; never 2xx containing B data. New endpoints automatically included.
3. **Client-scope sweep**: `org_member` with access to client X only → all client-nested routes for client Y denied; list endpoints exclude Y.
4. **SQL-level**: as `adpilot_app` with `app.org_id=A`, each table `SELECT` returns only A rows; `INSERT` with B org id fails `WITH CHECK`; no context → zero rows.
5. **Jobs/workflows**: job with org A args referencing B entity → fail closed + security event.
6. **Agents**: tools invoked with foreign ids → denied by `before_tool_callback`.
7. **Caches/storage**: keys and object paths include org; pre-signed URL generation requires authz.

## 5. Provider adapter testing

* **MockProvider** is a stateful fake implementing the full `AdProvider` protocol with configurable faults (rate limit, timeout-after-commit, partial failure, async report delays, disapprovals, external edits). It is itself contract-tested against recorded real responses to stay realistic.
* **Golden mapping tests**: normalized spec → provider request payloads (per API version) compared to reviewed golden JSON.
* **Recorded cassettes** from staging test accounts, scrubbed of tokens/ids, refreshed on API version upgrades.
* **Upgrade playbook** test: run the contract suite against new version adapter before switching `ACTIVE_VERSION`.

## 6. AI testing

* Deterministic **fake LLM** for unit/integration/E2E (scripted responses keyed by prompt hash + schema), so workflows are tested without network or cost.
* **Schema tests**: every agent's output schema round-trips; invalid outputs trigger exactly one repair attempt then failure.
* **Eval suites** per agent (AI_AGENT_ARCHITECTURE.md §6) with hard gates: compliance blocker recall, creative format compliance 100%, numeric faithfulness 100% for analyst/reporting.
* **Prompt-injection corpus**: curated malicious pages/docs; assert outputs remain schema-valid, contain no off-domain URLs, and no workflow side effects occur.
* **Cost regression**: tokens per run tracked per eval case; > 20% increase flagged.

## 7. Frontend testing

* Unit (Vitest + Testing Library) for money helpers, form schemas, permission gates, diff rendering.
* Playwright journeys: login (Keycloak), org switch, create client, run analysis (fake LLM), build campaign, compliance warning acknowledgement, approval by second user, publish (mock), see performance, engage kill switch, client approver restricted view.
* Accessibility checks (axe) in Playwright for main screens.
* Visual regression for domain components (post-M2).

## 8. Data and migration testing

* `alembic upgrade head` from empty and from previous release snapshot; `downgrade -1` smoke; data migrations tested with fixtures.
* Partition creation and retention jobs tested with time-travel clock.
* Restore drill verification scripts (DEPLOYMENT_ARCHITECTURE.md §6).

## 9. Test data

* Factories (factory_boy / polyfactory) producing tenant-correct graphs (org → client → ad account → campaign).
* Synthetic metrics generator with seasonality and conversion lag for analytics/optimization tests.
* No production data in non-production environments.
