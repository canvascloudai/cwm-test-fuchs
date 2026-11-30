# ADR-0016: OpenTelemetry → Collector → Grafana-compatible backend

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Need traces across api → jobs → agents → providers, cost and queue metrics, structured logs, vendor neutrality.

## Decision
OpenTelemetry SDKs (Python, Node) + OTel Collector (PII scrubbing, tail sampling) → Grafana Cloud (Tempo/Loki/Mimir) for MVP; self-hosted Grafana LGTM is the exit path; JSON structured logs with trace correlation; Grafana-otel-lgtm container locally.

## Alternatives considered
* Datadog/New Relic: excellent, costly at scale, proprietary agents.
* Self-hosting LGTM from day one: ops burden.

## Consequences
* + Vendor-neutral instrumentation; one pane for traces/logs/metrics.
* − Requires deliberate span/attribute conventions (documented in Phase 2).
