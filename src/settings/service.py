from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.app_setting import AppSetting, AppSettingAudit

# ---------------------------------------------------------------------------
# Định nghĩa tất cả settings có thể chỉnh sửa trên UI
# Đây là "schema" — những key này sẽ được seed vào DB lần đầu
# ---------------------------------------------------------------------------
SETTINGS_SCHEMA: list[dict[str, Any]] = [
    # ── AI Model ────────────────────────────────────────────────────────────
    {
        "key": "claude_model_filter",
        "category": "ai_model",
        "value_type": "str",
        "label": "Model Filter",
        "description": "Model Claude dùng để lọc nội dung (content filter). Ví dụ: claude-haiku-4-5-20251001",
    },
    {
        "key": "claude_model_summary",
        "category": "ai_model",
        "value_type": "str",
        "label": "Model Summary",
        "description": "Model Claude dùng để tóm tắt bài viết.",
    },
    {
        "key": "claude_model_editor",
        "category": "ai_model",
        "value_type": "str",
        "label": "Model Editor",
        "description": "Model Claude dùng để biên tập bài viết (editorial). Ví dụ: claude-sonnet-4-6",
    },
    {
        "key": "claude_model_recheck",
        "category": "ai_model",
        "value_type": "str",
        "label": "Model Recheck",
        "description": "Model Claude dùng để kiểm tra lại sau biên tập.",
    },
    {
        "key": "claude_filter_max_tokens",
        "category": "ai_model",
        "value_type": "int",
        "label": "Max Tokens — Filter",
        "description": "Số token tối đa Claude trả về khi chạy content filter. Khuyến nghị: 350+",
    },
    {
        "key": "claude_recheck_max_tokens",
        "category": "ai_model",
        "value_type": "int",
        "label": "Max Tokens — Recheck",
        "description": "Số token tối đa Claude trả về khi recheck sau biên tập.",
    },
    {
        "key": "claude_summary_max_tokens",
        "category": "ai_model",
        "value_type": "int",
        "label": "Max Tokens — Summary",
        "description": "Số token tối đa Claude trả về khi tóm tắt.",
    },
    {
        "key": "claude_editor_max_tokens",
        "category": "ai_model",
        "value_type": "int",
        "label": "Max Tokens — Editor",
        "description": "Số token tối đa Claude trả về khi biên tập (normal mode).",
    },
    {
        "key": "claude_economy_editor_max_tokens",
        "category": "ai_model",
        "value_type": "int",
        "label": "Max Tokens — Editor (Economy)",
        "description": "Số token tối đa khi biên tập ở chế độ tiết kiệm.",
    },
    {
        "key": "claude_timeout_seconds",
        "category": "ai_model",
        "value_type": "float",
        "label": "Timeout (giây)",
        "description": "Thời gian chờ tối đa mỗi lần gọi Claude API.",
    },
    {
        "key": "claude_max_retries",
        "category": "ai_model",
        "value_type": "int",
        "label": "Số lần retry",
        "description": "Số lần thử lại tối đa khi gọi Claude API thất bại.",
    },
    # ── Pipeline ────────────────────────────────────────────────────────────
    {
        "key": "processor_raw_limit",
        "category": "pipeline",
        "value_type": "int",
        "label": "Raw Article Limit mỗi batch",
        "description": "Số bài tối đa lấy từ raw_articles để xử lý mỗi lần chạy pipeline.",
    },
    {
        "key": "processor_recheck_only_warnings",
        "category": "pipeline",
        "value_type": "bool",
        "label": "Chỉ Recheck khi có Warning",
        "description": "Nếu bật, chỉ chạy recheck sau biên tập khi bài có soft_warning. Tắt = recheck tất cả.",
    },
    {
        "key": "automation_stagger_base_seconds",
        "category": "pipeline",
        "value_type": "float",
        "label": "Stagger Delay (giây)",
        "description": "Độ trễ cơ sở giữa các field khi chạy automation dispatch.",
    },
    {
        "key": "collector_http_timeout_seconds",
        "category": "pipeline",
        "value_type": "float",
        "label": "HTTP Timeout Collector (giây)",
        "description": "Thời gian chờ tối đa khi thu thập bài từ RSS/nguồn web.",
    },
    {
        "key": "collector_retry_attempts",
        "category": "pipeline",
        "value_type": "int",
        "label": "Retry Collector",
        "description": "Số lần thử lại khi thu thập bài thất bại.",
    },
    # ── Rate Limit ──────────────────────────────────────────────────────────
    {
        "key": "ai_rate_limit_enabled",
        "category": "rate_limit",
        "value_type": "bool",
        "label": "Bật Rate Limit AI",
        "description": "Bật/tắt giới hạn tốc độ gọi Claude API.",
    },
    {
        "key": "ai_rate_limit_requests_per_minute",
        "category": "rate_limit",
        "value_type": "int",
        "label": "Requests/phút",
        "description": "Số lần gọi AI tối đa mỗi phút.",
    },
    {
        "key": "ai_rate_limit_tokens_per_minute",
        "category": "rate_limit",
        "value_type": "int",
        "label": "Tokens/phút",
        "description": "Tổng token tối đa gửi đến AI mỗi phút.",
    },
    # ── Telegram ─────────────────────────────────────────────────────────────
    {
        "key": "telegram_manager_chat_ids",
        "category": "telegram",
        "value_type": "str",
        "label": "Manager Chat IDs",
        "description": "Danh sách chat_id Telegram nhận thông báo, cách nhau bằng dấu phẩy.",
    },
    {
        "key": "telegram_aggregated_alerts_only",
        "category": "telegram",
        "value_type": "bool",
        "label": "Chỉ gửi Alert tổng hợp",
        "description": "Nếu bật, chỉ gửi thông báo tổng hợp thay vì từng bài.",
    },
    {
        "key": "telegram_alert_interval_minutes",
        "category": "telegram",
        "value_type": "int",
        "label": "Khoảng cách Alert (phút)",
        "description": "Tần suất gửi alert tổng hợp qua Telegram.",
    },
]

