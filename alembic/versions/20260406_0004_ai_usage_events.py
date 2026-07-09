"""ai usage events

Revision ID: 20260406_0004
Revises: 20260406_0003
Create Date: 2026-04-06 14:30:00
"""

from alembic import op
import sqlalchemy as sa

revision = "20260406_0004"
down_revision = "20260406_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_usage_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(length=50), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["package_id"], ["packages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_usage_events_id"), "ai_usage_events", ["id"], unique=False)
    op.create_index(op.f("ix_ai_usage_events_package_id"), "ai_usage_events", ["package_id"], unique=False)
    op.create_index(op.f("ix_ai_usage_events_stage"), "ai_usage_events", ["stage"], unique=False)
    op.create_index(op.f("ix_ai_usage_events_provider"), "ai_usage_events", ["provider"], unique=False)
    op.create_index(op.f("ix_ai_usage_events_model"), "ai_usage_events", ["model"], unique=False)
    op.create_index(op.f("ix_ai_usage_events_created_at"), "ai_usage_events", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_ai_usage_events_created_at"), table_name="ai_usage_events")
    op.drop_index(op.f("ix_ai_usage_events_model"), table_name="ai_usage_events")
    op.drop_index(op.f("ix_ai_usage_events_provider"), table_name="ai_usage_events")
    op.drop_index(op.f("ix_ai_usage_events_stage"), table_name="ai_usage_events")
    op.drop_index(op.f("ix_ai_usage_events_package_id"), table_name="ai_usage_events")
    op.drop_index(op.f("ix_ai_usage_events_id"), table_name="ai_usage_events")
    op.drop_table("ai_usage_events")
