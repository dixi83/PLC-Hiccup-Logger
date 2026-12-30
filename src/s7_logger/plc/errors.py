"""Safe, protocol-independent PLC communication errors."""

from enum import StrEnum


class PLCErrorCode(StrEnum):
    """Stable categories for connection and read failures."""

    CONNECTION_TIMEOUT = "CONNECTION_TIMEOUT"
    CONNECTION_REFUSED = "CONNECTION_REFUSED"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    TLS_SECURITY_REQUIREMENT = "TLS_SECURITY_REQUIREMENT"
    INVALID_ADDRESS = "INVALID_ADDRESS"
    UNSUPPORTED_DATATYPE = "UNSUPPORTED_DATATYPE"
    PLC_COMMUNICATION_ERROR = "PLC_COMMUNICATION_ERROR"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    CONNECTION_LOST = "CONNECTION_LOST"


class PLCDriverError(RuntimeError):
    """A sanitized driver error safe for logs and user-facing diagnostics."""

    def __init__(self, code: PLCErrorCode, message: str) -> None:
        self.code = code
        super().__init__(message)


class PLCDriverConfigurationError(ValueError):
    """Raised when an invalid driver or protocol combination is requested."""