# Map key → settings field name trong config.py
_CONFIG_ATTR_MAP: dict[str, str] = {
    "claude_model_filter": "claude_model_filter",
    "claude_model_summary": "claude_model_summary",
    "claude_model_editor": "claude_model_editor",
    "claude_model_recheck": "claude_model_recheck",
    "claude_filter_max_tokens": "claude_filter_max_tokens",
    "claude_recheck_max_tokens": "claude_recheck_max_tokens",
    "claude_summary_max_tokens": "claude_summary_max_tokens",
    "claude_editor_max_tokens": "claude_editor_max_tokens",
    "claude_economy_editor_max_tokens": "claude_economy_editor_max_tokens",
    "claude_timeout_seconds": "claude_timeout_seconds",
    "claude_max_retries": "claude_max_retries",
    "processor_raw_limit": "processor_raw_limit",
    "processor_recheck_only_warnings": "processor_recheck_only_warnings",
    "automation_stagger_base_seconds": "automation_stagger_base_seconds",
    "collector_http_timeout_seconds": "collector_http_timeout_seconds",
    "collector_retry_attempts": "collector_retry_attempts",
    "ai_rate_limit_enabled": "ai_rate_limit_enabled",
    "ai_rate_limit_requests_per_minute": "ai_rate_limit_requests_per_minute",
    "ai_rate_limit_tokens_per_minute": "ai_rate_limit_tokens_per_minute",
    "telegram_manager_chat_ids": "telegram_manager_chat_ids",
    "telegram_aggregated_alerts_only": "telegram_aggregated_alerts_only",
    "telegram_alert_interval_minutes": "telegram_alert_interval_minutes",
}

CATEGORY_LABELS: dict[str, str] = {
    "ai_model": "AI Model & Tokens",
    "pipeline": "Pipeline",
    "rate_limit": "Rate Limit",
    "telegram": "Telegram",
}


def _env_default(key: str) -> str:
    """Lấy giá trị mặc định từ .env / config."""
    from src.core.config import settings as _settings

    attr = _CONFIG_ATTR_MAP.get(key, key)
    val = getattr(_settings, attr, "")
    return str(val) if val is not None else ""


async def get_all_settings(session: AsyncSession) -> list[dict[str, Any]]:
    """Trả về tất cả settings với giá trị hiệu lực (DB override .env)."""
    rows = {
        row.key: row
        for row in (await session.scalars(select(AppSetting))).all()
    }
    result = []
    for schema in SETTINGS_SCHEMA:
        key = schema["key"]
        db_row = rows.get(key)
        effective_value = db_row.value if db_row else _env_default(key)
        result.append(
            {
                **schema,
                "value": effective_value,
                "source": "db" if db_row else "env",
                "updated_at": db_row.updated_at if db_row else None,
            }
        )
    return result


async def get_settings_by_category(session: AsyncSession) -> dict[str, list[dict[str, Any]]]:
    """Nhóm settings theo category."""
    all_settings = await get_all_settings(session)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in all_settings:
        cat = item["category"]
        grouped.setdefault(cat, []).append(item)
    return grouped


