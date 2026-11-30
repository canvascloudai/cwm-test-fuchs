"""audit: append-only, hash-chained audit trail written in the caller's transaction
(MULTI_TENANCY.md §6). The DB trigger assigns seq/prev_hash/hash."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from adpilot.core.ids import new_id
from adpilot.core.tenancy import require_context
from adpilot.modules.audit.models import AuditLog


async def record(
    session: AsyncSession,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID | None = None,
    *,
    client_id: uuid.UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    ctx = require_context()
    if ctx.organization_id is None:
        raise RuntimeError("audit records require an organization in context")
    await session.execute(
        insert(AuditLog).values(
            id=new_id(),
            organization_id=ctx.organization_id,
            actor_type=ctx.actor.type.value,
            actor_id=ctx.actor.id,
            on_behalf_of=ctx.actor.on_behalf_of,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            client_id=client_id,
            before=before,
            after=after,
            request_id=ctx.request_id or None,
        )
    )


async def list_entries(
    session: AsyncSession, *, resource_type: str | None = None, resource_id: uuid.UUID | None = None, limit: int = 100
) -> list[AuditLog]:
    stmt = select(AuditLog).order_by(AuditLog.seq.desc()).limit(min(limit, 500))
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    if resource_id:
        stmt = stmt.where(AuditLog.resource_id == resource_id)
    return list((await session.execute(stmt)).scalars())


async def verify_chain(session: AsyncSession) -> bool:
    """Recompute the hash chain of the current organization."""
    result = await session.execute(
        text(
            """
            SELECT bool_and(ok) FROM (
              SELECT hash = sha256(prev_hash || convert_to(app.audit_canonical(a), 'UTF8'))
                     AND prev_hash = coalesce(lag(hash) OVER (ORDER BY seq), '\\x'::bytea) AS ok
                FROM app.audit_logs a
            ) s
            """
        )
    )
    return bool(result.scalar_one() is not False)
