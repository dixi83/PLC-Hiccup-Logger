"""Create Phase 1 configuration metadata.

Revision ID: 20261230_01
Revises:
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261230_01"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID_DEFAULT = sa.text("gen_random_uuid()")
NOW_DEFAULT = sa.text("CURRENT_TIMESTAMP")


def upgrade() -> None:
    """Create configuration, tag, status, and session metadata."""
    op.create_table(
        "app_user",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=UUID_DEFAULT),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=NOW_DEFAULT,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=NOW_DEFAULT,
        ),
        sa.CheckConstraint("length(trim(username)) > 0", name="ck_app_user_username_not_empty"),
        sa.CheckConstraint(
            "length(trim(password_hash)) > 0",
            name="ck_app_user_password_hash_not_empty",
        ),
        sa.UniqueConstraint("username", name="uq_app_user_username"),
    )

    op.create_table(
        "plc_connection",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=UUID_DEFAULT),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("host", sa.String(length=255), nullable=False),
        sa.Column("plc_family", sa.String(length=16), nullable=False),
        sa.Column("communication_driver", sa.String(length=16), nullable=False),
        sa.Column("rack", sa.SmallInteger(), nullable=True),
        sa.Column("slot", sa.SmallInteger(), nullable=True),
        sa.Column(
            "poll_interval_ms",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1000"),
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=NOW_DEFAULT,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=NOW_DEFAULT,
        ),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_plc_connection_name_not_empty"),
        sa.CheckConstraint("length(trim(host)) > 0", name="ck_plc_connection_host_not_empty"),
        sa.CheckConstraint(
            "((plc_family IN ('S7-300', 'S7-400') "
            "AND communication_driver = 'CLASSIC_S7') OR "
            "(plc_family IN ('S7-1200', 'S7-1500') "
            "AND communication_driver = 'S7COMMPLUS'))",
            name="ck_plc_connection_family_driver",
        ),
        sa.CheckConstraint("poll_interval_ms > 0", name="ck_plc_connection_poll_interval_positive"),
        sa.CheckConstraint("rack IS NULL OR rack >= 0", name="ck_plc_connection_rack_nonnegative"),
        sa.CheckConstraint("slot IS NULL OR slot >= 0", name="ck_plc_connection_slot_nonnegative"),
        sa.UniqueConstraint("name", name="uq_plc_connection_name"),
    )

    op.create_table(
        "plc_connection_status",
        sa.Column(
            "plc_connection_id",
            sa.Uuid(),
            sa.ForeignKey("plc_connection.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("last_successful_read", sa.DateTime(timezone=True), nullable=True),
        sa.Column("diagnostic_code", sa.String(length=100), nullable=True),
        sa.Column("diagnostic_detail", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=NOW_DEFAULT,
        ),
        sa.CheckConstraint(
            "state IN ('DISCONNECTED', 'CONNECTING', 'CONNECTED', 'ERROR')",
            name="ck_plc_connection_status_state",
        ),
        sa.CheckConstraint(
            "diagnostic_code IS NULL OR length(trim(diagnostic_code)) > 0",
            name="ck_plc_connection_status_code_not_empty",
        ),
    )

    op.create_table(
        "tag",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=UUID_DEFAULT),
        sa.Column(
            "plc_connection_id",
            sa.Uuid(),
            sa.ForeignKey("plc_connection.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("address_or_symbolic_path", sa.String(length=500), nullable=False),
        sa.Column("address_kind", sa.String(length=16), nullable=False),
        sa.Column("data_type", sa.String(length=8), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=NOW_DEFAULT,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=NOW_DEFAULT,
        ),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_tag_name_not_empty"),
        sa.CheckConstraint(
            "length(trim(address_or_symbolic_path)) > 0",
            name="ck_tag_address_not_empty",
        ),
        sa.CheckConstraint(
            "address_kind IN ('ABSOLUTE', 'SYMBOLIC')",
            name="ck_tag_address_kind",
        ),
        sa.CheckConstraint(
            "data_type IN ('BOOL', 'BYTE', 'WORD', 'INT', 'DWORD', 'DINT', 'REAL', 'LREAL')",
            name="ck_tag_data_type",
        ),
        sa.UniqueConstraint("plc_connection_id", "name", name="uq_tag_connection_name"),
    )
    op.create_index("ix_tag_plc_connection_id", "tag", ["plc_connection_id"])

    op.create_table(
        "log_session",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=UUID_DEFAULT),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "started_by",
            sa.Uuid(),
            sa.ForeignKey("app_user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('RUNNING', 'STOPPED', 'INTERRUPTED', 'ERROR')",
            name="ck_log_session_status",
        ),
        sa.CheckConstraint(
            "((status = 'RUNNING' AND ended_at IS NULL) OR "
            "(status <> 'RUNNING' AND ended_at IS NOT NULL))",
            name="ck_log_session_end_state",
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ck_log_session_time_order",
        ),
    )
    op.create_index("ix_log_session_started_at", "log_session", ["started_at"])
    op.create_index("ix_log_session_status", "log_session", ["status"])
    op.execute(
        "CREATE UNIQUE INDEX uq_log_session_one_running "
        "ON log_session ((TRUE)) WHERE status = 'RUNNING'"
    )


def downgrade() -> None:
    """Remove Phase 1 configuration metadata."""
    op.execute("DROP INDEX uq_log_session_one_running")
    op.drop_index("ix_log_session_status", table_name="log_session")
    op.drop_index("ix_log_session_started_at", table_name="log_session")
    op.drop_table("log_session")
    op.drop_index("ix_tag_plc_connection_id", table_name="tag")
    op.drop_table("tag")
    op.drop_table("plc_connection_status")
    op.drop_table("plc_connection")
    op.drop_table("app_user")
