"""Versioned authenticated encryption for persisted PLC passwords."""

import hashlib
import os
from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from dataclasses import dataclass
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from s7_logger.config.settings import SecretValue

_FORMAT = "v1"
_NONCE_BYTES = 12
_KEY_ID_BYTES = 8


class CredentialDecryptionError(ValueError):
    """Raised when encrypted credential data cannot be safely decrypted."""


@dataclass(frozen=True, slots=True)
class _Key:
    identifier: str
    aesgcm: AESGCM


class CredentialEncryption:
    """Encrypt credentials with the active key and read a rotation keyring."""

    def __init__(
        self,
        current_key: SecretValue,
        previous_key: SecretValue | None = None,
    ) -> None:
        current = self._decode_key(current_key, "current")
        keys = [self._create_key(current)]
        if previous_key is not None:
            previous = self._decode_key(previous_key, "previous")
            if previous != current:
                keys.append(self._create_key(previous))
        self._current = keys[0]
        self._keys = {key.identifier: key for key in keys}

    def encrypt(self, password: str, *, connection_id: UUID) -> str:
        """Return a self-describing versioned AES-GCM ciphertext."""
        if not isinstance(password, str) or not password:
            raise ValueError("password must be a non-empty string")
        nonce = os.urandom(_NONCE_BYTES)
        ciphertext = self._current.aesgcm.encrypt(
            nonce,
            password.encode("utf-8"),
            self._associated_data(connection_id),
        )
        return ":".join(
            (
                _FORMAT,
                self._current.identifier,
                b64encode(nonce).decode("ascii"),
                b64encode(ciphertext).decode("ascii"),
            )
        )

    def decrypt(self, ciphertext: str, *, connection_id: UUID) -> str:
        """Decrypt an envelope and fail closed on malformed or unauthenticated data."""
        parts = ciphertext.split(":")
        if len(parts) != 4 or parts[0] != _FORMAT:
            raise CredentialDecryptionError("Encrypted credential has an unsupported format")
        key = self._keys.get(parts[1])
        if key is None:
            raise CredentialDecryptionError(
                "Encrypted credential requires a master key that is not configured"
            )
        try:
            nonce = b64decode(parts[2], validate=True)
            encrypted = b64decode(parts[3], validate=True)
            plaintext = key.aesgcm.decrypt(
                nonce,
                encrypted,
                self._associated_data(connection_id),
            )
        except (Base64Error, InvalidTag, ValueError) as error:
            raise CredentialDecryptionError(
                "Encrypted credential failed authentication"
            ) from error
        if len(nonce) != _NONCE_BYTES:
            raise CredentialDecryptionError("Encrypted credential nonce is malformed")
        try:
            return plaintext.decode("utf-8")
        except UnicodeDecodeError as error:
            raise CredentialDecryptionError("Encrypted credential is not valid UTF-8") from error

    def uses_current_key(self, ciphertext: str) -> bool:
        """Return whether an envelope was encrypted with the configured active key."""
        parts = ciphertext.split(":")
        return len(parts) == 4 and parts[0] == _FORMAT and parts[1] == self._current.identifier

    @staticmethod
    def _decode_key(value: SecretValue, label: str) -> bytes:
        try:
            key = b64decode(value.get_secret_value(), altchars=b"-_", validate=True)
        except (Base64Error, ValueError) as error:
            raise ValueError(f"{label} credential master key is not valid base64") from error
        if len(key) != 32:
            raise ValueError(f"{label} credential master key must decode to 32 bytes")
        return key

    @staticmethod
    def _create_key(key: bytes) -> _Key:
        digest = hashlib.sha256(b"PLC-HICCUP-CREDENTIAL-KEY:" + key).digest()
        return _Key(identifier=digest[:_KEY_ID_BYTES].hex(), aesgcm=AESGCM(key))

    @staticmethod
    def _associated_data(connection_id: UUID) -> bytes:
        return b"s7-logger-plc-credential:v1:" + connection_id.bytes
