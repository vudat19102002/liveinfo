from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, false, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.db import Base


class Package(Base):
    __tablename__ = "packages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    keywords: Mapped[str | None] = mapped_column(Text, nullable=True)
    collect_schedule: Mapped[str | None] = mapped_column(String(100), nullable=True)
    publish_time: Mapped[str | None] = mapped_column(String(20), nullable=True)
    length_requirement: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_folder: Mapped[str | None] = mapped_column(String(255), nullable=True)
    test_group_chat_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    top_n_per_cycle: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("5"),
    )
    minimum_priority_score: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("70"),
    )
    collection_window_hours: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("24"),
    )
    process_schedule: Mapped[str | None] = mapped_column(String(120), nullable=True)
    publish_schedule: Mapped[str | None] = mapped_column(String(120), nullable=True)
    setup_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_paused: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    apply_standards: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    sources = relationship("PackageSource", back_populates="package", cascade="all, delete-orphan")
    field_sources = relationship("FieldSource", back_populates="package", cascade="all, delete-orphan")
    schedule_slots = relationship("ScheduleSlot", back_populates="package", cascade="all, delete-orphan")
    standards = relationship("UserStandard", back_populates="package", cascade="all, delete-orphan")
    content_filters = relationship("ContentFilter", back_populates="package", cascade="all, delete-orphan")
    priority_rules = relationship("PriorityRule", back_populates="package", cascade="all, delete-orphan")
    editorial_rules = relationship("EditorialRule", back_populates="package", cascade="all, delete-orphan")
    setup_reviews = relationship("PackageSetupReview", back_populates="package", cascade="all, delete-orphan")
    job_runs = relationship("JobRun", back_populates="package", cascade="all, delete-orphan")
    publish_outputs = relationship("PublishOutput", back_populates="package", cascade="all, delete-orphan")
    ai_usage_events = relationship("AIUsageEvent", back_populates="package", cascade="all, delete-orphan")

    @property
    def status(self) -> str:
        if self.is_paused:
            return "paused"
        if self.is_active:
            return "active"
        return "inactive"
