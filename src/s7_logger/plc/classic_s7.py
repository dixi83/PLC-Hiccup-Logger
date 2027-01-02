"""Read-only python-snap7 adapter for S7-300 and S7-400."""

import math
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

import s7  # type: ignore[import-untyped]
from s7.error import (  # type: ignore[import-untyped]
    S7ConnectionError,
    S7Error,
    S7TimeoutError,
)
from snap7 import util
from snap7.type import Area, Parameter

from s7_logger.domain import (
    ConnectionInfo,
    ConnectionState,
    ConnectionStatus,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
    TagReadResult,
)
from s7_logger.plc.classic_address import ClassicS7Address, parse_classic_address
from s7_logger.plc.contract import PLCConnectionConfiguration, TagDefinition
from s7_logger.plc.errors import PLCDriverConfigurationError, PLCDriverError, PLCErrorCode

_CLASSIC_FAMILIES = frozenset({PLCFamily.S7_300, PLCFamily.S7_400})


class ClassicS7Driver:
    """Expose only supported classic-S7 read operations from python-snap7."""

    def __init__(
        self,
        configuration: PLCConnectionConfiguration,
        *,
        client_factory: Callable[[], s7.Client] = s7.Client,
        now_provider: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if configuration.family not in _CLASSIC_FAMILIES:
            raise PLCDriverConfigurationError(
                f"{configuration.family.value} is not a classic-S7 family"
            )
        if configuration.driver is not PLCDriver.CLASSIC_S7:
            raise PLCDriverConfigurationError(f"{configuration.family.value} requires CLASSIC_S7")
        if configuration.rack is None or configuration.slot is None:
            raise PLCDriverConfigurationError("classic S7 requires rack and slot")
        if configuration.rack < 0 or configuration.slot < 0:
            raise PLCDriverConfigurationError("rack and slot must be non-negative")
        if (
            configuration.authentication.password is not None
            or configuration.authentication.username
            or configuration.tls.enabled
        ):
            raise PLCDriverConfigurationError(
                "classic S7 credentials and TLS are not supported by this driver"
            )
        self.configuration = configuration
        self._client_factory = client_factory
        self._now_provider = now_provider
        self._client: s7.Client | None = None
        self._status = ConnectionStatus(ConnectionState.DISCONNECTED)

    def connect(self) -> ConnectionInfo:
        client = self._client_factory()
        timeout_ms = max(1, round(self.configuration.connect_timeout_seconds * 1000))
        read_timeout_ms = max(1, round(self.configuration.read_timeout_seconds * 1000))
        client.set_param(Parameter.PingTimeout, timeout_ms)
        client.set_param(Parameter.SendTimeout, read_timeout_ms)
        client.set_param(Parameter.RecvTimeout, read_timeout_ms)
        self._set_status(ConnectionState.CONNECTING)
        try:
            client.connect(
                self.configuration.host,
                self.configuration.rack or 0,
                self.configuration.slot or 0,
                self.configuration.port,
            )
        except (OSError, S7Error) as error:
            failure = self._connect_error(error)
            self._set_status(
                ConnectionState.ERROR,
                diagnostic_code=failure.code.value,
                diagnostic_detail=str(failure),
            )
            raise failure from None
        self._client = client
        self._set_status(ConnectionState.CONNECTED)
        try:
            cpu_info = client.get_cpu_info()
        except (OSError, S7Error):
            cpu_model = None
        else:
            cpu_model = self._decode_cpu_text(cpu_info.ModuleTypeName)
        return ConnectionInfo(
            family=self.configuration.family,
            driver=PLCDriver.CLASSIC_S7,
            cpu_model=cpu_model,
            firmware_version=None,
        )

    def disconnect(self) -> None:
        if self._client is None:
            self._set_status(ConnectionState.DISCONNECTED)
            return
        client = self._client
        self._client = None
        try:
            client.disconnect()
        finally:
            self._set_status(ConnectionState.DISCONNECTED)

    def read_tag(self, tag: TagDefinition) -> TagReadResult:
        return self.read_tags([tag])[0]

    def read_tags(self, tags: Sequence[TagDefinition]) -> list[TagReadResult]:
        return [self._read_one(tag) for tag in tags]

    def connection_status(self) -> ConnectionStatus:
        if self._client is not None and not self._client.get_connected():
            self._set_status(
                ConnectionState.ERROR,
                diagnostic_code=PLCErrorCode.CONNECTION_LOST.value,
                diagnostic_detail="PLC connection was lost",
            )
        return self._status

    def now(self) -> datetime:
        value = self._now_provider()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("now_provider must return a timezone-aware datetime")
        return value.astimezone(UTC)

    def _read_one(self, tag: TagDefinition) -> TagReadResult:
        if tag.address_kind.value != "ABSOLUTE":
            return self._failed_result(
                tag, PLCErrorCode.INVALID_ADDRESS, "absolute address required"
            )
        try:
            address = parse_classic_address(tag.address, tag.data_type)
        except ValueError as error:
            return self._failed_result(
                tag,
                PLCErrorCode.INVALID_ADDRESS,
                f"Invalid classic-S7 address: {error}",
            )
        client = self._require_connected(tag)
        if client is None:
            return self._failed_result(tag, PLCErrorCode.CONNECTION_LOST, "PLC is not connected")
        try:
            if address.area == "DB":
                if address.db_number is None:
                    raise ValueError("DB address is missing its database number")
                raw = client.db_read(address.db_number, address.byte_offset, address.byte_size)
            else:
                raw = client.read_area(Area.MK, 0, address.byte_offset, address.byte_size)
            value = self._decode_value(raw, address, tag.data_type)
        except TimeoutError:
            return self._record_read_failure(
                tag, PLCErrorCode.CONNECTION_TIMEOUT, "Classic-S7 read timed out"
            )
        except (OSError, S7ConnectionError):
            return self._record_read_failure(
                tag, PLCErrorCode.CONNECTION_LOST, "Classic-S7 connection was lost"
            )
        except S7TimeoutError:
            return self._record_read_failure(
                tag, PLCErrorCode.CONNECTION_TIMEOUT, "Classic-S7 read timed out"
            )
        except S7Error:
            return self._record_read_failure(
                tag, PLCErrorCode.PLC_COMMUNICATION_ERROR, "Classic-S7 read failed"
            )
        except ValueError:
            return self._failed_result(
                tag, PLCErrorCode.INVALID_RESPONSE, "Classic-S7 response length was invalid"
            )
        if type(value) is float and not math.isfinite(value):
            return self._failed_result(
                tag,
                PLCErrorCode.INVALID_RESPONSE,
                "Classic-S7 response contains a non-finite floating-point value",
            )
        observed_at = self.now()
        self._set_status(
            ConnectionState.CONNECTED,
            last_successful_read=observed_at,
        )
        return TagReadResult(
            tag_id=tag.tag_id,
            value=value,
            data_type=tag.data_type,
            observed_at=observed_at,
            quality=ReadQuality.GOOD,
        )

    @staticmethod
    def _decode_value(
        raw: bytearray, address: ClassicS7Address, data_type: DataType
    ) -> bool | int | float:
        if len(raw) != address.byte_size:
            raise ValueError("invalid response length")
        if data_type is DataType.BOOL:
            return util.get_bool(raw, 0, address.bit_offset or 0)
        if data_type is DataType.BYTE:
            return util.get_byte(raw, 0)
        if data_type is DataType.WORD:
            return util.get_word(raw, 0)
        if data_type is DataType.INT:
            return util.get_int(raw, 0)
        if data_type is DataType.DWORD:
            return util.get_dword(raw, 0)
        if data_type is DataType.DINT:
            return util.get_dint(raw, 0)
        if data_type is DataType.REAL:
            return util.get_real(raw, 0)
        if data_type is DataType.LREAL:
            return util.get_lreal(raw, 0)
        raise ValueError(f"unsupported datatype {data_type.value}")

    def _require_connected(self, tag: TagDefinition) -> s7.Client | None:
        if self._client is None or not self._client.get_connected():
            self._status = self._failed_status(
                tag, PLCErrorCode.CONNECTION_LOST, "PLC is not connected"
            )
            return None
        return self._client

    def _record_read_failure(
        self, tag: TagDefinition, code: PLCErrorCode, detail: str
    ) -> TagReadResult:
        self._status = self._failed_status(tag, code, detail)
        return self._failed_result(tag, code, detail)

    def _failed_result(self, tag: TagDefinition, code: PLCErrorCode, detail: str) -> TagReadResult:
        quality = (
            ReadQuality.COMMUNICATION_ERROR
            if code
            in {
                PLCErrorCode.CONNECTION_TIMEOUT,
                PLCErrorCode.CONNECTION_REFUSED,
                PLCErrorCode.CONNECTION_LOST,
                PLCErrorCode.PLC_COMMUNICATION_ERROR,
            }
            else ReadQuality.BAD_READ
        )
        return TagReadResult(
            tag_id=tag.tag_id,
            value=None,
            data_type=tag.data_type,
            observed_at=self.now(),
            quality=quality,
            diagnostic_code=code.value,
            diagnostic_detail=detail,
        )

    def _failed_status(
        self, tag: TagDefinition, code: PLCErrorCode, detail: str
    ) -> ConnectionStatus:
        del tag
        return ConnectionStatus(
            state=ConnectionState.ERROR,
            last_successful_read=self._status.last_successful_read,
            diagnostic_code=code.value,
            diagnostic_detail=detail,
        )

    def _set_status(
        self,
        state: ConnectionState,
        diagnostic_code: str | None = None,
        diagnostic_detail: str | None = None,
        *,
        last_successful_read: datetime | None = None,
    ) -> None:
        self._status = ConnectionStatus(
            state=state,
            last_successful_read=(
                last_successful_read
                if last_successful_read is not None
                else self._status.last_successful_read
            ),
            diagnostic_code=diagnostic_code,
            diagnostic_detail=diagnostic_detail,
        )

    @staticmethod
    def _connect_error(error: OSError | S7Error) -> PLCDriverError:
        if isinstance(error, (TimeoutError, S7TimeoutError)):
            return PLCDriverError(
                PLCErrorCode.CONNECTION_TIMEOUT, "Classic-S7 connection timed out"
            )
        if isinstance(error, ConnectionRefusedError):
            return PLCDriverError(
                PLCErrorCode.CONNECTION_REFUSED, "Classic-S7 connection was refused"
            )
        return PLCDriverError(
            PLCErrorCode.PLC_COMMUNICATION_ERROR,
            "Unable to establish classic-S7 connection",
        )

    @staticmethod
    def _decode_cpu_text(value: bytes) -> str | None:
        if not isinstance(value, bytes):
            return None
        decoded = value.split(b"\0", 1)[0].decode("ascii", errors="replace").strip()
        return decoded or None
