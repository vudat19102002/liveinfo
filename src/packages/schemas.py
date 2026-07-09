from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ALLOWED_SOURCE_TYPES = {"rss", "twitter", "bluesky", "newdatas", "ai_discovered"}


class PackageBase(BaseModel):
    name: str = Field(..., max_length=255)
    description: str
    keywords: str | None = None
    collect_schedule: str | None = Field(default=None, max_length=100)
    length_requirement: int | None = None
    apply_standards: bool = False
    is_active: bool = True


class PackageCreate(PackageBase):
    pass


class PackageUpdate(BaseModel):
    collect_schedule: str | None = Field(default=None, max_length=100)
    length_requirement: int | None = None
    apply_standards: bool | None = None
    is_active: bool | None = None


class PackageOut(PackageBase):
    id: int

    model_config = {
        "from_attributes": True,
    }


class ImportResult(BaseModel):
    imported: int


class PackageSourceCreate(BaseModel):
    source_type: Literal["rss", "twitter", "bluesky", "newdatas", "ai_discovered"]
    source_url: str
    source_name: str | None = None
    discovered_by_ai: bool = False
    is_active: bool = True


class PackageSourceOut(PackageSourceCreate):
    id: int
    package_id: int

    model_config = {
        "from_attributes": True,
    }
