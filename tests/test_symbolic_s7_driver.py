import struct
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from s7commplus import (
    Client,
    S7AuthenticationError,
    S7CertificateError,
    S7ConnectionError,
    S7TimeoutError,
    SymbolicTag,
    TagResult,
)
from s7commplus.typeinfo import Softdatatype

from s7_logger.domain import (
    AddressKind,
    ConnectionState,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
)
from s7_logger.plc import (
    PLCAuthentication,
    PLCConnectionConfiguration,
    PLCDriverError,
    PLCErrorCode,
    PLCSecret,
    PLCTlsConfiguration,
    TagDefinition,
)
from s7_logger.plc.symbolic_s7 import SymbolicS7Driver

NOW = datetime(2026, 1, 2, 13, 0, tzinfo=UTC)


class FakeSymbolicClient:
    def __init__(self) -> None:
        self.connected = False
        self.protocol_version = 1
        self.device_info = SimpleNamespace(order_number="6ES7 515-2FM02-0AB0", firmware="V2.9")
        self.connect_kwargs: dict[str, Any] = {}
        self.connect_error: OSError | Exception | None = None
        self.resolved: dict[str, Softdatatype] = {}
        self.results: dict[str, TagResult] = {}
        self.batch_error: Exception | None = None
        self.read_names: list[str] = []
        self.disconnect_calls = 0

    def connect(self, **kwargs: Any) -> None:
        self.connect_kwargs = kwargs
        if self.connect_error is not None:
            raise self.connect_error
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False
        self.disconnect_calls += 1

    def resolve_tag(self, name: str) -> SimpleNamespace:
        if name not in self.resolved:
            raise KeyError(name)
        return SimpleNamespace(softdatatype=self.resolved[name])

    def read_tags(self, names: list[str]) -> list[TagResult]:
        self.read_names.extend(names)
        if self.batch_error is not None:
            raise self.batch_error
        return [self.results[name] for name in names]


def symbolic_configuration(
    *,
    authentication: PLCAuthentication | None = None,
    tls: PLCTlsConfiguration | None = None,
) -> PLCConnectionConfiguration:
    return PLCConnectionConfiguration(
        family=PLCFamily.S7_1500,
        driver=PLCDriver.S7COMMPLUS,
        host="plc.example.test",
        connect_timeout_seconds=2.0,
        read_timeout_seconds=3.0,
        authentication=authentication or PLCAuthentication(),
        tls=tls or PLCTlsConfiguration(),
    )


def symbolic_driver(
    fake: FakeSymbolicClient, configuration: PLCConnectionConfiguration | None = None
) -> SymbolicS7Driver:
    factory = cast(Callable[[], Client], lambda: fake)
    return SymbolicS7Driver(
        configuration or symbolic_configuration(),
        client_factory=factory,
        now_provider=lambda: NOW,
    )


def raw_value(softdatatype: Softdatatype, value: bool | int | float) -> bytes:
    formats = {
        Softdatatype.BOOL: ("?", 1),
        Softdatatype.BYTE: (">B", 1),
        Softdatatype.WORD: (">H", 2),
        Softdatatype.INT: (">h", 2),
        Softdatatype.DWORD: (">I", 4),
        Softdatatype.DINT: (">i", 4),
        Softdatatype.REAL: (">f", 4),
        Softdatatype.LREAL: (">d", 8),
    }
    return struct.pack(formats[softdatatype][0], value)


def symbolic_tag(name: str, softdatatype: Softdatatype) -> SymbolicTag:
    return SymbolicTag(
        name=name,
        access_area=1,
        lids=(1,),
        softdatatype=softdatatype,
        datatype=None,
    )


@pytest.mark.parametrize(
    ("data_type", "softdatatype", "wire_value", "expected"),
    [
        (DataType.BOOL, Softdatatype.BOOL, True, True),
        (DataType.BYTE, Softdatatype.BYTE, 255, 255),
        (DataType.WORD, Softdatatype.WORD, 65_535, 65_535),
        (DataType.INT, Softdatatype.INT, -32_768, -32_768),
        (DataType.DWORD, Softdatatype.DWORD, 4_294_967_295, 4_294_967_295),
        (DataType.DINT, Softdatatype.DINT, -2_147_483_648, -2_147_483_648),
        (DataType.REAL, Softdatatype.REAL, 1.5, 1.5),
        (DataType.LREAL, Softdatatype.LREAL, -2.25, -2.25),
    ],
)
def test_symbolic_driver_decodes_all_supported_datatypes(
    data_type: DataType,
    softdatatype: Softdatatype,
    wire_value: bool | int | float,
    expected: bool | int | float,
) -> None:
    name = f"Global.{data_type.value}"
    fake = FakeSymbolicClient()
    fake.resolved[name] = softdatatype
    fake.results[name] = TagResult(
        tag=symbolic_tag(name, softdatatype),
        value=raw_value(softdatatype, wire_value),
    )
    driver = symbolic_driver(fake)
    driver.connect()

    result = driver.read_tag(TagDefinition("tag", name, AddressKind.SYMBOLIC, data_type))

    assert result.value == expected
    assert result.quality is ReadQuality.GOOD
    assert result.observed_at == NOW


