"""clients: the agency's customers (BACKEND_ARCHITECTURE.md §4)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from adpilot.core.errors import NotFound, PreconditionFailed, ValidationFailed
from adpilot.core.ids import new_id
from adpilot.modules.access.catalog import SYSTEM_ROLE_IDS, SYSTEM_ROLES, P, Scope
from adpilot.modules.access.models import ClientMembership, Role
from adpilot.modules.access.service import Grants
from adpilot.modules.audit import service as audit
from adpilot.modules.clients.models import Client
from adpilot.modules.identity.models import User

UPDATABLE = (
    "name",
    "legal_name",
    "website_url",
    "industry",
    "markets",
    "languages",
    "timezone",
    "monthly_spend_cap_micros",
    "total_spend_cap_micros",
    "status",
)


def _snapshot(c: Client) -> dict[str, Any]:
    return {
        k: getattr(c, k) for k in ("name", "currency", "status", "monthly_spend_cap_micros", "total_spend_cap_micros")
    }


async def list_clients(session: AsyncSession, grants: Grants) -> list[Client]:
    stmt = select(Client).where(Client.deleted_at.is_(None)).order_by(Client.name)
    visible = grants.clients_with(P.CLIENT_READ)
    if visible is not None:
        if not visible:
            return []
        stmt = stmt.where(Client.id.in_(visible))
    return list((await session.execute(stmt)).scalars())


async def get_client(
    session: AsyncSession, grants: Grants, client_id: uuid.UUID, permission: P = P.CLIENT_READ
) -> Client:
    grants.require(P.CLIENT_READ, client_id, hide=True)
    client = (
        await session.execute(select(Client).where(Client.id == client_id, Client.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if client is None:
        raise NotFound("client not found")
    grants.require(permission, client_id)
    return client


async def create_client(session: AsyncSession, grants: Grants, org_id: uuid.UUID, data: dict[str, Any]) -> Client:
    grants.require(P.CLIENT_CREATE)
    client = Client(id=new_id(), organization_id=org_id, created_by=grants.user_id, **data)
    session.add(client)
    await session.flush()
    await session.refresh(client)
    await audit.record(session, "client.created", "client", client.id, client_id=client.id, after=_snapshot(client))
    return client


async def update_client(
    session: AsyncSession, grants: Grants, client_id: uuid.UUID, expected_version: int, changes: dict[str, Any]
) -> Client:
    client = await get_client(session, grants, client_id, P.CLIENT_UPDATE)
    if client.row_version != expected_version:
        raise PreconditionFailed("client was modified by someone else", code="client.version_mismatch")
    if changes.get("status") == "archived":
        raise ValidationFailed("use DELETE to archive a client", code="client.archive_via_delete")
    before = _snapshot(client)
    for key, value in changes.items():
        if key not in UPDATABLE:
            raise ValidationFailed(f"field {key} is not updatable")
        setattr(client, key, value)
    client.row_version += 1
    await session.flush()
    await session.refresh(client)
    await audit.record(
        session, "client.updated", "client", client.id, client_id=client.id, before=before, after=_snapshot(client)
    )
    return client


async def archive_client(session: AsyncSession, grants: Grants, client_id: uuid.UUID) -> None:
    client = await get_client(session, grants, client_id, P.CLIENT_ARCHIVE)
    client.status = "archived"
    client.deleted_at = datetime.now(UTC)
    client.row_version += 1
    await audit.record(session, "client.archived", "client", client.id, client_id=client.id)


async def list_client_members(session: AsyncSession, grants: Grants, client_id: uuid.UUID) -> list[dict[str, Any]]:
    await get_client(session, grants, client_id, P.CLIENT_READ)
    rows = await session.execute(
        select(ClientMembership.user_id, User.email, Role.key)
        .join(User, User.id == ClientMembership.user_id)
        .join(Role, Role.id == ClientMembership.role_id)
        .where(ClientMembership.client_id == client_id)
    )
    return [{"user_id": r[0], "email": r[1], "role": r[2]} for r in rows]


async def grant_client_access(
    session: AsyncSession, grants: Grants, org_id: uuid.UUID, client_id: uuid.UUID, user_id: uuid.UUID, role_key: str
) -> None:
    await get_client(session, grants, client_id, P.CLIENT_ACCESS_MANAGE)
    if role_key not in SYSTEM_ROLES or SYSTEM_ROLES[role_key][0] != Scope.CLIENT:
        raise ValidationFailed("role must be a client role", code="role.not_client_scope")
    existing = (
        await session.execute(
            select(ClientMembership).where(ClientMembership.client_id == client_id, ClientMembership.user_id == user_id)
        )
    ).scalar_one_or_none()
    if existing is not None:
        before = existing.role_id
        existing.role_id = SYSTEM_ROLE_IDS[role_key]
        await audit.record(
            session,
            "client_access.changed",
            "client_membership",
            existing.id,
            client_id=client_id,
            before={"role_id": str(before)},
            after={"user_id": str(user_id), "role": role_key},
        )
        return
    membership = ClientMembership(
        id=new_id(),
        organization_id=org_id,
        client_id=client_id,
        user_id=user_id,
        role_id=SYSTEM_ROLE_IDS[role_key],
        created_by=grants.user_id,
    )
    session.add(membership)
    try:
        async with session.begin_nested():
            await session.flush()
    except IntegrityError as exc:
        raise ValidationFailed(
            "user is not a member of this organization", code="client_access.not_org_member"
        ) from exc
    await audit.record(
        session,
        "client_access.granted",
        "client_membership",
        membership.id,
        client_id=client_id,
        after={"user_id": str(user_id), "role": role_key},
    )


async def revoke_client_access(session: AsyncSession, grants: Grants, client_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await get_client(session, grants, client_id, P.CLIENT_ACCESS_MANAGE)
    m = (
        await session.execute(
            select(ClientMembership).where(ClientMembership.client_id == client_id, ClientMembership.user_id == user_id)
        )
    ).scalar_one_or_none()
    if m is None:
        raise NotFound("client membership not found")
    await session.delete(m)
    await audit.record(
        session,
        "client_access.revoked",
        "client_membership",
        m.id,
        client_id=client_id,
        before={"user_id": str(user_id)},
    )
