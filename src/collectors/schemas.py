from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CollectedItem(BaseModel):
    title: str
    url: str
    raw_content: str
    published_at: datetime | None = None
    source: str | None = None
    source_type: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DiscoveredSourceCandidate(BaseModel):
    source_type: str = "ai_discovered"
    source_url: str
    source_name: str | None = None
    discovered_by_ai: bool = True
    is_active: bool = True
    score: float | None = None
