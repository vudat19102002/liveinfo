from __future__ import annotations

from datetime import time

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.models.content_filter import ContentFilter
from src.core.models.editorial_rule import EditorialRule
from src.core.models.field_source import FieldSource
from src.core.models.package import Package
from src.core.models.priority_rule import PriorityRule
from src.core.models.schedule_slot import ScheduleSlot
from src.fields.readiness import evaluate_field_readiness
from src.fields.source_service import (
    SUPPORTED_COLLECTION_METHODS,
    SUPPORTED_SOURCE_KINDS,
    validate_source,
)


@pytest.fixture()
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db_session:
        yield db_session

    await engine.dispose()


async def _create_package(
    session: AsyncSession,
    *,
    name: str = "Field A",
    description: str = "Demo field for readiness checks",
    sources: list[dict[str, object]] | None = None,
    include_policy: bool = False,
    policy_filter_severity: str = "hard_block",
    policy_examples: tuple[str | None, str | None] = ("Bai dung linh vuc", "Bai ngoai linh vuc"),
    slots: list[dict[str, object]] | None = None,
) -> Package:
    package = Package(name=name, description=description)
    session.add(package)
    await session.commit()
    await session.refresh(package)

    if sources:
        session.add_all([FieldSource(package_id=package.id, **source) for source in sources])
    if include_policy:
        session.add_all(
            [
                ContentFilter(
                    package_id=package.id,
                    rule_name="loc_dung_chu_de",
                    severity=policy_filter_severity,
                    instruction_text="Chỉ giữ nội dung đúng lĩnh vực.",
                    examples_positive=policy_examples[0],
                    examples_negative=policy_examples[1],
                    is_active=True,
                    sort_order=1,
                ),
                PriorityRule(
                    package_id=package.id,
                    rule_name="uu_tien_bai_noi_bat",
                    instruction_text="Ưu tiên bài đúng lĩnh vực và có tính thời sự.",
                    weight=10,
                    is_active=True,
                    sort_order=1,
                ),
                EditorialRule(
                    package_id=package.id,
                    rule_name="bien_tap_ngan_gon",
                    instruction_text="Biên tập ngắn gọn, rõ ràng, đúng lĩnh vực.",
                    style_type="news",
                    is_active=True,
                    sort_order=1,
                ),
            ]
        )
    if slots:
        session.add_all([ScheduleSlot(package_id=package.id, **slot) for slot in slots])

    await session.commit()
    return package


def _slot_payload(*, delivery_target: str = "sms_xml_feed") -> dict[str, object]:
    return {
        "slot_name": "ban_tin_sang",
        "is_active": True,
        "deadline_time": time(8, 0),
        "timezone": "Asia/Ho_Chi_Minh",
        "delivery_target": delivery_target,
        "requires_manual_review": True,
        "collection_window_hours": 24,
        "collection_cutoff_minutes_before_deadline": 60,
        "dedup_lookback_hours": 24,
    }


def test_supported_source_constants_include_expected_values() -> None:
    assert "rss" in SUPPORTED_SOURCE_KINDS
    assert "news_section" in SUPPORTED_SOURCE_KINDS
    assert "rss_then_crawl" in SUPPORTED_COLLECTION_METHODS
    assert "official_api_poll" in SUPPORTED_COLLECTION_METHODS


def test_validate_source_requires_kind_and_collection_method() -> None:
    result = validate_source(
        source_name="RSS A",
        platform="web",
        source_kind="",
        collection_method="",
        entry_value="https://example.com/feed.xml",
        enabled=True,
        trust_tier="A",
        is_experimental=False,
    )

    assert result.ready_for_activation is False
    assert result.blockers == [
        {
            "scope": "source",
            "target": "RSS A",
            "message": "Vấn đề: Nguồn chưa có loại nguồn rõ ràng",
            "action_hint": "Cần làm: Chọn loại nguồn phù hợp cho nguồn này",
        },
        {
            "scope": "source",
            "target": "RSS A",
            "message": "Vấn đề: Nguồn chưa có cách thu thập",
            "action_hint": "Cần làm: Chọn cách thu thập phù hợp cho nguồn này",
        },
    ]
    assert result.warnings == []
    assert result.suggestions == []


