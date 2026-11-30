"""Structured JSON logging with secret redaction (DEPLOYMENT_ARCHITECTURE.md §7)."""

from __future__ import annotations

import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

_SENSITIVE_KEYS = re.compile(r"(token|secret|password|authorization|cookie|api_key|ciphertext)", re.I)


def _redact(_: Any, __: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    for key in list(event_dict):
        if _SENSITIVE_KEYS.search(key):
            event_dict[key] = "[REDACTED]"
    return event_dict


def _add_tenant(_: Any, __: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    from adpilot.core.tenancy import current_context

    ctx = current_context()
    if ctx is not None:
        if ctx.organization_id:
            event_dict.setdefault("organization_id", str(ctx.organization_id))
        event_dict.setdefault("actor", ctx.actor.type.value)
        if ctx.request_id:
            event_dict.setdefault("request_id", ctx.request_id)
    return event_dict


def configure_logging(level: str = "INFO", json: bool = True) -> None:
    logging.basicConfig(level=level, format="%(message)s")
    renderer: Any = structlog.processors.JSONRenderer() if json else structlog.dev.ConsoleRenderer()
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _add_tenant,
            _redact,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        cache_logger_on_first_use=True,
    )
