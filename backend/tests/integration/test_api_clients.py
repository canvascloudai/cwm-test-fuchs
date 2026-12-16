from __future__ import annotations

from tests.integration.conftest import add_member, create_client


async def test_client_crud_with_etag(client, new_org) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    c = await create_client(client, org, monthly_spend_cap_micros=1_500_000_000)
    assert c["monthly_spend_cap_micros"] == "1500000000"  # money as string
    base = f"/v1/organizations/{org.id}/clients/{c['id']}"
    r = await client.patch(base, json={"name": "Renamed"}, headers=org.owner.headers)
    assert r.status_code == 412  # If-Match required
    r = await client.patch(base, json={"name": "Renamed"}, headers={**org.owner.headers, "If-Match": '"1"'})
    assert r.status_code == 200 and r.json()["row_version"] == 2 and r.headers["etag"] == '"2"'
    r = await client.patch(base, json={"name": "Stale"}, headers={**org.owner.headers, "If-Match": '"1"'})
    assert r.status_code == 412
    assert (await client.delete(base, headers=org.owner.headers)).status_code == 204
    assert (await client.get(base, headers=org.owner.headers)).status_code == 404


async def test_org_member_sees_only_assigned_clients(client, new_org, make_user) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    c1, c2 = await create_client(client, org), await create_client(client, org)
    member = make_user()
    member_id = await add_member(client, org, member)
    listing = await client.get(f"/v1/organizations/{org.id}/clients", headers=member.headers)
    assert listing.json() == []
    r = await client.put(
        f"/v1/organizations/{org.id}/clients/{c1['id']}/members",
        json={"user_id": member_id, "role": "client_editor"},
        headers=org.owner.headers,
    )
    assert r.status_code == 204
    listing = await client.get(f"/v1/organizations/{org.id}/clients", headers=member.headers)
    assert [x["id"] for x in listing.json()] == [c1["id"]]
    assert (
        await client.get(f"/v1/organizations/{org.id}/clients/{c2['id']}", headers=member.headers)
    ).status_code == 404
    # editor cannot archive or manage access
    assert (
        await client.delete(f"/v1/organizations/{org.id}/clients/{c1['id']}", headers=member.headers)
    ).status_code == 403
    r = await client.put(
        f"/v1/organizations/{org.id}/clients/{c1['id']}/members",
        json={"user_id": member_id, "role": "client_manager"},
        headers=member.headers,
    )
    assert r.status_code == 403
    # member cannot create clients
    r = await client.post(
        f"/v1/organizations/{org.id}/clients", json={"name": "x", "currency": "EUR"}, headers=member.headers
    )
    assert r.status_code == 403


async def test_client_access_requires_org_membership(client, new_org, make_user) -> None:  # type: ignore[no-untyped-def]
    org_a, org_b = await new_org(), await new_org()
    c = await create_client(client, org_a)
    outsider = make_user()
    outsider_id = await add_member(client, org_b, outsider)
    r = await client.put(
        f"/v1/organizations/{org_a.id}/clients/{c['id']}/members",
        json={"user_id": outsider_id, "role": "client_viewer"},
        headers=org_a.owner.headers,
    )
    assert r.status_code == 422 and r.json()["code"] == "client_access.not_org_member"


async def test_validation_errors_are_problem_json(client, new_org) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    r = await client.post(
        f"/v1/organizations/{org.id}/clients", json={"name": "", "currency": "eur"}, headers=org.owner.headers
    )
    assert r.status_code == 422
    fields = {e["field"] for e in r.json()["errors"]}
    assert {"name", "currency"} <= fields
