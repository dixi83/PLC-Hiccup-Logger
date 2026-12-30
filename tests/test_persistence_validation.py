from uuid import uuid4

import pytest

from s7_logger.domain import AddressKind, DataType, PLCDriver, PLCFamily
from s7_logger.persistence import (
    PersistenceValidationError,
    PLCConnectionSpec,
    TagSpec,
)


@pytest.mark.parametrize(
    ("family", "driver"),
    [
        (PLCFamily.S7_300, PLCDriver.S7COMMPLUS),
        (PLCFamily.S7_400, PLCDriver.S7COMMPLUS),
        (PLCFamily.S7_1200, PLCDriver.CLASSIC_S7),
        (PLCFamily.S7_1500, PLCDriver.CLASSIC_S7),
    ],
)
def test_connection_spec_enforces_protocol_mapping(family: PLCFamily, driver: PLCDriver) -> None:
    with pytest.raises(PersistenceValidationError, match="requires"):
        PLCConnectionSpec(
            name="PLC 1",
            host="192.0.2.1",
            plc_family=family,
            communication_driver=driver,
            rack=0,
            slot=3,
        )


@pytest.mark.parametrize("poll_interval_ms", [0, -1, True, 1.5])
def test_connection_spec_requires_positive_integer_poll_interval(
    poll_interval_ms: int,
) -> None:
    with pytest.raises(PersistenceValidationError, match="poll_interval_ms"):
        PLCConnectionSpec(
            name="PLC 1",
            host="plc.example.test",
            plc_family=PLCFamily.S7_400,
            communication_driver=PLCDriver.CLASSIC_S7,
            rack=0,
            slot=3,
            poll_interval_ms=poll_interval_ms,
        )


def test_connection_spec_rejects_rack_and_slot_for_s7commplus() -> None:
    with pytest.raises(PersistenceValidationError, match="rack or slot"):
        PLCConnectionSpec(
            name="PLC 1",
            host="plc.example.test",
            plc_family=PLCFamily.S7_1500,
            communication_driver=PLCDriver.S7COMMPLUS,
            rack=0,
            slot=1,
        )


def test_specs_normalize_user_text_without_accepting_empty_required_values() -> None:
    tag = TagSpec(
        plc_connection_id=uuid4(),
        name=" Tank Level ",
        address_or_symbolic_path=" Global.Tank.Level ",
        address_kind=AddressKind.SYMBOLIC,
        data_type=DataType.REAL,
        description="   ",
    )

    assert tag.name == "Tank Level"
    assert tag.address_or_symbolic_path == "Global.Tank.Level"
    assert tag.description is None

    with pytest.raises(PersistenceValidationError, match="name"):
        TagSpec(
            plc_connection_id=uuid4(),
            name=" ",
            address_or_symbolic_path="DB1.DBW0",
            address_kind=AddressKind.ABSOLUTE,
            data_type=DataType.INT,
        )
