"""Workflow pause/resume: paused_at / paused_by on workflow_runs.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30
"""

from __future__ import annotations

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE app.workflow_runs
            ADD COLUMN paused_at timestamptz,
            ADD COLUMN paused_by uuid REFERENCES app.users(id),
            ADD CONSTRAINT ck_workflow_runs_paused_status
                CHECK ((status = 'paused') = (paused_at IS NOT NULL) OR status IN ('succeeded','failed','cancelled'));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE app.workflow_runs
            DROP CONSTRAINT ck_workflow_runs_paused_status,
            DROP COLUMN paused_by,
            DROP COLUMN paused_at;
        """
    )
