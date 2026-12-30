from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone

import pytest

from s7_logger.domain import (
    AddressKind,
    ConnectionInfo,
    ConnectionState,
    ConnectionStatus,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
    TagReadResult,
)
from s7_logger.domain.models import DomainValidationError


def test_closed_domain_enums_match_supported_scope() -> None:
    assert {item.value for item in PLCFamily} == {"S7-300", "S7-400", "S7-1200", "S7-1500"}
    assert {item.value for item in PLCDriver} == {"CLASSIC_S7", "S7COMMPLUS"}
    assert {item.value for item in AddressKind} == {"ABSOLUTE", "SYMBOLIC"}
    assert {item.value for item in DataType} == {
        "BOOL",
        "BYTE",
        "WORD",
        "INT",
        "DWORD",
        "DINT",
        "REAL",
        "LREAL",
    }


def test_result_rejects_raw_values_outside_closed_enums() -> None:
    with pytest.raises(DomainValidationError, match="must be a DataType"):
        TagReadResult(
            tag_id="temperature",
            value=21.5,
            data_type="REAL",  # type: ignore[arg-type]
            observed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
            quality=ReadQuality.GOOD,
        )

    with pytest.raises(DomainValidationError, match="must be a ReadQuality"):
        TagReadResult(
            tag_id="temperature",
            value=None,
            data_type=DataType.REAL,
            observed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
            quality="BAD_READ",  # type: ignore[arg-type]
        )

    with pytest.raises(DomainValidationError, match="must be a PLCFamily"):
        ConnectionInfo(
            family="S7-1500",  # type: ignore[arg-type]
            driver=PLCDriver.S7COMMPLUS,
        )


@pytest.mark.parametrize(
    ("data_type", "value"),
    [
        (DataType.BOOL, True),
        (DataType.BYTE, 255),
        (DataType.WORD, 65_535),
        (DataType.INT, -32_768),
        (DataType.DWORD, 4_294_967_295),
        (DataType.DINT, -2_147_483_648),
        (DataType.REAL, 1.5),
        (DataType.LREAL, -1.25),
    ],
)
def test_good_reads_accept_supported_values(data_type: DataType, value: bool | int | float) -> None:
    result = TagReadResult(
        tag_id="temperature",
        value=value,
        data_type=data_type,
        observed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
        quality=ReadQuality.GOOD,
    )

    assert result.value == value


def test_tag_result_normalizes_observation_timestamp_to_utc() -> None:
    source_time = datetime(
        2026,
        1,
        2,
        12,
        0,
        tzinfo=timezone(timedelta(hours=2)),
    )

    result = TagReadResult(
        tag_id="temperature",
        value=21.5,
        data_type=DataType.REAL,
        observed_at=source_time,
        quality=ReadQuality.GOOD,
    )

    assert result.observed_at == datetime(2026, 1, 2, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("data_type", "value"),
    [
        (DataType.BOOL, 1),
        (DataType.BYTE, -1),
        (DataType.BYTE, 256),
        (DataType.WORD, 65_536),
        (DataType.INT, 32_768),
        (DataType.DWORD, -1),
        (DataType.DINT, 2_147_483_648),
        (DataType.REAL, 1),
        (DataType.LREAL, float("inf")),
        (DataType.REAL, float("nan")),
    ],
)
def test_good_reads_reject_values_incompatible_with_declared_type(
    data_type: DataType,
    value: bool | int | float,
) -> None:
    with pytest.raises(DomainValidationError):
        TagReadResult(
            tag_id="temperature",
            value=value,
            data_type=data_type,
            observed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
            quality=ReadQuality.GOOD,
        )


def test_good_read_requires_value() -> None:
    with pytest.raises(DomainValidationError, match="must contain a value"):
        TagReadResult(
            tag_id="temperature",
            value=None,
            data_type=DataType.REAL,
            observed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
            quality=ReadQuality.GOOD,
        )


def test_failed_read_cannot_fabricate_value() -> None:
    with pytest.raises(DomainValidationError, match="must not contain a value"):
        TagReadResult(
            tag_id="temperature",
            value=0.0,
            data_type=DataType.REAL,
            observed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
            quality=ReadQuality.COMMUNICATION_ERROR,
        )


def test_read_result_rejects_naive_timestamp_and_empty_identity() -> None:
    with pytest.raises(DomainValidationError, match="timezone-aware"):
        TagReadResult(
            tag_id="temperature",
            value=21.5,
            data_type=DataType.REAL,
            observed_at=datetime(2026, 1, 2, 12, 0),
            quality=ReadQuality.GOOD,
        )

    with pytest.raises(DomainValidationError, match="tag_id"):
        TagReadResult(
            tag_id=" ",
            value=21.5,
            data_type=DataType.REAL,
            observed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
            quality=ReadQuality.GOOD,
        )


def test_connection_models_are_sanitized_and_utc_normalized() -> None:
    info = ConnectionInfo(
        family=PLCFamily.S7_1500,
        driver=PLCDriver.S7COMMPLUS,
        protocol_version=" V2 ",
        cpu_model=" CPU 1516F ",
        firmware_version=" 3.1 ",
    )
    status = ConnectionStatus(
        state=ConnectionState.CONNECTED,
        last_successful_read=datetime(
            2026,
            1,
            2,
            12,
            0,
            tzinfo=timezone(timedelta(hours=1)),
        ),
        diagnostic_code=" READ_OK ",
    )

    assert info.protocol_version == "V2"
    assert info.cpu_model == "CPU 1516F"
    assert info.firmware_version == "3.1"
    assert status.last_successful_read == datetime(
        2026,
        1,
        2,
        11,
        0,
        tzinfo=UTC,
    )
    assert status.diagnostic_code == "READ_OK"


def test_domain_results_are_immutable() -> None:
    result = TagReadResult(
        tag_id="temperature",
        value=21.5,
        data_type=DataType.REAL,
        observed_at=datetime(2026, 1, 2, 12, 0, tzinfo=UTC),
        quality=ReadQuality.GOOD,
    )

    with pytest.raises(FrozenInstanceError):
        result.value = 22.5  # type: ignore[misc]
