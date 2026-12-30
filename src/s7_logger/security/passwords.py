"""Password hashing for the single local administrator account."""

import hashlib
import hmac
import re
import secrets
from base64 import b64decode, b64encode
from binascii import Error as Base64Error

_FORMAT = "scrypt"
_N = 16_384
_R = 8
_P = 1
_SALT_BYTES = 16
_HASH_BYTES = 32
_MINIMUM_PASSWORD_LENGTH = 12
_HASH_PATTERN = re.compile(
    rf"^{_FORMAT}\$(?P<n>\d+)\$(?P<r>\d+)\$(?P<p>\d+)\$(?P<salt>[^$]+)\$(?P<digest>[^$]+)$"
)


class PasswordHashError(ValueError):
    """Raised for malformed stored password hashes."""


def hash_password(password: str) -> str:
    """Hash an administrator password with salted memory-hard scrypt."""
    _validate_new_password(password)
    return _hash(password)


def hash_initial_password() -> str:
    """Hash the explicitly required one-time ``admin`` bootstrap credential."""
    return _hash("admin")


def _hash(password: str) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_HASH_BYTES)
    return (
        f"{_FORMAT}${_N}${_R}${_P}$"
        f"{b64encode(salt).decode('ascii')}${b64encode(digest).decode('ascii')}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password and reject malformed hashes explicitly."""
    match = _HASH_PATTERN.fullmatch(stored_hash)
    if match is None:
        raise PasswordHashError("Stored password hash has an unsupported format")
    try:
        n = int(match.group("n"))
        r = int(match.group("r"))
        p = int(match.group("p"))
        salt = b64decode(match.group("salt"), validate=True)
        expected = b64decode(match.group("digest"), validate=True)
    except (Base64Error, ValueError) as error:
        raise PasswordHashError("Stored password hash is malformed") from error
    if (n, r, p) != (_N, _R, _P) or len(salt) != _SALT_BYTES or len(expected) != _HASH_BYTES:
        raise PasswordHashError("Stored password hash parameters are unsupported")
    actual = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=len(expected))
    return hmac.compare_digest(actual, expected)


def _validate_new_password(password: str) -> None:
    if not isinstance(password, str):
        raise ValueError("password must be a string")
    if len(password) < _MINIMUM_PASSWORD_LENGTH:
        raise ValueError(f"password must contain at least {_MINIMUM_PASSWORD_LENGTH} characters")
    if password.strip().lower() in {"admin", "change-me", "changeme", "password", "secret"}:
        raise ValueError("password must not use a default or common placeholder")
