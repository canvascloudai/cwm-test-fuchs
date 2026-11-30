"""access: policy decision point (BACKEND_ARCHITECTURE.md §5).

Effective permissions = org role permissions (apply to every client) ∪ client role
permissions (apply to that client only). Deny by default.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from adpilot.core.errors import NotFound, PermissionDenied
from adpilot.modules.access.catalog import CLIENT_SCOPED, ORG_ONLY, P
from adpilot.modules.access.models import ClientMembership, Role, RolePermission


@dataclass(frozen=True, slots=True)
class Grants:
    user_id: uuid.UUID
    org_role: str
    org_permissions: frozenset[str]
    client_permissions: dict[uuid.UUID, frozenset[str]] = field(default_factory=dict)

    def can(self, permission: P, client_id: uuid.UUID | None = None) -> bool:
        if permission.value in self.org_permissions:
            return True
        if client_id is not None and permission in CLIENT_SCOPED:
            return permission.value in self.client_permissions.get(client_id, frozenset())
        return False

    def require(self, permission: P, client_id: uuid.UUID | None = None, *, hide: bool = False) -> None:
        """`hide=True` → 404 instead of 403, for resources the caller must not learn exist."""
        if not self.can(permission, client_id):
            if hide:
                raise NotFound("resource not found")
            raise PermissionDenied(f"missing permission {permission.value}")

    def clients_with(self, permission: P) -> set[uuid.UUID] | None:
        """None = all clients in the org; otherwise the explicit set."""
        if permission.value in self.org_permissions:
            return None
        return {cid for cid, perms in self.client_permissions.items() if permission.value in perms}

    def effective(self, client_id: uuid.UUID | None = None) -> list[str]:
        perms = set(self.org_permissions)
        if client_id is not None:
            perms |= self.client_permissions.get(client_id, frozenset())
        return sorted(perms)


async def build_grants(session: AsyncSession, user_id: uuid.UUID, org_role_id: uuid.UUID) -> Grants:
    """Resolve permissions for a user whose organization role is `org_role_id`
    (membership lookup is owned by `tenancy`). Session must be tenant-scoped."""
    role_key = (await session.execute(select(Role.key).where(Role.id == org_role_id))).scalar_one()
    org_perms = frozenset(
        (
            await session.execute(select(RolePermission.permission).where(RolePermission.role_id == org_role_id))
        ).scalars()
    )
    client_rows = (
        await session.execute(
            select(ClientMembership.client_id, RolePermission.permission)
            .join(RolePermission, RolePermission.role_id == ClientMembership.role_id)
            .where(ClientMembership.user_id == user_id)
        )
    ).all()
    client_perms: dict[uuid.UUID, set[str]] = {}
    for client_id, perm in client_rows:
        if P(perm) in ORG_ONLY:
            continue  # defensive: client roles can never confer org-level permissions
        client_perms.setdefault(client_id, set()).add(perm)
    return Grants(
        user_id=user_id,
        org_role=role_key,
        org_permissions=org_perms,
        client_permissions={k: frozenset(v) for k, v in client_perms.items()},
    )


async def role_by_key(session: AsyncSession, key: str) -> Role | None:
    return (await session.execute(select(Role).where(Role.key == key))).scalar_one_or_none()
