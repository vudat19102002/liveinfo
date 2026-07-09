"""processing checkpointing

Revision ID: 20260408_0007
Revises: 20260408_0006
Create Date: 2026-04-08 00:30:00
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260408_0007"
down_revision = "20260408_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("processed_articles", sa.Column("processing_stage", sa.String(length=40), nullable=True))
    op.add_column("processed_articles", sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("processed_articles", sa.Column("processing_updated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("processed_articles", "processing_updated_at")
    op.drop_column("processed_articles", "processing_started_at")
    op.drop_column("processed_articles", "processing_stage")
