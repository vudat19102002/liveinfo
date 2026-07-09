from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timezone
from typing import Any

import structlog
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.collectors import utils
from src.collectors.adapters import collect_bluesky, collect_newdatas, collect_rss, collect_twitter
from src.acquisition import service as acquisition_service
from src.collectors.langgraph_flow import run_discovery_flow
from src.core.models.field_source import FieldSource
from src.core.models.package import Package
from src.core.models.package_source import PackageSource
from src.core.models.raw_article import RawArticle

logger = structlog.get_logger(__name__)

adapter_map: dict[str, Callable[[Any], Any]] = {
    "rss": collect_rss,
    "twitter": collect_twitter,
    "bluesky": collect_bluesky,
    "newdatas": collect_newdatas,
    "ai_discovered": collect_rss,
}


@dataclass(slots=True)
class RuntimeResolvedSource:
    source_type: str
    source_url: str
    source_name: str | None
    discovered_by_ai: bool
    is_active: bool


def _coerce_source_dict(source: dict[str, Any] | PackageSource, package_id: int) -> dict[str, Any]:
    if isinstance(source, PackageSource):
        return {
            "source_type": source.source_type,
            "source_url": source.source_url,
            "source_name": source.source_name,
            "discovered_by_ai": source.discovered_by_ai,
            "is_active": source.is_active,
            "package_id": package_id,
        }
    data = dict(source)
    data.setdefault("source_type", "ai_discovered")
    data.setdefault("discovered_by_ai", True)
    data.setdefault("is_active", True)
    data["package_id"] = package_id
    return data


async def _load_package(session: AsyncSession, package_id: int) -> Package:
    package = await session.scalar(
        select(Package).options(selectinload(Package.sources), selectinload(Package.field_sources)).where(Package.id == package_id)
    )
    if package is None:
        raise LookupError(f"package {package_id} not found")
    return package


def _resolve_field_source(field_source: FieldSource) -> RuntimeResolvedSource | None:
    if not field_source.enabled:
        return None

    platform = field_source.platform.strip().lower()
    source_kind = field_source.source_kind.strip().lower()
    collection_method = field_source.collection_method.strip().lower()

    if platform == "web" and source_kind == "rss" and collection_method == "rss_then_crawl":
        return RuntimeResolvedSource(
            source_type="rss",
            source_url=field_source.entry_value,
            source_name=field_source.source_name,
            discovered_by_ai=False,
            is_active=True,
        )

    logger.warning(
        "collector.field_source_unsupported",
        field_source_id=field_source.id,
        package_id=field_source.package_id,
        platform=field_source.platform,
        source_kind=field_source.source_kind,
        collection_method=field_source.collection_method,
    )
    return None


def _runtime_sources_for_package(package: Package) -> list[PackageSource | RuntimeResolvedSource]:
    resolved_field_sources = [
        resolved
        for source in package.field_sources
        if (resolved := _resolve_field_source(source)) is not None
    ]
    if resolved_field_sources:
        return resolved_field_sources
    return [source for source in package.sources if source.is_active and not source.discovered_by_ai]


async def _ensure_discovered_sources(
    session: AsyncSession,
    package: Package,
    discovered_sources: list[dict[str, Any] | PackageSource],
) -> list[PackageSource]:
    persisted: list[PackageSource] = []
    for source in discovered_sources:
        data = _coerce_source_dict(source, package.id)
        existing = await session.scalar(
            select(PackageSource).where(
                PackageSource.package_id == package.id,
                PackageSource.source_url == data["source_url"],
            )
        )
        if existing is not None:
            persisted.append(existing)
            continue
        source_model = PackageSource(
            package_id=package.id,
            source_type=data["source_type"],
            source_url=data["source_url"],
            source_name=data.get("source_name"),
            discovered_by_ai=bool(data.get("discovered_by_ai", True)),
            is_active=bool(data.get("is_active", True)),
        )
        session.add(source_model)
        persisted.append(source_model)
    return persisted


async def _collect_from_source(source: PackageSource) -> list[dict[str, Any]]:
    adapter = adapter_map.get(source.source_type)
    if adapter is None:
        return []
    collected = await adapter(source)
    return list(collected)


