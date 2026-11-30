# Spike Q-04 — Procrastinate semantics for workflows and ad operations

* **Date**: 2026-11-30 · **Status**: Resolved — sufficient for M0–M5 · **Version**: `procrastinate 3.12.0`
* **Code**: `backend/src/adpilot/core/jobs.py`, `workflows/engine/` · **Evidence**: `tests/integration/test_workflow_demo.py`, `test_worker_crash_recovery.py`

## Findings
| Requirement (WORKFLOW_ARCHITECTURE.md) | Result |
|---|---|
| Transactional enqueue with the domain write | ✅ `task.configure(connection=<psycopg AsyncConnection>)` defers on the caller's connection; we pass the raw driver connection behind the SQLAlchemy session. A job exists iff the transaction commits — no outbox relay. |
| Per-ad-account serialisation | ✅ `lock=` (modes `ordered`/`mutex`) — will be used as `adacct:{id}` in M5. |
| De-duplication of waiting jobs | ✅ `queueing_lock=` (unique violation on conflict); used per workflow step. |
| Retries with backoff | Handled by our engine as new step *attempts* (visible in DB/UI) rather than opaque job retries. |
| Crash recovery | ✅ Verified with a real `SIGKILL` of a worker mid-step: the job stays `doing`; heartbeat-based `get_stalled_jobs` + `retry_job` re-deliver it; the step re-runs and the run continues without duplicated successors. A periodic task (`platform.retry_stalled_jobs`, every minute, 60 s heartbeat threshold) does this in production. |
| Cancellation | ✅ `cancel_job_by_id_async(job_id, abort=True)` for queued/running jobs; the engine additionally re-checks `cancel_requested_at` before committing step results. |
| Periodic jobs | ✅ Every worker runs the periodic deferrer; Procrastinate de-duplicates in the DB. **Change to the architecture: no separate `scheduler` process is required** (SYSTEM_COMPONENTS.md updated). |
| Tenant context | ✅ `tenant_task` wrapper requires `organization_id` + actor in job args, binds `TenantContext`, refuses inactive orgs; a job addressed to another tenant's step fails closed (test). |
| Version pinning | Schema SQL vendored in `alembic/sql/procrastinate_3.12.0_schema.sql`; upgrades add Alembic revisions applying the library's migration files. |

## Caveats
* Procrastinate tables are not RLS-protected (args hold ids only). Never put tenant data or secrets in job args (enforced by review; a lint is planned).
* Throughput was not load-tested in M0; Postgres-backed queues comfortably handle MVP volumes but should be measured before GA (TESTING_STRATEGY.md performance tests).
