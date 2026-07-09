from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable
import re

MIN_CONTEXTUAL_RELEVANCE_TO_APPLY_RECENCY = 2.0


@dataclass(slots=True)
class ProcessedCandidate:
    raw_article_id: int
    package_id: int
    title: str
    summary: str
    edited_content: str
    warning_flags: list[str] | None
    standards_checked: bool
    standards_passed: bool | None
    reject_reason: str | None
    published_at: datetime | None
    relevance_score: float


def select_top_candidates(
    candidates: Iterable[ProcessedCandidate],
    *,
    limit: int = 4,
) -> list[ProcessedCandidate]:
    ranked = sorted(candidates, key=_candidate_sort_key, reverse=True)
    return ranked[:limit]


def score_candidate(
    *,
    title: str,
    content: str,
    keywords: str | None,
    published_at: datetime | None,
    package_name: str | None = None,
    package_description: str | None = None,
    priority_rule_instructions: list[str] | None = None,
) -> float:
    keyword_relevance = _keyword_overlap(title, content, keywords)
    contextual_relevance = _contextual_overlap(
        title,
        content,
        package_name=package_name,
        package_description=package_description,
        priority_rule_instructions=priority_rule_instructions,
    )
    if keyword_relevance <= 0.0 and contextual_relevance < MIN_CONTEXTUAL_RELEVANCE_TO_APPLY_RECENCY:
        return 0.0
    relevance = keyword_relevance + contextual_relevance
    recency = _recency_score(published_at)
    return relevance * 10.0 + recency


def _candidate_sort_key(candidate: ProcessedCandidate) -> tuple[float, float, int]:
    recency = _recency_score(candidate.published_at)
    return (candidate.relevance_score, recency, -candidate.raw_article_id)


def _keyword_overlap(title: str, content: str, keywords: str | None) -> float:
    if not keywords:
        return 0.0
    haystack = f"{title} {content}".lower()
    terms = [item.strip().lower() for item in keywords.replace("\n", ",").split(",")]
    return float(sum(1 for term in terms if term and term in haystack))


def _contextual_overlap(
    title: str,
    content: str,
    *,
    package_name: str | None,
    package_description: str | None,
    priority_rule_instructions: list[str] | None,
) -> float:
    context_texts = [item for item in [package_name, package_description, *(priority_rule_instructions or [])] if item]
    if not context_texts:
        return 0.0

    haystack = f"{title} {content}".lower()
    haystack_tokens = set(_tokenize(haystack))
    if not haystack_tokens:
        return 0.0

    context_tokens = set()
    context_bigrams = set()
    for text in context_texts:
        tokens = _tokenize(text)
        context_tokens.update(tokens)
        context_bigrams.update(" ".join(pair) for pair in zip(tokens, tokens[1:]))

    token_matches = len(context_tokens & haystack_tokens)
    bigram_matches = sum(1 for bigram in context_bigrams if bigram in haystack)

    token_score = min(3.0, float(token_matches))
    bigram_score = min(6.0, float(bigram_matches) * 1.5)
    return token_score + bigram_score


def _tokenize(value: str) -> list[str]:
    return [token for token in re.findall(r"\w+", value.lower(), flags=re.UNICODE) if len(token) >= 2]


def _recency_score(published_at: datetime | None) -> float:
    if published_at is None:
        return 0.0
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    age_hours = (datetime.now(timezone.utc) - published_at).total_seconds() / 3600.0
    return max(0.0, 72.0 - age_hours)
