from __future__ import annotations

import asyncio
import calendar
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser

from src.collectors.schemas import CollectedItem


def _entry_published_at(entry: Any) -> datetime | None:
    published = getattr(entry, "published_parsed", None)
    if published is not None:
        return datetime.fromtimestamp(calendar.timegm(published), tz=timezone.utc)
    published_text = getattr(entry, "published", None) or getattr(entry, "updated", None)
    if not published_text:
        return None
    try:
        parsed = parsedate_to_datetime(published_text)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _collect_sync(source) -> list[dict[str, Any]]:
    feed = feedparser.parse(source.source_url)
    items: list[dict[str, Any]] = []
    for entry in feed.entries:
        content = getattr(entry, "summary", None) or getattr(entry, "description", None) or ""
        items.append(
            CollectedItem(
                title=getattr(entry, "title", "").strip(),
                url=getattr(entry, "link", "").strip(),
                raw_content=str(content).strip(),
                published_at=_entry_published_at(entry),
                source=getattr(source, "source_name", None) or source.source_url,
                source_type="rss",
                metadata={
                    "feed_title": feed.feed.get("title") if hasattr(feed, "feed") else None,
                    "entry_link": getattr(entry, "link", None),
                },
            ).model_dump()
        )
    return items


async def collect(source) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_collect_sync, source)
