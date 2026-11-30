"""Envelope encryption (AES-256-GCM).

* KEK (key-encryption key) comes from a KeyProvider. MVP: base64 env var held in
  a Kubernetes Secret. Production: swap LocalKeyProvider for a KMS / HSM / Vault
  Transit implementation with the same interface.
* Each complaint has two DEKs (data-encryption keys):
    - working DEK: transcript segments + draft versions (destroyed on purge)
    - final DEK:   complainant details, final text, translations
* Associated data (AAD) binds ciphertext to its complaint + purpose so a value
  cannot be swapped between rows.

Blob format: nonce(12) || ciphertext || tag(16)
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Any, Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_LEN = 12


class KeyProvider(Protocol):
    def wrap(self, dek: bytes, context: str) -> bytes: ...
    def unwrap(self, wrapped: bytes, context: str) -> bytes: ...


class LocalKeyProvider:
    def __init__(self, kek_b64: str):
        try:
            kek = base64.b64decode(kek_b64, validate=True)
        except (ValueError, TypeError):
            kek = b""
        if len(kek) != 32:
            # Not base64 of 32 bytes (e.g. a platform-generated random secret): derive a 256-bit key from it.
            if len(kek_b64) < 32:
                raise ValueError("KEK must be base64 of 32 random bytes, or a random secret of 32+ characters")
            kek = hashlib.sha256(kek_b64.encode()).digest()
        self._aead = AESGCM(kek)

    def wrap(self, dek: bytes, context: str) -> bytes:
        nonce = os.urandom(NONCE_LEN)
        return nonce + self._aead.encrypt(nonce, dek, context.encode())

    def unwrap(self, wrapped: bytes, context: str) -> bytes:
        return self._aead.decrypt(wrapped[:NONCE_LEN], wrapped[NONCE_LEN:], context.encode())


def new_dek() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def encrypt(dek: bytes, plaintext: str, aad: str) -> bytes:
    nonce = os.urandom(NONCE_LEN)
    return nonce + AESGCM(dek).encrypt(nonce, plaintext.encode("utf-8"), aad.encode())


def decrypt(dek: bytes, blob: bytes, aad: str) -> str:
    return AESGCM(dek).decrypt(blob[:NONCE_LEN], blob[NONCE_LEN:], aad.encode()).decode("utf-8")


def encrypt_json(dek: bytes, obj: Any, aad: str) -> bytes:
    return encrypt(dek, json.dumps(obj, ensure_ascii=False, separators=(",", ":")), aad)


def decrypt_json(dek: bytes, blob: bytes, aad: str) -> Any:
    return json.loads(decrypt(dek, blob, aad))


class CryptoShredded(Exception):
    """Raised when working data is requested after its key was destroyed."""
