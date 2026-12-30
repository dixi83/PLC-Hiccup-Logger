import pytest

from s7_logger.domain import PLCDriver, PLCFamily
from s7_logger.plc import (
    PLCConnectionConfiguration,
    PLCDriverConfigurationError,
    create_plc_driver,
)
from s7_logger.plc.classic_s7 import ClassicS7Driver
from s7_logger.plc.symbolic_s7 import SymbolicS7Driver


@pytest.mark.parametrize(
    ("family", "driver", "expected_type", "rack", "slot"),
    [
        (PLCFamily.S7_300, PLCDriver.CLASSIC_S7, ClassicS7Driver, 0, 2),
        (PLCFamily.S7_400, PLCDriver.CLASSIC_S7, ClassicS7Driver, 0, 3),
        (PLCFamily.S7_1200, PLCDriver.S7COMMPLUS, SymbolicS7Driver, None, None),
        (PLCFamily.S7_1500, PLCDriver.S7COMMPLUS, SymbolicS7Driver, None, None),
    ],
)
def test_factory_selects_exact_family_driver(
    family: PLCFamily,
    driver: PLCDriver,
    expected_type: type[ClassicS7Driver] | type[SymbolicS7Driver],
    rack: int | None,
    slot: int | None,
) -> None:
    driver_instance = create_plc_driver(
        PLCConnectionConfiguration(
            family=family,
            driver=driver,
            host="plc.example.test",
            rack=rack,
            slot=slot,
        )
    )

    assert isinstance(driver_instance, expected_type)


@pytest.mark.parametrize(
    ("family", "driver"),
    [
        (PLCFamily.S7_300, PLCDriver.S7COMMPLUS),
        (PLCFamily.S7_400, PLCDriver.S7COMMPLUS),
        (PLCFamily.S7_1200, PLCDriver.CLASSIC_S7),
        (PLCFamily.S7_1500, PLCDriver.CLASSIC_S7),
    ],
)
def test_factory_rejects_invalid_family_driver_combinations(
    family: PLCFamily, driver: PLCDriver
) -> None:
    with pytest.raises(PLCDriverConfigurationError, match="requires"):
        create_plc_driver(
            PLCConnectionConfiguration(
                family=family,
                driver=driver,
                host="plc.example.test",
            )
        )
