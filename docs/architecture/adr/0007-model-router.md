# ADR-0007: In-house model router over official provider SDKs

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Multiple providers (OpenAI, Gemini), task-based routing, per-tenant budgets with pre-flight reservation, exact cost attribution, fallbacks, EU residency constraints.

## Decision
`model_router` module: YAML model registry with tier aliases, task-class routing, provider clients using official SDKs, timeouts/retries/circuit breakers/fallbacks, output validation, `llm_calls` ledger and AI-credit metering. ADK agents call it through a custom `BaseLlm` adapter.

## Alternatives considered
* **LiteLLM (library or proxy)**: broad provider coverage and cost tables; but adds a dependency layer between us and SDK features (structured outputs, caching), and a proxy is another service. Acceptable fallback if Q-03 spike fails.
* **Single-provider**: simpler but no fallback and weaker cost optimisation.
* **Cloud gateway products**: vendor lock-in, data residency questions.

## Consequences
* + Full control of accounting and limits; provider swap is config.
* − We maintain provider adapters (2 initially) and price tables.
