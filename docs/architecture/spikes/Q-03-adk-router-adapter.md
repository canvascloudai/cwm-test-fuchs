# Spike Q-03 — Google ADK with ADPILOT's model router

* **Date**: 2026-11-30 · **Status**: Resolved — feasible · **Versions**: `google-adk 2.15.1`, `google-genai 2.34.0`
* **Code**: `backend/src/adpilot/ai/runtime_adk/` · **Evidence**: `tests/integration/test_workflow_demo.py`, `tests/unit/test_model_router.py`

## Question
Can ADK 2.x run agents whose every model call goes through our own router (provider choice, fallback, usage accounting), while combining read-only tools, a guard callback and a validated structured output?

## Findings
| Check | Result |
|---|---|
| Custom `BaseLlm` subclass (`RouterLlm`) implementing `generate_content_async` | ✅ Works; ADK is model-agnostic at this seam. Providers receive ADK's own `LlmRequest`/`LlmResponse` (google-genai types), so no translation inside the agent loop. |
| Tools + `output_schema` together | ✅ Requires the model to declare `LlmCapabilities(output_schema_and_tools=True)` (ADK 2.15 deprecates name-based detection; custom models must declare it). The demo agent calls a tool, then answers with JSON that validates against the Pydantic schema. |
| `before_tool_callback` as guard | ✅ Returning a dict skips the tool; used for the per-agent allow-list and tool-call budget. |
| Tenant binding of tools | ✅ Tools are closures bound to the workflow step's client; the model cannot pass an org/client id. |
| Usage accounting | ✅ `usage_metadata` from responses aggregated per agent run (`agent_runs.tokens_in/out`, `model_ids`). |
| Fallback | ✅ Router falls back to the next candidate on transient errors; step-level retry covers total outage (test injects a failure). |
| Cancellation | ✅ `Runner.run_async(..., abort_signal=asyncio.Event)` exists; wired in `run_agent` (UI cancel of a *running* agent step is M1). |
| Sessions | In-memory session service per agent run, as designed (durable state in our tables). |

## Consequences
* ADR-0006 and ADR-0007 stand. LiteLLM is not needed.
* M1 adds real providers behind the same `ModelProvider` protocol: OpenAI (translate genai `Content` ⇄ Responses/Chat API, incl. tool calls and JSON schema) and Gemini (google-genai client). The OpenAI translation layer is the main M1 risk; estimate 3–5 days with contract tests.
* ADK emits its own OpenTelemetry spans; they will nest under our job spans once OTel is enabled.
