"""Tenant context propagation (MULTI_TENANCY.md §4).

The context lives in a ContextVar so it flows through async call chains, and is
copied into every DB transaction as transaction-local settings consumed by RLS.
"""

from __future__ import annotations

import contextlib
import uuid
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import StrEnum


class ActorType(StrEnum):
    USER = "user"
    SYSTEM = "system"
    AGENT = "agent"


@dataclass(frozen=True, slots=True)
class Actor:
    type: ActorType
    id: uuid.UUID | None = None
    on_behalf_of: uuid.UUID | None = None

    @classmethod
    def user(cls, user_id: uuid.UUID) -> Actor:
        return cls(ActorType.USER, user_id)

    @classmethod
    def system(cls) -> Actor:
        return cls(ActorType.SYSTEM)

    @property
    def user_id(self) -> uuid.UUID | None:
        if self.type == ActorType.USER:
            return self.id
        return self.on_behalf_of


@dataclass(frozen=True, slots=True)
class TenantContext:
    """Identity of the unit of work. `organization_id=None` means "no tenant"
    (e.g. resolving the caller before an org is selected): RLS then hides all
    tenant rows (fail closed)."""

    organization_id: uuid.UUID | None
    actor: Actor
    request_id: str = ""
    attributes: dict[str, str] = field(default_factory=dict)


_current: ContextVar[TenantContext | None] = ContextVar("adpilot_tenant_context", default=None)


def current_context() -> TenantContext | None:
    return _current.get()


def require_context() -> TenantContext:
    ctx = _current.get()
    if ctx is None:
        raise RuntimeError("No tenant context bound")
    return ctx


def require_org_id() -> uuid.UUID:
    ctx = require_context()
    if ctx.organization_id is None:
        raise RuntimeError("Tenant context has no organization")
    return ctx.organization_id


@contextlib.contextmanager
def bind_context(ctx: TenantContext) -> Iterator[TenantContext]:
    token = _current.set(ctx)
    try:
        yield ctx
    finally:
        _current.reset(token)
