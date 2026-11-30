# ADR-0005: Postgres-persisted workflow engine + Procrastinate job queue; Temporal deferred

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Workflows: AI analysis, creative generation, campaign drafting, publishing (ordered external mutations), optimization cycles, reporting; they wait for humans (days), must survive crashes, carry tenant context, and must never duplicate external effects.

## Decision
* **Procrastinate** (PostgreSQL-based task queue; observed version 3.12.0) for job delivery: transactional enqueue in the same DB transaction as domain changes, retries, locks (`adacct:{id}` serialization), queueing locks (dedupe), periodic tasks.
* In-house **workflow engine** on `workflow_runs`/`workflow_steps` tables: typed steps, waits/signals, pause/resume/cancel, inspection.
* Redis is not a durable broker.

## Alternatives considered
* **Temporal** (self-hosted or Cloud): best-in-class durable execution; rejected for MVP due to extra cluster/vendor, deterministic-code constraints, learning curve. Revisit when workflows exceed ~20 types or need complex compensation.
* **Celery/Dramatiq + Redis/RabbitMQ**: mature, but requires an outbox relay for transactional enqueue and another durable system to operate.
* **arq/RQ**: simple, Redis-only durability; same outbox issue.
* **ADK 2.0 graph workflow runtime**: designed for agent graphs, not for Postgres-durable multi-day business processes with tenant RLS context.
* **Gwenflow flows**: in-process DAG; durable only via Temporal.

## Consequences
* + No lost/duplicate messages between DB and queue; one durable store; simple ops.
* − Postgres load from queue polling (LISTEN/NOTIFY mitigates); throughput ceiling far above MVP needs.
* − We own workflow engine code (~1–2k LOC) and its tests.
* Validation spike in M0 (Q-04).
