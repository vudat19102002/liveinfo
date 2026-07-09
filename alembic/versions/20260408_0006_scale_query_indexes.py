"""scale query indexes

Revision ID: 20260408_0006
Revises: 20260407_0005
Create Date: 2026-04-08 00:00:00
"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260408_0006"
down_revision = "20260407_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_raw_articles_package_ids_gin",
        "raw_articles",
        ["package_ids"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_processed_articles_package_id_raw_article_id",
        "processed_articles",
        ["package_id", "raw_article_id"],
        unique=False,
    )
    op.create_index(
        "ix_processed_articles_status_package_id",
        "processed_articles",
        ["status", "package_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_processed_articles_status_package_id", table_name="processed_articles")
    op.drop_index("ix_processed_articles_package_id_raw_article_id", table_name="processed_articles")
    op.drop_index("ix_raw_articles_package_ids_gin", table_name="raw_articles")
