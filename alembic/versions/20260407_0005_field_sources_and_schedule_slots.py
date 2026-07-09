"""field sources and schedule slots

Revision ID: 20260407_0005
Revises: 20260406_0004
Create Date: 2026-04-07 00:00:00
"""

from alembic import op
import sqlalchemy as sa

revision = "20260407_0005"
down_revision = "20260406_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "field_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_name", sa.String(length=255), nullable=False),
        sa.Column("platform", sa.String(length=50), nullable=False),
        sa.Column("source_kind", sa.String(length=50), nullable=False),
        sa.Column("collection_method", sa.String(length=50), nullable=False),
        sa.Column("entry_value", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default=sa.text("100")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("trust_tier", sa.String(length=1), nullable=False, server_default=sa.text("'B'")),
        sa.Column("is_experimental", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("trust_tier in ('A', 'B', 'C')", name="ck_field_sources_trust_tier"),
    )
    op.create_index("ix_field_sources_id", "field_sources", ["id"])
    op.create_index("ix_field_sources_package_id", "field_sources", ["package_id"])

    op.create_table(
        "schedule_slots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("slot_name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("deadline_time", sa.Time(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("delivery_target", sa.String(length=120), nullable=False),
        sa.Column("requires_manual_review", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("collection_window_hours", sa.Integer(), nullable=False, server_default=sa.text("24")),
        sa.Column(
            "collection_cutoff_minutes_before_deadline",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("60"),
        ),
        sa.Column("dedup_lookback_hours", sa.Integer(), nullable=False, server_default=sa.text("24")),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("collection_window_hours > 0", name="ck_schedule_slots_collection_window_hours"),
        sa.CheckConstraint("collection_cutoff_minutes_before_deadline >= 0", name="ck_schedule_slots_cutoff_minutes"),
        sa.CheckConstraint("dedup_lookback_hours >= 0", name="ck_schedule_slots_dedup_lookback_hours"),
    )
    op.create_index("ix_schedule_slots_id", "schedule_slots", ["id"])
    op.create_index("ix_schedule_slots_package_id", "schedule_slots", ["package_id"])


def downgrade() -> None:
    op.drop_index("ix_schedule_slots_package_id", table_name="schedule_slots")
    op.drop_index("ix_schedule_slots_id", table_name="schedule_slots")
    op.drop_table("schedule_slots")

    op.drop_index("ix_field_sources_package_id", table_name="field_sources")
    op.drop_index("ix_field_sources_id", table_name="field_sources")
    op.drop_table("field_sources")
