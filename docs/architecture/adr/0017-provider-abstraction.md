# ADR-0017: Capability-based advertising provider abstraction

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Google, Meta and TikTok differ in hierarchy, budgets, objectives, creative handling, reporting modes, rate limits and auth.

## Decision
A single `AdProvider` protocol with a per-adapter `ProviderCapabilities` descriptor; a normalized campaign model with typed provider-discriminated extensions; pure mapping functions per pinned API version with golden tests; normalized error kinds; adapters pinned to versions; MockProvider as first-class adapter.

## Alternatives considered
* Lowest-common-denominator model: loses platform strengths (keywords, ODAX specifics).
* Fully separate per-platform campaign models: duplicates lifecycle/approval/optimization logic.
* Third-party unified ads APIs: added vendor, coverage gaps, data residency and cost concerns.

## Consequences
* + Shared lifecycle, approvals, guardrails; platform specifics where needed.
* − Mapping layer must be maintained per API version (two Google upgrades/year, Meta versions).
