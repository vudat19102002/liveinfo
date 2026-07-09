"""add processed article failure metadata

Revision ID: 20260414_0008
Revises: 20260408_0007
Create Date: 2026-04-14 00:00:00
"""

from alembic import op
import sqlalchemy as sa

revision = "20260414_0008"
down_revision = "20260408_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("processed_articles", sa.Column("failure_stage", sa.String(length=40), nullable=True))
    op.add_column("processed_articles", sa.Column("failure_code", sa.String(length=80), nullable=True))
    op.add_column("processed_articles", sa.Column("failure_message", sa.Text(), nullable=True))
    op.add_column("processed_articles", sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "processed_articles",
        sa.Column("retryable", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("processed_articles", "retryable")
    op.drop_column("processed_articles", "failed_at")
    op.drop_column("processed_articles", "failure_message")
    op.drop_column("processed_articles", "failure_code")
    op.drop_column("processed_articles", "failure_stage")
