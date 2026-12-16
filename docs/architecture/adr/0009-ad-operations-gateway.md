# ADR-0009: Single ad-platform mutation gateway with intent ledger and reconciliation

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Publishing and optimization mutate real ad accounts (spend). Network failures can occur after the platform applied a change; platforms generally do not offer client-supplied idempotency keys for mutations (assumed; verify per platform). Duplicate campaigns or double budget increases are unacceptable.

## Decision
All mutations go through `ad_operations`: (1) persist operation intent with deterministic idempotency key and authorization proof; (2) per-ad-account serialized execution (job lock); (3) commit `SENT` before the network call; (4) classify outcome `confirmed/failed/unknown`; (5) reconcile `unknown` by reading platform state / searching by embedded reference tag before any retry; (6) absolute-value updates with compare-and-set preconditions; (7) kill switch checked before each operation. No other code path holds provider write methods.

## Alternatives considered
* Direct calls from campaign/optimization services with retries: simple but unsafe (duplicates, no single audit/kill-switch point).
* Distributed transaction/saga framework: overkill; compensation on ad platforms is not reliable anyway.

## Consequences
* + Exactly-once *effect* in practice; complete mutation audit trail; single enforcement point for approvals and kill switches.
* − Slower publishing (serialized per account) — acceptable.
* − Reference tags in entity names are visible to users; documented.
