from __future__ import annotations

from dataclasses import dataclass

SUPPORTED_PLATFORMS = {"web", "x", "facebook", "telegram", "other_api"}
SUPPORTED_SOURCE_KINDS = {
    "rss",
    "news_section",
    "website_entrypoint",
    "direct_url_pattern",
    "x_account",
    "facebook_page",
    "telegram_channel",
    "api_provider",
    "custom_feed",
}
SUPPORTED_COLLECTION_METHODS = {
    "rss_then_crawl",
    "crawl_listing_then_follow",
    "direct_article_crawl",
    "official_api_poll",
    "official_api_stream",
    "third_party_api_poll",
}


@dataclass(slots=True)
class SourceValidationSummary:
    overall_status: str
    ready_for_activation: bool
    blockers: list[dict[str, str]]
    warnings: list[dict[str, str]]
    suggestions: list[dict[str, str]]


def validate_source(
    *,
    source_name: str,
    platform: str,
    source_kind: str,
    collection_method: str,
    entry_value: str,
    enabled: bool,
    trust_tier: str,
    is_experimental: bool,
) -> SourceValidationSummary:
    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    suggestions: list[dict[str, str]] = []

    source_name = source_name.strip()
    platform = platform.strip().lower()
    source_kind = source_kind.strip().lower()
    collection_method = collection_method.strip().lower()
    entry_value = entry_value.strip()
    trust_tier = trust_tier.strip().upper()

    if not source_name:
        blockers.append(_blocker("", "Vấn đề: Nguồn chưa có tên rõ ràng", "Cần làm: Nhập tên nguồn cho nguồn này"))

    if platform not in SUPPORTED_PLATFORMS:
        blockers.append(
            _blocker(
                source_name,
                f'Vấn đề: Nền tảng "{platform}" không được hỗ trợ',
                "Cần làm: Chọn nền tảng nguồn được hệ thống hỗ trợ",
            )
        )

    if not source_kind:
        blockers.append(
            _blocker(
                source_name,
                "Vấn đề: Nguồn chưa có loại nguồn rõ ràng",
                "Cần làm: Chọn loại nguồn phù hợp cho nguồn này",
            )
        )
    elif source_kind not in SUPPORTED_SOURCE_KINDS:
        blockers.append(
            _blocker(
                source_name,
                f'Vấn đề: Loại nguồn "{source_kind}" chưa được hỗ trợ',
                "Cần làm: Chọn loại nguồn được hệ thống hỗ trợ",
            )
        )

    if not collection_method:
        blockers.append(
            _blocker(
                source_name,
                "Vấn đề: Nguồn chưa có cách thu thập",
                "Cần làm: Chọn cách thu thập phù hợp cho nguồn này",
            )
        )
    elif collection_method not in SUPPORTED_COLLECTION_METHODS:
        blockers.append(
            _blocker(
                source_name,
                f'Vấn đề: Cách thu thập "{collection_method}" chưa được hỗ trợ',
                "Cần làm: Chọn cách thu thập được hệ thống hỗ trợ",
            )
        )

    if not entry_value:
        blockers.append(
            _blocker(
                source_name,
                "Vấn đề: Nguồn chưa có địa chỉ hoặc định danh rõ ràng",
                "Cần làm: Nhập URL, feed hoặc định danh của nguồn này",
            )
        )

    if trust_tier not in {"A", "B", "C"}:
        blockers.append(
            _blocker(
                source_name,
                f'Vấn đề: Mức độ tin cậy "{trust_tier}" không hợp lệ',
                "Cần làm: Chọn mức độ tin cậy A, B hoặc C",
            )
        )

    if not enabled:
        warnings.append(
            _warning(
                source_name,
                "Lưu ý: Nguồn này đang tắt",
                "Khuyến nghị: Bật nguồn nếu muốn field sử dụng nguồn này",
            )
        )

    if is_experimental or trust_tier == "C":
        warnings.append(
            _warning(
                source_name,
                "Lưu ý: Nguồn này là nguồn thử nghiệm",
                "Khuyến nghị: Nên bổ sung thêm nguồn ổn định hơn",
            )
        )
        suggestions.append(
            _suggestion(
                source_name,
                "Gợi ý: Nên ưu tiên nguồn ổn định hơn cho field production",
                "Cần làm: Thêm ít nhất một nguồn Tier A hoặc Tier B",
            )
        )

    ready_for_activation = not blockers
    overall_status = "ready" if ready_for_activation else "not_ready"

    return SourceValidationSummary(
        overall_status=overall_status,
        ready_for_activation=ready_for_activation,
        blockers=blockers,
        warnings=warnings,
        suggestions=suggestions,
    )


def _blocker(source_name: str, message: str, action_hint: str) -> dict[str, str]:
    return {
        "scope": "source",
        "target": source_name,
        "message": message,
        "action_hint": action_hint,
    }


def _warning(source_name: str, message: str, action_hint: str) -> dict[str, str]:
    return {
        "scope": "source",
        "target": source_name,
        "message": message,
        "action_hint": action_hint,
    }


def _suggestion(source_name: str, message: str, action_hint: str) -> dict[str, str]:
    return {
        "scope": "source",
        "target": source_name,
        "message": message,
        "action_hint": action_hint,
    }
