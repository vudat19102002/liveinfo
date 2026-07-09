from __future__ import annotations

from datetime import datetime, time

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Time, func, text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.db import Base


class ScheduleSlot(Base):
    __tablename__ = "schedule_slots"
    __table_args__ = (
        CheckConstraint("collection_window_hours > 0", name="ck_schedule_slots_collection_window_hours"),
        CheckConstraint("collection_cutoff_minutes_before_deadline >= 0", name="ck_schedule_slots_cutoff_minutes"),
        CheckConstraint("dedup_lookback_hours >= 0", name="ck_schedule_slots_dedup_lookback_hours"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("packages.id", ondelete="CASCADE"), nullable=False, index=True)
    slot_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    deadline_time: Mapped[time] = mapped_column(Time(timezone=False), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    delivery_target: Mapped[str] = mapped_column(String(120), nullable=False)
    requires_manual_review: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    collection_window_hours: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("24"))
    collection_cutoff_minutes_before_deadline: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("60"))
    dedup_lookback_hours: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("24"))
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package = relationship("Package", back_populates="schedule_slots")
