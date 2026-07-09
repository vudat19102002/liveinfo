from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.db import Base


class FilterTemplate(Base):
    __tablename__ = "filter_templates"
    __table_args__ = (
        UniqueConstraint("template_key", name="uq_filter_templates_template_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    template_name: Mapped[str] = mapped_column(String(255), nullable=False)
    template_key: Mapped[str] = mapped_column(String(255), nullable=False)
    template_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    rules = relationship("FilterTemplateRule", back_populates="template", cascade="all, delete-orphan")
    content_filters = relationship("ContentFilter", back_populates="source_template")
