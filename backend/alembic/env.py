"""Alembic environment. Migrations run as the owner role `adpilot_migrator`
(never the runtime role) — DATABASE_ARCHITECTURE.md §7."""

from __future__ import annotations

import os

from alembic import context
from sqlalchemy import create_engine, pool

from adpilot.core.config import get_settings


def _url() -> str:
    return os.environ.get("ADP_DB_MIGRATOR_URL") or get_settings().db_migrator_url.get_secret_value()


def run_migrations_offline() -> None:
    context.configure(url=_url(), literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
