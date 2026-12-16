from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Text

from adpilot.core.db import Base


class Client(Base):
    __tablename__ = "clients"
    __table_args__ = {"schema": "app"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID]
    name: Mapped[str]
    legal_name: Mapped[str | None]
    website_url: Mapped[str | None]
    industry: Mapped[str | None]
    markets: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    languages: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    currency: Mapped[str]
    timezone: Mapped[str] = mapped_column(server_default=text("'UTC'"))
    status: Mapped[str] = mapped_column(server_default=text("'active'"))
    monthly_spend_cap_micros: Mapped[int | None] = mapped_column(BigInteger)
    total_spend_cap_micros: Mapped[int | None] = mapped_column(BigInteger)
    row_version: Mapped[int] = mapped_column(server_default=text("1"))
    created_by: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    deleted_at: Mapped[datetime | None]
