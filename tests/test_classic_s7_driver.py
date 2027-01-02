from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

import pytest
import s7  # type: ignore[import-untyped]
from snap7.type import Area

from s7_logger.domain import (
    AddressKind,
    ConnectionState,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
)
from s7_logger.plc import (
    PLCConnectionConfiguration,
    PLCDriverError,
    PLCErrorCode,
    TagDefinition,
)
from s7_logger.plc.classic_address import parse_classic_address
from s7_logger.plc.classic_s7 import ClassicS7Driver

NOW = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)


@dataclass
class FakeCpuInfo:
    ModuleTypeName: bytes = b"CPU 412-2 PN/DP"


class FakeClassicClient:
    def __init__(
        self,
        *,
        connect_error: OSError | None = None,
        responses: dict[tuple[object, int, int], bytearray] | None = None,
        read_error: OSError | None = None,
    ) -> None:
        self.connect_error = connect_error
        self.responses = responses or {}
        self.read_error = read_error
        self.connected = False
        self.params: list[tuple[object, int]] = []
        self.connection_calls: list[tuple[str, int, int, int]] = []
        self.read_calls: list[tuple[int, int, int]] = []
        self.area_read_calls: list[tuple[Area, int, int, int]] = []
        self.disconnect_calls = 0

    def set_param(self, parameter: object, value: int) -> int:
        self.params.append((parameter, value))
        return 0

    def connect(self, host: str, rack: int, slot: int, port: int) -> object:
        self.connection_calls.append((host, rack, slot, port))
        if self.connect_error is not None:
            raise self.connect_error
        self.connected = True
        return self

    def disconnect(self) -> int:
        self.disconnect_calls += 1
        self.connected = False
        return 0

    def get_connected(self) -> bool:
        return self.connected

    def db_read(self, db_number: int, start: int, size: int) -> bytearray:
        self.read_calls.append((db_number, start, size))
        if self.read_error is not None:
            self.connected = False
            raise self.read_error
        return self.responses[(db_number, start, size)]

    def read_area(self, area: Area, db_number: int, start: int, size: int) -> bytearray:
        self.area_read_calls.append((area, db_number, start, size))
        if self.read_error is not None:
            self.connected = False
            raise self.read_error
        return self.responses[(area, start, size)]

    def get_cpu_info(self) -> FakeCpuInfo:
        return FakeCpuInfo()


def classic_configuration() -> PLCConnectionConfiguration:
    return PLCConnectionConfiguration(
        family=PLCFamily.S7_400,
        driver=PLCDriver.CLASSIC_S7,
        host="192.0.2.10",
        rack=0,
        slot=3,
        connect_timeout_seconds=1.5,
        read_timeout_seconds=2,
    )


def classic_driver(fake: FakeClassicClient) -> ClassicS7Driver:
    factory = cast(Callable[[], s7.Client], lambda: fake)
    return ClassicS7Driver(
        classic_configuration(),
        client_factory=factory,
        now_provider=lambda: NOW,
    )


@pytest.mark.parametrize(
    ("address", "data_type", "raw", "expected"),
    [
        ("DB1.DBX4.7", DataType.BOOL, bytearray(b"\x80"), True),
        ("DB1.DBB4", DataType.BYTE, bytearray(b"\xff"), 255),
        ("DB1.DBW4", DataType.WORD, bytearray(b"\xff\xfe"), 65_534),
        ("DB1.DBW4", DataType.INT, bytearray(b"\xff\xfe"), -2),
        ("DB1.DBD4", DataType.DWORD, bytearray(b"\xff\xff\xff\xfe"), 4_294_967_294),
        ("DB1.DBD4", DataType.DINT, bytearray(b"\xff\xff\xff\xfe"), -2),
        ("DB1.DBD4", DataType.REAL, bytearray(b"?\xc0\x00\x00"), 1.5),
        (
            "DB1.DBD4",
            DataType.LREAL,
            bytearray(b"\xbf\xf8\x00\x00\x00\x00\x00\x00"),
            -1.5,
        ),
    ],
)
def test_classic_driver_decodes_all_supported_datatypes(
    address: str,
    data_type: DataType,
    raw: bytearray,
    expected: bool | int | float,
) -> None:
    parsed = parse_classic_address(address, data_type)
    assert parsed.db_number is not None
    fake = FakeClassicClient(
        responses={(parsed.db_number, parsed.byte_offset, parsed.byte_size): raw}
    )
    driver = classic_driver(fake)
    driver.connect()

    result = driver.read_tag(
        TagDefinition(
            tag_id=data_type.value,
            address=address,
            address_kind=AddressKind.ABSOLUTE,
            data_type=data_type,
        )
    )

    assert result.value == expected
    assert result.quality is ReadQuality.GOOD
    assert result.observed_at == NOW


