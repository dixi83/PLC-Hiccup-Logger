from uuid import uuid4

import pytest

from s7_logger.config import SecretValue
from s7_logger.security import (
    CredentialDecryptionError,
    CredentialEncryption,
    hash_initial_password,
    hash_password,
    verify_password,
)

CURRENT = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
PREVIOUS = "AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE="


def test_password_hash_uses_salt_and_verifies_without_plaintext() -> None:
    first = hash_password("a-strong-operator-password")
    second = hash_password("a-strong-operator-password")

    assert first != second
    assert "operator-password" not in first
    assert verify_password("a-strong-operator-password", first)
    assert not verify_password("wrong-password", first)


def test_initial_password_is_only_available_through_bootstrap_helper() -> None:
    assert verify_password("admin", hash_initial_password())
    with pytest.raises(ValueError, match="12 characters"):
        hash_password("admin")


def test_credentials_round_trip_with_connection_bound_aad() -> None:
    encryption = CredentialEncryption(SecretValue(CURRENT))
    connection_id = uuid4()

    encrypted = encryption.encrypt("PLC password", connection_id=connection_id)

    assert encrypted.startswith("v1:")
    assert "PLC password" not in encrypted
    assert encryption.decrypt(encrypted, connection_id=connection_id) == "PLC password"
    with pytest.raises(CredentialDecryptionError, match="authentication"):
        encryption.decrypt(encrypted, connection_id=uuid4())


def test_key_rotation_accepts_previous_key_but_encrypts_with_current() -> None:
    connection_id = uuid4()
    previous = CredentialEncryption(SecretValue(PREVIOUS))
    old_envelope = previous.encrypt("rotatable", connection_id=connection_id)
    rotated = CredentialEncryption(SecretValue(CURRENT), SecretValue(PREVIOUS))

    new_envelope = rotated.encrypt("current", connection_id=connection_id)

    assert rotated.decrypt(old_envelope, connection_id=connection_id) == "rotatable"
    assert old_envelope.split(":")[1] != new_envelope.split(":")[1]


def test_unknown_or_tampered_master_key_fails_closed() -> None:
    connection_id = uuid4()
    encrypted = CredentialEncryption(SecretValue(PREVIOUS)).encrypt(
        "protected",
        connection_id=connection_id,
    )

    with pytest.raises(CredentialDecryptionError, match="not configured"):
        CredentialEncryption(SecretValue(CURRENT)).decrypt(
            encrypted,
            connection_id=connection_id,
        )

    tampered = encrypted[:-1] + ("A" if encrypted[-1] != "A" else "B")
    with pytest.raises(CredentialDecryptionError):
        CredentialEncryption(SecretValue(PREVIOUS)).decrypt(
            tampered,
            connection_id=connection_id,
        )
