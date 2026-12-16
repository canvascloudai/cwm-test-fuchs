from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Text

from adpilot.core.db import Base


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = {"schema": "app"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID]
    workflow_run_id: Mapped[uuid.UUID | None]
    step_id: Mapped[uuid.UUID | None]
    agent_key: Mapped[str]
    agent_version: Mapped[int]
    status: Mapped[str]
    input: Mapped[dict[str, Any]] = mapped_column(JSONB)
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    validation_errors: Mapped[Any | None] = mapped_column(JSONB)
    model_ids: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    tokens_in: Mapped[int] = mapped_column(server_default=text("0"))
    tokens_out: Mapped[int] = mapped_column(server_default=text("0"))
    cost_micros_usd: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    trace_id: Mapped[str | None]
    started_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    finished_at: Mapped[datetime | None]
