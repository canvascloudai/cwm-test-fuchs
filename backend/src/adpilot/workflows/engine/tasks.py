"""Procrastinate tasks of the workflow engine (imported by the worker)."""

from __future__ import annotations

import uuid

import adpilot.workflows.definitions  # noqa: F401  (registers workflow definitions)
from adpilot.core.jobs import job_app, tenant_task


@tenant_task(name="workflows.run_step", queue="default")
async def run_step(step_id: str) -> None:
    from adpilot.workflows.engine.engine import execute_step

    await execute_step(uuid.UUID(step_id))


@job_app.periodic(cron="*/1 * * * *", periodic_id="retry_stalled_jobs")
@job_app.task(
    name="platform.retry_stalled_jobs", queue="default", queueing_lock="retry_stalled_jobs", pass_context=True
)
async def retry_stalled_jobs(context: object, timestamp: int) -> None:
    """Re-deliver jobs whose worker stopped heart-beating (crash recovery, Q-04)."""
    stalled = await job_app.job_manager.get_stalled_jobs(seconds_since_heartbeat=60)
    for job in stalled:
        await job_app.job_manager.retry_job(job)
