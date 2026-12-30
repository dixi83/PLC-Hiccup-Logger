"""Narrow read-only PLC communication boundary."""

from s7_logger.plc.contract import (
    PLCAuthentication,
    PLCConnectionConfiguration,
    PLCReadDriver,
    PLCSecret,
    PLCTlsConfiguration,
    TagDefinition,
)
from s7_logger.plc.errors import PLCDriverConfigurationError, PLCDriverError, PLCErrorCode
from s7_logger.plc.factory import create_plc_driver

__all__ = [
    "PLCAuthentication",
    "PLCConnectionConfiguration",
    "PLCDriverConfigurationError",
    "PLCDriverError",
    "PLCErrorCode",
    "PLCReadDriver",
    "PLCSecret",
    "PLCTlsConfiguration",
    "TagDefinition",
    "create_plc_driver",
]
