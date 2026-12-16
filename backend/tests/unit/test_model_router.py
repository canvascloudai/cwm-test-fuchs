from __future__ import annotations

import pytest
from google.adk.models.llm_request import LlmRequest

from adpilot.ai.model_router.providers.fake import FakeProvider, text_response
from adpilot.ai.model_router.router import CallRecord, ModelRouter, ModelUnavailable, Route


def _router(calls: list[CallRecord]) -> tuple[ModelRouter, FakeProvider, FakeProvider]:
    primary, secondary = FakeProvider(), FakeProvider()
    primary.name, secondary.name = "p1", "p2"
    primary.register("m", lambda r: text_response("primary"))
    secondary.register("m", lambda r: text_response("secondary"))

    async def hook(c: CallRecord) -> None:
        calls.append(c)

    return (
        ModelRouter({"p1": primary, "p2": secondary}, {"t": Route("t", ("p1/m", "p2/m"))}, on_call=[hook]),
        primary,
        secondary,
    )


async def test_primary_used() -> None:
    calls: list[CallRecord] = []
    router, _, _ = _router(calls)
    response = await router.generate("t", LlmRequest())
    assert response.content.parts[0].text == "primary"  # type: ignore[union-attr,index]
    assert [c.model_id for c in calls] == ["p1/m"] and calls[0].tokens_in == 10


async def test_fallback_on_transient_error() -> None:
    calls: list[CallRecord] = []
    router, primary, _ = _router(calls)
    primary.failures["m"] = 1
    response = await router.generate("t", LlmRequest())
    assert response.content.parts[0].text == "secondary"  # type: ignore[union-attr,index]
    assert [(c.model_id, c.status, c.fallback_of) for c in calls] == [
        ("p1/m", "transient_error", None),
        ("p2/m", "ok", "p1/m"),
    ]


async def test_all_fail_and_unknown_task() -> None:
    router, primary, secondary = _router([])
    primary.failures["m"] = secondary.failures["m"] = 1
    with pytest.raises(ModelUnavailable):
        await router.generate("t", LlmRequest())
    with pytest.raises(ModelUnavailable):
        await router.generate("nope", LlmRequest())
