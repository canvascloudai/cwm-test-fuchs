from __future__ import annotations

from adpilot.modules.access.catalog import SYSTEM_ROLE_IDS, SYSTEM_ROLES, P


def test_seeded_roles_match_code_catalogue(superuser_conn) -> None:  # type: ignore[no-untyped-def]
    rows = superuser_conn.execute(
        """SELECT r.id, r.key, r.scope, array_agg(p.permission ORDER BY p.permission)
           FROM app.roles r JOIN app.role_permissions p ON p.role_id = r.id
           WHERE r.is_system GROUP BY r.id, r.key, r.scope"""
    ).fetchall()
    db = {key: (rid, scope, set(perms)) for rid, key, scope, perms in rows}
    code = {
        key: (SYSTEM_ROLE_IDS[key], scope.value, {p.value for p in perms})
        for key, (scope, perms) in SYSTEM_ROLES.items()
    }
    assert db == code


def test_every_seeded_permission_exists_in_code(superuser_conn) -> None:  # type: ignore[no-untyped-def]
    perms = {r[0] for r in superuser_conn.execute("SELECT DISTINCT permission FROM app.role_permissions")}
    assert perms <= {p.value for p in P}
