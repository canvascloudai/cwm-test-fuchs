# Optimization Engine and Financial Guardrails

## 1. Principle

> **LLMs propose. A deterministic engine decides. Humans approve what the engine cannot.**

The Optimization Agent produces `ProposedAction` objects. The **guardrail engine** — pure Python, no LLM, fully unit-tested, versioned — evaluates each proposal against the client's approved **optimization policy** and returns `ALLOW`, `REQUIRE_APPROVAL` or `DENY` with reasons and clamped parameters. Only `ALLOW` decisions (in controlled automation mode) or human-approved actions reach the ad operations gateway.

## 2. Modes

| Mode | Behaviour | Who may enable |
|---|---|---|
| `recommend_only` (default) | Proposals stored and shown; nothing executed | `optimization.policy.manage` |
| `approval_required` | Engine-valid proposals become approval requests; executed after human approval and re-evaluation | `optimization.policy.manage` |
| `controlled_automation` | Engine `ALLOW` actions execute automatically within limits; anything else → approval or deny | `client_manager` with `optimization.policy.manage` **and** policy approved by a second user if org SoD enabled; plan entitlement `automation` |

A policy is itself a versioned, approved artefact (`optimization_policies.version`, `approved_by`). **Loosening** any limit (higher caps, more actions, higher frequency) requires approval; tightening applies immediately.

## 3. Policy (guardrail limits) schema

```python
class GuardrailLimits(BaseModel):
    currency: CurrencyCode                          # must equal ad account currency; no FX in guardrails
    max_daily_budget_micros: int                    # per campaign (or per ad set for ad-set budgets)
    max_total_daily_spend_micros: int               # sum across client's campaigns under this policy
    max_total_spend_micros: int | None              # lifetime / flight cap
    max_budget_increase_pct: Decimal                # per action, e.g. 0.20
    max_budget_decrease_pct: Decimal                # e.g. 0.50
    max_cumulative_increase_pct_7d: Decimal         # e.g. 0.50 vs budget 7 days ago (prevents ratcheting)
    min_budget_micros: int                          # floor; below → pause instead (if allowed)
    target_cpa_micros: int | None
    target_roas: Decimal | None                     # e.g. 3.5
    max_target_change_pct: Decimal                  # bid target adjustments
    min_conversions_for_decision: int               # data sufficiency, e.g. 30 in lookback
    min_spend_for_decision_micros: int
    lookback_days: int                              # e.g. 7 (14 for low volume)
    allowed_actions: set[ActionType]                # e.g. {PAUSE_AD, ADJUST_BUDGET, ADJUST_TARGET_CPA, ADD_NEGATIVE_KEYWORD}
    forbidden_actions: set[ActionType]              # always includes CREATE_CAMPAIGN, DELETE_*, CHANGE_OBJECTIVE, CHANGE_TARGETING_GEO, CHANGE_ACCOUNT_SPEND_LIMIT
    evaluation_cron: str                            # e.g. "0 6 * * *" in client tz; min interval 4 h
    cooldown_hours_per_entity: int                  # e.g. 24 (no repeat action on same entity)
    max_actions_per_run: int                        # e.g. 5
    max_automated_actions_per_day: int              # e.g. 10 per client
    quiet_hours: list[TimeRange] | None
    always_require_approval: set[ActionType]       # default {ADJUST_BUDGET if increase > 10%, ADJUST_TARGET_*}; enforced even in automation mode
```

Hard-coded platform ceilings (not user configurable) are applied on top, e.g., Meta: ≤ 4 budget changes per ad set per hour and 1 edit per object per 30 s (verified 2026-11-30); ADPILOT's cooldown default (24 h) is stricter.

## 4. Evaluation algorithm (deterministic)

For each proposal, in order — first failing rule determines outcome:

1. **Kill switch** at global/org/client/account/policy scope → `DENY(kill_switch)`.
2. **Policy enabled & mode**; action type ∈ `allowed_actions` and ∉ `forbidden_actions` → else `DENY`.
3. **Target validity**: entity belongs to client, is live, managed by ADPILOT (has external ref), not in `PUBLISHING`, no open human-edited version pending (avoid fighting humans) → else `DENY`.
4. **Freshness**: performance data synced within `2 × sync interval`; no sync errors → else `DENY(stale_data)`.
5. **Data sufficiency**: conversions ≥ `min_conversions_for_decision` and spend ≥ `min_spend_for_decision` in lookback (pausing an ad with zero conversions after high spend is allowed via separate rule `spend_without_conversion ≥ k × target_cpa`) → else `DENY(insufficient_data)`.
6. **Cooldown**: no executed action on the same entity within `cooldown_hours_per_entity`; run/day action caps → else `DENY(cooldown)`.
7. **Financial limits** (integer micros arithmetic):
   * `new_budget = current_budget × (1 + pct)` computed with `Decimal` then **rounded down** to the provider's minimum currency unit, in micros.
   * Clamp to `max_budget_increase_pct` / `max_budget_decrease_pct`; if clamped, parameters are adjusted and reason recorded.
   * `new_budget ≤ max_daily_budget_micros`; `Σ planned daily budgets ≤ max_total_daily_spend_micros`; projected flight spend (spent-to-date + remaining days × new daily) ≤ `max_total_spend_micros`; client caps (`clients.monthly_spend_cap_micros`) hold; 7-day cumulative increase ≤ limit.
   * Any violation not fixable by clamping → `DENY`.
