"""Schema invariants that every migration must keep (MULTI_TENANCY.md §7, TESTING_STRATEGY.md §4.1)."""

from __future__ import annotations

EXEMPT_NO_ORG = {"users", "user_identities", "processed_events", "role_permissions", "organizations", "roles"}


def _tenant_tables(conn) -> list[str]:  # type: ignore[no-untyped-def]
    return [
        r[0]
        for r in conn.execute(
            """SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
           JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'organization_id' AND NOT a.attisdropped
           WHERE n.nspname = 'app' AND c.relkind IN ('r', 'p') AND NOT c.relispartition"""
        ).fetchall()
    ]


def test_every_tenant_table_has_forced_rls_and_policy(superuser_conn) -> None:  # type: ignore[no-untyped-def]
    tables = _tenant_tables(superuser_conn)
    assert len(tables) >= 9
    for table in tables:
        rls, forced = superuser_conn.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = %s::regclass", (f"app.{table}",)
        ).fetchone()
        assert rls and forced, f"{table}: RLS must be enabled and forced"
        policies = superuser_conn.execute(
            "SELECT count(*) FROM pg_policies WHERE schemaname = 'app' AND tablename = %s", (table,)
        ).fetchone()[0]
        assert policies >= 1, f"{table}: no RLS policy"


def test_no_adpilot_role_has_bypassrls_or_superuser(superuser_conn) -> None:  # type: ignore[no-untyped-def]
    """Amazon RDS cannot grant BYPASSRLS; the design must not depend on it anywhere."""
    rows = superuser_conn.execute(
        "SELECT rolname FROM pg_roles WHERE rolname IN ('adpilot_migrator', 'adpilot_app', 'adpilot_platform_ops') "
        "AND (rolsuper OR rolbypassrls)"
    ).fetchall()
    assert rows == []


def test_every_rls_table_has_platform_ops_policy(superuser_conn) -> None:  # type: ignore[no-untyped-def]
    rows = superuser_conn.execute(
        """SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
           WHERE n.nspname = 'app' AND c.relkind IN ('r','p') AND c.relrowsecurity AND NOT c.relispartition
             AND NOT EXISTS (SELECT 1 FROM pg_policies p WHERE p.schemaname = 'app' AND p.tablename = c.relname
                             AND p.policyname = 'platform_ops_all' AND p.roles = '{adpilot_platform_ops}')"""
    ).fetchall()
    assert rows == [], f"tables missing platform_ops_all: {rows}"


def test_all_app_tables_have_rls(superuser_conn) -> None:  # type: ignore[no-untyped-def]
    rows = superuser_conn.execute(
        """SELECT c.relname, c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
           WHERE n.nspname = 'app' AND c.relkind IN ('r','p') AND NOT c.relispartition"""
    ).fetchall()
    missing = {name for name, rls in rows if not rls} - {"processed_events"}
    assert not missing, f"tables without RLS: {missing}"


def test_foreign_keys_between_tenant_tables_are_composite(superuser_conn) -> None:  # type: ignore[no-untyped-def]
    tenant = set(_tenant_tables(superuser_conn))
    rows = superuser_conn.execute(
        """SELECT con.conname, src.relname, dst.relname,
                  ARRAY(SELECT attname FROM pg_attribute WHERE attrelid = con.conrelid AND attnum = ANY(con.conkey))
           FROM pg_constraint con
           JOIN pg_class src ON src.oid = con.conrelid
           JOIN pg_class dst ON dst.oid = con.confrelid
           JOIN pg_namespace n ON n.oid = src.relnamespace
           WHERE con.contype = 'f' AND n.nspname = 'app' AND NOT src.relispartition"""
    ).fetchall()
    triggers = {r[0] for r in conn_triggers(superuser_conn)}
    offenders = []
    for name, src, dst, cols in rows:
        if src in tenant and dst in tenant and dst != "organizations" and "organization_id" not in cols:
            # role_id FKs may point at system roles (org NULL); a trigger enforces same-org instead.
            if dst == "roles" and f"trg_{src}_role_in_org" in triggers:
                continue
            offenders.append(f"{src}.{name} -> {dst}")
    assert not offenders, f"non-composite tenant FKs: {offenders}"


def test_app_role_cannot_bypass_rls_or_rewrite_audit(superuser_conn) -> None:  # type: ignore[no-untyped-def]
    bypass, superuser = superuser_conn.execute(
        "SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = 'adpilot_app'"
    ).fetchone()
    assert not bypass and not superuser
    for privilege in ("UPDATE", "DELETE", "TRUNCATE"):
        allowed = superuser_conn.execute(
            "SELECT has_table_privilege('adpilot_app', 'app.audit_logs', %s)", (privilege,)
        ).fetchone()[0]
        assert not allowed, f"adpilot_app must not have {privilege} on audit_logs"
    owns = superuser_conn.execute(
        "SELECT count(*) FROM pg_class c JOIN pg_roles r ON r.oid = c.relowner WHERE r.rolname = 'adpilot_app'"
    ).fetchone()[0]
    assert owns == 0, "the runtime role must not own objects (owners can disable RLS)"


def conn_triggers(conn):  # type: ignore[no-untyped-def]
    return conn.execute("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal").fetchall()
