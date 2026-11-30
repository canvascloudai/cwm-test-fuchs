from __future__ import annotations

import httpx

from tests.integration.conftest import add_member


async def test_create_org_and_me(client: httpx.AsyncClient, new_org, make_user) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    r = await client.get("/v1/me/organizations", headers=org.owner.headers)
    assert r.status_code == 200
    assert [o["id"] for o in r.json()] == [org.id]
    assert r.json()[0]["role_key"] == "org_owner"
    r = await client.get(f"/v1/organizations/{org.id}", headers=org.owner.headers)
    assert r.status_code == 200
    assert r.json()["my_role"] == "org_owner"
    assert "org.delete" in r.json()["my_permissions"]


async def test_unauthenticated_and_bad_tokens(client: httpx.AsyncClient, make_user) -> None:  # type: ignore[no-untyped-def]
    assert (await client.get("/v1/me")).status_code == 401
    assert (await client.get("/v1/me", headers={"Authorization": "Bearer x.y.z"})).status_code == 401
    wrong_aud = make_user(aud="someone-else")
    assert (await client.get("/v1/me", headers=wrong_aud.headers)).status_code == 401
    expired = make_user(exp=1)
    assert (await client.get("/v1/me", headers=expired.headers)).status_code == 401


async def test_non_member_gets_404(client: httpx.AsyncClient, new_org, make_user) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    outsider = make_user()
    r = await client.get(f"/v1/organizations/{org.id}", headers=outsider.headers)
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")


async def test_invitation_flow_and_roles(client: httpx.AsyncClient, new_org, make_user) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    member = make_user()
    member_id = await add_member(client, org, member, "org_member")
    r = await client.get(f"/v1/organizations/{org.id}/members", headers=member.headers)
    assert r.status_code == 200 and len(r.json()) == 2
    # members cannot invite
    r = await client.post(
        f"/v1/organizations/{org.id}/invitations", json={"email": "x@example.com"}, headers=member.headers
    )
    assert r.status_code == 403
    # admin cannot grant owner (escalation guard)
    admin = make_user()
    await add_member(client, org, admin, "org_admin")
    r = await client.patch(
        f"/v1/organizations/{org.id}/members/{member_id}", json={"role": "org_owner"}, headers=admin.headers
    )
    assert r.status_code == 403 and r.json()["code"] == "role.escalation"
    # last owner cannot be removed
    me = (await client.get("/v1/me", headers=org.owner.headers)).json()
    r = await client.delete(f"/v1/organizations/{org.id}/members/{me['id']}", headers=org.owner.headers)
    assert r.status_code == 409 and r.json()["code"] == "membership.last_owner"


async def test_invitation_requires_matching_verified_email(client: httpx.AsyncClient, new_org, make_user) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    r = await client.post(
        f"/v1/organizations/{org.id}/invitations", json={"email": "invitee@example.com"}, headers=org.owner.headers
    )
    token = r.json()["accept_url"].rsplit("/", 1)[-1]
    thief = make_user()
    r = await client.post(f"/v1/invitations/{token}/accept", headers=thief.headers)
    assert r.status_code == 403 and r.json()["code"] == "invitation.email_mismatch"
    unverified = make_user("invitee", email_verified=False)
    r = await client.post(f"/v1/invitations/{token}/accept", headers=unverified.headers)
    assert r.status_code == 403


async def test_first_login_concurrent_requests_create_one_user(
    client: httpx.AsyncClient, make_user, superuser_conn
) -> None:  # type: ignore[no-untyped-def]
    """A new user's first page load fires parallel API calls; identity resolution must not race."""
    import asyncio

    user = make_user()
    responses = await asyncio.gather(*(client.get("/v1/me", headers=user.headers) for _ in range(8)))
    assert [r.status_code for r in responses] == [200] * 8
    assert len({r.json()["id"] for r in responses}) == 1
    count = superuser_conn.execute(
        "SELECT count(*) FROM app.user_identities WHERE subject = %s", (user.sub,)
    ).fetchone()[0]
    assert count == 1
