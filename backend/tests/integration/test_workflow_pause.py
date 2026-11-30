"""Workflow pause/resume semantics (WORKFLOW_ARCHITECTURE.md §2, engine docstring)."""

from __future__ import annotations

import asyncio
import os
import uuid
from typing import Any

from tests.integration.conftest import create_client


async def _start(client, org, c) -> str:  # type: ignore[no-untyped-def]
    r = await client.post(
        f"/v1/organizations/{org.id}/clients/{c['id']}/workflow-runs",
        json={"definition_key": "demo_client_brief"},
        headers={**org.owner.headers, "Idempotency-Key": uuid.uuid4().hex},
    )
    assert r.status_code == 202, r.text
    return str(r.json()["workflow_run_id"])


async def _post(client, org, run_id: str, action: str, **kw: Any):  # type: ignore[no-untyped-def]
    return await client.post(
        f"/v1/organizations/{org.id}/workflow-runs/{run_id}/{action}", headers=org.owner.headers, **kw
    )


def _steps(conn, run_id: str) -> list[tuple[str, int, str, bool]]:  # type: ignore[no-untyped-def]
    return conn.execute(
        "SELECT step_key, attempt, status, job_id IS NOT NULL FROM app.workflow_steps WHERE run_id = %s ORDER BY created_at",
        (run_id,),
    ).fetchall()


def _run_status(conn, run_id: str) -> str:  # type: ignore[no-untyped-def]
    return str(conn.execute("SELECT status FROM app.workflow_runs WHERE id = %s", (run_id,)).fetchone()[0])


async def test_pause_before_execution_parks_and_resume_continues(client, new_org, run_worker, superuser_conn) -> None:  # type: ignore[no-untyped-def]
    await run_worker()
    org = await new_org()
    c = await create_client(client, org)
    run_id = await _start(client, org, c)
    r = await _post(client, org, run_id, "pause")
    assert r.status_code == 200 and r.json()["status"] == "paused" and r.json()["paused_at"]
    await run_worker()
    assert _steps(superuser_conn, run_id) == [("gather", 1, "pending", False)]  # parked, job consumed
    assert _run_status(superuser_conn, run_id) == "paused"

    r = await _post(client, org, run_id, "resume")
    assert r.status_code == 200 and r.json()["status"] == "running"
    await run_worker()
    assert _run_status(superuser_conn, run_id) == "waiting"
    assert [s[:3] for s in _steps(superuser_conn, run_id)] == [
        ("gather", 1, "succeeded"),
        ("summarize", 1, "succeeded"),
        ("await_ack", 1, "waiting"),
    ]


async def test_pause_while_waiting_blocks_signals_until_resume(client, new_org, run_worker, superuser_conn) -> None:  # type: ignore[no-untyped-def]
    await run_worker()
    org = await new_org()
    c = await create_client(client, org)
    run_id = await _start(client, org, c)
    await run_worker()
    assert (await _post(client, org, run_id, "pause")).status_code == 200
    r = await _post(client, org, run_id, "signal", json={"step_key": "await_ack"})
    assert r.status_code == 409 and r.json()["code"] == "workflow.paused"
    assert (await _post(client, org, run_id, "pause")).json()["code"] == "workflow.already_paused"
    r = await _post(client, org, run_id, "resume")
    assert r.json()["status"] == "waiting"
    assert (await _post(client, org, run_id, "signal", json={"step_key": "await_ack"})).status_code == 204
    await run_worker()
    assert _run_status(superuser_conn, run_id) == "succeeded"


async def test_in_flight_step_completes_but_successor_is_parked(client, new_org, run_worker, superuser_conn) -> None:  # type: ignore[no-untyped-def]
    from adpilot.core.tenancy import Actor, TenantContext, bind_context
    from adpilot.workflows.engine.engine import execute_step

    await run_worker()
    org = await new_org()
    c = await create_client(client, org)
    run_id = await _start(client, org, c)
    # Run only `gather` so `summarize` is queued, then execute `summarize` by hand with a slow model.
    superuser_conn.execute("UPDATE procrastinate_jobs SET queue_name = 'parked-test' WHERE status = 'todo'")
    gather = superuser_conn.execute("SELECT id FROM app.workflow_steps WHERE run_id = %s", (run_id,)).fetchone()[0]
    with bind_context(TenantContext(uuid.UUID(org.id), Actor.system())):
        await execute_step(gather)
    summarize = superuser_conn.execute(
        "SELECT id FROM app.workflow_steps WHERE run_id = %s AND step_key = 'summarize'", (run_id,)
    ).fetchone()[0]
    os.environ["ADP_FAKE_MODEL_DELAY_SECONDS"] = "1.5"
    try:
        with bind_context(TenantContext(uuid.UUID(org.id), Actor.system())):
            task = asyncio.create_task(execute_step(summarize))
            for _ in range(50):
                await asyncio.sleep(0.05)
                if (
                    superuser_conn.execute(
                        "SELECT status FROM app.workflow_steps WHERE id = %s", (summarize,)
                    ).fetchone()[0]
                    == "running"
                ):
                    break
            assert (await _post(client, org, run_id, "pause")).status_code == 200
            await task
    finally:
        os.environ.pop("ADP_FAKE_MODEL_DELAY_SECONDS", None)
        superuser_conn.execute("DELETE FROM procrastinate_jobs WHERE queue_name = 'parked-test'")
    assert _steps(superuser_conn, run_id)[1:] == [
        ("summarize", 1, "succeeded", True),
        ("await_ack", 1, "pending", False),
    ]
    assert _run_status(superuser_conn, run_id) == "paused"
    assert (await _post(client, org, run_id, "resume")).status_code == 200
    await run_worker()
    assert _run_status(superuser_conn, run_id) == "waiting"


async def test_cancel_paused_run_and_terminal_conflicts(client, new_org, run_worker, superuser_conn) -> None:  # type: ignore[no-untyped-def]
    await run_worker()
    org = await new_org()
    c = await create_client(client, org)
    run_id = await _start(client, org, c)
    assert (await _post(client, org, run_id, "resume")).json()["code"] == "workflow.not_paused"
    await _post(client, org, run_id, "pause")
    assert (await _post(client, org, run_id, "cancel")).status_code == 202
    assert _run_status(superuser_conn, run_id) == "cancelled"
    assert (await _post(client, org, run_id, "pause")).json()["code"] == "workflow.terminal"
    assert (await _post(client, org, run_id, "resume")).status_code == 409
    actions = {
        r[0]
        for r in superuser_conn.execute(
            "SELECT action FROM app.audit_logs WHERE resource_id = %s", (run_id,)
        ).fetchall()
    }
    assert {"workflow.paused", "workflow.cancel_requested"} <= actions
