"""Cross-tenant sweep over EVERY org-scoped endpoint in the OpenAPI document
(TESTING_STRATEGY.md §4.2). New endpoints are covered automatically; an unknown
path parameter fails the test so the sweep is extended deliberately."""

from __future__ import annotations

import re
import uuid
from typing import Any

from tests.integration.conftest import add_member, create_client

BODIES: dict[tuple[str, str], dict[str, Any]] = {
    ("POST", "/v1/organizations/{org_id}/invitations"): {"email": "sweep@example.com", "role": "org_member"},
    ("PATCH", "/v1/organizations/{org_id}/members/{user_id}"): {"role": "org_admin"},
    ("POST", "/v1/organizations/{org_id}/clients"): {"name": "x", "currency": "EUR"},
    ("PATCH", "/v1/organizations/{org_id}/clients/{client_id}"): {"name": "pwned"},
    ("PUT", "/v1/organizations/{org_id}/clients/{client_id}/members"): {"role": "client_manager"},
    ("POST", "/v1/organizations/{org_id}/clients/{client_id}/workflow-runs"): {"definition_key": "demo_client_brief"},
    ("POST", "/v1/organizations/{org_id}/workflow-runs/{run_id}/signal"): {"step_key": "await_ack"},
}


async def _world(client, new_org, make_user, run_worker) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    worlds = {}
    for name in ("a", "b"):
        org = await new_org()
        c = await create_client(client, org)
        member = make_user()
        member_id = await add_member(client, org, member)
        r = await client.post(
            f"/v1/organizations/{org.id}/clients/{c['id']}/workflow-runs",
            json={"definition_key": "demo_client_brief"},
            headers={**org.owner.headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        worlds[name] = {
            "org": org,
            "client_id": c["id"],
            "user_id": member_id,
            "run_id": r.json()["workflow_run_id"],
            "step_key": "await_ack",
        }
    await run_worker()
    return worlds


def _fill(path: str, ids: dict[str, Any], org_id: str) -> str:
    def sub(m: re.Match[str]) -> str:
        key = m.group(1)
        if key == "org_id":
            return org_id
        if key not in ids:
            raise AssertionError(f"sweep does not know path parameter {{{key}}} in {path}; extend the test")
        return str(ids[key])

    return re.sub(r"\{(\w+)\}", sub, path)


async def test_no_endpoint_leaks_or_mutates_other_tenant(
    client, new_org, make_user, run_worker, superuser_conn
) -> None:  # type: ignore[no-untyped-def]
    w = await _world(client, new_org, make_user, run_worker)
    a, b = w["a"], w["b"]
    before_b = superuser_conn.execute(
        "SELECT name, row_version FROM app.clients WHERE id = %s", (b["client_id"],)
    ).fetchone()
    spec = (await client.get("/openapi.json")).json()
    checked = 0
    for path, operations in spec["paths"].items():
        if "{org_id}" not in path:
            continue
        for method in operations:
            method = method.upper()
            body = BODIES.get((method, path))
            if body is not None and "user_id" in body:
                body = {**body}
            if (method, path) == ("PUT", "/v1/organizations/{org_id}/clients/{client_id}/members"):
                body = {"user_id": b["user_id"], "role": "client_manager"}
            headers = {**a["org"].owner.headers, "Idempotency-Key": uuid.uuid4().hex, "If-Match": '"1"'}
            # 1) attacker addresses the victim organization directly
            url = _fill(path, {k: v for k, v in b.items() if k != "org"}, b["org"].id)
            r = await client.request(method, url, json=body, headers=headers)
            assert r.status_code == 404, f"{method} {path} (victim org) → {r.status_code} {r.text[:200]}"
            # 2) attacker uses their own organization but the victim's resource ids
            if re.search(r"\{(?!org_id)\w+\}", path):
                url = _fill(path, {k: v for k, v in b.items() if k != "org"}, a["org"].id)
                r = await client.request(method, url, json=body, headers=headers)
                assert r.status_code in (403, 404, 409, 422), (
                    f"{method} {path} (foreign ids) → {r.status_code} {r.text[:200]}"
                )
                payload = r.json()
                payload.pop("instance", None)  # echoes the request path, not data
                leaked = str(payload)
                assert b["client_id"] not in leaked and b["run_id"] not in leaked, f"{method} {path} leaked ids"
            checked += 1
    assert checked >= 18, checked
    after_b = superuser_conn.execute(
        "SELECT name, row_version FROM app.clients WHERE id = %s", (b["client_id"],)
    ).fetchone()
    assert before_b == after_b
    b_members = superuser_conn.execute(
        "SELECT count(*) FROM app.memberships WHERE organization_id = %s", (b["org"].id,)
    ).fetchone()[0]
    assert b_members == 2
    b_run = superuser_conn.execute("SELECT status FROM app.workflow_runs WHERE id = %s", (b["run_id"],)).fetchone()[0]
    assert b_run == "waiting"
