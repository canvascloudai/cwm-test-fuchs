"""Envelope encryption for secrets at rest (SECURITY_ARCHITECTURE.md §4).

Each secret gets a fresh 256-bit data key (DEK). The secret is sealed with
AES-256-GCM using caller-supplied associated data (AAD) — for ad-platform
credentials `org_id|integration_id|provider` — so a ciphertext copied to another
tenant's row fails to decrypt. The DEK is wrapped by a key provider (AWS KMS in
deployed environments; a local master key in dev/CI only).
"""

from __future__ import annotations

import base64
import os
import uuid
from dataclasses import dataclass
from typing import Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from adpilot.core.config import KmsProvider, Settings

_NONCE = 12


class DecryptionError(Exception):
    """Raised for any authentication failure; never reveals which part failed."""


class KeyProviderUnavailable(RuntimeError):
    """No key provider is configured for this environment; encryption fails closed."""


class KeyProvider(Protocol):
    key_id: str

    async def generate_data_key(self) -> tuple[bytes, bytes]:
        """Return (plaintext_dek, wrapped_dek)."""
        ...

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes: ...


class LocalKeyProvider:
    """Wraps DEKs with a local AES-256 master key. Never allowed in production
    (enforced in `get_settings`)."""

    def __init__(self, master_key: bytes, key_id: str = "local-master-v1") -> None:
        if len(master_key) != 32:
            raise ValueError("master key must be 32 bytes")
        self._aead = AESGCM(master_key)
        self.key_id = key_id

    @classmethod
    def from_b64(cls, value: str, key_id: str = "local-master-v1") -> LocalKeyProvider:
        return cls(base64.b64decode(value), key_id)

    async def generate_data_key(self) -> tuple[bytes, bytes]:
        dek = AESGCM.generate_key(bit_length=256)
        nonce = os.urandom(_NONCE)
        return dek, nonce + self._aead.encrypt(nonce, dek, self.key_id.encode())

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes:
        if key_id != self.key_id:
            raise DecryptionError("unknown key id")
        try:
            return self._aead.decrypt(wrapped[:_NONCE], wrapped[_NONCE:], key_id.encode())
        except InvalidTag as exc:
            raise DecryptionError("cannot unwrap data key") from exc


class UnavailableKeyProvider:
    """Deployed environments without a real KMS provider (staging until AWS KMS lands).
    Every operation raises, so no secret is ever sealed with a development key."""

    key_id = "unavailable"

    async def generate_data_key(self) -> tuple[bytes, bytes]:
        raise KeyProviderUnavailable("no KMS key provider is configured in this environment")

    async def unwrap(self, wrapped: bytes, key_id: str) -> bytes:
        raise KeyProviderUnavailable("no KMS key provider is configured in this environment")


def build_key_provider(settings: Settings) -> KeyProvider:
    """The only constructor used by application code. Settings validation has already
    refused `local` outside local/ci and `aws` (not implemented)."""
    match settings.kms_provider:
        case KmsProvider.LOCAL:
            if settings.local_kms_master_key_b64 is None:
                raise KeyProviderUnavailable("ADP_LOCAL_KMS_MASTER_KEY_B64 is not set")
            return LocalKeyProvider.from_b64(settings.local_kms_master_key_b64.get_secret_value())
        case KmsProvider.UNAVAILABLE:
            return UnavailableKeyProvider()
        case _:
            raise KeyProviderUnavailable(f"unsupported KMS provider {settings.kms_provider!r}")


@dataclass(frozen=True, slots=True)
class SealedSecret:
    ciphertext: bytes  # nonce || AES-GCM(ciphertext + tag)
    wrapped_key: bytes
    key_id: str


class EnvelopeCipher:
    def __init__(self, provider: KeyProvider) -> None:
        self._provider = provider

    async def seal(self, plaintext: bytes, aad: bytes) -> SealedSecret:
        dek, wrapped = await self._provider.generate_data_key()
        nonce = os.urandom(_NONCE)
        ciphertext = nonce + AESGCM(dek).encrypt(nonce, plaintext, aad)
        return SealedSecret(ciphertext=ciphertext, wrapped_key=wrapped, key_id=self._provider.key_id)

    async def open(self, sealed: SealedSecret, aad: bytes) -> bytes:
        dek = await self._provider.unwrap(sealed.wrapped_key, sealed.key_id)
        try:
            return AESGCM(dek).decrypt(sealed.ciphertext[:_NONCE], sealed.ciphertext[_NONCE:], aad)
        except InvalidTag as exc:
            raise DecryptionError("cannot decrypt secret") from exc


def credential_aad(organization_id: uuid.UUID, integration_id: uuid.UUID, provider: str) -> bytes:
    return f"adpilot:credential:v1|{organization_id}|{integration_id}|{provider}".encode()