8. **Direction & target logic sanity**: e.g., budget increase only if CPA ≤ target CPA (or ROAS ≥ target) over lookback; target changes within `max_target_change_pct`. Prevents an LLM rationale from overriding the numbers.
9. **Mode resolution**: `recommend_only` → `RECOMMEND`; `approval_required` → `REQUIRE_APPROVAL`; `controlled_automation` → `ALLOW` unless the action is in the policy's `always_require_approval` set (default: budget increases > 10%, any target change) → `REQUIRE_APPROVAL`.

The engine returns `GuardrailDecision {decision, reasons[], final_params, engine_version, policy_version, inputs_digest}`; stored on `optimization_actions` and in `audit_logs`. Given the same inputs, the engine returns the same decision (property-tested).

## 5. Execution, idempotency and reconciliation

### Idempotency keys

* **Optimization action**: `opt:{policy_id}:{policy_version}:{entity_id}:{action_type}:{evaluation_window_start}` → `UNIQUE(organization_id, idempotency_key)` on `optimization_actions` prevents the same evaluation from producing two actions even if the evaluation job runs twice.
* **Ad operation**: `adop:{source}:{source_id}:{seq}` (e.g., `adop:opt:{action_id}:0`, `adop:pub:{campaign_version_id}:{seq}`) → `UNIQUE` on `ad_operations`.
* **Budget changes are absolute, not relative**: the operation payload contains `new_budget_micros` (target value), never "+10%". Re-sending is therefore idempotent at the platform level: applying "set budget = X" twice yields X.
* **Pre-condition check** (compare-and-set): before sending, the worker reads the current platform value; if it no longer equals the `expected_current_budget_micros` recorded at decision time, the operation is **aborted** (`cancelled: precondition_failed`) and the action re-evaluated — prevents compounding with concurrent human edits.

### Operation state machine

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> sent : worker commits SENT before network call
  sent --> confirmed : success response (external id stored)
  sent --> failed : definitive error (non-retryable)
  sent --> unknown : timeout / connection lost after send
  unknown --> confirmed : reconciliation finds intended state
  unknown --> pending : reconciliation proves not applied (safe to retry)
  unknown --> needs_human : ambiguous after N attempts
  failed --> pending : manual retry (new attempt, same key)
  pending --> cancelled : precondition failed / kill switch / superseded
  confirmed --> [*]
  cancelled --> [*]
```

* `SENT` is committed **before** the network call so a crash leaves evidence that the request may have been sent → crash recovery treats `sent` older than timeout as `unknown`.
* **Reconciliation** for `unknown`: read the target entity (or search by reference tag for creations); if platform state equals intended state → `confirmed`; if equals pre-state → `pending` (retry); otherwise `needs_human` + alert.
* Retries: transient errors with exponential backoff (30 s, 2 min, 10 min, 1 h), max 5; rate-limit errors rescheduled without consuming attempts.
* Per-account serialization via Procrastinate lock `adacct:{ad_account_id}` — no concurrent mutations to the same account from ADPILOT.
* **Read-back verification** after confirmation (next sync or immediate get) — mismatch → drift alert.

### Creation de-duplication (publishing)

Campaign creation operations embed the reference tag (see ADVERTISING_INTEGRATIONS.md §5). Before retrying any `create_*` operation in `unknown`, the worker searches by tag; found → `confirmed` with that id. This is the core protection against duplicate campaigns.

## 6. Emergency stop (kill switch)

| Scope | Who | Effect |
|---|---|---|
| Global | Platform operators | Halts all `ad_ops` mutations except pauses; all automation off |
| Organization | `org_owner`, `org_admin` | Same within org |
| Client | `client_manager` (`optimization.kill_switch`) | Same within client |
| Ad account / policy | `client_manager` | Narrow scope |

* Engaging a kill switch: (1) sets flag (checked by engine and gateway before every op), (2) cancels `pending` ops in scope, (3) optionally ("stop spend") enqueues **pause** operations for all live campaigns in scope — pauses are the only mutation allowed under a kill switch.
* Disengaging requires the same permission + reason; audited; automation does not auto-resume — policies stay disabled until re-enabled explicitly.

## 7. Execution frequency

* Evaluation runs per policy `evaluation_cron` (min every 4 h; default daily after the morning sync in client tz). Ad-hoc evaluation by user allowed (rate-limited).
* Evaluation never runs if the previous run for the same policy is still active (queueing lock `opt:{policy_id}`).

## 8. Audit history

Every proposal, decision (with reasons and inputs digest), approval, execution attempt, reconciliation result, kill switch change and policy change is written to `audit_logs`, linked by ids; the UI's "Optimization history" timeline is built from `optimization_actions` + `ad_operations` + audit.

## 9. Outcome measurement

After an executed action, a follow-up job measures metrics over the next lookback window vs the baseline and stores `outcome` (used for evaluation of the Optimization Agent and for future rule tuning). No automatic rollback in MVP; rollback suggestions are proposals like any other.

## 10. Failure modes considered

| Failure | Behaviour |
|---|---|
| Worker crash between SENT and response | `unknown` → reconciliation |
| Duplicate evaluation job | Idempotency key unique violation → no second action |
| Duplicate execution job | Operation status check + account lock → no-op |
| Human changed budget in platform meanwhile | Precondition CAS fails → cancelled, re-evaluate |
| Stale/incomplete conversions (restatement) | Freshness + sufficiency rules; restatement lookback in sync |
| LLM proposes forbidden action or absurd value | Enum validation (schema) + engine deny/clamp |
| Currency mismatch | Deny; guardrails never convert currency |
| Provider rate limit | Reschedule; no attempt consumed |
| Policy edited during run | Run pinned to `policy_version`; actions validated against current version at execution → deny if changed |
