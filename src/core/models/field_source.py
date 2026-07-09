from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, false, func, text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.db import Base


class FieldSource(Base):
    __tablename__ = "field_sources"
    __table_args__ = (
        CheckConstraint(
            "trust_tier in ('A', 'B', 'C')",
            name="ck_field_sources_trust_tier",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("packages.id", ondelete="CASCADE"), nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    platform: Mapped[str] = mapped_column(String(50), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(50), nullable=False)
    collection_method: Mapped[str] = mapped_column(String(50), nullable=False)
    entry_value: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("100"))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    trust_tier: Mapped[str] = mapped_column(String(1), nullable=False, server_default=text("'B'"))
    is_experimental: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package = relationship("Package", back_populates="field_sources")
