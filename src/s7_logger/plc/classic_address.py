"""Parser and datatype constraints for supported classic-S7 DB addresses."""

import re
from dataclasses import dataclass

from s7_logger.domain import DataType

_ADDRESS_PATTERN = re.compile(
    r"^DB(?P<db>\d+)\.(?P<form>DBX|DBB|DBW|DBD)(?P<offset>\d+)"
    r"(?:\.(?P<bit>[0-7]))?$",
    re.IGNORECASE,
)

_BYTE_SIZES = {
    DataType.BOOL: 1,
    DataType.BYTE: 1,
    DataType.WORD: 2,
    DataType.INT: 2,
    DataType.DWORD: 4,
    DataType.DINT: 4,
    DataType.REAL: 4,
    DataType.LREAL: 8,
}

_COMPATIBLE_FORMS = {
    DataType.BOOL: frozenset({"DBX"}),
    DataType.BYTE: frozenset({"DBB"}),
    DataType.WORD: frozenset({"DBW"}),
    DataType.INT: frozenset({"DBW"}),
    DataType.DWORD: frozenset({"DBD"}),
    DataType.DINT: frozenset({"DBD"}),
    DataType.REAL: frozenset({"DBD"}),
    DataType.LREAL: frozenset({"DBD"}),
}


@dataclass(frozen=True, slots=True)
class ClassicS7Address:
    """Parsed DB-only classic-S7 address."""

    db_number: int
    byte_offset: int
    bit_offset: int | None
    byte_size: int


def parse_classic_address(address: str, data_type: DataType) -> ClassicS7Address:
    """Parse the supported DB grammar and enforce datatype/form compatibility."""
    match = _ADDRESS_PATTERN.fullmatch(address.strip())
    if match is None:
        raise ValueError("expected DBn.DBX/DBB/DBW/DBD address")
    form = str(match.group("form")).upper()
    bit_text = match.group("bit")
    if data_type not in _COMPATIBLE_FORMS:
        raise ValueError(f"unsupported datatype {data_type.value}")
    if form not in _COMPATIBLE_FORMS[data_type]:
        compatible_forms = " or ".join(sorted(_COMPATIBLE_FORMS[data_type]))
        raise ValueError(f"{data_type.value} requires {compatible_forms}")
    if data_type is DataType.BOOL:
        if bit_text is None:
            raise ValueError("BOOL address requires a bit in range 0-7")
        bit_offset = int(bit_text)
    else:
        if bit_text is not None:
            raise ValueError(f"{data_type.value} address must not contain a bit")
        bit_offset = None
    db_number = int(match.group("db"))
    byte_offset = int(match.group("offset"))
    if not 1 <= db_number <= 65_535:
        raise ValueError("DB number must be between 1 and 65535")
    return ClassicS7Address(
        db_number=db_number,
        byte_offset=byte_offset,
        bit_offset=bit_offset,
        byte_size=_BYTE_SIZES[data_type],
    )