async def upsert_setting(
    session: AsyncSession,
    key: str,
    new_value: str,
) -> AppSetting:
    """Lưu setting vào DB và ghi audit log."""
    schema = next((s for s in SETTINGS_SCHEMA if s["key"] == key), None)
    if schema is None:
        raise ValueError(f"Unknown setting key: {key}")

    # Validate value_type
    _validate_value(key, new_value, schema["value_type"])

    existing = await session.get(AppSetting, key)
    old_value = existing.value if existing else None

    now = datetime.now(timezone.utc)
    if existing:
        existing.value = new_value
        existing.updated_at = now
    else:
        existing = AppSetting(
            key=key,
            value=new_value,
            category=schema["category"],
            value_type=schema["value_type"],
            label=schema["label"],
            description=schema.get("description"),
            updated_at=now,
        )
        session.add(existing)

    # Audit log
    audit = AppSettingAudit(
        key=key,
        old_value=old_value,
        new_value=new_value,
        changed_at=now,
    )
    session.add(audit)
    await session.commit()
    await session.refresh(existing)
    return existing


async def reset_setting_to_env(session: AsyncSession, key: str) -> None:
    """Xóa override DB, rollback về giá trị .env."""
    existing = await session.get(AppSetting, key)
    if existing:
        old_value = existing.value
        env_value = _env_default(key)
        await session.delete(existing)
        audit = AppSettingAudit(
            key=key,
            old_value=old_value,
            new_value=f"[reset to env: {env_value}]",
            changed_at=datetime.now(timezone.utc),
        )
        session.add(audit)
        await session.commit()


async def get_audit_log(
    session: AsyncSession,
    key: str | None = None,
    limit: int = 50,
) -> list[AppSettingAudit]:
    """Lấy audit log, tùy chọn lọc theo key."""
    query = select(AppSettingAudit).order_by(AppSettingAudit.changed_at.desc()).limit(limit)
    if key:
        query = query.where(AppSettingAudit.key == key)
    return list((await session.scalars(query)).all())


def _validate_value(key: str, value: str, value_type: str) -> None:
    try:
        if value_type == "int":
            int(value)
        elif value_type == "float":
            float(value)
        elif value_type == "bool":
            if value.lower() not in {"true", "false", "1", "0", "yes", "no"}:
                raise ValueError(f"Giá trị bool không hợp lệ: {value!r}")
    except ValueError as exc:
        raise ValueError(f"Giá trị không hợp lệ cho '{key}' (kiểu {value_type}): {exc}") from exc


def get_masked_api_keys() -> list[dict[str, str]]:
    """Trả về các API key ở dạng masked để hiển thị read-only."""
    from src.core.config import settings as _settings

    def _mask(val: str) -> str:
        if not val or len(val) < 12:
            return "Chưa cấu hình"
        return f"{val[:8]}...{val[-4:]}"

    return [
        {
            "label": "Anthropic (Claude) API Key",
            "env_var": "CLAUDE_API_KEY",
            "masked": _mask(_settings.claude_api_key),
            "is_set": bool(_settings.claude_api_key),
        },
        {
            "label": "Grok API Key",
            "env_var": "GROK_API_KEY",
            "masked": _mask(_settings.grok_api_key),
            "is_set": bool(_settings.grok_api_key),
        },
        {
            "label": "Perplexity API Key",
            "env_var": "PERPLEXITY_API_KEY",
            "masked": _mask(_settings.perplexity_api_key),
            "is_set": bool(_settings.perplexity_api_key),
        },
        {
            "label": "Telegram Bot Token",
            "env_var": "TELEGRAM_BOT_TOKEN",
            "masked": _mask(_settings.telegram_bot_token),
            "is_set": bool(_settings.telegram_bot_token),
        },
    ]


def get_cost_rates_display() -> list[dict[str, str]]:
    """Đọc cost rates từ .env và format thành list để hiển thị."""
    import json
    from src.core.config import settings as _settings

    try:
        raw = json.loads(_settings.ai_cost_rates_json or "{}")
    except Exception:
        return []

    rows = []
    for provider, models in raw.items():
        if not isinstance(models, dict):
            continue
        for model_name, rates in models.items():
            if not isinstance(rates, dict):
                continue
            rows.append(
                {
                    "provider": provider,
                    "model": model_name,
                    "input_per_million": str(rates.get("input_per_million", "?")),
                    "output_per_million": str(rates.get("output_per_million", "?")),
                }
            )
    return rows
