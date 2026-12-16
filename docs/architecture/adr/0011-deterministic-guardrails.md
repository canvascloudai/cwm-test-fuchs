# ADR-0011: LLMs propose, deterministic policy engine authorises

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Optimization involves spend decisions. LLM outputs are non-deterministic and injectable.

## Decision
Optimization agents output typed proposals only. A pure, versioned guardrail engine evaluates proposals against approved policies (limits, allowed actions, cooldowns, data sufficiency, caps, kill switches) and returns allow / require approval / deny with clamped parameters and reasons. Only the engine's decision or a human approval constitutes an authorization proof for the gateway.

## Alternatives considered
* LLM with "tool to change budget" and prompt rules: rejected (unbounded risk).
* User-authored rule engine only (no LLM): safe but less useful; our engine is the safety layer, LLM adds analysis.

## Consequences
* + Provable limits; testable with property tests and backtests.
* − Engine rules must be maintained as platforms evolve; conservative defaults may reduce automation upside.
