from __future__ import annotations

import importlib.util
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.models.field_source import FieldSource
from src.core.models.package import Package
from src.core.models.schedule_slot import ScheduleSlot
from src.fields.schedule_service import build_collection_window, validate_slot

_migration_path = (
    Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20260407_0005_field_sources_and_schedule_slots.py"
)
_migration_spec = importlib.util.spec_from_file_location(
    "migration_20260407_0005_field_sources_and_schedule_slots",
    _migration_path,
)
assert _migration_spec is not None and _migration_spec.loader is not None
migration_20260407_0005_field_sources_and_schedule_slots = importlib.util.module_from_spec(_migration_spec)
_migration_spec.loader.exec_module(migration_20260407_0005_field_sources_and_schedule_slots)


@pytest.fixture()
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db_session:
        yield db_session

    await engine.dispose()


@pytest.mark.asyncio
async def test_package_can_store_field_sources_and_schedule_slots(session: AsyncSession) -> None:
    package = Package(name="Field A", description="Demo field")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    source = FieldSource(
        package_id=package.id,
        source_name="RSS A",
        platform="web",
        source_kind="rss",
        collection_method="rss_then_crawl",
        entry_value="https://example.com/feed.xml",
        priority=10,
        enabled=True,
        trust_tier="A",
        is_experimental=False,
    )
    slot = ScheduleSlot(
        package_id=package.id,
        slot_name="ban_tin_sang",
        is_active=True,
        deadline_time=time(8, 0),
        timezone="Asia/Ho_Chi_Minh",
        delivery_target="sms_xml_feed",
        requires_manual_review=True,
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
        dedup_lookback_hours=24,
    )

    session.add_all([source, slot])
    await session.commit()

    stored_sources = (await session.scalars(select(FieldSource))).all()
    stored_slots = (await session.scalars(select(ScheduleSlot))).all()

    assert len(stored_sources) == 1
    assert len(stored_slots) == 1
    assert stored_sources[0].package_id == package.id
    assert stored_slots[0].package_id == package.id


def test_20260407_0005_migration_creates_field_sources_and_schedule_slots_tables() -> None:
    engine = create_engine("sqlite:///:memory:")
    try:
        Package.__table__.create(engine)
        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with Operations.context(context):
                migration_20260407_0005_field_sources_and_schedule_slots.upgrade()

            inspector = inspect(connection)
            assert "field_sources" in inspector.get_table_names()
            assert "schedule_slots" in inspector.get_table_names()

            field_source_indexes = {index["name"] for index in inspector.get_indexes("field_sources")}
            schedule_slot_indexes = {index["name"] for index in inspector.get_indexes("schedule_slots")}

            assert "ix_field_sources_id" in field_source_indexes
            assert "ix_field_sources_package_id" in field_source_indexes
            assert "ix_schedule_slots_id" in schedule_slot_indexes
            assert "ix_schedule_slots_package_id" in schedule_slot_indexes
    finally:
        engine.dispose()


def test_build_collection_window_uses_deadline_cutoff_and_window_hours() -> None:
    slot = ScheduleSlot(
        package_id=1,
        slot_name="ban_tin_sang",
        is_active=True,
        deadline_time=time(8, 0),
        timezone="Asia/Ho_Chi_Minh",
        delivery_target="sms_xml_feed",
        requires_manual_review=True,
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
        dedup_lookback_hours=24,
    )
    deadline_at = datetime(2026, 4, 7, 8, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))

    window = build_collection_window(deadline_at, slot)

    assert window.collection_end_at == datetime(2026, 4, 7, 7, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    assert window.collection_start_at == datetime(2026, 4, 6, 7, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))


def test_build_collection_window_rejects_naive_deadline() -> None:
    slot = ScheduleSlot(
        package_id=1,
        slot_name="ban_tin_sang",
        is_active=True,
        deadline_time=time(8, 0),
        timezone="Asia/Ho_Chi_Minh",
        delivery_target="sms_xml_feed",
        requires_manual_review=True,
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
        dedup_lookback_hours=24,
    )

    with pytest.raises(ValueError, match="deadline_at must be timezone-aware"):
        build_collection_window(datetime(2026, 4, 7, 8, 0), slot)


def test_build_collection_window_normalizes_deadline_timezone() -> None:
    slot = ScheduleSlot(
        package_id=1,
        slot_name="ban_tin_sang",
        is_active=True,
        deadline_time=time(8, 0),
        timezone="Asia/Ho_Chi_Minh",
        delivery_target="sms_xml_feed",
        requires_manual_review=True,
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
        dedup_lookback_hours=24,
    )
    deadline_at = datetime(2026, 4, 7, 1, 0, tzinfo=ZoneInfo("UTC"))

    window = build_collection_window(deadline_at, slot)

    assert window.collection_end_at == datetime(2026, 4, 7, 7, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    assert window.collection_start_at == datetime(2026, 4, 6, 7, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))


def test_validate_slot_reports_missing_target_as_blocker() -> None:
    result = validate_slot(
        slot_name="ban_tin_sang",
        deadline_time=time(8, 0),
        timezone="Asia/Ho_Chi_Minh",
        delivery_target="",
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
        dedup_lookback_hours=24,
    )

    assert result.ready_for_activation is False
    assert result.overall_status == "not_ready"
    assert result.blockers == [
        {
            "scope": "slot",
            "target": "ban_tin_sang",
            "message": 'Vấn đề: Slot "ban_tin_sang" chưa có target đầu ra',
            "action_hint": "Cần làm: Chọn target đầu ra cho slot này",
        }
    ]


def test_validate_slot_accepts_basic_valid_slot() -> None:
    result = validate_slot(
        slot_name="ban_tin_chieu",
        deadline_time=time(14, 0),
        timezone="Asia/Ho_Chi_Minh",
        delivery_target="sms_xml_feed",
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
        dedup_lookback_hours=24,
    )

    assert result.ready_for_activation is True
    assert result.overall_status == "ready"
    assert result.blockers == []
    assert result.warnings == []
    assert result.suggestions == []
