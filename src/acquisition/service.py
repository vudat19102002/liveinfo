from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.acquisition.fetchers import fetch_article_html
from src.acquisition.normalizer import normalize_html_to_text


@dataclass(slots=True)
class AcquisitionResult:
    title: str
    url: str
    canonical_url: str
    raw_html: str | None = None
    raw_text: str = ""
    normalized_text: str = ""
    fetch_status: str = ""
    normalization_status: str = ""
    acquisition_method: str = ""
    source_type: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_raw_article_fields(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "canonical_url": self.canonical_url,
            "raw_content": self.raw_text or self.normalized_text,
            "raw_html": self.raw_html,
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "acquisition_method": self.acquisition_method,
            "fetch_status": self.fetch_status,
            "normalization_status": self.normalization_status,
            "source_type": self.source_type,
            "metadata": dict(self.metadata),
        }


async def fetch_full_article(*, title: str, url: str, source_type: str) -> AcquisitionResult:
    try:
        canonical_url, raw_html = await fetch_article_html(url)
    except Exception:
        return AcquisitionResult(
            title=title,
            url=url,
            canonical_url=url,
            raw_html=None,
            raw_text="",
            normalized_text="",
            fetch_status="fetch_failed",
            normalization_status="not_attempted",
            acquisition_method="article_fetch",
            source_type=source_type,
        )

    normalized_text = normalize_html_to_text(raw_html)
    return AcquisitionResult(
        title=title,
        url=url,
        canonical_url=canonical_url,
        raw_html=raw_html,
        raw_text=normalized_text,
        normalized_text=normalized_text,
        fetch_status="fetched",
        normalization_status="normalized",
        acquisition_method="article_fetch",
        source_type=source_type,
    )
