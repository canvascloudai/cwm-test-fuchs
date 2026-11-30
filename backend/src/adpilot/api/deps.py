"""Request dependencies: authentication, tenant scope, transactions.

Org-scoped endpoints depend on `OrgScopeDep`, which:
  1. verifies the bearer token and resolves the user,
  2. binds TenantContext(org_id from the path, user actor),
  3. opens ONE transaction (RLS settings applied on begin),
  4. loads the caller's grants — no active membership ⇒ 404 (no existence leak),
  5. commits when the endpoint returns, *before* the response is sent
     (`scope="function"`), so clients never observe uncommitted state.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from adpilot.core.db import get_database
from adpilot.core.errors import NotFound, Unauthenticated
from adpilot.core.security.jwt import JwtVerifier
from adpilot.core.tenancy import Actor, TenantContext, bind_context
from adpilot.modules.access.service import Grants
from adpilot.modules.identity.service import Principal, resolve_principal
from adpilot.modules.tenancy.service import load_grants


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Unauthenticated("missing bearer token")
    return token.strip()


async def get_principal(request: Request) -> Principal:
    verifier: JwtVerifier = request.app.state.jwt_verifier
    claims = await verifier.verify(_bearer(request))
    # Resolve with no organization bound: tenant rows are invisible (fail closed).
    with bind_context(TenantContext(None, Actor.system(), request_id=request.state.request_id)):
        async with get_database().transaction() as session:
            return await resolve_principal(session, claims)


PrincipalDep = Annotated[Principal, Depends(get_principal)]


@dataclass(frozen=True, slots=True)
class UserScope:
    principal: Principal
    session: AsyncSession


async def user_scope(request: Request, principal: PrincipalDep) -> AsyncIterator[UserScope]:
    """Authenticated user, no organization selected (e.g. /v1/me)."""
    ctx = TenantContext(None, Actor.user(principal.user_id), request_id=request.state.request_id)
    with bind_context(ctx):
        async with get_database().transaction() as session:
            yield UserScope(principal, session)


UserScopeDep = Annotated[UserScope, Depends(user_scope, scope="function")]


@dataclass(frozen=True, slots=True)
class OrgScope:
    organization_id: uuid.UUID
    principal: Principal
    grants: Grants
    session: AsyncSession


async def org_scope(org_id: uuid.UUID, request: Request, principal: PrincipalDep) -> AsyncIterator[OrgScope]:
    ctx = TenantContext(org_id, Actor.user(principal.user_id), request_id=request.state.request_id)
    with bind_context(ctx):
        async with get_database().transaction() as session:
            grants = await load_grants(session, principal.user_id)
            if grants is None:
                raise NotFound("organization not found")
            yield OrgScope(org_id, principal, grants, session)


OrgScopeDep = Annotated[OrgScope, Depends(org_scope, scope="function")]
