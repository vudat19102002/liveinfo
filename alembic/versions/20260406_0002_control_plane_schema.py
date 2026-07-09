"""control plane schema

Revision ID: 20260406_0002
Revises: 20260405_0001
Create Date: 2026-04-06 00:00:00
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260406_0002"
down_revision = "20260405_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("packages", sa.Column("output_folder", sa.String(length=255), nullable=True))
    op.add_column("packages", sa.Column("test_group_chat_id", sa.String(length=50), nullable=True))
    op.add_column(
        "packages",
        sa.Column(
            "top_n_per_cycle",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("5"),
        ),
    )
    op.add_column(
        "packages",
        sa.Column(
            "minimum_priority_score",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("70"),
        ),
    )
    op.add_column(
        "packages",
        sa.Column(
            "collection_window_hours",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("24"),
        ),
    )
    op.add_column("packages", sa.Column("process_schedule", sa.String(length=120), nullable=True))
    op.add_column("packages", sa.Column("publish_schedule", sa.String(length=120), nullable=True))
    op.add_column("packages", sa.Column("setup_score", sa.Integer(), nullable=True))
    op.add_column(
        "packages",
        sa.Column("is_paused", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    op.add_column(
        "package_sources",
        sa.Column("source_base_url", sa.String(length=1024), nullable=True),
    )
    op.add_column(
        "package_sources",
        sa.Column("source_entrypoint_url", sa.String(length=1024), nullable=True),
    )
    op.add_column(
        "package_sources",
        sa.Column("source_account_id", sa.String(length=255), nullable=True),
    )
    op.add_column("package_sources", sa.Column("fetch_method", sa.String(length=50), nullable=True))
    op.add_column(
        "package_sources",
        sa.Column("priority_weight", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column("package_sources", sa.Column("health_status", sa.String(length=50), nullable=True))
    op.add_column(
        "package_sources",
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "package_sources",
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column("raw_articles", sa.Column("canonical_url", sa.String(length=2048), nullable=True))
    op.add_column("raw_articles", sa.Column("raw_html", sa.Text(), nullable=True))
    op.add_column(
        "raw_articles",
        sa.Column("raw_json", sa.JSON(), nullable=True),
    )
    op.add_column("raw_articles", sa.Column("raw_text", sa.Text(), nullable=True))
    op.add_column("raw_articles", sa.Column("normalized_text", sa.Text(), nullable=True))
    op.add_column(
        "raw_articles",
        sa.Column("acquisition_method", sa.String(length=50), nullable=True),
    )
    op.add_column("raw_articles", sa.Column("fetch_status", sa.String(length=50), nullable=True))
    op.add_column(
        "raw_articles",
        sa.Column("normalization_status", sa.String(length=50), nullable=True),
    )

    op.create_table(
        "filter_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("template_name", sa.String(length=255), nullable=False),
        sa.Column("template_key", sa.String(length=255), nullable=False),
        sa.Column("template_description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("template_key", name="uq_filter_templates_template_key"),
    )
    op.create_index("ix_filter_templates_id", "filter_templates", ["id"])

    op.create_table(
        "filter_template_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "filter_template_id",
            sa.Integer(),
            sa.ForeignKey("filter_templates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rule_name", sa.String(length=255), nullable=False),
        sa.Column("severity", sa.String(length=30), nullable=False),
        sa.Column("instruction_text", sa.Text(), nullable=False),
        sa.Column("examples_positive", sa.Text(), nullable=True),
        sa.Column("examples_negative", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.CheckConstraint(
            "severity in ('hard_block','soft_warning')",
            name="ck_filter_template_rules_severity",
        ),
        sa.UniqueConstraint(
            "filter_template_id",
            "rule_name",
            name="uq_filter_template_rules_template_rule",
        ),
    )
    op.create_index("ix_filter_template_rules_id", "filter_template_rules", ["id"])
    op.create_index(
        "ix_filter_template_rules_filter_template_id",
        "filter_template_rules",
        ["filter_template_id"],
    )

    op.create_table(
        "content_filters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "source_template_id",
            sa.Integer(),
            sa.ForeignKey("filter_templates.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("rule_name", sa.String(length=255), nullable=False),
        sa.Column("severity", sa.String(length=30), nullable=False),
        sa.Column("instruction_text", sa.Text(), nullable=False),
        sa.Column("examples_positive", sa.Text(), nullable=True),
        sa.Column("examples_negative", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.CheckConstraint(
            "severity in ('hard_block','soft_warning')",
            name="ck_content_filters_severity",
        ),
        sa.UniqueConstraint("package_id", "rule_name", name="uq_content_filters_package_rule"),
    )
    op.create_index("ix_content_filters_id", "content_filters", ["id"])
    op.create_index("ix_content_filters_package_id", "content_filters", ["package_id"])
    op.create_index("ix_content_filters_source_template_id", "content_filters", ["source_template_id"])

    op.create_table(
        "priority_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_name", sa.String(length=255), nullable=False),
        sa.Column("instruction_text", sa.Text(), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.UniqueConstraint("package_id", "rule_name", name="uq_priority_rules_package_rule"),
    )
    op.create_index("ix_priority_rules_id", "priority_rules", ["id"])
    op.create_index("ix_priority_rules_package_id", "priority_rules", ["package_id"])

    op.create_table(
        "editorial_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_name", sa.String(length=255), nullable=False),
        sa.Column("instruction_text", sa.Text(), nullable=False),
        sa.Column("style_type", sa.String(length=50), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.UniqueConstraint("package_id", "rule_name", name="uq_editorial_rules_package_rule"),
    )
    op.create_index("ix_editorial_rules_id", "editorial_rules", ["id"])
    op.create_index("ix_editorial_rules_package_id", "editorial_rules", ["package_id"])

    op.create_table(
        "package_setup_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("setup_score", sa.Integer(), nullable=False),
        sa.Column(
            "issues",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "suggestions",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ai_model", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_package_setup_reviews_id", "package_setup_reviews", ["id"])
    op.create_index("ix_package_setup_reviews_package_id", "package_setup_reviews", ["package_id"])

    op.create_table(
        "job_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="queued"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "details_json",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_job_runs_id", "job_runs", ["id"])
    op.create_index("ix_job_runs_package_id", "job_runs", ["package_id"])

    op.create_table(
        "publish_outputs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "job_run_id",
            sa.Integer(),
            sa.ForeignKey("job_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("output_folder", sa.String(length=255), nullable=False),
        sa.Column("output_filename", sa.String(length=255), nullable=False),
        sa.Column("output_path", sa.String(length=1024), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_publish_outputs_id", "publish_outputs", ["id"])
    op.create_index("ix_publish_outputs_package_id", "publish_outputs", ["package_id"])
    op.create_index("ix_publish_outputs_job_run_id", "publish_outputs", ["job_run_id"])


def downgrade() -> None:
    op.drop_index("ix_publish_outputs_job_run_id", table_name="publish_outputs")
    op.drop_index("ix_publish_outputs_package_id", table_name="publish_outputs")
    op.drop_index("ix_publish_outputs_id", table_name="publish_outputs")
    op.drop_table("publish_outputs")

    op.drop_index("ix_job_runs_package_id", table_name="job_runs")
    op.drop_index("ix_job_runs_id", table_name="job_runs")
    op.drop_table("job_runs")

    op.drop_index("ix_package_setup_reviews_package_id", table_name="package_setup_reviews")
    op.drop_index("ix_package_setup_reviews_id", table_name="package_setup_reviews")
    op.drop_table("package_setup_reviews")

    op.drop_index("ix_editorial_rules_package_id", table_name="editorial_rules")
    op.drop_index("ix_editorial_rules_id", table_name="editorial_rules")
    op.drop_table("editorial_rules")

    op.drop_index("ix_priority_rules_package_id", table_name="priority_rules")
    op.drop_index("ix_priority_rules_id", table_name="priority_rules")
    op.drop_table("priority_rules")

    op.drop_index("ix_content_filters_source_template_id", table_name="content_filters")
    op.drop_index("ix_content_filters_package_id", table_name="content_filters")
    op.drop_index("ix_content_filters_id", table_name="content_filters")
    op.drop_table("content_filters")

    op.drop_index("ix_filter_template_rules_filter_template_id", table_name="filter_template_rules")
    op.drop_index("ix_filter_template_rules_id", table_name="filter_template_rules")
    op.drop_table("filter_template_rules")

    op.drop_index("ix_filter_templates_id", table_name="filter_templates")
    op.drop_table("filter_templates")

    op.drop_column("raw_articles", "normalization_status")
    op.drop_column("raw_articles", "fetch_status")
    op.drop_column("raw_articles", "acquisition_method")
    op.drop_column("raw_articles", "normalized_text")
    op.drop_column("raw_articles", "raw_text")
    op.drop_column("raw_articles", "raw_json")
    op.drop_column("raw_articles", "raw_html")
    op.drop_column("raw_articles", "canonical_url")

    op.drop_column("package_sources", "last_failure_at")
    op.drop_column("package_sources", "last_success_at")
    op.drop_column("package_sources", "health_status")
    op.drop_column("package_sources", "priority_weight")
    op.drop_column("package_sources", "fetch_method")
    op.drop_column("package_sources", "source_account_id")
    op.drop_column("package_sources", "source_entrypoint_url")
    op.drop_column("package_sources", "source_base_url")

    op.drop_column("packages", "is_paused")
    op.drop_column("packages", "setup_score")
    op.drop_column("packages", "publish_schedule")
    op.drop_column("packages", "process_schedule")
    op.drop_column("packages", "collection_window_hours")
    op.drop_column("packages", "minimum_priority_score")
    op.drop_column("packages", "top_n_per_cycle")
    op.drop_column("packages", "test_group_chat_id")
    op.drop_column("packages", "output_folder")
