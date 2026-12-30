"""SQLAlchemy mappings for the Phase 1 metadata schema."""

from datetime import datetime
from enum import StrEnum
from typing import Final, TypeVar
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from s7_logger.domain.enums import (
    AddressKind,
    ConnectionState,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
)
from s7_logger.persistence.session_types import LogSessionStatus

_DomainEnum = TypeVar("_DomainEnum", bound=StrEnum)
_NOW_DEFAULT: Final = text("CURRENT_TIMESTAMP")


class Base(DeclarativeBase):
    """Base for all persistence models."""


def _enum_values(enum_type: type[_DomainEnum]) -> list[str]:
    return [item.value for item in enum_type]


def _enum(column_name: str, enum_type: type[_DomainEnum]) -> Enum:
    return Enum(
        enum_type,
        name=f"ck_{column_name}",
        values_callable=_enum_values,
        native_enum=False,
        validate_strings=True,
    )


class AppUser(Base):
    """Local application account metadata."""

    __tablename__ = "app_user"
    __table_args__ = (
        CheckConstraint(
            "length(trim(username)) > 0",
            name="ck_app_user_username_not_empty",
        ),
        CheckConstraint(
            "length(trim(password_hash)) > 0",
            name="ck_app_user_password_hash_not_empty",
        ),
        UniqueConstraint("username", name="uq_app_user_username"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(100), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text(), nullable=False)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean(), nullable=False, default=True, server_default=true()
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean(), nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )


class AppSession(Base):
    """Opaque, expiring administrator login session."""

    __tablename__ = "app_session"
    __table_args__ = (
        CheckConstraint(
            "length(token_hash) = 64",
            name="ck_app_session_token_hash_length",
        ),
        Index("ix_app_session_expires_at", "expires_at"),
    )

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(),
        ForeignKey("app_user.id", ondelete="CASCADE"),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )


class PLCConnection(Base):
    """Manually configured PLC endpoint and polling settings."""

    __tablename__ = "plc_connection"
    __table_args__ = (
        CheckConstraint(
            "((plc_family IN ('S7-300', 'S7-400') "
            "AND communication_driver = 'CLASSIC_S7') OR "
            "(plc_family IN ('S7-1200', 'S7-1500') "
            "AND communication_driver = 'S7COMMPLUS'))",
            name="ck_plc_connection_family_driver",
        ),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_plc_connection_name_not_empty",
        ),
        CheckConstraint(
            "length(trim(host)) > 0",
            name="ck_plc_connection_host_not_empty",
        ),
        CheckConstraint(
            "poll_interval_ms > 0",
            name="ck_plc_connection_poll_interval_positive",
        ),
        CheckConstraint(
            "rack IS NULL OR rack >= 0",
            name="ck_plc_connection_rack_nonnegative",
        ),
        CheckConstraint(
            "slot IS NULL OR slot >= 0",
            name="ck_plc_connection_slot_nonnegative",
        ),
        CheckConstraint(
            "encrypted_password IS NULL OR length(trim(encrypted_password)) > 0",
            name="ck_plc_connection_password_envelope_not_empty",
        ),
        UniqueConstraint("name", name="uq_plc_connection_name"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    host: Mapped[str] = mapped_column(String(255), nullable=False)
    plc_family: Mapped[PLCFamily] = mapped_column(_enum("plc_family", PLCFamily), nullable=False)
    communication_driver: Mapped[PLCDriver] = mapped_column(
        _enum("communication_driver", PLCDriver), nullable=False
    )
    rack: Mapped[int | None] = mapped_column(SmallInteger(), nullable=True)
    slot: Mapped[int | None] = mapped_column(SmallInteger(), nullable=True)
    poll_interval_ms: Mapped[int] = mapped_column(
        Integer(), nullable=False, default=1000, server_default=text("1000")
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean(), nullable=False, default=True, server_default=true()
    )
    credential_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    encrypted_password: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )

    status: Mapped["PLCConnectionStatus"] = relationship(
        back_populates="plc_connection",
        cascade="all, delete-orphan",
    )
    tags: Mapped[list["Tag"]] = relationship(
        back_populates="plc_connection",
        cascade="all, delete-orphan",
    )


class PLCConnectionStatus(Base):
    """Sanitized operational status for one PLC connection."""

    __tablename__ = "plc_connection_status"
    __table_args__ = (
        CheckConstraint(
            "state IN ('DISCONNECTED', 'CONNECTING', 'CONNECTED', 'ERROR')",
            name="ck_plc_connection_status_state",
        ),
        CheckConstraint(
            "diagnostic_code IS NULL OR length(trim(diagnostic_code)) > 0",
            name="ck_plc_connection_status_code_not_empty",
        ),
    )

    plc_connection_id: Mapped[UUID] = mapped_column(
        Uuid(),
        ForeignKey("plc_connection.id", ondelete="CASCADE"),
        primary_key=True,
    )
    state: Mapped[ConnectionState] = mapped_column(
        _enum("connection_state", ConnectionState), nullable=False
    )
    last_successful_read: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    diagnostic_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    diagnostic_detail: Mapped[str | None] = mapped_column(Text(), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )

    plc_connection: Mapped[PLCConnection] = relationship(back_populates="status")


