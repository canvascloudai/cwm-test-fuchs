"""tenancy: organizations, memberships, invitations."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from adpilot.core.errors import Conflict, NotFound, PermissionDenied, ValidationFailed
from adpilot.core.ids import new_id
from adpilot.modules.access.catalog import ORG_ROLE_RANK, SYSTEM_ROLE_IDS, P
from adpilot.modules.access.models import Role
from adpilot.modules.access.service import Grants, build_grants
from adpilot.modules.audit import service as audit
from adpilot.modules.identity.models import User
from adpilot.modules.identity.service import Principal
from adpilot.modules.tenancy.models import Invitation, Membership, Organization

INVITATION_TTL = timedelta(days=7)


async def load_grants(session: AsyncSession, user_id: uuid.UUID) -> Grants | None:
    """Grants of `user_id` in the organization bound to the session (RLS-scoped).
    None when the user has no active membership there."""
    role_id = (
        await session.execute(
            select(Membership.role_id).where(Membership.user_id == user_id, Membership.status == "active")
        )
    ).scalar_one_or_none()
    if role_id is None:
        return None
    return await build_grants(session, user_id, role_id)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


async def create_organization(
    session: AsyncSession,
    org_id: uuid.UUID,
    principal: Principal,
    *,
    slug: str,
    name: str,
    default_timezone: str,
    default_currency: str,
) -> Organization:
    """Caller must have bound a TenantContext whose organization_id == org_id."""
    org = Organization(
        id=org_id,
        slug=slug,
        name=name,
        default_timezone=default_timezone,
        default_currency=default_currency,
        status="trialing",
    )
    session.add(org)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise Conflict("organization slug is taken", code="organization.slug_taken") from exc
    session.add(
        Membership(id=new_id(), organization_id=org_id, user_id=principal.user_id, role_id=SYSTEM_ROLE_IDS["org_owner"])
    )
    await session.flush()
    await audit.record(session, "organization.created", "organization", org_id, after={"slug": slug, "name": name})
    await audit.record(
        session,
        "membership.added",
        "membership",
        principal.user_id,
        after={"user_id": str(principal.user_id), "role": "org_owner"},
    )
    return org


async def list_my_organizations(session: AsyncSession, user_id: uuid.UUID) -> list[dict[str, object]]:
    rows = await session.execute(text("SELECT * FROM app.orgs_for_user(:uid)"), {"uid": user_id})
    return [dict(r._mapping) for r in rows]


async def get_organization(session: AsyncSession) -> Organization:
    org = (await session.execute(select(Organization))).scalar_one_or_none()
    if org is None:
        raise NotFound("organization not found")
    return org


async def list_members(session: AsyncSession) -> list[dict[str, object]]:
    rows = await session.execute(
        select(Membership.user_id, User.email, User.display_name, Role.key, Membership.status, Membership.created_at)
        .join(User, User.id == Membership.user_id)
        .join(Role, Role.id == Membership.role_id)
        .order_by(User.email)
    )
    return [
        {"user_id": r[0], "email": r[1], "display_name": r[2], "role": r[3], "status": r[4], "joined_at": r[5]}
        for r in rows
    ]


def _assert_can_grant(grants: Grants, role_key: str) -> None:
    if role_key not in ORG_ROLE_RANK:
        raise ValidationFailed(f"unknown organization role {role_key}", code="role.unknown")
    if ORG_ROLE_RANK[role_key] > ORG_ROLE_RANK.get(grants.org_role, 0):
        raise PermissionDenied("cannot grant a role above your own", code="role.escalation")


async def create_invitation(
    session: AsyncSession, grants: Grants, org_id: uuid.UUID, *, email: str, role_key: str
) -> tuple[Invitation, str]:
    grants.require(P.ORG_MEMBER_MANAGE)
    _assert_can_grant(grants, role_key)
    existing_member = await session.execute(
        select(Membership.id).join(User, User.id == Membership.user_id).where(func.lower(User.email) == email.lower())
    )
    if existing_member.first() is not None:
        raise Conflict("user is already a member", code="membership.exists")
    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        id=new_id(),
        organization_id=org_id,
        email=email,
        role_id=SYSTEM_ROLE_IDS[role_key],
        token_hash=hash_token(token),
        expires_at=datetime.now(UTC) + INVITATION_TTL,
        invited_by=grants.user_id,
    )
    session.add(invitation)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise Conflict("an open invitation for this email exists", code="invitation.exists") from exc
    await audit.record(
        session, "invitation.created", "invitation", invitation.id, after={"email": email, "role": role_key}
    )
    return invitation, token


@dataclass(frozen=True, slots=True)
class InvitationRef:
    id: uuid.UUID
    organization_id: uuid.UUID
    email: str
    role_id: uuid.UUID


async def find_invitation(session: AsyncSession, token: str) -> InvitationRef:
    row = (await session.execute(text("SELECT * FROM app.find_invitation(:h)"), {"h": hash_token(token)})).first()
    if row is None:
        raise NotFound("invitation not found")
    inv = row._mapping
    if inv["accepted_at"] is not None or inv["revoked_at"] is not None:
        raise Conflict("invitation is no longer valid", code="invitation.used")
    if inv["expires_at"] < datetime.now(UTC):
        raise Conflict("invitation expired", code="invitation.expired")
    return InvitationRef(
        id=inv["id"], organization_id=inv["organization_id"], email=inv["email"], role_id=inv["role_id"]
    )


async def accept_invitation(session: AsyncSession, principal: Principal, invitation: InvitationRef) -> None:
    """Caller must have bound the invitation's organization as tenant context."""
    if not principal.email_verified or principal.email.lower() != invitation.email.lower():
        # The invitee must prove control of the invited address via the IdP.
        raise PermissionDenied(
            "invitation was issued to a different (or unverified) email", code="invitation.email_mismatch"
        )
    session.add(
        Membership(
            id=new_id(),
            organization_id=invitation.organization_id,
            user_id=principal.user_id,
            role_id=invitation.role_id,
        )
    )
    try:
        await session.flush()
    except IntegrityError as exc:
        raise Conflict("already a member", code="membership.exists") from exc
    inv = (await session.execute(select(Invitation).where(Invitation.id == invitation.id))).scalar_one()
    inv.accepted_at = datetime.now(UTC)
    inv.accepted_by = principal.user_id
    await audit.record(session, "invitation.accepted", "invitation", inv.id, after={"user_id": str(principal.user_id)})


