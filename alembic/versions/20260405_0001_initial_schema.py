"""initial schema

Revision ID: 20260405_0001
Revises:
Create Date: 2026-04-05 00:00:00
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "20260405_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "packages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("keywords", sa.Text(), nullable=True),
        sa.Column("collect_schedule", sa.String(length=100), nullable=True),
        sa.Column("publish_time", sa.String(length=20), nullable=True),
        sa.Column("length_requirement", sa.Integer(), nullable=True),
        sa.Column("apply_standards", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_packages_id", "packages", ["id"])
    op.create_unique_constraint("uq_packages_name", "packages", ["name"])

    op.create_table(
        "package_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("source_url", sa.String(length=1024), nullable=False),
        sa.Column("source_name", sa.String(length=255), nullable=True),
        sa.Column("discovered_by_ai", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "source_type in ('rss','twitter','bluesky','newdatas','ai_discovered')",
            name="ck_package_sources_source_type",
        ),
    )
    op.create_index("ix_package_sources_id", "package_sources", ["id"])
    op.create_unique_constraint(
        "uq_package_sources_pkg_url",
        "package_sources",
        ["package_id", "source_url"],
    )

    op.create_table(
        "raw_articles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("raw_content", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=255), nullable=True),
        sa.Column("source_type", sa.String(length=50), nullable=True),
        sa.Column("package_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_raw_articles_id", "raw_articles", ["id"])
    op.create_index("ix_raw_articles_url", "raw_articles", ["url"], unique=True)

    op.create_table(
        "user_standards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("standard_text", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_user_standards_id", "user_standards", ["id"])

    op.create_table(
        "processed_articles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("raw_article_id", sa.Integer(), sa.ForeignKey("raw_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("edited_content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending_review"),
        sa.Column("standards_checked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("standards_passed", sa.Boolean(), nullable=True),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        sa.Column("length_chars", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_processed_articles_id", "processed_articles", ["id"])


def downgrade() -> None:
    op.drop_index("ix_processed_articles_id", table_name="processed_articles")
    op.drop_table("processed_articles")

    op.drop_index("ix_user_standards_id", table_name="user_standards")
    op.drop_table("user_standards")

    op.drop_index("ix_raw_articles_url", table_name="raw_articles")
    op.drop_index("ix_raw_articles_id", table_name="raw_articles")
    op.drop_table("raw_articles")

    op.drop_index("ix_package_sources_id", table_name="package_sources")
    op.drop_table("package_sources")

    op.drop_constraint("uq_packages_name", "packages", type_="unique")
    op.drop_index("ix_packages_id", table_name="packages")
    op.drop_table("packages")
