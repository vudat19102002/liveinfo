from __future__ import annotations

import pytest

from src.fields.service import review_field_setup_quality
from src.setup_assistant.service import review_field_setup


@pytest.mark.asyncio
async def test_review_field_setup_scores_vague_configuration() -> None:
    result = await review_field_setup(
        name="Tin",
        description="Lay tin moi",
        sources=["https://vnexpress.net"],
    )

    assert result.score == 35
    assert result.issues == [
        "Ten linh vuc qua chung, can cu the hon.",
        "Mo ta linh vuc chua du chi tiet.",
        "Nguon thong tin qua rong, can entrypoint cu the hon.",
    ]
    assert result.suggestions == [
        "Dat ten linh vuc ro rang hon, vi du theo chu de hoac nhom nguon.",
        "Bo sung pham vi, loai noi dung va goc nhin uu tien cho linh vuc.",
        "Them RSS, category page, tag page, hoac entrypoint cu the thay vi chi dung trang chu.",
    ]


@pytest.mark.asyncio
async def test_review_field_setup_keeps_full_score_for_well_specified_field() -> None:
    result = await review_field_setup(
        name="Kinh doanh va dau tu",
        description="Theo doi thi truong, doanh nghiep, dau tu, va chinh sach anh huong den nha dau tu.",
        sources=["https://example.com/rss/kinh-doanh.xml"],
    )

    assert result.score == 100
    assert result.issues == []
    assert result.suggestions == []


@pytest.mark.asyncio
async def test_review_field_setup_detects_broad_homepage_but_not_specific_feed_path() -> None:
    homepage_result = await review_field_setup(
        name="Kinh doanh va dau tu",
        description="Theo doi thi truong, doanh nghiep, dau tu, va chinh sach anh huong den nha dau tu.",
        sources=["https://example.com"],
    )

    assert homepage_result.score == 75
    assert homepage_result.issues == ["Nguon thong tin qua rong, can entrypoint cu the hon."]
    assert homepage_result.suggestions == [
        "Them RSS, category page, tag page, hoac entrypoint cu the thay vi chi dung trang chu.",
    ]

    feed_result = await review_field_setup(
        name="Kinh doanh va dau tu",
        description="Theo doi thi truong, doanh nghiep, dau tu, va chinh sach anh huong den nha dau tu.",
        sources=["https://example.com/rss/kinh-doanh.xml"],
    )

    assert feed_result.score == 100
    assert feed_result.issues == []
    assert feed_result.suggestions == []


@pytest.mark.asyncio
async def test_fields_service_review_helper_uses_setup_assistant() -> None:
    result = await review_field_setup_quality(
        name="Tin",
        description="Lay tin moi",
        sources=["https://vnexpress.net"],
    )

    assert result.score == 35
    assert result.issues == [
        "Ten linh vuc qua chung, can cu the hon.",
        "Mo ta linh vuc chua du chi tiet.",
        "Nguon thong tin qua rong, can entrypoint cu the hon.",
    ]
    assert result.suggestions == [
        "Dat ten linh vuc ro rang hon, vi du theo chu de hoac nhom nguon.",
        "Bo sung pham vi, loai noi dung va goc nhin uu tien cho linh vuc.",
        "Them RSS, category page, tag page, hoac entrypoint cu the thay vi chi dung trang chu.",
    ]
