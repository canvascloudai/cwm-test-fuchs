"""M0 demo workflow: gather → agent → wait for human ack → finalize.

Exercises every engine feature needed later: task steps, an ADK agent step with a
tenant-bound tool, a human wait with signal, retries, cancellation and audit.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select

from adpilot.ai.agents.demo_brief import DEMO_BRIEF_AGENT, BriefRequest
from adpilot.ai.model_router.config import get_router
from adpilot.ai.model_router.router import ModelUnavailable, TransientModelError
from adpilot.ai.runtime_adk.runtime import run_agent
from adpilot.core.db import get_database
from adpilot.modules.access.catalog import P
from adpilot.modules.audit import service as audit
from adpilot.modules.clients.models import Client
from adpilot.workflows.engine.definition import RetryPolicy, StepContext, StepSpec, WorkflowDefinition, register


class DemoBriefInput(BaseModel):
    focus: str | None = Field(default=None, max_length=500)


async def _load_client(sc: StepContext) -> Client:
    async with get_database().transaction() as session:
        client = (await session.execute(select(Client).where(Client.id == sc.client_id))).scalar_one()
        session.expunge(client)
        return client


async def gather(sc: StepContext) -> dict[str, Any]:
    client = await _load_client(sc)
    return {"client_name": client.name, "website_url": client.website_url, "industry": client.industry}


async def summarize(sc: StepContext) -> dict[str, Any]:
    # Tool bound to THIS run's client by closure — the model cannot choose another client.
    async def get_client_markets() -> dict[str, Any]:
        """Return the advertising markets (ISO country codes) and languages of the client."""
        client = await _load_client(sc)
        return {"markets": client.markets, "languages": client.languages}

    request = BriefRequest(**sc.outputs["gather"], focus=sc.input.get("focus"))
    result = await run_agent(
        DEMO_BRIEF_AGENT,
        request,
        router=get_router(),
        tools=[get_client_markets],
        workflow_run_id=sc.run_id,
        step_id=sc.step_id,
    )
    return {
        "brief": result.output.model_dump(mode="json"),
        "agent_run_id": str(result.agent_run_id),
        "tokens": result.tokens_in + result.tokens_out,
    }


async def finalize(sc: StepContext) -> dict[str, Any]:
    ack = sc.outputs.get("await_ack", {})
    async with get_database().transaction() as session:
        await audit.record(
            session,
            "demo.brief_acknowledged",
            "workflow_run",
            sc.run_id,
            client_id=sc.client_id,
            after={"note": ack.get("note")},
        )
    return {"acknowledged": True}


DEMO_CLIENT_BRIEF = register(
    WorkflowDefinition(
        key="demo_client_brief",
        version=1,
        input_model=DemoBriefInput,
        start_permission=P.CLIENT_INTEL_RUN_ANALYSIS.value,
        subject_type="client",
        steps=(
            StepSpec(key="gather", handler=gather, next="summarize", queue="interactive"),
            StepSpec(
                key="summarize",
                handler=summarize,
                next="await_ack",
                queue="ai",
                timeout_s=120,
                retry=RetryPolicy(
                    max_attempts=3,
                    backoff_seconds=(2, 10),
                    retry_on=(TransientModelError, ModelUnavailable, TimeoutError),
                ),
            ),
            StepSpec(key="await_ack", kind="wait", wait_key=lambda sc: f"{sc.run_id}:ack", next="finalize"),
            StepSpec(key="finalize", handler=finalize, next=None),
        ),
    )
)
