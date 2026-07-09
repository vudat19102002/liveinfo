from __future__ import annotations

from datetime import time

from pydantic import BaseModel, Field


class FieldBase(BaseModel):
    name: str = Field(..., max_length=255)
    description: str
    keywords: str | None = None
    collect_schedule: str | None = Field(default=None, max_length=100)
    process_schedule: str | None = Field(default=None, max_length=120)
    publish_schedule: str | None = Field(default=None, max_length=120)
    output_folder: str | None = Field(default=None, max_length=255)
    test_group_chat_id: str | None = Field(default=None, max_length=50)
    top_n_per_cycle: int = 5
    minimum_priority_score: int = 70
    collection_window_hours: int = 24
    is_paused: bool = False
    is_active: bool = True


class FieldCreate(FieldBase):
    pass


class FieldUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    description: str | None = None
    keywords: str | None = None
    collect_schedule: str | None = Field(default=None, max_length=100)
    process_schedule: str | None = Field(default=None, max_length=120)
    publish_schedule: str | None = Field(default=None, max_length=120)
    output_folder: str | None = Field(default=None, max_length=255)
    test_group_chat_id: str | None = Field(default=None, max_length=50)
    top_n_per_cycle: int | None = None
    minimum_priority_score: int | None = None
    collection_window_hours: int | None = None
    is_paused: bool | None = None
    is_active: bool | None = None


class FieldOut(FieldBase):
    id: int
    status: str

    model_config = {
        "from_attributes": True,
    }


class FieldImportResult(BaseModel):
    imported: int
    sources_created: int


class ReadinessMessage(BaseModel):
    scope: str
    target: str
    message: str
    action_hint: str


class FieldReadinessOut(BaseModel):
    overall_status: str
    ready_for_activation: bool
    blockers: list[ReadinessMessage]
    warnings: list[ReadinessMessage]
    suggestions: list[ReadinessMessage]

    model_config = {
        "from_attributes": True,
    }


class FieldSourceOut(BaseModel):
    id: int
    source_name: str
    platform: str
    source_kind: str
    collection_method: str
    entry_value: str
    priority: int
    enabled: bool
    trust_tier: str
    is_experimental: bool
    notes: str | None = None

    model_config = {
        "from_attributes": True,
    }


class SourceValidationOut(BaseModel):
    overall_status: str
    ready_for_activation: bool
    blockers: list[ReadinessMessage]
    warnings: list[ReadinessMessage]
    suggestions: list[ReadinessMessage]


class FieldSourceCreate(BaseModel):
    source_name: str
    platform: str
    source_kind: str
    collection_method: str
    entry_value: str
    priority: int = 100
    enabled: bool = True
    trust_tier: str = "B"
    is_experimental: bool = False
    notes: str | None = None


class FieldSourceUpdate(BaseModel):
    source_name: str | None = None
    platform: str | None = None
    source_kind: str | None = None
    collection_method: str | None = None
    entry_value: str | None = None
    priority: int | None = None
    enabled: bool | None = None
    trust_tier: str | None = None
    is_experimental: bool | None = None
    notes: str | None = None


class FieldSourceListResponse(BaseModel):
    sources: list[FieldSourceOut]


class FieldSourceMutationResponse(BaseModel):
    message: str
    source: FieldSourceOut
    validation: SourceValidationOut


class FieldSourceErrorResponse(BaseModel):
    message: str
    blockers: list[ReadinessMessage]


class FieldSourceDeleteResponse(BaseModel):
    message: str


class ScheduleSlotOut(BaseModel):
    id: int
    slot_name: str
    is_active: bool
    deadline_time: time
    timezone: str
    delivery_target: str
    requires_manual_review: bool
    collection_window_hours: int
    collection_cutoff_minutes_before_deadline: int
    dedup_lookback_hours: int
    notes: str | None = None

    model_config = {
        "from_attributes": True,
    }


class SlotValidationOut(BaseModel):
    overall_status: str
    ready_for_activation: bool
    blockers: list[ReadinessMessage]
    warnings: list[ReadinessMessage]
    suggestions: list[ReadinessMessage]


class ScheduleSlotCreate(BaseModel):
    slot_name: str
    is_active: bool = True
    deadline_time: time
    timezone: str
    delivery_target: str
    requires_manual_review: bool = True
    collection_window_hours: int = 24
    collection_cutoff_minutes_before_deadline: int = 60
    dedup_lookback_hours: int = 24
    notes: str | None = None


class ScheduleSlotUpdate(BaseModel):
    slot_name: str | None = None
    is_active: bool | None = None
    deadline_time: time | None = None
    timezone: str | None = None
    delivery_target: str | None = None
    requires_manual_review: bool | None = None
    collection_window_hours: int | None = None
    collection_cutoff_minutes_before_deadline: int | None = None
    dedup_lookback_hours: int | None = None
    notes: str | None = None


class ScheduleSlotListResponse(BaseModel):
    slots: list[ScheduleSlotOut]


class ScheduleSlotMutationResponse(BaseModel):
    message: str
    slot: ScheduleSlotOut
    validation: SlotValidationOut


class ScheduleSlotErrorResponse(BaseModel):
    message: str
    blockers: list[ReadinessMessage]


class ScheduleSlotDeleteResponse(BaseModel):
    message: str


class PolicySummaryOut(BaseModel):
    content_filters: int
    priority_rules: int
    editorial_rules: int
    missing_groups: list[str]
    has_hard_block: bool
    has_examples: bool
    warnings: list[str]


class FieldSetupWorkspace(BaseModel):
    field: FieldOut
    sources: list[FieldSourceOut]
    schedule_slots: list[ScheduleSlotOut]
    policy_summary: PolicySummaryOut
    readiness: FieldReadinessOut


class FieldActionResponse(BaseModel):
    message: str
    field: FieldOut | None = None
    ready_for_activation: bool | None = None
    blockers: list[ReadinessMessage] = Field(default_factory=list)
