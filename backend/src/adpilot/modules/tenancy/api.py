from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from adpilot.api.deps import OrgScopeDep, PrincipalDep, UserScopeDep
from adpilot.core.db import get_database
from adpilot.core.ids import new_id
from adpilot.core.tenancy import Actor, TenantContext, bind_context
from adpilot.modules.access.catalog import P
from adpilot.modules.identity.service import get_user
from adpilot.modules.tenancy import service

router = APIRouter(prefix="/v1", tags=["organizations"])

OrgRole = Literal["org_owner", "org_admin", "org_member", "org_billing"]


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    locale: str
    timezone: str


class MyOrgOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    status: str
    role_key: str


class OrgCreate(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9](?:[a-z0-9-]{1,48}[a-z0-9])$")
    name: str = Field(min_length=1, max_length=200)
    default_timezone: str = "UTC"
    default_currency: str = Field(default="EUR", pattern=r"^[A-Z]{3}$")


class OrgOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    slug: str
    name: str
    status: str
    default_timezone: str
    default_currency: str
    data_region: str
    created_at: datetime


class OrgContextOut(OrgOut):
    my_role: str
    my_permissions: list[str]


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: str
    status: str
    joined_at: datetime


class InvitationCreate(BaseModel):
    email: EmailStr
    role: OrgRole = "org_member"


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    expires_at: datetime
    accept_url: str = Field(description="Shown once. M0 has no email delivery; share it out of band.")


class RoleChange(BaseModel):
    role: OrgRole


@router.get("/me", response_model=MeOut)
async def me(scope: UserScopeDep) -> MeOut:
    user = await get_user(scope.session, scope.principal.user_id)
    assert user is not None
    return MeOut(
        id=user.id, email=user.email, display_name=user.display_name, locale=user.locale, timezone=user.timezone
    )


@router.get("/me/organizations", response_model=list[MyOrgOut])
async def my_organizations(scope: UserScopeDep) -> list[MyOrgOut]:
    rows = await service.list_my_organizations(scope.session, scope.principal.user_id)
    return [MyOrgOut.model_validate(r) for r in rows]


@router.post("/organizations", response_model=OrgOut, status_code=status.HTTP_201_CREATED)
async def create_organization(body: OrgCreate, request: Request, principal: PrincipalDep) -> OrgOut:
    org_id = new_id()
    ctx = TenantContext(org_id, Actor.user(principal.user_id), request_id=request.state.request_id)
    with bind_context(ctx):
        async with get_database().transaction() as session:
            org = await service.create_organization(session, org_id, principal, **body.model_dump())
            await session.refresh(org)
            return OrgOut.model_validate(org)


@router.get("/organizations/{org_id}", response_model=OrgContextOut)
async def get_organization(scope: OrgScopeDep) -> OrgContextOut:
    org = await service.get_organization(scope.session)
    return OrgContextOut(
        **OrgOut.model_validate(org).model_dump(),
        my_role=scope.grants.org_role,
        my_permissions=scope.grants.effective(),
    )


@router.get("/organizations/{org_id}/members", response_model=list[MemberOut])
async def list_members(scope: OrgScopeDep) -> list[MemberOut]:
    scope.grants.require(P.ORG_MEMBER_READ)
    return [MemberOut.model_validate(m) for m in await service.list_members(scope.session)]


@router.post("/organizations/{org_id}/invitations", response_model=InvitationOut, status_code=201)
async def invite(body: InvitationCreate, scope: OrgScopeDep, request: Request) -> InvitationOut:
    invitation, token = await service.create_invitation(
        scope.session, scope.grants, scope.organization_id, email=body.email, role_key=body.role
    )
    base = request.app.state.settings.public_web_url.rstrip("/")
    return InvitationOut(
        id=invitation.id, email=invitation.email, expires_at=invitation.expires_at, accept_url=f"{base}/invite/{token}"
    )


@router.post("/invitations/{token}/accept", response_model=MyOrgOut)
async def accept_invitation(token: str, request: Request, principal: PrincipalDep) -> MyOrgOut:
    user_ctx = TenantContext(None, Actor.user(principal.user_id), request_id=request.state.request_id)
    with bind_context(user_ctx):
        async with get_database().transaction() as session:
            invitation = await service.find_invitation(session, token)
    org_ctx = TenantContext(
        invitation.organization_id, Actor.user(principal.user_id), request_id=request.state.request_id
    )
    with bind_context(org_ctx):
        async with get_database().transaction() as session:
            await service.accept_invitation(session, principal, invitation)
            org = await service.get_organization(session)
            grants = await service.load_grants(session, principal.user_id)
            assert grants is not None
            return MyOrgOut(id=org.id, slug=org.slug, name=org.name, status=org.status, role_key=grants.org_role)


@router.patch("/organizations/{org_id}/members/{user_id}", status_code=204)
async def change_role(user_id: uuid.UUID, body: RoleChange, scope: OrgScopeDep) -> None:
    await service.change_member_role(scope.session, scope.grants, user_id, body.role)


@router.delete("/organizations/{org_id}/members/{user_id}", status_code=204)
async def remove_member(user_id: uuid.UUID, scope: OrgScopeDep) -> None:
    await service.remove_member(scope.session, scope.grants, user_id)
