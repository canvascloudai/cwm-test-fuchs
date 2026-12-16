from __future__ import annotations

import uuid

import pytest

from adpilot.core.errors import NotFound, PermissionDenied
from adpilot.modules.access.catalog import ORG_ONLY, SYSTEM_ROLES, P, Scope
from adpilot.modules.access.service import Grants


def test_client_roles_never_contain_org_permissions() -> None:
    for key, (scope, perms) in SYSTEM_ROLES.items():
        if scope == Scope.CLIENT:
            assert not perms & ORG_ONLY, key


def test_owner_has_everything_and_admin_cannot_delete_org() -> None:
    assert SYSTEM_ROLES["org_owner"][1] == frozenset(P)
    assert P.ORG_DELETE not in SYSTEM_ROLES["org_admin"][1]


def test_editor_cannot_approve_or_publish() -> None:
    perms = SYSTEM_ROLES["client_editor"][1]
    assert P.CAMPAIGN_APPROVE not in perms and P.CAMPAIGN_PUBLISH not in perms


def test_grants_client_scoping() -> None:
    c1, c2 = uuid.uuid4(), uuid.uuid4()
    g = Grants(
        uuid.uuid4(), "org_member", frozenset({"org.member.read"}), {c1: frozenset({"client.read", "campaign.read"})}
    )
    assert g.can(P.CLIENT_READ, c1) and not g.can(P.CLIENT_READ, c2) and not g.can(P.CLIENT_READ)
    assert g.clients_with(P.CLIENT_READ) == {c1}
    with pytest.raises(NotFound):
        g.require(P.CLIENT_READ, c2, hide=True)
    with pytest.raises(PermissionDenied):
        g.require(P.CAMPAIGN_PUBLISH, c1)