class Tag(Base):
    """A manually configured absolute or symbolic PLC tag."""

    __tablename__ = "tag"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_tag_name_not_empty"),
        CheckConstraint(
            "length(trim(address_or_symbolic_path)) > 0",
            name="ck_tag_address_not_empty",
        ),
        CheckConstraint(
            "address_kind IN ('ABSOLUTE', 'SYMBOLIC')",
            name="ck_tag_address_kind",
        ),
        CheckConstraint(
            "data_type IN ('BOOL', 'BYTE', 'WORD', 'INT', 'DWORD', 'DINT', 'REAL', 'LREAL')",
            name="ck_tag_data_type",
        ),
        UniqueConstraint("plc_connection_id", "name", name="uq_tag_connection_name"),
        Index("ix_tag_plc_connection_id", "plc_connection_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    plc_connection_id: Mapped[UUID] = mapped_column(
        Uuid(),
        ForeignKey("plc_connection.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    address_or_symbolic_path: Mapped[str] = mapped_column(String(500), nullable=False)
    address_kind: Mapped[AddressKind] = mapped_column(
        _enum("address_kind", AddressKind), nullable=False
    )
    data_type: Mapped[DataType] = mapped_column(_enum("data_type", DataType), nullable=False)
    description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    enabled: Mapped[bool] = mapped_column(
        Boolean(), nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )

    plc_connection: Mapped[PLCConnection] = relationship(back_populates="tags")
    graph_series: Mapped[list["GraphSeries"]] = relationship(
        back_populates="tag",
        cascade="all, delete-orphan",
    )


class Graph(Base):
    """A named collection of configured tag series."""

    __tablename__ = "graph"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_graph_name_not_empty"),
        CheckConstraint("sort_order >= 0", name="ck_graph_sort_order_nonnegative"),
        UniqueConstraint("name", name="uq_graph_name"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )

    series: Mapped[list["GraphSeries"]] = relationship(
        back_populates="graph",
        cascade="all, delete-orphan",
    )


class GraphSeries(Base):
    """One tag's color and order within a graph."""

    __tablename__ = "graph_series"
    __table_args__ = (
        CheckConstraint(
            "color ~ '^#[0-9A-Fa-f]{6}$'",
            name="ck_graph_series_hex_color",
        ),
        CheckConstraint("sort_order >= 0", name="ck_graph_series_sort_order_nonnegative"),
        UniqueConstraint("graph_id", "tag_id", name="uq_graph_series_graph_tag"),
        Index("ix_graph_series_tag_id", "tag_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    graph_id: Mapped[UUID] = mapped_column(
        Uuid(),
        ForeignKey("graph.id", ondelete="CASCADE"),
        nullable=False,
    )
    tag_id: Mapped[UUID] = mapped_column(
        Uuid(),
        ForeignKey("tag.id", ondelete="CASCADE"),
        nullable=False,
    )
    color: Mapped[str] = mapped_column(String(7), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)

    graph: Mapped[Graph] = relationship(back_populates="series")
    tag: Mapped[Tag] = relationship(back_populates="graph_series")


class LogSession(Base):
    """One global logging session lifecycle."""

    __tablename__ = "log_session"
    __table_args__ = (
        CheckConstraint(
            "status IN ('RUNNING', 'STOPPED', 'INTERRUPTED', 'ERROR')",
            name="ck_log_session_status",
        ),
        CheckConstraint(
            "((status = 'RUNNING' AND ended_at IS NULL) OR "
            "(status <> 'RUNNING' AND ended_at IS NOT NULL))",
            name="ck_log_session_end_state",
        ),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ck_log_session_time_order",
        ),
        Index("ix_log_session_started_at", "started_at"),
        Index("ix_log_session_status", "status"),
        Index(
            "uq_log_session_one_running",
            text("TRUE"),
            unique=True,
            postgresql_where=text("status = 'RUNNING'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True, default=uuid4)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[LogSessionStatus] = mapped_column(
        _enum("log_session_status", LogSessionStatus), nullable=False
    )
    started_by: Mapped[UUID | None] = mapped_column(
        Uuid(), ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text(), nullable=True)


class Measurement(Base):
    """One append-only measurement or failed-read observation."""

    __tablename__ = "measurement"
    __table_args__ = (
        CheckConstraint(
            "quality IN ('GOOD', 'BAD_READ', 'COMMUNICATION_ERROR')",
            name="ck_measurement_quality",
        ),
        CheckConstraint(
            "((quality = 'GOOD' AND value_numeric IS NOT NULL) OR "
            "(quality <> 'GOOD' AND value_numeric IS NULL))",
            name="ck_measurement_value_quality",
        ),
        CheckConstraint(
            "diagnostic_code IS NULL OR length(trim(diagnostic_code)) > 0",
            name="ck_measurement_diagnostic_code_not_empty",
        ),
        Index("ix_measurement_session_tag_time", "session_id", "tag_id", "observed_at"),
        Index("ix_measurement_tag_time", "tag_id", "observed_at"),
        Index(
            "ix_measurement_observed_at_brin",
            "observed_at",
            postgresql_using="brin",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger(), primary_key=True, autoincrement=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    tag_id: Mapped[UUID] = mapped_column(
        Uuid(),
        ForeignKey("tag.id", ondelete="RESTRICT"),
        nullable=False,
    )
    session_id: Mapped[UUID] = mapped_column(
        Uuid(),
        ForeignKey("log_session.id", ondelete="RESTRICT"),
        nullable=False,
    )
    value_numeric: Mapped[float | None] = mapped_column(Float(), nullable=True)
    quality: Mapped[ReadQuality] = mapped_column(_enum("read_quality", ReadQuality), nullable=False)
    diagnostic_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    diagnostic_detail: Mapped[str | None] = mapped_column(Text(), nullable=True)


class LoggerControl(Base):
    """Singleton desired global logger state."""

    __tablename__ = "logger_control"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_logger_control_singleton"),
        CheckConstraint(
            "desired_state IN ('RUNNING', 'STOPPED')",
            name="ck_logger_control_state",
        ),
    )

    id: Mapped[int] = mapped_column(SmallInteger(), primary_key=True)
    desired_state: Mapped[str] = mapped_column(String(16), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=_NOW_DEFAULT
    )
