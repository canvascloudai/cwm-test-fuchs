"""SQL-level isolation as the runtime role (TESTING_STRATEGY.md §4.4)."""

from __future__ import annotations

import os

import psycopg
import pytest

from tests.integration.conftest import create_client


def _app_conn(database: str) -> psycopg.Connection:  # type: ignore[type-arg]
    host, port = os.environ["ADP_TEST_PG_HOST"], os.environ["ADP_TEST_PG_PORT"]
    return psycopg.connect(f"postgresql://adpilot_app:app@{host}:{port}/{database}")


async def test_rls_scopes_rows_to_current_org(client, new_org, database) -> None:  # type: ignore[no-untyped-def]
    org_a, org_b = await new_org(), await new_org()
    await create_client(client, org_a)
    await create_client(client, org_b)
    with _app_conn(database) as conn:
        conn.execute("SELECT set_config('app.org_id', %s, true)", (org_a.id,))
        orgs = {str(r[0]) for r in conn.execute("SELECT organization_id FROM app.clients")}
        assert orgs == {org_a.id}
        assert conn.execute("SELECT count(*) FROM app.organizations").fetchone()[0] == 1
        audit_orgs = {str(r[0]) for r in conn.execute("SELECT DISTINCT organization_id FROM app.audit_logs")}
        assert audit_orgs == {org_a.id}


async def test_no_context_means_no_rows(client, new_org, database) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    await create_client(client, org)
    with _app_conn(database) as conn:
        for table in ("organizations", "clients", "memberships", "audit_logs", "workflow_runs", "users"):
            assert conn.execute(f"SELECT count(*) FROM app.{table}").fetchone()[0] == 0, table


async def test_cannot_insert_into_another_org(client, new_org, database) -> None:  # type: ignore[no-untyped-def]
    org_a, org_b = await new_org(), await new_org()
    with _app_conn(database) as conn:
        conn.execute("SELECT set_config('app.org_id', %s, true)", (org_a.id,))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "INSERT INTO app.clients (id, organization_id, name, currency) VALUES (gen_random_uuid(), %s, 'x', 'EUR')",
                (org_b.id,),
            )


async def test_cannot_link_child_to_parent_of_other_org(client, new_org, database, superuser_conn) -> None:  # type: ignore[no-untyped-def]
    """Even with RLS bypassed, composite FKs prevent cross-tenant references."""
    org_a, org_b = await new_org(), await new_org()
    client_b = await create_client(client, org_b)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        superuser_conn.execute(
            """INSERT INTO app.workflow_runs (id, organization_id, client_id, definition_key, definition_version,
                                              idempotency_key) VALUES (gen_random_uuid(), %s, %s, 'x', 1, 'k')""",
            (org_a.id, client_b["id"]),
        )


async def test_audit_log_is_append_only_for_app(client, new_org, database) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    with _app_conn(database) as conn:
        conn.execute("SELECT set_config('app.org_id', %s, true)", (org.id,))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("UPDATE app.audit_logs SET action = 'tampered'")


async def test_audit_chain_detects_tampering(client, new_org, superuser_conn) -> None:  # type: ignore[no-untyped-def]
    org = await new_org()
    await create_client(client, org)
    url = f"/v1/organizations/{org.id}/audit-logs/verify"
    assert (await client.get(url, headers=org.owner.headers)).json() == {"valid": True}
    superuser_conn.execute(
        "UPDATE app.audit_logs SET action = 'client.deleted' WHERE organization_id = %s AND action = 'client.created'",
        (org.id,),
    )
    assert (await client.get(url, headers=org.owner.headers)).json() == {"valid": False}


def test_definer_functions_do_not_leak_other_users_orgs(database, superuser_conn) -> None:  # type: ignore[no-untyped-def]
    member = superuser_conn.execute("SELECT user_id FROM app.memberships LIMIT 1").fetchone()
    if member is None:
        pytest.skip("no memberships yet")
    with _app_conn(database) as conn:
        # caller identity not set → nothing
        assert conn.execute("SELECT count(*) FROM app.orgs_for_user(%s)", (member[0],)).fetchone()[0] == 0
        conn.execute("SELECT set_config('app.user_id', gen_random_uuid()::text, true)")
        assert conn.execute("SELECT count(*) FROM app.orgs_for_user(%s)", (member[0],)).fetchone()[0] == 0


async def test_membership_cannot_use_another_orgs_custom_role(client, new_org, superuser_conn) -> None:  # type: ignore[no-untyped-def]
    org_a, org_b = await new_org(), await new_org()
    role_b = superuser_conn.execute(
        "INSERT INTO app.roles (id, organization_id, key, name, scope) VALUES (gen_random_uuid(), %s, 'custom', 'C', 'org') "
        "RETURNING id",
        (org_b.id,),
    ).fetchone()[0]
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        superuser_conn.execute("UPDATE app.memberships SET role_id = %s WHERE organization_id = %s", (role_b, org_a.id))