def test_validate_source_warns_for_experimental_source() -> None:
    result = validate_source(
        source_name="Twitter API bridge",
        platform="other_api",
        source_kind="api_provider",
        collection_method="third_party_api_poll",
        entry_value="https://third-party.example/api",
        enabled=True,
        trust_tier="C",
        is_experimental=True,
    )

    assert result.ready_for_activation is True
    assert result.blockers == []
    assert result.warnings == [
        {
            "scope": "source",
            "target": "Twitter API bridge",
            "message": "Lưu ý: Nguồn này là nguồn thử nghiệm",
            "action_hint": "Khuyến nghị: Nên bổ sung thêm nguồn ổn định hơn",
        }
    ]
    assert result.suggestions == [
        {
            "scope": "source",
            "target": "Twitter API bridge",
            "message": "Gợi ý: Nên ưu tiên nguồn ổn định hơn cho field production",
            "action_hint": "Cần làm: Thêm ít nhất một nguồn Tier A hoặc Tier B",
        }
    ]


def test_validate_source_accepts_supported_source() -> None:
    result = validate_source(
        source_name="VnExpress RSS",
        platform="web",
        source_kind="rss",
        collection_method="rss_then_crawl",
        entry_value="https://vnexpress.net/rss/tin-moi-nhat.rss",
        enabled=True,
        trust_tier="A",
        is_experimental=False,
    )

    assert result.ready_for_activation is True
    assert result.blockers == []
    assert result.warnings == []
    assert result.suggestions == []


def test_validate_source_normalizes_whitespace_and_case() -> None:
    result = validate_source(
        source_name="  VnExpress RSS  ",
        platform=" WEB ",
        source_kind=" RSS ",
        collection_method=" RSS_THEN_CRAWL ",
        entry_value="  https://vnexpress.net/rss/tin-moi-nhat.rss  ",
        enabled=True,
        trust_tier=" a ",
        is_experimental=False,
    )

    assert result.ready_for_activation is True
    assert result.blockers == []
    assert result.warnings == []
    assert result.suggestions == []


@pytest.mark.asyncio
async def test_readiness_returns_blocker_when_no_enabled_sources(session: AsyncSession) -> None:
    package = await _create_package(
        session,
        sources=[
            {
                "source_name": "RSS A",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.com/feed.xml",
                "priority": 10,
                "enabled": False,
                "trust_tier": "A",
                "is_experimental": False,
            }
        ],
        include_policy=True,
        slots=[_slot_payload()],
    )

    readiness = await evaluate_field_readiness(session, package.id)

    assert readiness.ready_for_activation is False
    assert readiness.blockers[0]["message"] == "Vấn đề: Chưa có nguồn nào đang bật"


@pytest.mark.asyncio
async def test_readiness_returns_warning_for_single_source(session: AsyncSession) -> None:
    package = await _create_package(
        session,
        sources=[
            {
                "source_name": "RSS A",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.com/feed.xml",
                "priority": 10,
                "enabled": True,
                "trust_tier": "A",
                "is_experimental": False,
            }
        ],
        include_policy=True,
        slots=[_slot_payload()],
    )

    readiness = await evaluate_field_readiness(session, package.id)

    assert readiness.ready_for_activation is True
    assert readiness.warnings[0]["message"] == "Lưu ý: Field hiện chỉ có một nguồn dữ liệu"


@pytest.mark.asyncio
async def test_readiness_blocks_missing_policy_groups(session: AsyncSession) -> None:
    package = await _create_package(
        session,
        sources=[
            {
                "source_name": "RSS A",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.com/feed.xml",
                "priority": 10,
                "enabled": True,
                "trust_tier": "A",
                "is_experimental": False,
            },
            {
                "source_name": "RSS B",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.org/feed.xml",
                "priority": 20,
                "enabled": True,
                "trust_tier": "A",
                "is_experimental": False,
            },
        ],
        include_policy=False,
        slots=[_slot_payload()],
    )

    readiness = await evaluate_field_readiness(session, package.id)

    messages = {item["message"] for item in readiness.blockers}
    assert readiness.ready_for_activation is False
    assert "Vấn đề: Field chưa có bộ lọc nội dung" in messages
    assert "Vấn đề: Field chưa có quy tắc ưu tiên" in messages
    assert "Vấn đề: Field chưa có quy tắc biên tập" in messages


