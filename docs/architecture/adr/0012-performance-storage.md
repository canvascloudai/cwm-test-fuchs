# ADR-0012: Native Postgres partitioning for performance data; no TSDB/OLAP in MVP

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Daily-grain metrics per entity: estimated ≤ 5M rows/month at MVP scale; queries are per org/client/date range.

## Decision
`performance_metrics_daily` range-partitioned by month in PostgreSQL, PK including partition key, indexes leading with org; raw payload snapshots in object storage; monthly aggregates for long retention; partitions detached and archived after retention.

## Alternatives considered
* TimescaleDB: good fit but extension availability on managed Postgres varies; licensing considerations for some features.
* ClickHouse/BigQuery: excellent analytics, but a second datastore, sync pipeline and tenant isolation model.

## Consequences
* + One datastore with RLS; simple ops.
* − Revisit when > 500M rows or analytics p95 > 2 s (then add read replica, then OLAP store).