def test_symbolic_driver_uses_exact_catalog_name_without_automatic_rewrite() -> None:
    fake = FakeSymbolicClient()
    fake.resolved["Global.Sensors.303LT301.Level_M"] = Softdatatype.REAL
    fake.results["Global.Sensors.303LT301.Level_M"] = TagResult(
        tag=symbolic_tag("Global.Sensors.303LT301.Level_M", Softdatatype.REAL),
        value=raw_value(Softdatatype.REAL, 5.2),
    )
    driver = symbolic_driver(fake)
    driver.connect()

    good = driver.read_tag(
        TagDefinition(
            "good",
            "Global.Sensors.303LT301.Level_M",
            AddressKind.SYMBOLIC,
            DataType.REAL,
        )
    )
    wincc_style = driver.read_tag(
        TagDefinition(
            "wincc",
            '"Global.Sensors".303LT301.Level_M',
            AddressKind.SYMBOLIC,
            DataType.REAL,
        )
    )

    assert good.quality is ReadQuality.GOOD
    assert wincc_style.value is None
    assert wincc_style.diagnostic_code == PLCErrorCode.INVALID_ADDRESS
    assert fake.read_names == ["Global.Sensors.303LT301.Level_M"]


def test_symbolic_driver_passes_password_only_auth_and_plain_first_attempt() -> None:
    fake = FakeSymbolicClient()
    password = PLCSecret("sensitive-password")
    driver = symbolic_driver(
        fake,
        symbolic_configuration(authentication=PLCAuthentication(password=password)),
    )

    info = driver.connect()

    assert fake.connect_kwargs["username"] == ""
    assert fake.connect_kwargs["password"] == password.get_secret_value()
    assert fake.connect_kwargs["use_tls"] is False
    assert fake.connect_kwargs["tls_cert"] is None
    assert fake.connect_kwargs["tls_key"] is None
    assert fake.connect_kwargs["tls_ca"] is None
    assert info.protocol_version == "V1"
    assert info.cpu_model == "6ES7 515-2FM02-0AB0"
    assert "sensitive-password" not in repr(driver)
    driver.disconnect()
    assert fake.disconnect_calls == 1


def test_symbolic_driver_passes_username_password_authentication() -> None:
    fake = FakeSymbolicClient()
    driver = symbolic_driver(
        fake,
        symbolic_configuration(
            authentication=PLCAuthentication(
                username="logger",
                password=PLCSecret("different-secret"),
            )
        ),
    )

    driver.connect()

    assert fake.connect_kwargs["username"] == "logger"
    assert fake.connect_kwargs["password"] == "different-" + "secret"


def test_symbolic_driver_passes_explicit_tls_material_only_when_configured() -> None:
    fake = FakeSymbolicClient()
    tls = PLCTlsConfiguration(
        enabled=True,
        ca_file=Path("/run/secrets/plc-ca.pem"),
        certificate_fingerprint="AA:BB",
    )
    driver = symbolic_driver(fake, symbolic_configuration(tls=tls))

    driver.connect()

    assert fake.connect_kwargs["use_tls"] is True
    assert fake.connect_kwargs["tls_ca"] == "/run/secrets/plc-ca.pem"
    assert fake.connect_kwargs["tls_cert_fingerprint"] == "AA:BB"