@pytest.mark.asyncio
async def test_readiness_warns_for_thin_policy_but_still_allows_activation(session: AsyncSession) -> None:
    package = await _create_package(
        session,
        sources=[
            {
                "source_name": "RSS A",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.com/feed.xml",
                "priority": 10,
                "enabled": True,
                "trust_tier": "A",
                "is_experimental": False,
            },
            {
                "source_name": "RSS B",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.org/feed.xml",
                "priority": 20,
                "enabled": True,
                "trust_tier": "B",
                "is_experimental": False,
            },
        ],
        include_policy=True,
        policy_filter_severity="soft_warning",
        policy_examples=(None, None),
        slots=[_slot_payload()],
    )

    readiness = await evaluate_field_readiness(session, package.id)

    warning_messages = {item["message"] for item in readiness.warnings}
    assert readiness.ready_for_activation is True
    assert readiness.blockers == []
    assert "Lưu ý: Bộ lọc nội dung hiện chưa có quy tắc chặn cứng" in warning_messages
    assert "Lưu ý: Bộ lọc nội dung hiện chưa có ví dụ minh họa" in warning_messages


@pytest.mark.asyncio
async def test_readiness_blocks_whitespace_only_slot_delivery_target(session: AsyncSession) -> None:
    package = await _create_package(
        session,
        sources=[
            {
                "source_name": "RSS A",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.com/feed.xml",
                "priority": 10,
                "enabled": True,
                "trust_tier": "A",
                "is_experimental": False,
            },
            {
                "source_name": "RSS B",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.org/feed.xml",
                "priority": 20,
                "enabled": True,
                "trust_tier": "A",
                "is_experimental": False,
            },
        ],
        include_policy=True,
        slots=[_slot_payload(delivery_target="   ")],
    )

    readiness = await evaluate_field_readiness(session, package.id)

    assert readiness.ready_for_activation is False
    assert readiness.blockers[0]["message"] == 'Vấn đề: Slot "ban_tin_sang" chưa có target đầu ra'


@pytest.mark.asyncio
async def test_readiness_blocks_invalid_slot_configuration(session: AsyncSession) -> None:
    package = await _create_package(
        session,
        sources=[
            {
                "source_name": "RSS A",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.com/feed.xml",
                "priority": 10,
                "enabled": True,
                "trust_tier": "A",
                "is_experimental": False,
            },
            {
                "source_name": "RSS B",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.org/feed.xml",
                "priority": 20,
                "enabled": True,
                "trust_tier": "A",
                "is_experimental": False,
            },
        ],
        include_policy=True,
        slots=[_slot_payload(delivery_target="")],
    )

    readiness = await evaluate_field_readiness(session, package.id)

    assert readiness.ready_for_activation is False
    assert readiness.blockers[0]["message"] == 'Vấn đề: Slot "ban_tin_sang" chưa có target đầu ra'


@pytest.mark.asyncio
async def test_readiness_accepts_complete_setup(session: AsyncSession) -> None:
    package = await _create_package(
        session,
        sources=[
            {
                "source_name": "RSS A",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.com/feed.xml",
                "priority": 10,
                "enabled": True,
                "trust_tier": "A",
                "is_experimental": False,
            },
            {
                "source_name": "RSS B",
                "platform": "web",
                "source_kind": "rss",
                "collection_method": "rss_then_crawl",
                "entry_value": "https://example.org/feed.xml",
                "priority": 20,
                "enabled": True,
                "trust_tier": "B",
                "is_experimental": False,
            },
        ],
        include_policy=True,
        slots=[_slot_payload()],
    )

    readiness = await evaluate_field_readiness(session, package.id)

    assert readiness.ready_for_activation is True
    assert readiness.blockers == []
    assert readiness.warnings == []
    assert readiness.suggestions == []
