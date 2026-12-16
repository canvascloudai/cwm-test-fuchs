# ADR-0006: Google ADK as agent runtime behind an internal port; Gwenflow not adopted for MVP

* **Status**: Accepted — confirmed by product owner 2026-11-30 (Q-02 closed: no Gwenflow, ADK only)
* **Date**: 2026-11-30

## Context
The brief proposes both Google ADK and Gwenflow. Verified 2026-11-30: google-adk 2.15.1 (Apache-2.0, ~bi-weekly releases, 2.0 GA May 2026, callbacks, eval framework, model-agnostic connectors, HITL tool confirmation); gwenflow 1.6.3 (MIT, PyPI "Alpha", small community, agents/tools/structured output/DAG flows, durability only via optional Temporal extra).

## Decision
* Use **ADK** for reasoning agents (`LlmAgent`-style agents, tools, callbacks for guardrails, eval tooling), wrapped by ADPILOT's `AgentRuntime` port (`run_agent(key, input, ctx) -> AgentResult`).
* Use ADPILOT's workflow engine (ADR-0005) for orchestration; ADK multi-agent composition allowed only inside a single workflow step.
* ADK sessions are ephemeral (in-memory) per agent run; durable state in our tables.
* **Do not adopt Gwenflow.** Product owner decision (2026-11-30): ADK is the only agent framework. If the M0 spike (Q-03) fails, the fallback is ADK's LiteLLM connector or a thin in-house agent loop — not a second framework.

## Alternatives considered
* **ADK + Gwenflow together**: two agent loops, two tool conventions, two tracing models; no capability gap justifies it.
* **Gwenflow only**: simpler API, but alpha status and small maintainer base are risks for a commercial core dependency.
* **No framework (in-house loop)**: maximal control, but re-implements callbacks, evals, multimodal handling.
* **LangGraph / other frameworks**: viable, but not requested and no advantage over ADK for our model (deterministic orchestration outside).

## Consequences
* + One agent framework; strong eval tooling; Google-backed maintenance.
* − ADK fast release cadence → pin versions, upgrade deliberately, isolate behind the port.
* − ADK is Gemini-optimised; OpenAI usage goes through our router adapter (spike Q-03).
