# ADR-0002: Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic

* **Status**: Accepted
* **Date**: 2026-11-30

## Context
Backend must integrate official ad platform SDKs (Google Ads Python client), AI SDKs (OpenAI, Google Gen AI, Google ADK — Python-first), and provide a typed, documented API.

## Decision
Python 3.13; FastAPI (OpenAPI generation, dependency injection for authz/tenant context); Pydantic v2 for all boundaries; SQLAlchemy 2.x with asyncio and psycopg 3; Alembic migrations; uv for dependency management; ruff + mypy strict; structlog. Versions observed 2026-11-30: fastapi 0.165.0, pydantic 2.14.4, sqlalchemy 2.1.9 (exact pins in Phase 2 lockfiles).

## Alternatives considered
* **Django + DRF**: batteries included (admin, auth), but async ORM maturity and Pydantic-first typing weaker; admin not needed (we build our own UI).
* **Node.js/TypeScript (NestJS)**: one language with frontend, but Google ADK, ads SDKs and data tooling are stronger in Python.
* **Go**: performance and simplicity, but weak AI/ads SDK ecosystem.

## Consequences
* + Best ecosystem fit for AI + ads; strong typing via Pydantic/mypy.
* − Two languages across the stack (TS frontend) → mitigated by generated API client.
* − CPU-heavy work (video probing, PDF rendering) offloaded to worker subprocesses.
