"""Application authentication and secret-protection primitives."""

from s7_logger.security.credentials import (
    CredentialDecryptionError,
    CredentialEncryption,
)
from s7_logger.security.passwords import (
    PasswordHashError,
    hash_initial_password,
    hash_password,
    verify_password,
)

__all__ = [
    "CredentialDecryptionError",
    "CredentialEncryption",
    "PasswordHashError",
    "hash_initial_password",
    "hash_password",
    "verify_password",
]
