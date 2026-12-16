"""Model router (AI_MODEL_ROUTING.md, ADR-0007).

M0 scope: task-class routing over an ordered candidate list, per-call timeout,
fallback on transient/unavailable errors, usage accounting hook. Providers speak
ADK's `LlmRequest`/`LlmResponse` (google-genai types) so ADK agents can use the
router through `RouterLlm` without a translation layer in the agent loop.
Real OpenAI/Gemini providers and credit reservation arrive in M1.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Protocol

from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse


class ModelError(Exception):
    transient: bool = False


class TransientModelError(ModelError):
    transient = True


class ModelUnavailable(ModelError):
    """All candidates failed."""


class ModelProvider(Protocol):
    name: str

    async def generate(self, model: str, request: LlmRequest) -> LlmResponse: ...


@dataclass(frozen=True, slots=True)
class Route:
    task: str
    candidates: tuple[str, ...]  # "provider/model" ids, in preference order
    timeout_s: float = 60.0
    max_output_tokens: int | None = None


@dataclass(slots=True)
class CallRecord:
    task: str
    model_id: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    status: str = "ok"
    fallback_of: str | None = None


UsageHook = Callable[[CallRecord], Awaitable[None]]


@dataclass
class ModelRouter:
    providers: dict[str, ModelProvider]
    routes: dict[str, Route]
    on_call: list[UsageHook] = field(default_factory=list)

    async def generate(self, task: str, request: LlmRequest) -> LlmResponse:
        route = self.routes.get(task)
        if route is None:
            raise ModelUnavailable(f"no route for task {task!r}")
        if route.max_output_tokens is not None:
            request.config.max_output_tokens = route.max_output_tokens
        previous: str | None = None
        last_error: Exception | None = None
        for model_id in route.candidates:
            provider_name, _, model = model_id.partition("/")
            provider = self.providers.get(provider_name)
            if provider is None:
                continue
            record = CallRecord(task=task, model_id=model_id, fallback_of=previous)
            started = time.monotonic()
            try:
                async with asyncio.timeout(route.timeout_s):
                    response = await provider.generate(model, request)
            except (TimeoutError, TransientModelError) as exc:
                record.status, last_error, previous = "transient_error", exc, model_id
                record.latency_ms = int((time.monotonic() - started) * 1000)
                await self._emit(record)
                continue
            record.latency_ms = int((time.monotonic() - started) * 1000)
            usage = response.usage_metadata
            if usage is not None:
                record.tokens_in = usage.prompt_token_count or 0
                record.tokens_out = usage.candidates_token_count or 0
            await self._emit(record)
            return response
        raise ModelUnavailable(f"all candidates failed for {task!r}") from last_error

    async def _emit(self, record: CallRecord) -> None:
        for hook in self.on_call:
            await hook(record)
