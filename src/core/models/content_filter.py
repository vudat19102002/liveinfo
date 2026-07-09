from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint, true, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.db import Base


class ContentFilter(Base):
    __tablename__ = "content_filters"
    __table_args__ = (
        UniqueConstraint("package_id", "rule_name", name="uq_content_filters_package_rule"),
        CheckConstraint(
            "severity in ('hard_block','soft_warning')",
            name="ck_content_filters_severity",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("packages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_template_id: Mapped[int | None] = mapped_column(
        ForeignKey("filter_templates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    rule_name: Mapped[str] = mapped_column(String(255), nullable=False)
    severity: Mapped[str] = mapped_column(String(30), nullable=False)
    instruction_text: Mapped[str] = mapped_column(Text, nullable=False)
    examples_positive: Mapped[str | None] = mapped_column(Text, nullable=True)
    examples_negative: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))

    package = relationship("Package", back_populates="content_filters")
    source_template = relationship("FilterTemplate", back_populates="content_filters")
