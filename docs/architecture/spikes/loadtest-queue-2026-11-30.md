# Load test — workflow engine on Procrastinate/PostgreSQL

* **Date**: 2026-11-30 · **Script**: `backend/scripts/loadtest_queue.py` · **Status**: M0 baseline (not a capacity certification)

## What was measured
The full production code path for every step: transactional enqueue → Procrastinate delivery to separate worker **processes** → tenant context binding (`tenant_task`, org-active check under RLS) → Tx A (claim step) → handler → Tx B (record result, audit where applicable, enqueue next step in the same transaction). Synthetic 3-step workflow; each step sleeps 20 ms to stand in for I/O. Runs spread across 20 tenants. No AI or external calls.

## Environment (important caveat)
One 4-vCPU / 15 GB container running **everything**: PostgreSQL 17 (Docker, default config), the producer and all worker processes. No network latency between app and DB. Numbers are a lower bound on what dedicated Fargate tasks + RDS would do for CPU, and an optimistic bound for DB round-trip latency (RDS adds ~0.5–1 ms per query). **Re-run against staging RDS before relying on these numbers for sizing.**

## Results

### Throughput (backlog drain: all runs enqueued, then workers started)
| Workers × concurrency | Runs | Steps | Wall (s) | Steps/s | Runs/s | Enqueue (runs/s, 1 producer) |
|---|---|---|---|---|---|---|
| 4 × 8 | 2,000 | 6,000 | 27.7 | **216** | 72 | 116 |
| 2 × 16 | 2,000 | 6,000 | 30.7 | 195 | 65 | 122 |
| 1 × 1 | 500 | 1,500 | 64.7 | 23 | 7.7 | 108 |

Single-slot cost is ~43 ms per step (20 ms synthetic work + ~23 ms engine/queue/DB overhead including 2 transactions, row locks, job bookkeeping). With 32 slots the bottleneck is the shared 4 vCPUs (Postgres + 4 Python processes), not the queue design.

### Latency (open loop: workers running, producer enqueues at a fixed rate)
| Arrival rate | Load vs measured capacity | Steps | Pickup p50 | p95 | p99 | max |
|---|---|---|---|---|---|---|
| 30 runs/s (90 steps/s) | ~41 % | 2,700 | **22 ms** | 138 ms | 277 ms | 840 ms |
| 60 runs/s (180 steps/s) | ~83 % | 5,400 | **76 ms** | 303 ms | 347 ms | 813 ms |

"Pickup" = step row created → step claimed by a worker (includes LISTEN/NOTIFY wake-up and queue fetch).

### Integrity (all six runs)
* **0 duplicate step executions**, **0 runs with missing steps**, every run `succeeded` (7,400 runs / 22,200 steps total, incl. the 200-run harness validation).
* Combined with `test_worker_crash_recovery.py` (real SIGKILL) and the duplicate-delivery test, this supports the engine's exactly-once *effect* claim for step transitions.

## Interpretation for ADPILOT
* MVP target load is far below this: even 500 orgs × hourly sync of 10 accounts + daily optimization is < 2 jobs/s on average, with bursts absorbed in seconds.
* Expected first bottleneck at scale: Postgres CPU from per-step transactions + audit inserts, not Procrastinate itself. Mitigations if ever needed: batch sync writes, larger RDS class, move high-volume non-workflow jobs (metric sync) off the workflow engine onto plain tasks.
* Pickup latency of tens of ms is irrelevant for AI steps (seconds) and acceptable for UI-triggered short steps.

## Follow-ups
* Re-run on staging (Fargate + RDS `db.t4g.small`) once AWS access exists; record results here.
* Add a periodic queue-depth / oldest-job-age metric and alarm (WORKFLOW_ARCHITECTURE.md §10) — part of the staging observability work.
