from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from adpilot.core.db import Base


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = {"schema": "app"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID | None]
    key: Mapped[str]
    name: Mapped[str]
    scope: Mapped[str]
    is_system: Mapped[bool]


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = {"schema": "app"}

    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.roles.id"), primary_key=True)
    permission: Mapped[str] = mapped_column(primary_key=True)


class ClientMembership(Base):
    __tablename__ = "client_memberships"
    __table_args__ = {"schema": "app"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID]
    client_id: Mapped[uuid.UUID]
    user_id: Mapped[uuid.UUID]
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.roles.id"))
    created_by: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
