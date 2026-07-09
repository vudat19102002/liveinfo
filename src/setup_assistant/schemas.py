from __future__ import annotations

from pydantic import BaseModel, Field


class SetupReviewResult(BaseModel):
    score: int = Field(ge=0, le=100)
    issues: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
