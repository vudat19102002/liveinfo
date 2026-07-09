from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.core.models.ai_usage_event import AIUsageEvent
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.main import app as fastapi_app


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'ops.db'}", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    yield session_factory
    await engine.dispose()


@pytest.fixture()
async def client(session_factory):
    async def _override_db():
        async with session_factory() as db_session:
            yield db_session

    app: FastAPI = fastapi_app
    app.dependency_overrides[get_db_session] = _override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _seed_dashboard_data(session_factory) -> None:
    async with session_factory() as session:
        package_a = Package(name="Linh vuc A", description="Mo ta A", is_active=True, is_paused=False)
        package_b = Package(name="Linh vuc B", description="Mo ta B", is_active=True, is_paused=True)
        package_c = Package(name="Linh vuc C", description="Mo ta C", is_active=False, is_paused=False)
        session.add_all([package_a, package_b, package_c])
        await session.flush()

        raw_1 = RawArticle(
            title="Raw 1",
            url="https://example.com/raw-1",
            raw_content="Noi dung 1",
            source="manual",
            source_type="rss",
            package_ids=[package_a.id],
            metadata_json={},
        )
        raw_2 = RawArticle(
            title="Raw 2",
            url="https://example.com/raw-2",
            raw_content="Noi dung 2",
            source="manual",
            source_type="rss",
            package_ids=[package_a.id],
            metadata_json={},
        )
        raw_3 = RawArticle(
            title="Raw 3",
            url="https://example.com/raw-3",
            raw_content="Noi dung 3",
            source="manual",
            source_type="rss",
            package_ids=[package_b.id],
            metadata_json={},
        )
        raw_4 = RawArticle(
            title="Raw 4",
            url="https://example.com/raw-4",
            raw_content="Noi dung 4",
            source="manual",
            source_type="rss",
            package_ids=[package_c.id],
            metadata_json={},
        )
        session.add_all(
            [
                raw_1,
                raw_2,
                raw_3,
                raw_4,
            ]
        )
        await session.flush()

        session.add_all(
            [
                ProcessedArticle(
                    raw_article_id=raw_1.id,
                    package_id=1,
                    summary="Summary 1",
                    edited_content="Edited 1",
                    status="pending_review",
                    standards_checked=False,
                    standards_passed=None,
                    warning_flags=None,
                    reject_reason=None,
                ),
                ProcessedArticle(
                    raw_article_id=raw_2.id,
                    package_id=1,
                    summary="Summary 2",
                    edited_content="Edited 2",
                    status="approved",
                    standards_checked=True,
                    standards_passed=True,
                    warning_flags=None,
                    reject_reason=None,
                ),
                ProcessedArticle(
                    raw_article_id=raw_3.id,
                    package_id=2,
                    summary="Summary 3",
                    edited_content="Edited 3",
                    status="published",
                    standards_checked=True,
                    standards_passed=True,
                    warning_flags=None,
                    reject_reason=None,
                ),
                ProcessedArticle(
                    raw_article_id=raw_4.id,
                    package_id=3,
                    summary="Summary 4",
                    edited_content="Edited 4",
                    status="rejected",
                    standards_checked=True,
                    standards_passed=False,
                    warning_flags=None,
                    reject_reason="Rejected",
                ),
            ]
        )
        await session.commit()


async def _seed_ai_usage_data(session_factory) -> None:
    async with session_factory() as session:
        packages = (await session.scalars(select(Package).order_by(Package.id.asc()))).all()
        if len(packages) >= 2:
            package_a, package_b = packages[:2]
        else:
            package_a = Package(name="Linh vuc Usage A", description="Mo ta A", is_active=True, is_paused=False)
            package_b = Package(name="Linh vuc Usage B", description="Mo ta B", is_active=True, is_paused=False)
            session.add_all([package_a, package_b])
            await session.flush()

        session.add_all(
            [
                AIUsageEvent(
                    package_id=package_a.id,
                    stage="content_filter",
                    provider="claude",
                    model="claude-haiku-4-5-20251001",
                    input_tokens=120,
                    output_tokens=20,
                    estimated_cost_usd=0.0012,
                ),
                AIUsageEvent(
                    package_id=package_a.id,
                    stage="editorial",
                    provider="claude",
                    model="claude-sonnet-4-6",
                    input_tokens=300,
                    output_tokens=80,
                    estimated_cost_usd=0.009,
                ),
                AIUsageEvent(
                    package_id=package_b.id,
                    stage="content_filter",
                    provider="claude",
                    model="claude-haiku-4-5-20251001",
                    input_tokens=200,
                    output_tokens=40,
                    estimated_cost_usd=0.002,
                ),
            ]
        )
        await session.commit()


