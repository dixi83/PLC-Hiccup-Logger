"""Validated JSON shapes exposed by the application API."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from s7_logger.domain import AddressKind, DataType, PLCDriver, PLCFamily, ReadQuality
from s7_logger.domain.enums import ConnectionState
from s7_logger.persistence import LogSessionStatus


class LoginInput(BaseModel):
    username: str
    password: str


class PasswordChangeInput(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12)


class PLCConnectionInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    host: str = Field(min_length=1, max_length=255)
    plc_family: PLCFamily
    communication_driver: PLCDriver
    rack: int | None = Field(default=None, ge=0, le=32_767)
    slot: int | None = Field(default=None, ge=0, le=32_767)
    poll_interval_ms: int = Field(default=1000, gt=0)
    enabled: bool = True
    credential_username: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=1)
    clear_password: bool = False


class TagInput(BaseModel):
    plc_connection_id: UUID
    name: str = Field(min_length=1, max_length=100)
    address_or_symbolic_path: str = Field(min_length=1, max_length=500)
    address_kind: AddressKind
    data_type: DataType
    description: str | None = None
    enabled: bool = True


class GraphSeriesInput(BaseModel):
    tag_id: UUID
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    sort_order: int = Field(default=0, ge=0)


class GraphInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    sort_order: int = Field(default=0, ge=0)
    series: list[GraphSeriesInput] = Field(default_factory=list)


class ConnectionStatusResponse(BaseModel):
    state: ConnectionState
    last_successful_read: datetime | None
    diagnostic_code: str | None
    diagnostic_detail: str | None
    updated_at: datetime


class PLCConnectionResponse(BaseModel):
    id: UUID
    name: str
    host: str
    plc_family: PLCFamily
    communication_driver: PLCDriver
    rack: int | None
    slot: int | None
    poll_interval_ms: int
    enabled: bool
    credential_username: str | None
    has_password: bool
    status: ConnectionStatusResponse


class TagResponse(BaseModel):
    id: UUID
    plc_connection_id: UUID
    name: str
    address_or_symbolic_path: str
    address_kind: AddressKind
    data_type: DataType
    description: str | None
    enabled: bool


class GraphSeriesResponse(BaseModel):
    id: UUID
    tag_id: UUID
    color: str
    sort_order: int


class GraphResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    sort_order: int
    series: list[GraphSeriesResponse]


class LogSessionResponse(BaseModel):
    id: UUID
    started_at: datetime
    ended_at: datetime | None
    status: LogSessionStatus
    notes: str | None


class MeasurementResponse(BaseModel):
    id: int
    observed_at: datetime
    tag_id: UUID
    value: float | None
    quality: ReadQuality
    diagnostic_code: str | None
    diagnostic_detail: str | None


class MeasurementPageResponse(BaseModel):
    session: LogSessionResponse
    measurements: list[MeasurementResponse]
    sampled: bool


class LoggerStatusResponse(BaseModel):
    desired_state: LogSessionStatus
    active_session: LogSessionResponse | None
    connections: list[PLCConnectionResponse]


class AdminResponse(BaseModel):
    username: str
    must_change_password: bool
