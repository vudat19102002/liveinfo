from __future__ import annotations

from urllib.parse import urlparse

from src.setup_assistant.schemas import SetupReviewResult


def _is_vague_name(name: str) -> bool:
    return len(name.strip()) < 5


def _is_vague_description(description: str) -> bool:
    return len(description.strip()) < 40


def _is_broad_source(source: str) -> bool:
    parsed = urlparse(source.strip())
    if parsed.scheme not in {"http", "https"}:
        return False
    if not parsed.netloc:
        return False
    path = parsed.path.rstrip("/")
    return path == ""


async def review_field_setup(name: str, description: str, sources: list[str]) -> SetupReviewResult:
    issues: list[str] = []
    suggestions: list[str] = []
    score = 100

    normalized_name = name.strip()
    normalized_description = description.strip()
    normalized_sources = [source.strip() for source in sources if source and source.strip()]

    if _is_vague_name(normalized_name):
        issues.append("Ten linh vuc qua chung, can cu the hon.")
        suggestions.append("Dat ten linh vuc ro rang hon, vi du theo chu de hoac nhom nguon.")
        score -= 20

    if _is_vague_description(normalized_description):
        issues.append("Mo ta linh vuc chua du chi tiet.")
        suggestions.append("Bo sung pham vi, loai noi dung va goc nhin uu tien cho linh vuc.")
        score -= 20

    if any(_is_broad_source(source) for source in normalized_sources):
        issues.append("Nguon thong tin qua rong, can entrypoint cu the hon.")
        suggestions.append("Them RSS, category page, tag page, hoac entrypoint cu the thay vi chi dung trang chu.")
        score -= 25

    return SetupReviewResult(score=max(score, 0), issues=issues, suggestions=suggestions)
