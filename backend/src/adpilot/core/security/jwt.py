"""OIDC access-token verification (resource server). ADR-0004, SECURITY_ARCHITECTURE.md §2.

Only asymmetric algorithms from an allow-list; issuer/audience/exp/iat/sub required;
JWKS cached and refreshed on unknown `kid` (rate-limited, so forged kids cannot
cause a fetch storm)."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

import httpx
import jwt

from adpilot.core.errors import Unauthenticated


@dataclass(frozen=True, slots=True)
class TokenClaims:
    issuer: str
    subject: str
    email: str | None
    email_verified: bool
    name: str | None
    raw: dict[str, Any]


class JwtVerifier:
    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str | None = None,
        algorithms: list[str] | None = None,
        leeway_seconds: int = 30,
        jwks: dict[str, Any] | None = None,
        cache_ttl_seconds: int = 600,
        min_refresh_interval_seconds: int = 60,
    ) -> None:
        self.issuer = issuer
        self.audience = audience
        self.jwks_url = jwks_url or issuer.rstrip("/") + "/protocol/openid-connect/certs"
        self.algorithms = algorithms or ["RS256", "ES256"]
        if any(a.startswith("HS") or a == "none" for a in self.algorithms):
            raise ValueError("symmetric / none algorithms are not allowed")
        self.leeway = leeway_seconds
        self._static = jwks is not None
        self._keys: dict[str, jwt.PyJWK] = self._parse(jwks) if jwks else {}
        self._fetched_at = time.monotonic() if jwks else 0.0
        self._ttl = cache_ttl_seconds
        self._min_refresh = min_refresh_interval_seconds
        self._lock = asyncio.Lock()

    @staticmethod
    def _parse(jwks: dict[str, Any]) -> dict[str, jwt.PyJWK]:
        keys: dict[str, jwt.PyJWK] = {}
        for k in jwks.get("keys", []):
            if k.get("use", "sig") != "sig" or "kid" not in k:
                continue
            try:
                keys[k["kid"]] = jwt.PyJWK(k)
            except jwt.PyJWKError:
                continue
        return keys

    async def _refresh(self, force: bool) -> None:
        if self._static:
            return
        async with self._lock:
            age = time.monotonic() - self._fetched_at
            if not force and self._keys and age < self._ttl:
                return
            if force and age < self._min_refresh:
                return
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(self.jwks_url)
                response.raise_for_status()
                self._keys = self._parse(response.json())
                self._fetched_at = time.monotonic()

    async def verify(self, token: str) -> TokenClaims:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise Unauthenticated("malformed token") from exc
        alg, kid = header.get("alg"), header.get("kid")
        if alg not in self.algorithms or not kid:
            raise Unauthenticated("token algorithm or key id not accepted")
        await self._refresh(force=False)
        key = self._keys.get(kid)
        if key is None:
            await self._refresh(force=True)
            key = self._keys.get(kid)
        if key is None:
            raise Unauthenticated("unknown signing key")
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key=key.key,
                algorithms=[alg],
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as exc:
            raise Unauthenticated("invalid token") from exc
        return TokenClaims(
            issuer=claims["iss"],
            subject=claims["sub"],
            email=claims.get("email"),
            email_verified=bool(claims.get("email_verified", False)),
            name=claims.get("name") or claims.get("preferred_username"),
            raw=claims,
        )
