"""Add authentication sessions, PLC credentials, and graph configuration.

Revision ID: 20261230_03
Revises: 20261230_02
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261230_03"
down_revision: str | None = "20261230_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add application-control persistence without storing plaintext PLC passwords."""
    op.create_table(
        "app_session",
        sa.Column("token_hash", sa.String(length=64), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "length(token_hash) = 64",
            name="ck_app_session_token_hash_length",
        ),
    )
    op.create_index("ix_app_session_expires_at", "app_session", ["expires_at"])

    op.add_column(
        "plc_connection",
        sa.Column("credential_username", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "plc_connection",
        sa.Column("encrypted_password", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "ck_plc_connection_password_envelope_not_empty",
        "plc_connection",
        "encrypted_password IS NULL OR length(trim(encrypted_password)) > 0",
    )

    op.create_table(
        "graph",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_graph_name_not_empty"),
        sa.CheckConstraint("sort_order >= 0", name="ck_graph_sort_order_nonnegative"),
        sa.UniqueConstraint("name", name="uq_graph_name"),
    )
    op.create_table(
        "graph_series",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "graph_id",
            sa.Uuid(),
            sa.ForeignKey("graph.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "tag_id",
            sa.Uuid(),
            sa.ForeignKey("tag.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.CheckConstraint(
            "color ~ '^#[0-9A-Fa-f]{6}$'",
            name="ck_graph_series_hex_color",
        ),
        sa.CheckConstraint("sort_order >= 0", name="ck_graph_series_sort_order_nonnegative"),
        sa.UniqueConstraint("graph_id", "tag_id", name="uq_graph_series_graph_tag"),
    )
    op.create_index("ix_graph_series_tag_id", "graph_series", ["tag_id"])


def downgrade() -> None:
    """Remove application-control additions."""
    op.drop_index("ix_graph_series_tag_id", table_name="graph_series")
    op.drop_table("graph_series")
    op.drop_table("graph")
    op.drop_constraint(
        "ck_plc_connection_password_envelope_not_empty",
        "plc_connection",
        type_="check",
    )
    op.drop_column("plc_connection", "encrypted_password")
    op.drop_column("plc_connection", "credential_username")
    op.drop_index("ix_app_session_expires_at", table_name="app_session")
    op.drop_table("app_session")
