from __future__ import annotations

import os
import subprocess
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import jwt
import psycopg
import pytest
from asgi_lifespan import LifespanManager
from cryptography.hazmat.primitives.asymmetric import rsa

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
ISSUER = os.environ["ADP_OIDC_ISSUER"]
AUDIENCE = os.environ["ADP_OIDC_AUDIENCE"]


def _admin_url(db: str = "postgres") -> str:
    return os.environ["ADP_TEST_ADMIN_URL"].rsplit("/", 1)[0] + f"/{db}"


@pytest.fixture(scope="session")
def database() -> str:
    """Create a fresh, migrated test database."""
    db = os.environ["ADP_TEST_DB_NAME"]
    url = os.environ["ADP_TEST_ADMIN_URL"]
    try:
        psycopg.connect(url, connect_timeout=3).close()
    except psycopg.OperationalError:
        if os.environ.get("ADP_TEST_REQUIRE_DB") == "1":  # CI: a missing DB must fail, never skip
            pytest.fail("PostgreSQL not available but ADP_TEST_REQUIRE_DB=1")
        pytest.skip("PostgreSQL not available (set ADP_TEST_ADMIN_URL)")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
            (db,),
        )
        conn.execute(f'DROP DATABASE IF EXISTS "{db}"')
    # Run the bootstrap as a NON-superuser admin with only CREATEROLE/CREATEDB — the
    # privileges of the Amazon RDS master user — so every test run proves RDS compatibility.
    with psycopg.connect(url, autocommit=True) as conn:
        if conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'adpilot_bootstrap_admin'").fetchone() is None:
            conn.execute("CREATE ROLE adpilot_bootstrap_admin LOGIN CREATEROLE CREATEDB PASSWORD 'bootstrap'")
        for role in ("adpilot_migrator", "adpilot_app", "adpilot_platform_ops"):
            # Roles left over from earlier runs: give the admin what their creator would hold.
            if conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
                conn.execute(f"GRANT {role} TO adpilot_bootstrap_admin WITH ADMIN OPTION")
    admin = url.replace("postgres:postgres@", "adpilot_bootstrap_admin:bootstrap@", 1)
    result = subprocess.run(
        [
            "psql",
            admin,
            "-q",
            "-v",
            "migrator_password=migrator",
            "-v",
            "app_password=app",
            "-v",
            "ops_password=ops",
            "-v",
            f"dbname={db}",
            "-f",
            str(REPO / "infra" / "db" / "bootstrap.sql"),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"bootstrap.sql failed as restricted (RDS-like) admin: {result.stderr}"
    subprocess.run(
        ["uv", "run", "--no-sync", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        check=True,
        capture_output=True,
        env={**os.environ},
    )
    return db


@pytest.fixture(scope="session")
def superuser_conn(database: str) -> psycopg.Connection[Any]:
    conn = psycopg.connect(_admin_url(database), autocommit=True)
    yield conn
    conn.close()


# ----------------------------------------------------------------- identity / JWT
@pytest.fixture(scope="session")
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def jwks(signing_key: rsa.RSAPrivateKey) -> dict[str, Any]:
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key(), as_dict=True)
    jwk.update({"kid": "test-key", "use": "sig", "alg": "RS256"})
    return {"keys": [jwk]}


@dataclass(frozen=True)
class TestUser:
    sub: str
    email: str
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@pytest.fixture(scope="session")
def make_user(signing_key: rsa.RSAPrivateKey) -> Callable[..., TestUser]:
    def _make(name: str | None = None, *, email_verified: bool = True, **claims: Any) -> TestUser:
        name = name or f"user-{uuid.uuid4().hex[:10]}"
        email = f"{name}@example.com"
        now = int(time.time())
        payload = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": f"sub-{name}",
            "iat": now,
            "exp": now + 3600,
            "email": email,
            "email_verified": email_verified,
            "name": name,
            **claims,
        }
        token = jwt.encode(payload, signing_key, algorithm="RS256", headers={"kid": "test-key"})
        return TestUser(sub=payload["sub"], email=email, token=token)

    return _make


# ----------------------------------------------------------------------- API app
@pytest.fixture(scope="session")
async def client(database: str, jwks: dict[str, Any]) -> AsyncIterator[httpx.AsyncClient]:
    from adpilot.core.config import get_settings
    from adpilot.core.security.jwt import JwtVerifier
    from adpilot.main_api import create_app

    settings = get_settings()
    verifier = JwtVerifier(issuer=ISSUER, audience=AUDIENCE, jwks=jwks)
    app = create_app(settings, verifier)
    async with LifespanManager(app) as manager:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=manager.app), base_url="http://test") as c:
            yield c


@pytest.fixture
def run_worker() -> Callable[[], Awaitable[None]]:
    """Process every runnable job, then return (deterministic, in-process)."""
    from adpilot.core.jobs import QUEUES, job_app

    async def _run() -> None:
        await job_app.run_worker_async(queues=list(QUEUES), wait=False, concurrency=1, install_signal_handlers=False)

    return _run


@dataclass
class Org:
    id: str
    owner: TestUser


@pytest.fixture
def new_org(client: httpx.AsyncClient, make_user: Callable[..., TestUser]) -> Callable[..., Awaitable[Org]]:
    async def _new(owner: TestUser | None = None) -> Org:
        owner = owner or make_user()
        slug = f"org-{uuid.uuid4().hex[:12]}"
        r = await client.post("/v1/organizations", json={"slug": slug, "name": slug.upper()}, headers=owner.headers)
        assert r.status_code == 201, r.text
        return Org(id=r.json()["id"], owner=owner)

    return _new


async def add_member(client: httpx.AsyncClient, org: Org, user: TestUser, role: str = "org_member") -> str:
    r = await client.post(
        f"/v1/organizations/{org.id}/invitations", json={"email": user.email, "role": role}, headers=org.owner.headers
    )
    assert r.status_code == 201, r.text
    token = r.json()["accept_url"].rsplit("/", 1)[-1]
    r = await client.post(f"/v1/invitations/{token}/accept", headers=user.headers)
    assert r.status_code == 200, r.text
    me = await client.get("/v1/me", headers=user.headers)
    return str(me.json()["id"])


async def create_client(
    client: httpx.AsyncClient, org: Org, user: TestUser | None = None, **fields: Any
) -> dict[str, Any]:
    body = {
        "name": f"Client {uuid.uuid4().hex[:6]}",
        "currency": "EUR",
        "markets": ["DE", "AT"],
        "languages": ["de"],
        **fields,
    }
    r = await client.post(f"/v1/organizations/{org.id}/clients", json=body, headers=(user or org.owner).headers)
    assert r.status_code == 201, r.text
    return dict(r.json())
