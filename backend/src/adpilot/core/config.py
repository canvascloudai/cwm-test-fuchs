"""Application settings (12-factor). Validated at startup; invalid config fails fast."""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    CI = "ci"
    STAGING = "staging"
    PRODUCTION = "production"


class KmsProvider(StrEnum):
    LOCAL = "local"  # local AES master key — local development and CI only
    UNAVAILABLE = "unavailable"  # deployed without a real KMS provider: every use fails closed
    AWS = "aws"  # AWS KMS — not implemented yet (planned with M4 credential storage)


_LOCAL_KMS_ENVIRONMENTS = frozenset({Environment.LOCAL, Environment.CI})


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

    # Envelope encryption. Unset → "local" in local/ci, "unavailable" in staging/production.
    # The local dev key is refused outside local/ci (fail closed, see _check_kms_provider).
    kms_provider: KmsProvider | None = None
    local_kms_master_key_b64: SecretStr | None = None

    otel_enabled: bool = False
    otel_exporter_endpoint: str = "http://localhost:4318"

    public_web_url: str = "http://localhost:3000"
    membership_cache_seconds: int = 0  # 0 = check membership on every request

    @property
    def is_production(self) -> bool:
        return self.env == Environment.PRODUCTION

    @model_validator(mode="after")
    def _check_kms_provider(self) -> Settings:
        if self.kms_provider is None:
            self.kms_provider = KmsProvider.LOCAL if self.env in _LOCAL_KMS_ENVIRONMENTS else KmsProvider.UNAVAILABLE
        if self.kms_provider is KmsProvider.LOCAL and self.env not in _LOCAL_KMS_ENVIRONMENTS:
            raise ValueError(f"the local KMS key provider is not allowed in environment {self.env.value!r}")
        if self.kms_provider is KmsProvider.AWS:
            raise ValueError("the AWS KMS key provider is not implemented yet; use 'unavailable'")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
