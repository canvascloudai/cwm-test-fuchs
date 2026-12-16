# ADR-0008: Money as BIGINT micros + ISO-4217 currency

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Budgets, caps, spend and invoices across currencies with different minor units; platforms use different representations (Google uses micros; others use decimal amounts or minor units). Floating-point is forbidden.

## Decision
Store all money as `bigint` micros (1 unit = 1,000,000) with a `char(3)` currency on the same row. Python uses `int`/`Decimal` only; API serialises micros as strings; frontend uses BigInt. Adapters convert to provider formats and round **down** to the currency's minor unit for budgets. No FX conversion in guardrails; reporting FX conversion (post-MVP) uses dated rates stored separately and is labelled as estimated.

## Alternatives considered
* `numeric(20,6)`: exact, but slower and easier to misuse with floats in drivers; mixed scales.
* Minor units (cents): breaks for currencies with 3 decimals and for platforms reporting fractional values; micros covers both.

## Consequences
* + Exact arithmetic, single convention, aligns with Google Ads.
* − Must remember minor-unit rounding per currency (ISO 4217 exponent table in code); tests enforce.
