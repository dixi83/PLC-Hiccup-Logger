"""Create measurement storage and global poller control.

Revision ID: 20261230_02
Revises: 20261230_01
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261230_02"
down_revision: str | None = "20261230_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create append-only measurements and the one-row logger control state."""
    op.create_table(
        "logger_control",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("desired_state", sa.String(length=16), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("id = 1", name="ck_logger_control_singleton"),
        sa.CheckConstraint(
            "desired_state IN ('RUNNING', 'STOPPED')",
            name="ck_logger_control_state",
        ),
    )
    op.execute("INSERT INTO logger_control (id, desired_state) VALUES (1, 'STOPPED')")

    op.create_table(
        "measurement",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "observed_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "tag_id",
            sa.Uuid(),
            sa.ForeignKey("tag.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("log_session.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("value_numeric", sa.Float(), nullable=True),
        sa.Column("quality", sa.String(length=24), nullable=False),
        sa.Column("diagnostic_code", sa.String(length=100), nullable=True),
        sa.Column("diagnostic_detail", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "quality IN ('GOOD', 'BAD_READ', 'COMMUNICATION_ERROR')",
            name="ck_measurement_quality",
        ),
        sa.CheckConstraint(
            "((quality = 'GOOD' AND value_numeric IS NOT NULL) OR "
            "(quality <> 'GOOD' AND value_numeric IS NULL))",
            name="ck_measurement_value_quality",
        ),
        sa.CheckConstraint(
            "diagnostic_code IS NULL OR length(trim(diagnostic_code)) > 0",
            name="ck_measurement_diagnostic_code_not_empty",
        ),
    )
    op.create_index(
        "ix_measurement_session_tag_time",
        "measurement",
        ["session_id", "tag_id", "observed_at"],
    )
    op.create_index(
        "ix_measurement_tag_time",
        "measurement",
        ["tag_id", "observed_at"],
    )
    op.execute(
        "CREATE INDEX ix_measurement_observed_at_brin ON measurement USING BRIN (observed_at)"
    )


def downgrade() -> None:
    """Remove measurement and control storage."""
    op.execute("DROP INDEX ix_measurement_observed_at_brin")
    op.drop_index("ix_measurement_tag_time", table_name="measurement")
    op.drop_index("ix_measurement_session_tag_time", table_name="measurement")
    op.drop_table("measurement")
    op.drop_table("logger_control")
