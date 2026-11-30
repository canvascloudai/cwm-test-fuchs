"""Procrastinate job queue schema (ADR-0005), vendored at version 3.12.0.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30

The SQL is vendored (not read from the installed package) so this migration is
immutable. Future Procrastinate upgrades add new Alembic revisions that apply the
library's own migration files from `procrastinate/sql/migrations/`.

Job tables carry no RLS: job args contain only ids + organization_id and every
handler re-loads entities under the tenant context (WORKFLOW_ARCHITECTURE.md §7).
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).parent.parent / "sql" / "procrastinate_3.12.0_schema.sql"


def upgrade() -> None:
    sql = SQL_FILE.read_text(encoding="utf-8")
    # Execute on the raw psycopg connection: no parameter interpolation of '%'.
    op.get_bind().connection.driver_connection.execute(sql)
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO adpilot_app, adpilot_platform_ops;
        GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO adpilot_app, adpilot_platform_ops;
        GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO adpilot_app, adpilot_platform_ops;
        REVOKE ALL ON public.alembic_version FROM adpilot_app, adpilot_platform_ops;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS procrastinate_periodic_defers, procrastinate_events, procrastinate_jobs,
            procrastinate_workers, procrastinate_version CASCADE;
        DROP TYPE IF EXISTS procrastinate_job_status, procrastinate_job_event_type,
            procrastinate_job_to_defer_v2, procrastinate_lock_mode CASCADE;
        DO $$ DECLARE r record; BEGIN
            FOR r IN SELECT p.oid::regprocedure AS f FROM pg_proc p
                     WHERE p.proname LIKE 'procrastinate%' AND p.pronamespace = 'public'::regnamespace
            LOOP EXECUTE 'DROP FUNCTION IF EXISTS ' || r.f || ' CASCADE'; END LOOP;
        END $$;
        """
    )