@pytest.mark.asyncio
async def test_dashboard_returns_field_and_pipeline_kpis(client: AsyncClient, session_factory) -> None:
    await _seed_dashboard_data(session_factory)
    await _seed_ai_usage_data(session_factory)

    response = await client.get("/ops/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert payload["field_counts"] == {"total": 3, "active": 1, "paused": 1, "inactive": 1}
    assert payload["pipeline_counts"] == {
        "raw_articles": 4,
        "processed_articles": 4,
        "pending_review": 1,
        "approved": 1,
        "published": 1,
        "rejected": 1,
    }
    assert payload["service_health"] == {
        "database": "ok",
        "redis": "unknown",
        "celery_worker": "unknown",
    }
    assert payload["ai_usage"] == {
        "events": 3,
        "input_tokens": 620,
        "output_tokens": 140,
        "estimated_cost_usd": 0.0122,
    }


@pytest.mark.asyncio
async def test_cost_summary_returns_totals_and_breakdowns(client: AsyncClient, session_factory) -> None:
    await _seed_ai_usage_data(session_factory)

    response = await client.get("/ops/costs/summary")
    assert response.status_code == 200
    payload = response.json()

    assert payload["totals"] == {
        "events": 3,
        "input_tokens": 620,
        "output_tokens": 140,
        "estimated_cost_usd": 0.0122,
    }
    assert payload["by_stage"] == [
        {
            "key": "content_filter",
            "events": 2,
            "input_tokens": 320,
            "output_tokens": 60,
            "estimated_cost_usd": 0.0032,
            "label": None,
        },
        {
            "key": "editorial",
            "events": 1,
            "input_tokens": 300,
            "output_tokens": 80,
            "estimated_cost_usd": 0.009,
            "label": None,
        },
    ]
    assert payload["by_field"] == [
        {
            "key": "1",
            "label": "Linh vuc Usage A",
            "events": 2,
            "input_tokens": 420,
            "output_tokens": 100,
            "estimated_cost_usd": 0.0102,
        },
        {
            "key": "2",
            "label": "Linh vuc Usage B",
            "events": 1,
            "input_tokens": 200,
            "output_tokens": 40,
            "estimated_cost_usd": 0.002,
        },
    ]
    assert payload["by_model"] == [
        {
            "key": "claude-haiku-4-5-20251001",
            "events": 2,
            "input_tokens": 320,
            "output_tokens": 60,
            "estimated_cost_usd": 0.0032,
            "label": None,
        },
        {
            "key": "claude-sonnet-4-6",
            "events": 1,
            "input_tokens": 300,
            "output_tokens": 80,
            "estimated_cost_usd": 0.009,
            "label": None,
        },
    ]
    assert payload["by_provider"] == [
        {
            "key": "claude",
            "events": 3,
            "input_tokens": 620,
            "output_tokens": 140,
            "estimated_cost_usd": 0.0122,
            "label": None,
        }
    ]


class _FakeTaskResult:
    def __init__(self, task_id: str):
        self.id = task_id


class _FakeCelery:
    def __init__(self):
        self.calls: list[tuple[str, list[int] | None, dict[str, object] | None]] = []

    def send_task(self, task_name: str, args=None, kwargs=None):
        self.calls.append((task_name, args, kwargs))
        return _FakeTaskResult(f"{task_name}-task-id")


async def _seed_field_readiness_data(session_factory) -> None:
    async with session_factory() as session:
        ready_field = Package(name="Field Ready", description="Ready", is_active=False, is_paused=False)
        blocked_field = Package(name="Field Blocked", description="Blocked", is_active=False, is_paused=False)
        session.add_all([ready_field, blocked_field])
        await session.flush()

        from src.core.models.field_source import FieldSource
        from src.core.models.content_filter import ContentFilter
        from src.core.models.priority_rule import PriorityRule
        from src.core.models.editorial_rule import EditorialRule
        from src.core.models.schedule_slot import ScheduleSlot
        from datetime import time

        session.add_all([
            FieldSource(
                package_id=ready_field.id,
                source_name="RSS A",
                platform="web",
                source_kind="rss",
                collection_method="rss_then_crawl",
                entry_value="https://example.com/feed.xml",
                priority=10,
                enabled=True,
                trust_tier="A",
                is_experimental=False,
            ),
            ContentFilter(
                package_id=ready_field.id,
                rule_name="loc",
                severity="hard_block",
                instruction_text="Loc dung linh vuc",
                examples_positive="dung",
                examples_negative="sai",
                is_active=True,
                sort_order=1,
            ),
            PriorityRule(
                package_id=ready_field.id,
                rule_name="uu_tien",
                instruction_text="uu tien",
                weight=10,
                is_active=True,
                sort_order=1,
            ),
            EditorialRule(
                package_id=ready_field.id,
                rule_name="bien_tap",
                instruction_text="bien tap",
                style_type="news",
                is_active=True,
                sort_order=1,
            ),
            ScheduleSlot(
                package_id=ready_field.id,
                slot_name="sang",
                is_active=True,
                deadline_time=time(8, 0),
                timezone="Asia/Ho_Chi_Minh",
                delivery_target="sms_xml_feed",
                requires_manual_review=True,
                collection_window_hours=24,
                collection_cutoff_minutes_before_deadline=60,
                dedup_lookback_hours=24,
            ),
        ])
        await session.commit()


@pytest.mark.asyncio
async def test_queue_overview_returns_counts_by_field(client: AsyncClient, session_factory) -> None:
    await _seed_dashboard_data(session_factory)

    response = await client.get("/ops/queue-overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["items"] == [
        {
            "field_id": 1,
            "field_name": "Linh vuc A",
            "pending_review": 1,
            "approved": 1,
            "published": 0,
            "rejected": 0,
        },
        {
            "field_id": 2,
            "field_name": "Linh vuc B",
            "pending_review": 0,
            "approved": 0,
            "published": 1,
            "rejected": 0,
        },
        {
            "field_id": 3,
            "field_name": "Linh vuc C",
            "pending_review": 0,
            "approved": 0,
            "published": 0,
            "rejected": 1,
        },
    ]


@pytest.mark.asyncio
async def test_field_readiness_overview_returns_ready_and_blocked_fields(client: AsyncClient, session_factory) -> None:
    await _seed_field_readiness_data(session_factory)

    response = await client.get("/ops/fields/readiness")
    assert response.status_code == 200
    payload = response.json()
    assert payload["items"][0]["field_name"] == "Field Ready"
    assert payload["items"][0]["ready_for_activation"] is True
    assert payload["items"][0]["blockers_count"] == 0
    assert payload["items"][1]["field_name"] == "Field Blocked"
    assert payload["items"][1]["ready_for_activation"] is False
    assert payload["items"][1]["blockers_count"] > 0


@pytest.mark.asyncio
async def test_ops_process_trigger_enqueues_processor_task(client: AsyncClient, session_factory, monkeypatch: pytest.MonkeyPatch) -> None:
    await _seed_field_readiness_data(session_factory)
    fake_celery = _FakeCelery()
    monkeypatch.setattr("src.ops.service.celery_app", fake_celery)

    response = await client.post("/ops/fields/1/process")
    assert response.status_code == 200
    assert response.json() == {
        "message": "Đã đưa field vào hàng đợi process",
        "field_id": 1,
        "task_id": "processors.process_package-task-id",
    }
    assert fake_celery.calls == [("processors.process_package", [1], None)]


@pytest.mark.asyncio
async def test_ops_publish_trigger_enqueues_publish_task(client: AsyncClient, session_factory, monkeypatch: pytest.MonkeyPatch) -> None:
    await _seed_field_readiness_data(session_factory)
    fake_celery = _FakeCelery()
    monkeypatch.setattr("src.ops.service.celery_app", fake_celery)

    response = await client.post("/ops/fields/1/publish")
    assert response.status_code == 200
    assert response.json() == {
        "message": "Đã đưa field vào hàng đợi publish",
        "field_id": 1,
        "task_id": "publishers.publish_package_approved-task-id",
    }
    assert fake_celery.calls == [("publishers.publish_package_approved", [1], None)]
