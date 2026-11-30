"""identity: map IdP identities to ADPILOT users (BACKEND_ARCHITECTURE.md §4)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from adpilot.core.errors import Unauthenticated
from adpilot.core.ids import new_id
from adpilot.core.security.jwt import TokenClaims
from adpilot.modules.identity.models import User


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: uuid.UUID
    email: str
    email_verified: bool
    display_name: str


async def resolve_principal(session: AsyncSession, claims: TokenClaims) -> Principal:
    """Upsert the user for (issuer, subject). Org/role claims from the IdP are
    ignored on purpose: memberships live in ADPILOT."""
    if not claims.email:
        raise Unauthenticated("token has no email claim")
    user_id = (
        await session.execute(
            text("SELECT app.resolve_user(:uid, :iid, :iss, :sub, :email, :verified, :name)"),
            {
                "uid": new_id(),
                "iid": new_id(),
                "iss": claims.issuer,
                "sub": claims.subject,
                "email": claims.email,
                "verified": claims.email_verified,
                "name": claims.name or "",
            },
        )
    ).scalar_one()
    if user_id is None:
        raise Unauthenticated("user is deactivated")
    return Principal(
        user_id=user_id, email=claims.email, email_verified=claims.email_verified, display_name=claims.name or ""
    )


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