async def _owner_count(session: AsyncSession) -> int:
    return int(
        (
            await session.execute(
                select(func.count())
                .select_from(Membership)
                .where(Membership.role_id == SYSTEM_ROLE_IDS["org_owner"], Membership.status == "active")
            )
        ).scalar_one()
    )


async def change_member_role(session: AsyncSession, grants: Grants, user_id: uuid.UUID, role_key: str) -> None:
    grants.require(P.ORG_MEMBER_MANAGE)
    _assert_can_grant(grants, role_key)
    m = (await session.execute(select(Membership).where(Membership.user_id == user_id))).scalar_one_or_none()
    if m is None:
        raise NotFound("member not found")
    current = (await session.execute(select(Role.key).where(Role.id == m.role_id))).scalar_one()
    _assert_can_grant(grants, current)  # cannot modify someone ranked above you
    if current == "org_owner" and role_key != "org_owner" and await _owner_count(session) <= 1:
        raise Conflict("the last owner cannot be demoted", code="membership.last_owner")
    m.role_id = SYSTEM_ROLE_IDS[role_key]
    await audit.record(
        session, "membership.role_changed", "membership", user_id, before={"role": current}, after={"role": role_key}
    )


async def remove_member(session: AsyncSession, grants: Grants, user_id: uuid.UUID) -> None:
    grants.require(P.ORG_MEMBER_MANAGE)
    m = (await session.execute(select(Membership).where(Membership.user_id == user_id))).scalar_one_or_none()
    if m is None:
        raise NotFound("member not found")
    current = (await session.execute(select(Role.key).where(Role.id == m.role_id))).scalar_one()
    _assert_can_grant(grants, current)
    if current == "org_owner" and await _owner_count(session) <= 1:
        raise Conflict("the last owner cannot be removed", code="membership.last_owner")
    await session.delete(m)  # cascades client memberships (composite FK)
    await audit.record(session, "membership.removed", "membership", user_id, before={"role": current})
