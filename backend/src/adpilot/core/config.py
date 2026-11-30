"""Application settings (12-factor). Validated at startup; invalid config fails fast."""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    CI = "ci"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ADP_", env_file=".env", extra="ignore")

    env: Environment = Environment.LOCAL
    service_name: str = "adpilot-backend"
    log_level: str = "INFO"
    log_json: bool = True

    # Runtime DB URL uses the non-owner, RLS-subject role (adpilot_app).
    db_url: SecretStr = SecretStr("postgresql+psycopg://adpilot_app:app@localhost:5432/adpilot")
    # Migrations use the owner role (adpilot_migrator).
    db_migrator_url: SecretStr = SecretStr("postgresql+psycopg://adpilot_migrator:migrator@localhost:5432/adpilot")
    db_pool_size: int = 10
    redis_url: str = "redis://localhost:6379/0"

    # OIDC (resource server side): tokens are validated, never issued here.
    oidc_issuer: str = "http://localhost:8080/realms/adpilot"
    oidc_audience: str = "adpilot-api"
    oidc_jwks_url: str | None = None  # defaults to <issuer>/protocol/openid-connect/certs discovery
    oidc_allowed_algs: list[str] = Field(default_factory=lambda: ["RS256", "ES256"])
    oidc_leeway_seconds: int = 30

    # Envelope encryption: local key provider only outside production.
    kms_provider: str = "local"
    local_kms_master_key_b64: SecretStr | None = None

    otel_enabled: bool = False
    otel_exporter_endpoint: str = "http://localhost:4318"

    public_web_url: str = "http://localhost:3000"
    membership_cache_seconds: int = 0  # 0 = check membership on every request

    @property
    def is_production(self) -> bool:
        return self.env == Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and settings.kms_provider == "local":
        raise RuntimeError("Local KMS provider is not allowed in production")
    return settings
