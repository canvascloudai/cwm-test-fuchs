from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_serializer

from adpilot.api.deps import OrgScopeDep
from adpilot.core.errors import PreconditionFailed
from adpilot.modules.clients import service
from adpilot.modules.clients.models import Client

router = APIRouter(prefix="/v1/organizations/{org_id}/clients", tags=["clients"])

ClientRole = Literal["client_manager", "client_editor", "client_viewer", "client_approver"]
Micros = Annotated[int, Field(ge=0, le=9_000_000_000_000_000_000)]


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    legal_name: str | None = None
    website_url: HttpUrl | None = None
    industry: str | None = None
    markets: list[Annotated[str, Field(pattern=r"^[A-Z]{2}$")]] = []
    languages: list[Annotated[str, Field(pattern=r"^[a-z]{2}(-[A-Z]{2})?$")]] = []
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    timezone: str = "UTC"
    monthly_spend_cap_micros: Micros | None = None
    total_spend_cap_micros: Micros | None = None


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    legal_name: str | None = None
    website_url: HttpUrl | None = None
    industry: str | None = None
    markets: list[Annotated[str, Field(pattern=r"^[A-Z]{2}$")]] | None = None
    languages: list[str] | None = None
    timezone: str | None = None
    status: Literal["active", "paused"] | None = None
    monthly_spend_cap_micros: Micros | None = None
    total_spend_cap_micros: Micros | None = None


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    legal_name: str | None
    website_url: str | None
    industry: str | None
    markets: list[str]
    languages: list[str]
    currency: str
    timezone: str
    status: str
    monthly_spend_cap_micros: int | None
    total_spend_cap_micros: int | None
    row_version: int
    created_at: datetime

    # Money is serialised as a string (API_DESIGN.md §2): JS numbers lose precision above 2^53.
    @field_serializer("monthly_spend_cap_micros", "total_spend_cap_micros")
    def _money(self, v: int | None) -> str | None:
        return None if v is None else str(v)


class ClientMemberIn(BaseModel):
    user_id: uuid.UUID
    role: ClientRole


class ClientMemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    role: str


def _etag(c: Client) -> str:
    return f'"{c.row_version}"'


def _parse_if_match(value: str | None) -> int:
    if not value:
        raise PreconditionFailed("If-Match header is required", code="precondition.if_match_required")
    try:
        return int(value.strip().strip("W/").strip('"'))
    except ValueError as exc:
        raise PreconditionFailed("malformed If-Match header") from exc


def _dump(model: BaseModel, *, exclude_unset: bool = False) -> dict[str, object]:
    data = model.model_dump(exclude_unset=exclude_unset)
    if data.get("website_url") is not None:
        data["website_url"] = str(data["website_url"])
    return data


@router.get("", response_model=list[ClientOut])
async def list_clients(scope: OrgScopeDep) -> list[ClientOut]:
    return [ClientOut.model_validate(c) for c in await service.list_clients(scope.session, scope.grants)]


@router.post("", response_model=ClientOut, status_code=201)
async def create_client(body: ClientCreate, scope: OrgScopeDep, response: Response) -> ClientOut:
    client = await service.create_client(scope.session, scope.grants, scope.organization_id, _dump(body))
    response.headers["ETag"] = _etag(client)
    return ClientOut.model_validate(client)


@router.get("/{client_id}", response_model=ClientOut)
async def get_client(client_id: uuid.UUID, scope: OrgScopeDep, response: Response) -> ClientOut:
    client = await service.get_client(scope.session, scope.grants, client_id)
    response.headers["ETag"] = _etag(client)
    return ClientOut.model_validate(client)


@router.patch("/{client_id}", response_model=ClientOut)
async def update_client(
    client_id: uuid.UUID,
    body: ClientUpdate,
    scope: OrgScopeDep,
    response: Response,
    if_match: Annotated[str | None, Header()] = None,
) -> ClientOut:
    client = await service.update_client(
        scope.session, scope.grants, client_id, _parse_if_match(if_match), _dump(body, exclude_unset=True)
    )
    response.headers["ETag"] = _etag(client)
    return ClientOut.model_validate(client)


@router.delete("/{client_id}", status_code=204)
async def archive_client(client_id: uuid.UUID, scope: OrgScopeDep) -> None:
    await service.archive_client(scope.session, scope.grants, client_id)


@router.get("/{client_id}/members", response_model=list[ClientMemberOut])
async def list_members(client_id: uuid.UUID, scope: OrgScopeDep) -> list[ClientMemberOut]:
    return [
        ClientMemberOut.model_validate(m)
        for m in await service.list_client_members(scope.session, scope.grants, client_id)
    ]


@router.put("/{client_id}/members", status_code=204)
async def grant_access(client_id: uuid.UUID, body: ClientMemberIn, scope: OrgScopeDep) -> None:
    await service.grant_client_access(
        scope.session, scope.grants, scope.organization_id, client_id, body.user_id, body.role
    )


@router.delete("/{client_id}/members/{user_id}", status_code=204)
async def revoke_access(client_id: uuid.UUID, user_id: uuid.UUID, scope: OrgScopeDep) -> None:
    await service.revoke_client_access(scope.session, scope.grants, client_id, user_id)
