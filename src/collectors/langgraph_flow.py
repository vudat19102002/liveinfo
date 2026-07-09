from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.collectors.schemas import DiscoveredSourceCandidate
from src.core.models.package import Package
from src.core.models.package_source import PackageSource


class DiscoveryState(TypedDict, total=False):
    session: AsyncSession
    package: Package
    candidates: list[dict[str, Any]]
    ranked_candidates: list[dict[str, Any]]
    persisted_sources: list[PackageSource]


def _score_candidate(candidate: dict[str, Any], package: Package) -> float:
    haystack = " ".join(
        part
        for part in [package.name, package.description, package.keywords or "", candidate.get("source_name", ""), candidate.get("source_url", "")]
        if part
    ).lower()
    tokens = [token for token in (package.keywords or "").replace(",", " ").split() if token]
    if not tokens:
        tokens = [token for token in package.name.split() if token]
    matches = sum(1 for token in tokens if token.lower() in haystack)
    return float(matches)


async def _discover_sources(state: DiscoveryState) -> dict[str, Any]:
    package = state["package"]
    initial_candidates = state.get("candidates")
    if initial_candidates is not None:
        return {"candidates": initial_candidates}
    if not package.keywords and not package.description:
        return {"candidates": []}
    return {"candidates": []}


async def _rank_sources(state: DiscoveryState) -> dict[str, Any]:
    package = state["package"]
    ranked: list[dict[str, Any]] = []
    for candidate in state.get("candidates", []):
        normalized = DiscoveredSourceCandidate.model_validate(candidate).model_dump()
        normalized["score"] = _score_candidate(normalized, package)
        ranked.append(normalized)
    ranked.sort(key=lambda item: item.get("score", 0.0), reverse=True)
    return {"ranked_candidates": ranked}


async def _persist_sources(state: DiscoveryState) -> dict[str, Any]:
    session = state["session"]
    package = state["package"]
    persisted: list[PackageSource] = []
    for candidate in state.get("ranked_candidates", []):
        source_url = candidate["source_url"]
        existing = await session.scalar(
            select(PackageSource).where(
                PackageSource.package_id == package.id,
                PackageSource.source_url == source_url,
            )
        )
        if existing is not None:
            persisted.append(existing)
            continue
        source = PackageSource(
            package_id=package.id,
            source_type=candidate.get("source_type", "ai_discovered"),
            source_url=source_url,
            source_name=candidate.get("source_name"),
            discovered_by_ai=bool(candidate.get("discovered_by_ai", True)),
            is_active=bool(candidate.get("is_active", True)),
        )
        session.add(source)
        persisted.append(source)
    if persisted:
        await session.commit()
        for source in persisted:
            await session.refresh(source)
    return {"persisted_sources": persisted}


_builder = StateGraph(DiscoveryState)
_builder.add_node("discover", _discover_sources)
_builder.add_node("rank", _rank_sources)
_builder.add_node("persist", _persist_sources)
_builder.set_entry_point("discover")
_builder.add_edge("discover", "rank")
_builder.add_edge("rank", "persist")
_builder.add_edge("persist", END)
_graph = _builder.compile()


async def run_discovery_flow(
    session: AsyncSession,
    package: Package,
    candidates: list[dict[str, Any]] | None = None,
) -> list[PackageSource]:
    result = await _graph.ainvoke({"session": session, "package": package, "candidates": candidates})
    return result.get("persisted_sources", [])
