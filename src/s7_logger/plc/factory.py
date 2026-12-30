"""Closed factory for read-only PLC driver selection."""

from collections.abc import Callable
from datetime import datetime
from typing import TypeAlias

from s7_logger.domain import PLCDriver, PLCFamily
from s7_logger.plc.classic_s7 import ClassicS7Driver
from s7_logger.plc.contract import PLCConnectionConfiguration
from s7_logger.plc.errors import PLCDriverConfigurationError
from s7_logger.plc.symbolic_s7 import SymbolicS7Driver

PLCDriverInstance: TypeAlias = ClassicS7Driver | SymbolicS7Driver

_FAMILY_DRIVERS = {
    PLCFamily.S7_300: PLCDriver.CLASSIC_S7,
    PLCFamily.S7_400: PLCDriver.CLASSIC_S7,
    PLCFamily.S7_1200: PLCDriver.S7COMMPLUS,
    PLCFamily.S7_1500: PLCDriver.S7COMMPLUS,
}


def create_plc_driver(
    configuration: PLCConnectionConfiguration,
    *,
    now_provider: Callable[[], datetime] | None = None,
) -> PLCDriverInstance:
    """Construct exactly the approved driver for a PLC family."""
    expected = _FAMILY_DRIVERS.get(configuration.family)
    if expected is None:
        raise PLCDriverConfigurationError("Unsupported PLC family")
    if configuration.driver is not expected:
        raise PLCDriverConfigurationError(f"{configuration.family.value} requires {expected.value}")
    if now_provider is not None:
        if expected is PLCDriver.CLASSIC_S7:
            return ClassicS7Driver(configuration, now_provider=now_provider)
        return SymbolicS7Driver(configuration, now_provider=now_provider)
    if expected is PLCDriver.CLASSIC_S7:
        return ClassicS7Driver(configuration)
    return SymbolicS7Driver(configuration)
