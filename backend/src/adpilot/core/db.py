"""Database engine and tenant-scoped transactions.

Every transaction gets `app.org_id`, `app.user_id`, `app.actor` as *transaction-local*
settings (set_config(..., true)), so pooled connections never leak tenant context.
If no context is bound the org id is the NIL UUID and every RLS-protected query
returns no rows (fail closed).
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Session

from adpilot.core.config import Settings, get_settings
from adpilot.core.ids import NIL_UUID
from adpilot.core.tenancy import current_context


class Base(DeclarativeBase):
    # All timestamp columns are timestamptz; bind parameters as timestamptz too, so
    # correctness never depends on the DB session time zone (DATABASE_ARCHITECTURE.md §1).
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


_SET_CONTEXT_SQL = text(
    "SELECT set_config('app.org_id', :org_id, true),"
    " set_config('app.user_id', :user_id, true),"
    " set_config('app.actor', :actor, true)"
)


def _apply_tenant_settings(session: Session, transaction: Any, connection: Connection) -> None:
    ctx = current_context()
    org_id = str(ctx.organization_id) if ctx and ctx.organization_id else str(NIL_UUID)
    user_id = str(ctx.actor.user_id) if ctx and ctx.actor.user_id else ""
    actor = ctx.actor.type.value if ctx else "none"
    connection.execute(_SET_CONTEXT_SQL, {"org_id": org_id, "user_id": user_id, "actor": actor})


event.listen(Session, "after_begin", _apply_tenant_settings)


class Database:
    def __init__(self, settings: Settings | None = None, url: str | None = None) -> None:
        settings = settings or get_settings()
        self.engine: AsyncEngine = create_async_engine(
            url or settings.db_url.get_secret_value(),
            pool_size=settings.db_pool_size,
            pool_pre_ping=True,
        )
        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    @contextlib.asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """One unit of work = one transaction with the currently bound tenant context."""
        async with self.sessionmaker() as session, session.begin():
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()


_db: Database | None = None


def get_database() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db


def set_database(db: Database | None) -> None:
    global _db
    _db = db


async def raw_psycopg_connection(session: AsyncSession) -> Any:
    """The psycopg AsyncConnection behind a session's current transaction.

    Used to enqueue Procrastinate jobs *inside* the same transaction as the domain
    write (transactional enqueue, ADR-0005)."""
    conn = await session.connection()
    raw = await conn.get_raw_connection()
    return raw.driver_connection
