"""ADK model adapter that sends every agent model call through ADPILOT's router.

Spike Q-03 (M0): ADK 2.15 accepts a `BaseLlm` subclass; declaring
`output_schema_and_tools=True` lets agents combine read-only tools with a
structured final answer. The router — not ADK/LiteLLM — owns provider choice,
fallbacks and usage accounting.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from google.adk.models._capabilities import LlmCapabilities
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from pydantic import Field


class RouterLlm(BaseLlm):
    task: str
    router: Any = Field(exclude=True)

    @property
    def capabilities(self) -> LlmCapabilities:
        return LlmCapabilities(output_schema_and_tools=True)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        # Streaming to the UI is handled at the workflow layer; agent steps use one turn.
        response: LlmResponse = await self.router.generate(self.task, llm_request)
        yield response