async def _maybe_fetch_full_content(item: dict[str, Any]) -> dict[str, Any]:
    if item.get("source_type") != "rss" or not item.get("url"):
        return item

    acquisition = await acquisition_service.fetch_full_article(
        title=str(item.get("title") or ""),
        url=str(item["url"]),
        source_type=str(item.get("source_type") or "rss"),
    )
    merged = dict(item)
    merged["canonical_url"] = acquisition.canonical_url or merged.get("url")
    merged["fetch_status"] = acquisition.fetch_status
    merged["normalization_status"] = acquisition.normalization_status
    merged["acquisition_method"] = acquisition.acquisition_method
    merged["raw_html"] = acquisition.raw_html
    if acquisition.fetch_status == "fetched":
        merged["raw_content"] = acquisition.raw_text or acquisition.normalized_text or merged.get(
            "raw_content", ""
        )
        merged["raw_text"] = acquisition.raw_text
        merged["normalized_text"] = acquisition.normalized_text
    merged["metadata"] = {
        **dict(item.get("metadata") or {}),
        **acquisition.metadata,
    }
    merged["source"] = item.get("source") or merged.get("source")
    merged["published_at"] = item.get("published_at")
    return merged


def _item_persistence_key(item: dict[str, Any]) -> str:
    canonical_url = str(item.get("canonical_url") or "").strip()
    if canonical_url:
        return canonical_url
    return str(item.get("url") or "").strip()


def _dedup_acquired_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        key = _item_persistence_key(item)
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        deduped.append(item)
    return deduped


async def _upsert_raw_article(
    session: AsyncSession,
    package_id: int,
    item: dict[str, Any],
) -> RawArticle:
    lookup = [RawArticle.url == item["url"]]
    canonical_url = item.get("canonical_url")
    if canonical_url:
        lookup.append(RawArticle.url == canonical_url)
        lookup.append(RawArticle.canonical_url == canonical_url)
    existing = await session.scalar(select(RawArticle).where(or_(*lookup)))
    metadata = dict(item.get("metadata") or {})
    published_at = item.get("published_at")
    incoming_fetch_status = item.get("fetch_status")
    incoming_is_success = incoming_fetch_status == "fetched"
    if published_at is not None and published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    if existing is not None:
        if package_id not in existing.package_ids:
            existing.package_ids.append(package_id)
        existing.title = item.get("title") or existing.title
        existing.canonical_url = item.get("canonical_url") or existing.canonical_url
        existing.source = item.get("source") or existing.source
        existing.source_type = item.get("source_type") or existing.source_type
        if incoming_is_success:
            existing.raw_content = item.get("raw_content") or existing.raw_content
            existing.raw_html = item.get("raw_html") or existing.raw_html
            existing.raw_text = item.get("raw_text") or existing.raw_text
            existing.normalized_text = item.get("normalized_text") or existing.normalized_text
            existing.acquisition_method = item.get("acquisition_method") or existing.acquisition_method
            existing.fetch_status = incoming_fetch_status or existing.fetch_status
            existing.normalization_status = item.get("normalization_status") or existing.normalization_status
        elif existing.fetch_status is None:
            existing.acquisition_method = item.get("acquisition_method") or existing.acquisition_method
            existing.fetch_status = incoming_fetch_status or existing.fetch_status
            existing.normalization_status = item.get("normalization_status") or existing.normalization_status
            if item.get("raw_html") is not None:
                existing.raw_html = item.get("raw_html")
        existing.metadata_json.update(metadata)
        if published_at is not None:
            existing.published_at = published_at
        return existing

    raw_article = RawArticle(
        title=item["title"],
        url=item["url"],
        raw_content=item["raw_content"],
        canonical_url=item.get("canonical_url"),
        raw_html=item.get("raw_html"),
        raw_text=item.get("raw_text"),
        normalized_text=item.get("normalized_text"),
        acquisition_method=item.get("acquisition_method"),
        fetch_status=item.get("fetch_status"),
        normalization_status=item.get("normalization_status"),
        published_at=published_at,
        source=item.get("source"),
        source_type=item.get("source_type"),
        package_ids=[package_id],
        metadata_json=metadata,
    )
    session.add(raw_article)
    return raw_article


async def collect_for_package(session: AsyncSession, package_id: int) -> int:
    package = await _load_package(session, package_id)
    manual_sources = _runtime_sources_for_package(package)
    discovered_sources = await run_discovery_flow(session, package)
    ai_sources = await _ensure_discovered_sources(session, package, discovered_sources)
    all_sources = manual_sources + [source for source in ai_sources if source.is_active]

    unique_sources: dict[str, PackageSource | RuntimeResolvedSource] = {}
    for source in all_sources:
        unique_sources.setdefault(source.source_url, source)

    collected_items: list[dict[str, Any]] = []
    for source in unique_sources.values():
        collected_items.extend(await _collect_from_source(source))

    collected_items = utils.filter_recent_24h(collected_items)
    collected_items = utils.dedup_urls(collected_items)
    collected_items = [await _maybe_fetch_full_content(item) for item in collected_items]
    collected_items = _dedup_acquired_items(collected_items)

    for item in collected_items:
        await _upsert_raw_article(session, package_id, item)

    await session.commit()
    return len(collected_items)
