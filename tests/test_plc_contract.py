from datetime import UTC, datetime
from pathlib import Path

import pytest

from s7_logger.domain import PLCDriver, PLCFamily
from s7_logger.plc import (
    PLCAuthentication,
    PLCConnectionConfiguration,
    PLCSecret,
    PLCTlsConfiguration,
)


def test_plc_secret_masks_string_and_repr() -> None:
    secret = PLCSecret("highly-sensitive-value")

    assert "highly-sensitive-value" not in str(secret)
    assert "highly-sensitive-value" not in repr(secret)


def test_password_only_authentication_uses_empty_username() -> None:
    authentication = PLCAuthentication(password=PLCSecret("password"))

    assert authentication.username == ""
    assert authentication.password is not None


def test_username_authentication_requires_password() -> None:
    with pytest.raises(ValueError, match="password is required"):
        PLCAuthentication(username="operator")


def test_tls_material_requires_explicit_tls() -> None:
    with pytest.raises(ValueError, match="enabled TLS"):
        PLCTlsConfiguration(ca_file=Path("/var/run/secrets/ca.pem"))


def test_tls_requires_server_trust_configuration() -> None:
    with pytest.raises(ValueError, match="server verification"):
        PLCTlsConfiguration(enabled=True)


def test_tls_accepts_certificate_fingerprint_without_a_ca_file() -> None:
    assert PLCTlsConfiguration(
        enabled=True,
        certificate_fingerprint="AA:BB:CC",
    ).enabled


def test_connection_configuration_normalizes_host_and_rejects_invalid_port() -> None:
    configuration = PLCConnectionConfiguration(
        family=PLCFamily.S7_1500,
        driver=PLCDriver.S7COMMPLUS,
        host=" plc.example.test ",
    )

    assert configuration.host == "plc.example.test"
    with pytest.raises(ValueError, match="port"):
        PLCConnectionConfiguration(
            family=PLCFamily.S7_1500,
            driver=PLCDriver.S7COMMPLUS,
            host="plc.example.test",
            port=0,
        )


def test_symbolic_configuration_does_not_require_certificates() -> None:
    configuration = PLCConnectionConfiguration(
        family=PLCFamily.S7_1500,
        driver=PLCDriver.S7COMMPLUS,
        host="plc.example.test",
    )

    assert not configuration.tls.enabled
    assert configuration.connect_timeout_seconds == 5.0
    assert configuration.authentication.username == ""
    assert datetime.now(UTC).tzinfo is not None
