from __future__ import annotations

import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from adpilot.core.errors import Unauthenticated
from adpilot.core.security.jwt import JwtVerifier

ISS, AUD = "https://idp.example/realms/a", "adpilot-api"


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def verifier(key: rsa.RSAPrivateKey) -> JwtVerifier:
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk.update({"kid": "k1", "use": "sig"})
    return JwtVerifier(issuer=ISS, audience=AUD, jwks={"keys": [jwk]})


def _token(key: Any, **overrides: Any) -> str:
    now = int(time.time())
    claims = {"iss": ISS, "aud": AUD, "sub": "s", "iat": now, "exp": now + 60, "email": "a@b.com", **overrides}
    headers = {"kid": overrides.pop("_kid", "k1")}
    return jwt.encode(
        {k: v for k, v in claims.items() if not k.startswith("_")}, key, algorithm="RS256", headers=headers
    )


async def test_valid(verifier: JwtVerifier, key: rsa.RSAPrivateKey) -> None:
    claims = await verifier.verify(_token(key))
    assert claims.subject == "s" and claims.email == "a@b.com"


@pytest.mark.parametrize("override", [{"iss": "https://evil"}, {"aud": "other"}, {"exp": 1}, {"_kid": "unknown"}])
async def test_rejects(verifier: JwtVerifier, key: rsa.RSAPrivateKey, override: dict[str, Any]) -> None:
    with pytest.raises(Unauthenticated):
        await verifier.verify(_token(key, **override))


async def test_rejects_hs256_confusion(verifier: JwtVerifier) -> None:
    forged = jwt.encode(
        {"iss": ISS, "aud": AUD, "sub": "s", "iat": 1, "exp": 2**31}, "secret", algorithm="HS256", headers={"kid": "k1"}
    )
    with pytest.raises(Unauthenticated):
        await verifier.verify(forged)


async def test_rejects_other_signer(verifier: JwtVerifier) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(Unauthenticated):
        await verifier.verify(_token(other))


def test_symmetric_algorithms_not_configurable() -> None:
    with pytest.raises(ValueError):
        JwtVerifier(issuer=ISS, audience=AUD, algorithms=["HS256"], jwks={"keys": []})
