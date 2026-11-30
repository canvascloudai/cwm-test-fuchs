from __future__ import annotations

import pytest
from pydantic import BaseModel

from adpilot.workflows.engine.definition import RetryPolicy, StepSpec, WorkflowDefinition


class In(BaseModel):
    pass


async def _h(sc):  # type: ignore[no-untyped-def]
    return {}


def test_rejects_dangling_next_and_missing_handlers() -> None:
    with pytest.raises(ValueError):
        WorkflowDefinition("w", 1, In, (StepSpec("a", handler=_h, next="missing"),), "client.read")
    with pytest.raises(ValueError):
        WorkflowDefinition("w", 1, In, (StepSpec("a"),), "client.read")
    with pytest.raises(ValueError):
        WorkflowDefinition("w", 1, In, (StepSpec("a", kind="wait"),), "client.read")


def test_backoff_schedule() -> None:
    policy = RetryPolicy(max_attempts=5, backoff_seconds=(1, 5))
    assert [policy.delay_for(i) for i in (1, 2, 3, 4)] == [1, 5, 5, 5]
