from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func, JSON, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.db import Base


class PackageSetupReview(Base):
    __tablename__ = "package_setup_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    package_id: Mapped[int] = mapped_column(
        ForeignKey("packages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    setup_score: Mapped[int] = mapped_column(Integer, nullable=False)
    issues: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        server_default=text("'[]'"),
    )
    suggestions: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        server_default=text("'[]'"),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_model: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package = relationship("Package", back_populates="setup_reviews")
