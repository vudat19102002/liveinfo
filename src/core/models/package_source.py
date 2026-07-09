from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    false,
    true,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.db import Base


class PackageSource(Base):
    __tablename__ = "package_sources"
    __table_args__ = (
        UniqueConstraint("package_id", "source_url", name="uq_package_sources_pkg_url"),
        CheckConstraint(
            "source_type in ('rss','twitter','bluesky','newdatas','ai_discovered')",
            name="ck_package_sources_source_type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_base_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_entrypoint_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_account_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fetch_method: Mapped[str | None] = mapped_column(String(50), nullable=True)
    priority_weight: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    health_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discovered_by_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package = relationship("Package", back_populates="sources")
