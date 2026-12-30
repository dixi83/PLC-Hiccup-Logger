"""Read-only synchronous s7commplus adapter for S7-1200 and S7-1500."""

import math
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from s7commplus import (
    Client,
    S7AuthenticationError,
    S7CertificateError,
    S7ConnectionError,
    S7Error,
    S7NotConnectedError,
    S7ProtocolError,
    S7RequestError,
    S7TimeoutError,
    S7TlsHandshakeError,
    TagResult,
)
from s7commplus.typeinfo import Softdatatype
from s7commplus.values import decode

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
from s7_logger.plc.contract import PLCConnectionConfiguration, TagDefinition
from s7_logger.plc.errors import PLCDriverConfigurationError, PLCDriverError, PLCErrorCode

_SYMBOLIC_FAMILIES = frozenset({PLCFamily.S7_1200, PLCFamily.S7_1500})
_SOFTDATATYPES = {
    DataType.BOOL: frozenset({Softdatatype.BOOL, Softdatatype.BBOOL}),
    DataType.BYTE: frozenset({Softdatatype.BYTE}),
    DataType.WORD: frozenset({Softdatatype.WORD}),
    DataType.INT: frozenset({Softdatatype.INT}),
    DataType.DWORD: frozenset({Softdatatype.DWORD}),
    DataType.DINT: frozenset({Softdatatype.DINT}),
    DataType.REAL: frozenset({Softdatatype.REAL}),
    DataType.LREAL: frozenset({Softdatatype.LREAL}),
}


