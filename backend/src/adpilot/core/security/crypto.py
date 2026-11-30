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

_NONCE = 12


class DecryptionError(Exception):
    """Raised for any authentication failure; never reveals which part failed."""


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
