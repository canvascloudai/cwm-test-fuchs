# ADR-0010: Immutable campaign versions; approvals bound to content hash

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Approvals must apply to exactly what is published; edits after approval must invalidate it; live campaigns need change sets without stopping delivery.

## Decision
Campaign configuration is stored as immutable `campaign_versions` with canonical-JSON SHA-256 `content_hash` covering the spec and referenced creative/asset hashes. Approval requests and decisions store the hash; publishing verifies the recomputed hash equals the approved hash, at API and in the worker. Campaign status and version status are separate state machines.

## Alternatives considered
* Mutable campaign rows + "approved" flag: edits can slip in after approval; rejected.
* Event sourcing of campaigns: powerful history, but more complexity than needed; versions + ledger give sufficient history.

## Consequences
* + Tamper-evident approvals; clear diffs; full history.
* − Storage growth (JSON snapshots) — small relative to metrics.
* − Canonicalisation must be stable across code versions (versioned canonicaliser; tests).
