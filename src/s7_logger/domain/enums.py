"""Closed protocol-independent domain enums."""

from enum import StrEnum


class PLCFamily(StrEnum):
    """Siemens PLC families supported by the project."""

    S7_300 = "S7-300"
    S7_400 = "S7-400"
    S7_1200 = "S7-1200"
    S7_1500 = "S7-1500"


class PLCDriver(StrEnum):
    """Approved read-oriented communication drivers."""

    CLASSIC_S7 = "CLASSIC_S7"
    S7COMMPLUS = "S7COMMPLUS"


class AddressKind(StrEnum):
    """Supported forms of manually configured tag addresses."""

    ABSOLUTE = "ABSOLUTE"
    SYMBOLIC = "SYMBOLIC"


class DataType(StrEnum):
    """PLC datatypes in the initial product scope."""

    BOOL = "BOOL"
    BYTE = "BYTE"
    WORD = "WORD"
    INT = "INT"
    DWORD = "DWORD"
    DINT = "DINT"
    REAL = "REAL"
    LREAL = "LREAL"


class ReadQuality(StrEnum):
    """Quality of an attempted tag read."""

    GOOD = "GOOD"
    BAD_READ = "BAD_READ"
    COMMUNICATION_ERROR = "COMMUNICATION_ERROR"


class ConnectionState(StrEnum):
    """Application-level PLC connection states."""

    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    ERROR = "ERROR"
