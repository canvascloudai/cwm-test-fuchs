# ADR-0003: Shared-schema multi-tenancy with PostgreSQL RLS + composite tenant FKs

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Hundreds of agencies (tenants) with thousands of clients; strict isolation required across API, jobs and agents; small ops team.

## Decision
Single database/schema; `organization_id` on every tenant row; `UNIQUE(organization_id, id)` on tenant tables and composite foreign keys `(organization_id, parent_id)`; RLS `ENABLE` + `FORCE` with policies on `current_setting('app.org_id')` set via `SET LOCAL` per transaction; application DB role without `BYPASSRLS`; fail-closed when context missing; client-level scoping in the application layer.

## Alternatives considered
* **Database per tenant**: strongest isolation, but migrations × N, connection explosion, costly for small tenants.
* **Schema per tenant**: similar migration/catalog bloat issues; RLS still useful within.
* **Application-only filtering**: single bug = data leak; rejected.
* **RLS also for client scope**: deferred (complexity/perf), Q-06.

## Consequences
* + Defence in depth; cheap tenants; one migration path.
* − Must manage pooled connections carefully (transaction-local settings only).
* − Platform-wide jobs need a separate audited role.
* − Noisy-neighbour risk mitigated by per-org rate limits and job concurrency limits; enterprise isolation (dedicated DB) possible later via routing by org.