@pytest.mark.parametrize(
    ("error", "expected_code"),
    [
        (S7TimeoutError("secret timeout"), PLCErrorCode.CONNECTION_TIMEOUT),
        (ConnectionRefusedError("secret refused"), PLCErrorCode.CONNECTION_REFUSED),
        (S7AuthenticationError("secret authentication"), PLCErrorCode.AUTHENTICATION_FAILED),
        (
            S7CertificateError("secret certificate"),
            PLCErrorCode.TLS_SECURITY_REQUIREMENT,
        ),
        (S7ConnectionError("secret protocol"), PLCErrorCode.PLC_COMMUNICATION_ERROR),
    ],
)
def test_symbolic_connection_errors_are_sanitized_and_classified(
    error: Exception, expected_code: PLCErrorCode
) -> None:
    fake = FakeSymbolicClient()
    fake.connect_error = error
    driver = symbolic_driver(fake)

    with pytest.raises(PLCDriverError) as raised:
        driver.connect()

    assert raised.value.code is expected_code
    assert "secret" not in str(raised.value)
    assert driver.connection_status().diagnostic_code == expected_code


def test_symbolic_batch_preserves_partial_failures_without_stale_values() -> None:
    fake = FakeSymbolicClient()
    good_name = "Global.Good"
    bad_name = "Global.Bad"
    fake.resolved[good_name] = Softdatatype.INT
    fake.resolved[bad_name] = Softdatatype.INT
    fake.results[good_name] = TagResult(
        tag=symbolic_tag(good_name, Softdatatype.INT),
        value=struct.pack(">h", 42),
    )
    fake.results[bad_name] = TagResult(
        tag=symbolic_tag(bad_name, Softdatatype.INT),
        error=S7ConnectionError("secret"),
    )
    driver = symbolic_driver(fake)
    driver.connect()

    results = driver.read_tags(
        [
            TagDefinition("good", good_name, AddressKind.SYMBOLIC, DataType.INT),
            TagDefinition("bad", bad_name, AddressKind.SYMBOLIC, DataType.INT),
        ]
    )

    assert results[0].value == 42
    assert results[1].value is None
    assert results[1].quality is ReadQuality.COMMUNICATION_ERROR
    assert results[1].diagnostic_code == PLCErrorCode.CONNECTION_LOST
    assert "secret" not in str(results[1])


def test_symbolic_driver_rejects_catalog_type_mismatch() -> None:
    fake = FakeSymbolicClient()
    fake.resolved["Global.Level"] = Softdatatype.REAL
    driver = symbolic_driver(fake)
    driver.connect()

    result = driver.read_tag(
        TagDefinition("level", "Global.Level", AddressKind.SYMBOLIC, DataType.INT)
    )

    assert result.value is None
    assert result.diagnostic_code == PLCErrorCode.UNSUPPORTED_DATATYPE
    assert fake.read_names == []


def test_symbolic_batch_rejects_duplicate_tag_ids() -> None:
    fake = FakeSymbolicClient()
    driver = symbolic_driver(fake)
    driver.connect()

    results = driver.read_tags(
        [
            TagDefinition("duplicate", "Global.A", AddressKind.SYMBOLIC, DataType.INT),
            TagDefinition("duplicate", "Global.B", AddressKind.SYMBOLIC, DataType.INT),
        ]
    )

    assert len(results) == 2
    assert all(result.value is None for result in results)
    assert all(result.diagnostic_code == PLCErrorCode.INVALID_ADDRESS for result in results)
    assert fake.read_names == []


@pytest.mark.parametrize("wire_value", [float("nan"), float("inf"), -float("inf")])
def test_symbolic_non_finite_float_is_bad_read(wire_value: float) -> None:
    name = "Global.Level"
    fake = FakeSymbolicClient()
    fake.resolved[name] = Softdatatype.REAL
    fake.results[name] = TagResult(
        tag=symbolic_tag(name, Softdatatype.REAL),
        value=raw_value(Softdatatype.REAL, wire_value),
    )
    driver = symbolic_driver(fake)
    driver.connect()

    result = driver.read_tag(TagDefinition("level", name, AddressKind.SYMBOLIC, DataType.REAL))

    assert result.value is None
    assert result.quality is ReadQuality.BAD_READ
    assert result.diagnostic_code == PLCErrorCode.INVALID_RESPONSE


def test_symbolic_connection_loss_is_visible_without_a_value() -> None:
    fake = FakeSymbolicClient()
    name = "Global.Level"
    fake.resolved[name] = Softdatatype.REAL
    fake.batch_error = S7ConnectionError("secret")
    driver = symbolic_driver(fake)
    driver.connect()

    result = driver.read_tag(TagDefinition("level", name, AddressKind.SYMBOLIC, DataType.REAL))

    assert result.value is None
    assert result.diagnostic_code == PLCErrorCode.CONNECTION_LOST
    assert driver.connection_status().state is ConnectionState.ERROR
