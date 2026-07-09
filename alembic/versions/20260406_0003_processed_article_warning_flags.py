"""processed article warning flags

Revision ID: 20260406_0003
Revises: 20260406_0002
Create Date: 2026-04-06 03:00:00
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "20260406_0003"
down_revision = "20260406_0002"
branch_labels = None
depends_on = None

WARNING_FLAGS_TYPE = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column(
        "processed_articles",
        sa.Column("warning_flags", WARNING_FLAGS_TYPE, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("processed_articles", "warning_flags")
