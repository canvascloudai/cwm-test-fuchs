from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from adpilot.api.deps import OrgScopeDep
from adpilot.modules.access.catalog import P
from adpilot.modules.audit import service

router = APIRouter(prefix="/v1/organizations/{org_id}/audit-logs", tags=["audit"])


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    seq: int
    occurred_at: datetime
    actor_type: str
    actor_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: uuid.UUID | None
    client_id: uuid.UUID | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class ChainStatus(BaseModel):
    valid: bool


@router.get("", response_model=list[AuditOut])
async def list_audit(
    scope: OrgScopeDep,
    resource_type: str | None = None,
    resource_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
) -> list[AuditOut]:
    scope.grants.require(P.AUDIT_READ)
    rows = await service.list_entries(scope.session, resource_type=resource_type, resource_id=resource_id, limit=limit)
    return [AuditOut.model_validate(r) for r in rows]


@router.get("/verify", response_model=ChainStatus)
async def verify(scope: OrgScopeDep) -> ChainStatus:
    scope.grants.require(P.AUDIT_READ)
    return ChainStatus(valid=await service.verify_chain(scope.session))
