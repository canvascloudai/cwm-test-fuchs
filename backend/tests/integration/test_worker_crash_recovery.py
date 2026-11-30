"""M0 exit criterion: a workflow survives a worker being killed mid-step (Q-04).

A real worker subprocess is SIGKILLed while the agent step is running. A fresh
worker then recovers the stalled job (Procrastinate heartbeat-based detection) and
the run completes — without duplicating the step's successors."""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import time
import uuid

from tests.integration.conftest import BACKEND, create_client


async def test_run_survives_worker_kill(client, new_org, run_worker, superuser_conn) -> None:  # type: ignore[no-untyped-def]
    from adpilot.core.jobs import job_app

    await run_worker()  # drain other tests' jobs
    org = await new_org()
    c = await create_client(client, org)
    r = await client.post(
        f"/v1/organizations/{org.id}/clients/{c['id']}/workflow-runs",
        json={"definition_key": "demo_client_brief"},
        headers={**org.owner.headers, "Idempotency-Key": uuid.uuid4().hex},
    )
    run_id = r.json()["workflow_run_id"]

    env = {**os.environ, "ADP_FAKE_MODEL_DELAY_SECONDS": "30"}
    worker = subprocess.Popen(
        [sys.executable, "-m", "adpilot.main_worker", "--concurrency", "1"],
        cwd=BACKEND,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            row = superuser_conn.execute(
                "SELECT status FROM app.workflow_steps WHERE run_id = %s AND step_key = 'summarize'", (run_id,)
            ).fetchone()
            if row and row[0] == "running":
                break
            await asyncio.sleep(0.2)
        else:
            raise AssertionError("summarize step never started")
        worker.send_signal(signal.SIGKILL)
        worker.wait(timeout=10)
    finally:
        if worker.poll() is None:
            worker.kill()

    job = superuser_conn.execute(
        "SELECT j.status FROM procrastinate_jobs j JOIN app.workflow_steps s ON s.job_id = j.id "
        "WHERE s.run_id = %s AND s.step_key = 'summarize'",
        (run_id,),
    ).fetchone()
    assert job == ("doing",)  # orphaned by the dead worker

    # Recovery as done by the periodic `platform.retry_stalled_jobs` task.
    await job_app.job_manager.prune_stalled_workers(seconds_since_heartbeat=0)
    for stalled in await job_app.job_manager.get_stalled_jobs(seconds_since_heartbeat=0):
        await job_app.job_manager.retry_job(stalled)
    await run_worker()

    steps = superuser_conn.execute(
        "SELECT step_key, attempt, status FROM app.workflow_steps WHERE run_id = %s ORDER BY created_at", (run_id,)
    ).fetchall()
    assert steps == [("gather", 1, "succeeded"), ("summarize", 1, "succeeded"), ("await_ack", 1, "waiting")], steps
    status = superuser_conn.execute("SELECT status FROM app.workflow_runs WHERE id = %s", (run_id,)).fetchone()
    assert status == ("waiting",)