def test_classic_driver_connects_reports_cpu_and_disconnects() -> None:
    fake = FakeClassicClient()
    driver = classic_driver(fake)

    info = driver.connect()
    status = driver.connection_status()
    driver.disconnect()

    assert info.cpu_model == "CPU 412-2 PN/DP"
    assert status.state is ConnectionState.CONNECTED
    assert fake.connection_calls == [("192.0.2.10", 0, 3, 102)]
    assert len(fake.params) == 3
    assert fake.disconnect_calls == 1
    assert driver.connection_status().state is ConnectionState.DISCONNECTED


def test_classic_driver_read_tags_returns_per_item_invalid_address() -> None:
    parsed = parse_classic_address("DB11.DBW64", DataType.INT)
    assert parsed.db_number is not None
    fake = FakeClassicClient(
        responses={(parsed.db_number, parsed.byte_offset, parsed.byte_size): bytearray(b"\x00*")}
    )
    driver = classic_driver(fake)
    driver.connect()

    results = driver.read_tags(
        [
            TagDefinition("valid", "DB11.DBW64", AddressKind.ABSOLUTE, DataType.INT),
            TagDefinition("invalid", "DB11.DBW64.2", AddressKind.ABSOLUTE, DataType.INT),
            TagDefinition("symbolic", "Global.Value", AddressKind.SYMBOLIC, DataType.INT),
        ]
    )

    assert [result.value for result in results] == [42, None, None]
    assert results[0].quality is ReadQuality.GOOD
    assert results[1].diagnostic_code == PLCErrorCode.INVALID_ADDRESS
    assert results[2].diagnostic_code == PLCErrorCode.INVALID_ADDRESS


def test_classic_driver_reads_marker_bool() -> None:
    parsed = parse_classic_address("M1.5", DataType.BOOL)
    fake = FakeClassicClient(
        responses={(Area.MK, parsed.byte_offset, parsed.byte_size): bytearray(b"\x20")}
    )
    driver = classic_driver(fake)
    driver.connect()

    result = driver.read_tag(
        TagDefinition("marker", "M1.5", AddressKind.ABSOLUTE, DataType.BOOL)
    )

    assert result.value is True
    assert result.quality is ReadQuality.GOOD
    assert fake.area_read_calls == [(Area.MK, 0, 1, 1)]


@pytest.mark.parametrize(
    ("address", "data_type"),
    [
        ("M0.0", DataType.BYTE),
        ("M0", DataType.BOOL),
        ("M0.8", DataType.BOOL),
        ("DB0.DBX0.0", DataType.BOOL),
        ("DB1.DBX0", DataType.BOOL),
        ("DB1.DBD0", DataType.INT),
        ("DB1.DBX0.8", DataType.BOOL),
    ],
)
def test_classic_address_rejects_unsupported_or_mismatched_forms(
    address: str, data_type: DataType
) -> None:
    with pytest.raises(ValueError):
        parse_classic_address(address, data_type)


def test_classic_connection_timeout_is_classified() -> None:
    fake = FakeClassicClient(connect_error=TimeoutError("secret details"))
    driver = classic_driver(fake)

    with pytest.raises(PLCDriverError) as raised:
        driver.connect()

    assert raised.value.code is PLCErrorCode.CONNECTION_TIMEOUT
    assert "secret details" not in str(raised.value)
    assert driver.connection_status().diagnostic_code == PLCErrorCode.CONNECTION_TIMEOUT


def test_classic_read_connection_loss_never_returns_a_value() -> None:
    fake = FakeClassicClient(read_error=ConnectionResetError("secret"))
    driver = classic_driver(fake)
    driver.connect()

    result = driver.read_tag(
        TagDefinition("pressure", "DB1.DBW0", AddressKind.ABSOLUTE, DataType.INT)
    )

    assert result.value is None
    assert result.quality is ReadQuality.COMMUNICATION_ERROR
    assert result.diagnostic_code == PLCErrorCode.CONNECTION_LOST
    assert "secret" not in str(result)
    assert driver.connection_status().state is ConnectionState.ERROR


@pytest.mark.parametrize(
    "raw",
    [
        bytearray(b"\x7f\xc0\x00\x00"),
        bytearray(b"\xff\x80\x00\x00"),
    ],
)
def test_classic_non_finite_float_is_bad_read(raw: bytearray) -> None:
    parsed = parse_classic_address("DB1.DBD0", DataType.REAL)
    fake = FakeClassicClient(responses={(1, 0, parsed.byte_size): raw})
    driver = classic_driver(fake)
    driver.connect()

    result = driver.read_tag(
        TagDefinition("level", "DB1.DBD0", AddressKind.ABSOLUTE, DataType.REAL)
    )

    assert result.value is None
    assert result.quality is ReadQuality.BAD_READ
    assert result.diagnostic_code == PLCErrorCode.INVALID_RESPONSE
