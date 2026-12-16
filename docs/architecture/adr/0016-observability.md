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

## Addendum — AWS (2026-11-30, with ADR-0013)
* On AWS the **default backend is CloudWatch**: container logs via the `awslogs` driver (JSON lines, KMS-encrypted
  log groups, 30-day retention in staging), metrics and alarms (ALB, ECS, RDS, Valkey) to SNS, Container Insights.
* OpenTelemetry instrumentation in the code is unchanged. Traces are disabled in staging until an ADOT
  (AWS Distro for OpenTelemetry) collector sidecar exporting to X-Ray/CloudWatch is added (follow-up).
* Grafana (Cloud or self-hosted LGTM) stays an option on top of the same OTel data; not deployed.

## Consequences
* + Vendor-neutral instrumentation; one pane for traces/logs/metrics.
* − Requires deliberate span/attribute conventions (documented in Phase 2).