class SymbolicS7Driver:
    """Expose only exact-catalog symbolic reads from synchronous s7commplus."""

    def __init__(
        self,
        configuration: PLCConnectionConfiguration,
        *,
        client_factory: Callable[[], Client] = Client,
        now_provider: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if configuration.family not in _SYMBOLIC_FAMILIES:
            raise PLCDriverConfigurationError(
                f"{configuration.family.value} is not a symbolic-S7 family"
            )
        if configuration.driver is not PLCDriver.S7COMMPLUS:
            raise PLCDriverConfigurationError(f"{configuration.family.value} requires S7COMMPLUS")
        if configuration.rack is not None or configuration.slot is not None:
            raise PLCDriverConfigurationError("S7CommPlus does not use rack or slot")
        self.configuration = configuration
        self._client_factory = client_factory
        self._now_provider = now_provider
        self._client: Client | None = None
        self._status = ConnectionStatus(ConnectionState.DISCONNECTED)

    def connect(self) -> ConnectionInfo:
        client = self._client_factory()
        self._set_status(ConnectionState.CONNECTING)
        try:
            client.connect(
                host=self.configuration.host,
                port=self.configuration.port,
                use_tls=self.configuration.tls.enabled,
                tls_cert=(
                    str(self.configuration.tls.client_certificate)
                    if self.configuration.tls.client_certificate is not None
                    else None
                ),
                tls_key=(
                    str(self.configuration.tls.client_private_key)
                    if self.configuration.tls.client_private_key is not None
                    else None
                ),
                tls_ca=(
                    str(self.configuration.tls.ca_file)
                    if self.configuration.tls.ca_file is not None
                    else None
                ),
                tls_cert_fingerprint=self.configuration.tls.certificate_fingerprint,
                username=self.configuration.authentication.username,
                password=self._password_value(),
                timeout=self.configuration.connect_timeout_seconds,
                request_timeout=self.configuration.read_timeout_seconds,
                auto_reconnect=False,
            )
        except (OSError, S7Error) as error:
            code, detail = self._connect_failure(error)
            self._set_status(
                ConnectionState.ERROR,
                diagnostic_code=code.value,
                diagnostic_detail=detail,
            )
            raise PLCDriverError(code, detail) from None
        self._client = client
        self._set_status(ConnectionState.CONNECTED)
        info = client.device_info
        return ConnectionInfo(
            family=self.configuration.family,
            driver=PLCDriver.S7COMMPLUS,
            protocol_version=f"V{client.protocol_version}" if client.protocol_version else None,
            cpu_model=info.order_number if info is not None else None,
            firmware_version=info.firmware if info is not None else None,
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
        tag_ids = [tag.tag_id for tag in tags]
        if len(tag_ids) != len(set(tag_ids)):
            return [
                self._failed_result(
                    tag,
                    PLCErrorCode.INVALID_ADDRESS,
                    "Tag IDs must be unique within one read batch",
                )
                for tag in tags
            ]
        client = self._client
        if client is None or not client.connected:
            self._set_status(
                ConnectionState.ERROR,
                diagnostic_code=PLCErrorCode.CONNECTION_LOST.value,
                diagnostic_detail="S7CommPlus is not connected",
            )
            return [
                self._failed_result(
                    tag,
                    PLCErrorCode.CONNECTION_LOST,
                    "S7CommPlus is not connected",
                )
                for tag in tags
            ]

        valid_tags: list[TagDefinition] = []
        resolved_types: dict[str, Softdatatype] = {}
        results_by_id: dict[str, TagReadResult] = {}
        for tag in tags:
            failure = self._validate_symbolic_tag(tag)
            if failure is not None:
                results_by_id[tag.tag_id] = failure
                continue
            try:
                resolved = client.resolve_tag(tag.address)
            except KeyError:
                results_by_id[tag.tag_id] = self._failed_result(
                    tag,
                    PLCErrorCode.INVALID_ADDRESS,
                    "Exact symbolic name was not found in the PLC catalog",
                )
                continue
            except (OSError, S7Error) as error:
                code, detail = self._read_failure(error)
                results_by_id[tag.tag_id] = self._record_read_failure(tag, code, detail)
                continue
            if resolved.softdatatype not in _SOFTDATATYPES[tag.data_type]:
                results_by_id[tag.tag_id] = self._failed_result(
                    tag,
                    PLCErrorCode.UNSUPPORTED_DATATYPE,
                    "Catalog datatype does not match the configured datatype",
                )
                continue
            valid_tags.append(tag)
            resolved_types[tag.tag_id] = resolved.softdatatype

        if valid_tags:
            try:
                raw_results = client.read_tags([tag.address for tag in valid_tags])
            except (OSError, S7Error) as error:
                code, detail = self._read_failure(error)
                for tag in valid_tags:
                    results_by_id[tag.tag_id] = self._record_read_failure(tag, code, detail)
            else:
                if len(raw_results) != len(valid_tags):
                    for tag in valid_tags:
                        results_by_id[tag.tag_id] = self._failed_result(
                            tag, PLCErrorCode.INVALID_RESPONSE, "Incomplete symbolic read response"
                        )
                else:
                    for tag, raw_result in zip(valid_tags, raw_results, strict=True):
                        results_by_id[tag.tag_id] = self._convert_result(
                            tag, resolved_types[tag.tag_id], raw_result
                        )
        return [results_by_id[tag.tag_id] for tag in tags]

    def connection_status(self) -> ConnectionStatus:
        if self._client is not None and not self._client.connected:
            self._set_status(
                ConnectionState.ERROR,
                diagnostic_code=PLCErrorCode.CONNECTION_LOST.value,
                diagnostic_detail="S7CommPlus connection was lost",
            )
        return self._status

    def now(self) -> datetime:
        value = self._now_provider()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("now_provider must return a timezone-aware datetime")
        return value.astimezone(UTC)

    def _validate_symbolic_tag(self, tag: TagDefinition) -> TagReadResult | None:
        if tag.address_kind is not AddressKind.SYMBOLIC:
            return self._failed_result(
                tag, PLCErrorCode.INVALID_ADDRESS, "symbolic address required"
            )
        if '"' in tag.address:
            return self._failed_result(
                tag,
                PLCErrorCode.INVALID_ADDRESS,
                "Use the exact unquoted PLC catalog name, for example "
                "Global.Sensors.303LT301.Level_M",
            )
        return None

    def _convert_result(
        self, tag: TagDefinition, softdatatype: Softdatatype, result: TagResult
    ) -> TagReadResult:
        if result.error is not None:
            code, detail = self._read_failure(result.error)
            return self._record_read_failure(tag, code, detail)
        if result.value is None:
            return self._failed_result(
                tag, PLCErrorCode.INVALID_RESPONSE, "Symbolic read returned no value"
            )
        value = decode(softdatatype, result.value)
        if not self._value_matches_type(tag.data_type, value):
            return self._failed_result(
                tag,
                PLCErrorCode.INVALID_RESPONSE,
                "Symbolic response could not be decoded as the configured datatype",
            )
        if type(value) is float and not math.isfinite(value):
            return self._failed_result(
                tag,
                PLCErrorCode.INVALID_RESPONSE,
                "Symbolic response contains a non-finite floating-point value",
            )
        observed_at = self.now()
        self._set_status(ConnectionState.CONNECTED, last_successful_read=observed_at)
        return TagReadResult(
            tag_id=tag.tag_id,
            value=value,
            data_type=tag.data_type,
            observed_at=observed_at,
            quality=ReadQuality.GOOD,
        )

    @staticmethod
    def _value_matches_type(data_type: DataType, value: Any) -> bool:
        if data_type is DataType.BOOL:
            return type(value) is bool
        if data_type in {
            DataType.BYTE,
            DataType.WORD,
            DataType.INT,
            DataType.DWORD,
            DataType.DINT,
        }:
            return type(value) is int
        return type(value) is float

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

    def _record_read_failure(
        self, tag: TagDefinition, code: PLCErrorCode, detail: str
    ) -> TagReadResult:
        self._set_status(
            ConnectionState.ERROR,
            diagnostic_code=code.value,
            diagnostic_detail=detail,
        )
        return self._failed_result(tag, code, detail)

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

    def _password_value(self) -> str | None:
        password = self.configuration.authentication.password
        return password.get_secret_value() if password is not None else None

    @staticmethod
    def _connect_failure(error: OSError | S7Error) -> tuple[PLCErrorCode, str]:
        if isinstance(error, (TimeoutError, S7TimeoutError)):
            return PLCErrorCode.CONNECTION_TIMEOUT, "S7CommPlus connection timed out"
        if isinstance(error, ConnectionRefusedError):
            return PLCErrorCode.CONNECTION_REFUSED, "S7CommPlus connection was refused"
        if isinstance(error, S7AuthenticationError):
            return PLCErrorCode.AUTHENTICATION_FAILED, "S7CommPlus authentication failed"
        if isinstance(error, (S7TlsHandshakeError, S7CertificateError)):
            return (
                PLCErrorCode.TLS_SECURITY_REQUIREMENT,
                "The PLC requires additional TLS or certificate configuration",
            )
        return PLCErrorCode.PLC_COMMUNICATION_ERROR, "Unable to establish S7CommPlus connection"

    @staticmethod
    def _read_failure(error: Exception) -> tuple[PLCErrorCode, str]:
        if isinstance(error, (TimeoutError, S7TimeoutError)):
            return PLCErrorCode.CONNECTION_TIMEOUT, "S7CommPlus read timed out"
        if isinstance(error, (S7NotConnectedError, ConnectionResetError, BrokenPipeError)):
            return PLCErrorCode.CONNECTION_LOST, "S7CommPlus connection was lost"
        if isinstance(error, S7AuthenticationError):
            return PLCErrorCode.AUTHENTICATION_FAILED, "S7CommPlus authentication failed"
        if isinstance(error, (S7TlsHandshakeError, S7CertificateError)):
            return (
                PLCErrorCode.TLS_SECURITY_REQUIREMENT,
                "The PLC requires additional TLS or certificate configuration",
            )
        if isinstance(error, S7ProtocolError):
            return PLCErrorCode.INVALID_RESPONSE, "Invalid S7CommPlus protocol response"
        if isinstance(error, S7RequestError):
            return PLCErrorCode.PLC_COMMUNICATION_ERROR, "S7CommPlus PLC read failed"
        if isinstance(error, S7ConnectionError):
            return PLCErrorCode.CONNECTION_LOST, "S7CommPlus connection failed"
        return PLCErrorCode.PLC_COMMUNICATION_ERROR, "S7CommPlus read failed"
