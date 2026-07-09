from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class PolicyValidationIssue(BaseModel):
    path: str
    message: str


class PolicyFieldConfig(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    code: str | None = Field(default=None, max_length=255)
    description: str = Field(..., min_length=1)
    collection_window_hours: int = Field(default=24, gt=0)
    top_n_per_cycle: int = Field(default=5, gt=0)
    minimum_priority_score: int = Field(default=70, ge=0)


class ContentFilterConfig(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    severity: Literal["hard_block", "soft_warning"]
    enabled: bool = True
    order: int = Field(default=1, ge=0)
    instruction: str = Field(..., min_length=1)
    examples_positive: list[str] = Field(default_factory=list)
    examples_negative: list[str] = Field(default_factory=list)


class PriorityRuleConfig(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    enabled: bool = True
    order: int = Field(default=1, ge=0)
    instruction: str = Field(..., min_length=1)


class EditorialRuleConfig(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    enabled: bool = True
    order: int = Field(default=1, ge=0)
    instruction: str = Field(..., min_length=1)


class PolicyConfig(BaseModel):
    version: int = Field(default=1, ge=1)
    field: PolicyFieldConfig
    content_filters: list[ContentFilterConfig] = Field(default_factory=list)
    priority_rules: list[PriorityRuleConfig] = Field(default_factory=list)
    editorial_rules: list[EditorialRuleConfig] = Field(default_factory=list)


class PolicyValidateRequest(BaseModel):
    yaml_text: str = Field(..., min_length=1)


class PolicyValidateResponse(BaseModel):
    valid: bool
    errors: list[PolicyValidationIssue]
    warnings: list[str]
    normalized: dict[str, Any] | None = None


class PolicyImportResponse(BaseModel):
    field_id: int
    imported: bool
    content_filters: int
    priority_rules: int
    editorial_rules: int
    version: int
    warnings: list[str] = Field(default_factory=list)


class PolicyExportResponse(BaseModel):
    yaml_text: str


class PolicyCompiledPreviewResponse(BaseModel):
    field_id: int
    filter_prompt: str
    priority_prompt: str
    editorial_prompt: str


class PolicyTestRequest(BaseModel):
    raw_article_id: int | None = None
    title: str | None = None
    content: str | None = None


class PolicyTestResponse(BaseModel):
    field_id: int
    title: str
    filter_status: str
    filter_reason: str | None
    matched_rules: list[str]
    priority_score: float
    meets_threshold: bool
    editorial_preview: str | None = None


class PolicyFieldSettingsOut(BaseModel):
    collection_window_hours: int
    top_n_per_cycle: int
    minimum_priority_score: int


class PolicyFieldSettingsUpdate(BaseModel):
    collection_window_hours: int = Field(..., gt=0)
    top_n_per_cycle: int = Field(..., gt=0)
    minimum_priority_score: int = Field(..., ge=0)


class ContentFilterRuleOut(BaseModel):
    id: int
    name: str
    severity: Literal["hard_block", "soft_warning"]
    enabled: bool
    order: int
    instruction: str
    examples_positive: list[str] = Field(default_factory=list)
    examples_negative: list[str] = Field(default_factory=list)


class ContentFilterRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    severity: Literal["hard_block", "soft_warning"]
    enabled: bool = True
    order: int = Field(default=1, ge=0)
    instruction: str = Field(..., min_length=1)
    examples_positive: list[str] = Field(default_factory=list)
    examples_negative: list[str] = Field(default_factory=list)


class ContentFilterRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    severity: Literal["hard_block", "soft_warning"] | None = None
    enabled: bool | None = None
    order: int | None = Field(default=None, ge=0)
    instruction: str | None = Field(default=None, min_length=1)
    examples_positive: list[str] | None = None
    examples_negative: list[str] | None = None


class SimpleRuleOut(BaseModel):
    id: int
    name: str
    enabled: bool
    order: int
    instruction: str


class SimpleRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    enabled: bool = True
    order: int = Field(default=1, ge=0)
    instruction: str = Field(..., min_length=1)


class SimpleRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    enabled: bool | None = None
    order: int | None = Field(default=None, ge=0)
    instruction: str | None = Field(default=None, min_length=1)


class PolicyWorkspaceSummary(BaseModel):
    content_filters: int
    priority_rules: int
    editorial_rules: int
    missing_groups: list[str]
    has_hard_block: bool
    has_examples: bool
    warnings: list[str]


class PolicyWorkspaceResponse(BaseModel):
    field_id: int
    field_settings: PolicyFieldSettingsOut
    content_filters: list[ContentFilterRuleOut]
    priority_rules: list[SimpleRuleOut]
    editorial_rules: list[SimpleRuleOut]
    summary: PolicyWorkspaceSummary


class PolicyFieldSettingsMutationResponse(BaseModel):
    message: str
    field_settings: PolicyFieldSettingsOut


class ContentFilterRuleMutationResponse(BaseModel):
    message: str
    rule: ContentFilterRuleOut


class SimpleRuleMutationResponse(BaseModel):
    message: str
    rule: SimpleRuleOut


class PolicyRuleDeleteResponse(BaseModel):
    message: str
