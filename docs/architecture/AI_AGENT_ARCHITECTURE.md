# AI Agent Architecture

## 1. Position of AI in the system

The core design rule: **workflows decide *what happens next*; agents decide *what to say*.**

| Concern | Owner | Why |
|---|---|---|
| Sequencing, retries, waiting for humans, persistence, cancellation | `workflows` engine (deterministic Python, Postgres state) | Must survive crashes, be auditable and testable without LLMs |
| Reasoning, analysis, generation, summarisation | Agents (Google ADK `LlmAgent`s) | Natural-language and multimodal judgement |
| Validation, guardrails, permissions, money | Deterministic services (`campaigns.validate`, `optimization.guardrails`, `access`) | Must be provably correct |
| External mutations | `ad_operations` gateway only | Single choke point (ADR-0009) |

Consequence: the "Orchestrator Agent" is **not** an autonomous LLM that drives everything. It is split into (a) the deterministic workflow engine, which orchestrates, and (b) a small LLM **intent router/planner** used only when a user issues a free-text request ("draft a TikTok campaign for the spring sale"), whose output is a *typed workflow start request* that the user confirms. See ADR-0006.

## 2. Frameworks: Google ADK (Gwenflow evaluated and rejected)

Verified 2026-11-30 ([ADVERTISING_API_FEASIBILITY.md §5](ADVERTISING_API_FEASIBILITY.md#5-ai-framework-verification)):

* **Google ADK** (`google-adk` 2.15.1, Apache-2.0, ~bi-weekly releases, 2.0 GA May 2026): agents, function tools, before/after model/tool callbacks that can short-circuit tool execution, session/memory services, evaluation framework (`adk eval`, pytest `AgentEvaluator`), graph workflow runtime (new in 2.0), tool confirmation (HITL), model-agnostic via LiteLLM and other connectors.
* **Gwenflow** (`gwenflow` 1.6.3, MIT, PyPI status "3 - Alpha", small community): agents with tools, Pydantic structured output, DAG flows, OpenTelemetry; durable execution only through an optional Temporal extra with feature restrictions.

**Decision (ADR-0006):**
* **ADK is the agent runtime** for reasoning agents, wrapped behind ADPILOT's `AgentRuntime` port so it can be replaced.
* **ADK's graph workflow runtime is *not* used for business workflows.** Business workflows need Postgres-durable state, tenant context, human approval waits of days, and audit — owned by ADPILOT's workflow engine (ADR-0005). ADK multi-agent composition may be used *inside a single workflow step* (e.g., a creative generator + critic loop) where state is ephemeral.
* **Gwenflow is not adopted in MVP.** It duplicates ADK's role (agent loop, tools, structured output, flows), is alpha-status with a small maintainer base, and its durability requires Temporal, which we deliberately do not run. Running two agent frameworks doubles prompt/tool/tracing conventions for no capability gain. If ADK fails the M0 spike (custom model adapter, structured output reliability, callback guardrails), the fallback is ADK's LiteLLM connector or a thin in-house agent loop — not Gwenflow (product owner decision, 2026-11-30).

**So how do "ADK and Gwenflow work together"?** They do not, by design. If both were required by a stakeholder, the only coherent split would be Gwenflow for in-step DAG fan-out and ADK for single agents — and that split has no advantage over ADK alone. Product owner confirmed on 2026-11-30: ADK only, no Gwenflow (Q-02 closed).

## 3. Orchestration model

```mermaid
flowchart TB
  subgraph WF["Workflow engine (deterministic, Postgres-durable)"]
    T["Trigger<br/>(API command / schedule / event)"] --> RUN["workflow_run"]
    RUN --> S1["Step: gather context<br/>(deterministic queries)"]
    S1 --> S2["Step: agent call"]
    S2 --> V{"Output schema valid<br/>+ semantic checks?"}
    V -- no --> RP["repair attempt (≤1)<br/>or fail step"]
    RP --> S2
    V -- yes --> S3["Step: deterministic apply<br/>(create version / record proposal)"]
    S3 --> H{"Needs human?"}
    H -- yes --> WAIT["WAITING step<br/>(approval / input)"]
    WAIT -- "event: approval.granted" --> S4
    H -- no --> S4["Next step / complete"]
  end

  subgraph RT["Agent runtime (ADK) — one agent run per step"]
    AG["LlmAgent<br/>instruction = versioned prompt<br/>output_schema = Pydantic"]
    CB["Callbacks:<br/>before_tool: authz + scope check + budget<br/>after_model: PII/secret scrub, size limits"]
    TL["Read-only tool set<br/>(bound to AgentContext)"]
    AG --> CB --> TL
  end

  subgraph MR["Model router"]
    R1["task class → model + fallback"]
  end

  S2 --> AG
  AG --> MR
  TL -- "service facades, tenant-scoped" --> DOM["Domain modules (read)"]
  S3 -- "writes via services" --> DOM
```

### Agent invocation contract

```python
class AgentContext(BaseModel):
    organization_id: UUID
    client_id: UUID | None
    workflow_run_id: UUID
    on_behalf_of_user_id: UUID | None
    locale: str
    budget: TokenBudget          # max tokens / max cost for this run
    deadline: datetime

async def run_agent(key: AgentKey, input: BaseModel, ctx: AgentContext) -> AgentResult[OutputT]:
    ...  # persists agent_runs row, executes via ADK Runner, validates output, records llm_calls
```

* **Structured output**: every agent declares Pydantic `Input`/`Output` models. Output is validated twice: by the model provider's structured output mode where supported, and by Pydantic in our code. Invalid → one repair turn with the validation errors → otherwise step fails (no silent coercion).
* **Sessions**: ADK session state is **ephemeral per agent run** (in-memory session service). Durable state lives in `workflow_steps` and `agent_runs`. This avoids a second persistence model and tenant-context leaks through shared session stores.
* **Prompts**: versioned files in repo (`ai/prompts/<agent>/<version>.md`) with hash recorded in `agent_definitions`. Prompt changes go through eval gates (§6).

## 4. Tool policy

* Agents get **read-only tools** that call domain facades. Tools are created per run and bound to `AgentContext`; they accept business arguments (e.g., `campaign_version_id`) but never `organization_id`/`client_id`.
* `before_tool_callback` enforces: tool in allow-list for this agent; arguments reference entities within `ctx.client_id`; per-run tool call budget; returns an error dict (ADK semantics: a returned dict skips tool execution) on violation.
* **No agent has a tool that mutates ad platforms, approves anything, changes budgets, or sends external communication.** "Write" outcomes are returned as structured *proposals* in the agent's output; the workflow step applies them deterministically.
* Web access is a dedicated `fetch_page` tool only for the Business Analyst Agent, implemented by `core.security.ssrf_safe_fetch` (allow http/https, public IPs only, size/time caps, no cookies/credentials, content-type allow-list) and returning **sanitised text wrapped as untrusted data**.

## 5. Agent catalogue

Common to all agents unless noted:
* **Logging**: `agent_runs` row (input, output, status, model ids, tokens, cost, trace id), `agent_run_events` (tool calls with redacted args), OTel span tree `agent.run → llm.call / tool.call`.
* **Retry**: model-level retries in the router (transient errors, with fallback model); agent-level: 1 schema-repair turn; step-level: workflow retry policy (max 2, exponential backoff) for transient failures only.
* **Error handling**: typed failures `AgentOutputInvalid`, `AgentBudgetExceeded`, `AgentTimeout`, `ModelUnavailable`, `ToolDenied` → workflow step `failed` with reason; user sees actionable message; partial outputs never applied.
* **Security boundary**: tenant-bound read tools only; untrusted content isolation; outputs are data, never executed.

### 5.1 Orchestrator (Intent Router) Agent
* **Purpose**: turn a user's free-text request into a typed `WorkflowStartRequest` (or a clarifying question).
* **Input**: `{utterance, ui_context (client_id, page), available_workflows[] with JSON schemas}`.
* **Output**: `{kind: start_workflow|clarify|unsupported, workflow_key?, parameters?, question?, confidence}`.
* **Tools**: `list_clients_brief`, `get_client_summary` (read-only).
* **Permissions**: none of its own; resulting workflow start is authorised as the user and **confirmed by the user in the UI**.
* **Model**: fast/cheap reasoning tier with reliable structured output.
* **Triggers**: chat/command palette.
* **Evaluation**: intent accuracy on labelled utterances (≥ 95% on top-10 intents), zero hallucinated workflow keys (enum-constrained).

### 5.2 Business Analyst Agent
* **Purpose**: build/refresh the business profile from website, uploaded docs, and user answers.
* **Input**: `{client_basics, knowledge_sources[] (sanitised text chunks), markets, language, existing_profile?}`.
* **Output**: `BusinessProfile {offer[], value_props[], audiences[{name, pains, motivations}], competitors[], pricing_signals, seasonality, geo_focus, constraints, open_questions[], citations[source_id]}`.
* **Tools**: `fetch_page(url)` (SSRF-safe, same registrable domain as client website by default, max 30 pages), `get_knowledge_source(id)`.
* **Model**: long-context reasoning tier; multimodal for PDFs/images.
* **Triggers**: client onboarding, manual "re-analyse", new knowledge source.
* **Evaluation**: rubric (coverage, factual grounding — each claim cites a source), hallucination check judge, human acceptance rate.
* **Security**: highest prompt-injection exposure → **quarantined**: its output is a schema-constrained profile; no other tools; downstream agents receive the profile, not raw web text.

### 5.3 Marketing Strategy Agent
* **Purpose**: propose strategy: objectives, KPIs, channel mix, budget split, audiences, messaging pillars, test plan.
* **Input**: `{business_profile, brand_profile, goals, total_budget_micros, currency, period, markets, channel_capabilities}`.
* **Output**: `StrategyProposal` with `budget_allocations` that **must sum to total** (checked deterministically), assumptions, risks.
* **Tools**: `get_benchmarks(industry, market, channel)` (internal curated table, post-MVP), `get_historical_performance(client)`.
* **Model**: strong reasoning tier.
* **Evaluation**: rubric scoring by expert-written references; deterministic constraint checks (sum, min per channel, supported markets).

### 5.4 Creative Agent
* **Purpose**: generate ad copy variants per platform format; image generation prompts / images; video scripts and storyboards.
* **Input**: `{brand_profile, strategy_pillars, audience, platform, format_specs (char limits, aspect ratios), language, count}`.
* **Output**: `CreativeVariant[] {format, headlines[], descriptions[], primary_text, cta, image_prompts[], script?, rationale}`.
* **Tools**: `get_format_specs(platform, format)`, `get_brand_assets()`; image generation is a **separate deterministic step** calling the router's image task (not an agent tool), so cost is controlled per request.
* **Model**: creative-writing tier; image model per router.
* **Evaluation**: format compliance (deterministic char limits — 100% required), brand-voice rubric judge, duplicate detection, human selection rate.
* **Security**: generated assets labelled `origin=ai_generated` with metadata (needed for platform AI-disclosure rules).

### 5.5 Campaign Agent
* **Purpose**: map strategy + creatives to a platform-specific campaign structure in ADPILOT's normalized model.
* **Input**: `{strategy_version, creative_versions[], ad_account (currency, tz), provider_capabilities, constraints (budget caps)}`.
* **Output**: `CampaignSpec` (normalized; see ADVERTISING_INTEGRATIONS.md §4) with naming, ad groups, targeting, budgets, schedule.
* **Tools**: `get_capabilities(provider)`, `search_targeting(provider, query)` (read-only provider lookups via `integrations` cache), `get_creative_version(id)`.
* **Model**: strong reasoning with reliable structured output.
* **Evaluation**: schema validity 100%; `campaigns.validate` pass rate; budget equality with strategy; expert review sample.

### 5.6 Compliance Reviewer Agent
* **Purpose**: flag policy risks (platform ad policies, special categories — housing/employment/credit/political/health, prohibited claims, trademark, AI-disclosure, local law hints) in copy and images.
* **Input**: `{campaign_version_snapshot, creatives (text + image refs), markets, platform}`.
* **Output**: `ComplianceReport {findings[{severity: blocker|warning|info, rule_ref, location, explanation, suggested_fix}], special_ad_category_suggestion}`.
* **Process**: deterministic rule pack runs first (banned terms list, char limits, URL checks, required disclaimers); the agent **can add** findings but **cannot clear** deterministic blockers. Humans can override warnings (audited), not blockers (must edit).
* **Model**: strong reasoning + multimodal.
* **Evaluation**: recall on curated violation set (target ≥ 0.9 for blockers), precision tracked; regressions block deploy.

### 5.7 Performance Analyst Agent
* **Purpose**: explain performance: trends, anomalies, drivers, data sufficiency.
* **Input**: `{metrics_snapshot (pre-aggregated by deterministic code), targets (CPA/ROAS), period, comparisons, change history}` — numbers are computed in SQL, **never by the LLM**.
* **Output**: `PerformanceDiagnosis {findings[{entity, metric, observation, evidence_refs, confidence}], data_quality_issues[]}`.
* **Tools**: `get_metrics(entity, range, grain)` (read-only, aggregated), `get_change_log(entity)`.
* **Model**: mid reasoning tier.
* **Evaluation**: numeric faithfulness check (every number in output must appear in input evidence), judge rubric.

### 5.8 Optimization Agent
* **Purpose**: propose actions (pause ad, shift budget, adjust bid target, add negative keyword…) within an allowed action list.
* **Input**: `{diagnosis, policy_summary (allowed actions, limits), current settings}`.
* **Output**: `ProposedAction[] {action_type ∈ allowed enum, target, params, expected_effect, rationale, evidence_refs}`.
* **Tools**: none beyond read-only metrics.
* **Authority**: **none**. All proposals go to the guardrail engine ([OPTIMIZATION_ENGINE.md](OPTIMIZATION_ENGINE.md)).
* **Evaluation**: backtests on historical data (would the action have violated guardrails? proposal acceptance rate; outcome tracking post-execution).

### 5.9 Reporting Agent
* **Purpose**: write the narrative of client reports (executive summary, highlights, next steps) in the client's language.
* **Input**: `{report_data (deterministic tables), diagnosis, audience (client/internal), language, tone}`.
* **Output**: `ReportNarrative {sections[{heading, markdown}], key_numbers_used[]}`.
* **Evaluation**: numeric faithfulness (100% of cited numbers present in data), readability, human edit distance.
* **Security**: output rendered as sanitised Markdown (no HTML).

### 5.10 Integration Agent
* **Purpose**: diagnose integration issues and explain provider errors in plain language; suggest account-to-client mapping from account names.
* **Input**: `{integration_status, recent_errors (redacted), ad_accounts[], clients[]}`.
* **Output**: `{diagnosis, user_actions[], mapping_suggestions[{ad_account_id, client_id, confidence}]}`.
* **Tools**: `get_integration_health`, `get_provider_error_catalog`.
* **Authority**: suggestions only; assignment requires a human with `ad_account.assign`.
* **Model**: cheap tier.

## 6. Evaluation and release gates

* **Offline eval suites** per agent (ADK eval sets + our pytest harness): golden inputs, rubric judges, deterministic checks. Stored in `ai/evals/<agent>/`.
* **Gates**: prompt or model change merges only if the agent's eval score does not regress beyond tolerance; blockers (compliance recall, format compliance, numeric faithfulness) are hard gates.
* **Online signals**: acceptance/edit rate per output, user thumbs, downstream validation failures, cost per run.
* **Shadow mode** for new model versions: run in parallel on sampled traffic, compare, do not apply.

## 7. Pause, cancel, retry, inspect

| Operation | Mechanism |
|---|---|
| Pause | **Implemented (M0)**: `paused_at` + status `paused` (DB constraint keeps them consistent). No new step starts while paused; a job delivered for a paused run parks its step; a step already in flight finishes and its output is recorded, but its successor is parked; signals are refused; resume enqueues exactly the parked steps; cancel always allowed |
| Cancel | `cancel_requested_at` set; running step checks a cancellation token between model/tool calls (ADK callback checks token); Procrastinate job aborted where supported; status `cancelled`; no partial apply |
| Retry | Failed step can be retried by a user with the same permission (`POST /workflow-runs/{id}/steps/{key}/retry`) → new attempt row; inputs re-gathered unless "retry with same input" |
| Inspect | UI shows step timeline, agent inputs/outputs (redacted), tool calls, model, tokens, cost, validation errors, trace link |

## 8. Prompt-injection posture

1. Untrusted content (web pages, uploaded docs, ad comments, competitor text) is wrapped in clearly delimited data blocks and passed only to agents whose outputs are schema-constrained.
2. Agents that read untrusted content have no side-effecting tools (there are none anywhere) and limited read tools.
3. Output validators reject URLs not on the client's domain allow-list in creatives, instructions-like strings in structured fields, and unexpected entity ids.
4. All consequential actions require deterministic checks and/or human approval, so a successful injection can at worst produce a bad *proposal* visible to a human.
