"""add app_settings and app_settings_audit tables

Revision ID: 20260416_0009
Revises: 20260414_0008
Create Date: 2026-04-16 00:00:00
"""

from alembic import op
import sqlalchemy as sa

revision = "20260416_0009"
down_revision = "20260414_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("value_type", sa.String(length=20), nullable=False, server_default="str"),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index("ix_app_settings_category", "app_settings", ["category"])

    op.create_table(
        "app_settings_audit",
        sa.Column("id", sa.Integer(), nullable=False, autoincrement=True),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_app_settings_audit_key", "app_settings_audit", ["key"])
    op.create_index("ix_app_settings_audit_changed_at", "app_settings_audit", ["changed_at"])


def downgrade() -> None:
    op.drop_index("ix_app_settings_audit_changed_at", table_name="app_settings_audit")
    op.drop_index("ix_app_settings_audit_key", table_name="app_settings_audit")
    op.drop_table("app_settings_audit")
    op.drop_index("ix_app_settings_category", table_name="app_settings")
    op.drop_table("app_settings")
