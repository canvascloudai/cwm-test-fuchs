from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Header, Response, status
from pydantic import BaseModel, ConfigDict, Field

import adpilot.workflows.definitions  # noqa: F401  (registers definitions)
from adpilot.api.deps import OrgScopeDep
from adpilot.core.errors import NotFound, ValidationFailed
from adpilot.modules.access.catalog import P
from adpilot.modules.clients import service as clients
from adpilot.workflows.engine import engine
from adpilot.workflows.engine.definition import get_definition
from adpilot.workflows.engine.models import WorkflowRun

router = APIRouter(prefix="/v1/organizations/{org_id}", tags=["workflows"])


class StartWorkflow(BaseModel):
    definition_key: str
    input: dict[str, Any] = {}


class Accepted(BaseModel):
    workflow_run_id: uuid.UUID
    created: bool


class StepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    step_key: str
    attempt: int
    status: str
    output: dict[str, Any] | None
    error: dict[str, Any] | None
    started_at: datetime | None
    finished_at: datetime | None


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    client_id: uuid.UUID | None
    definition_key: str
    definition_version: int
    status: str
    input: dict[str, Any]
    error: dict[str, Any] | None
    cancel_requested_at: datetime | None
    paused_at: datetime | None
    created_at: datetime
    finished_at: datetime | None
    steps: list[StepOut] = []


class Signal(BaseModel):
    step_key: str
    payload: dict[str, Any] = Field(default_factory=dict)


async def _visible_run(scope: OrgScopeDep, run_id: uuid.UUID) -> WorkflowRun:
    run = await engine.get_run(scope.session, run_id)
    if run.client_id is None:
        scope.grants.require(P.ORG_MANAGE, hide=True)
    else:
        scope.grants.require(P.CLIENT_READ, run.client_id, hide=True)
    return run


def _start_permission(run: WorkflowRun) -> P:
    return P(get_definition(run.definition_key, run.definition_version).start_permission)


@router.post("/clients/{client_id}/workflow-runs", response_model=Accepted, status_code=status.HTTP_202_ACCEPTED)
async def start_workflow(
    client_id: uuid.UUID,
    body: StartWorkflow,
    scope: OrgScopeDep,
    response: Response,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=128)],
) -> Accepted:
    try:
        definition = get_definition(body.definition_key)
    except KeyError as exc:
        raise ValidationFailed("unknown workflow", code="workflow.unknown") from exc
    await clients.get_client(scope.session, scope.grants, client_id, P(definition.start_permission))
    payload = definition.input_model.model_validate(body.input)
    run, created = await engine.start(
        scope.session,
        definition,
        payload,
        organization_id=scope.organization_id,
        client_id=client_id,
        idempotency_key=f"{scope.principal.user_id}:{idempotency_key}",
        started_by=scope.principal.user_id,
        subject_id=client_id,
    )
    response.headers["Location"] = f"/v1/organizations/{scope.organization_id}/workflow-runs/{run.id}"
    return Accepted(workflow_run_id=run.id, created=created)


@router.get("/workflow-runs/{run_id}", response_model=RunOut)
async def get_run(run_id: uuid.UUID, scope: OrgScopeDep) -> RunOut:
    run = await _visible_run(scope, run_id)
    steps = await engine.list_steps(scope.session, run.id)
    out = RunOut.model_validate(run)
    out.steps = [StepOut.model_validate(s) for s in steps]
    return out


@router.get("/clients/{client_id}/workflow-runs", response_model=list[RunOut])
async def list_runs(client_id: uuid.UUID, scope: OrgScopeDep) -> list[RunOut]:
    await clients.get_client(scope.session, scope.grants, client_id)
    from sqlalchemy import select

    runs = (
        await scope.session.execute(
            select(WorkflowRun)
            .where(WorkflowRun.client_id == client_id)
            .order_by(WorkflowRun.created_at.desc())
            .limit(100)
        )
    ).scalars()
    return [RunOut.model_validate(r) for r in runs]


@router.post("/workflow-runs/{run_id}/signal", status_code=204)
async def signal(run_id: uuid.UUID, body: Signal, scope: OrgScopeDep) -> None:
    run = await _visible_run(scope, run_id)
    scope.grants.require(_start_permission(run), run.client_id)
    await engine.signal(scope.session, run, body.step_key, {**body.payload, "by": str(scope.principal.user_id)})


@router.post("/workflow-runs/{run_id}/cancel", status_code=202)
async def cancel(run_id: uuid.UUID, scope: OrgScopeDep) -> dict[str, str]:
    run = await _visible_run(scope, run_id)
    scope.grants.require(_start_permission(run), run.client_id)
    job_ids = await engine.cancel(scope.session, run)
    await scope.session.commit()  # make the request visible before touching the queue
    await engine.cancel_jobs(job_ids)
    return {"status": run.status}


@router.post("/workflow-runs/{run_id}/pause", response_model=RunOut)
async def pause(run_id: uuid.UUID, scope: OrgScopeDep) -> RunOut:
    run = await _visible_run(scope, run_id)
    scope.grants.require(_start_permission(run), run.client_id)
    await engine.pause(scope.session, run, scope.principal.user_id)
    return RunOut.model_validate(run)


@router.post("/workflow-runs/{run_id}/resume", response_model=RunOut)
async def resume(run_id: uuid.UUID, scope: OrgScopeDep) -> RunOut:
    run = await _visible_run(scope, run_id)
    scope.grants.require(_start_permission(run), run.client_id)
    await engine.resume(scope.session, run)
    return RunOut.model_validate(run)


@router.post("/workflow-runs/{run_id}/steps/{step_key}/retry", response_model=StepOut, status_code=202)
async def retry(run_id: uuid.UUID, step_key: str, scope: OrgScopeDep) -> StepOut:
    run = await _visible_run(scope, run_id)
    scope.grants.require(_start_permission(run), run.client_id)
    try:
        get_definition(run.definition_key, run.definition_version).step(step_key)
    except KeyError as exc:
        raise NotFound("unknown step") from exc
    return StepOut.model_validate(await engine.retry_step(scope.session, run, step_key))
