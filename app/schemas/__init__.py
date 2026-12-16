from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MemberCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    relation: str = ""
    gender: str = ""
    birth_date: date | None = None
    blood_type: str | None = None
    allergies: str | None = None
    chronic_conditions: str | None = None
    past_surgeries: str | None = None
    note: str | None = None


class MemberUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    relation: str | None = None
    gender: str | None = None
    birth_date: date | None = None
    blood_type: str | None = None
    allergies: str | None = None
    chronic_conditions: str | None = None
    past_surgeries: str | None = None
    note: str | None = None
    archived: bool | None = None


class MemberOut(ORMModel):
    id: int
    name: str
    relation: str
    gender: str
    birth_date: date | None
    blood_type: str | None
    allergies: str | None
    chronic_conditions: str | None
    past_surgeries: str | None
    note: str | None
    archived: bool
    created_at: datetime
    updated_at: datetime


class ReportOut(ORMModel):
    id: int
    member_id: int
    report_type: str
    hospital: str
    report_date: date | None
    original_name: str
    source_file: str
    file_hash: str
    page_count: int
    parse_status: str
    parse_error: str | None
    created_at: datetime


class ObservationCreate(BaseModel):
    member_id: int
    report_id: int | None = None
    item_code: str = Field(min_length=1, max_length=64)
    item_name: str = Field(min_length=1, max_length=128)
    category: str = ""
    value_raw: str = Field(min_length=1, max_length=128)
    value_num: float | None = None
    unit: str = ""
    ref_low: float | None = None
    ref_high: float | None = None
    ref_text: str = ""
    ref_source: str = "report"
    flag: str = "unknown"
    confidence: float = 1.0
    page_no: int | None = None
    region: str | None = None
    measured_at: date


class ObservationUpdate(BaseModel):
    value_raw: str | None = None
    value_num: float | None = None
    unit: str | None = None
    ref_text: str | None = None
    flag: str | None = None
    reason: str = ""


class ObservationOut(ORMModel):
    id: int
    member_id: int
    report_id: int | None
    item_code: str
    item_name: str
    category: str
    value_raw: str
    value_num: float | None
    unit: str
    ref_low: float | None
    ref_high: float | None
    ref_text: str
    ref_source: str
    flag: str
    confidence: float
    page_no: int | None
    region: str | None
    measured_at: date
    superseded_by_id: int | None


class TimelineEventOut(ORMModel):
    id: int
    member_id: int
    event_type: str
    event_date: date
    title: str
    summary: str
    report_id: int | None


class TrendPoint(BaseModel):
    date: date
    value: float
    flag: str
    observation_id: int
    report_id: int | None


class HealthStats(BaseModel):
    members: int
    reports: int
    observations: int
    attention: int


class ExtractedFieldOut(ORMModel):
    id: int
    job_id: int
    item_name: str
    value_raw: str
    unit: str
    ref_text: str
    flag: str
    confidence: float
    page_no: int | None
    region: str | None
    confirmed: bool


class ConfirmField(BaseModel):
    id: int
    item_name: str | None = None
    value_raw: str | None = None
    unit: str | None = None
    ref_text: str | None = None
    flag: str | None = None


class ConfirmPayload(BaseModel):
    fields: list[ConfirmField]


class ParseJobOut(ORMModel):
    id: int
    report_id: int
    stage: str
    status: str
    source: str
    error: str | None
    retry_count: int


class InsightOut(ORMModel):
    id: int
    member_id: int
    scope_start: date | None
    scope_end: date | None
    content: str
    evidence_json: str
    model: str
    created_at: datetime
    invalidated_at: datetime | None


class InsightRequest(BaseModel):
    member_ids: list[int] = Field(min_length=1)
    start: date | None = None
    end: date | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    member_ids: list[int] = Field(min_length=1)


class ChatMessageOut(ORMModel):
    id: int
    role: str
    content: str
    evidence_json: str
    created_at: datetime


class VisitRequest(BaseModel):
    member_id: int
    visit_date: date | None = None
    department: str = ""


class ReminderCreate(BaseModel):
    member_id: int
    type: str
    due_date: date
    content: str = ""
    status: str = "open"


class ReminderUpdate(BaseModel):
    type: str | None = None
    due_date: date | None = None
    content: str | None = None
    status: str | None = None


class ReminderOut(ORMModel):
    id: int
    member_id: int
    type: str
    due_date: date
    content: str
    status: str


class GrowthPoint(BaseModel):
    date: date
    height: float | None = None
    weight: float | None = None
    head: float | None = None
    height_percentile: float | None = None
    weight_percentile: float | None = None
    head_percentile: float | None = None
    reference_note: str = ""


class WearableReading(BaseModel):
    date: date
    item_code: str
    value: float
    unit: str = ""


class WearableImport(BaseModel):
    member_id: int
    readings: list[WearableReading] = Field(min_length=1)


class ModelConfigCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    provider: str = "custom"
    base_url: str = Field(min_length=1, max_length=255)
    api_key: str = ""
    model: str = Field(min_length=1, max_length=128)
    temperature: float = Field(default=0.2, ge=0, le=2)
    enabled: bool = True
    is_active: bool = False


class ModelConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    provider: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)
    enabled: bool | None = None
    is_active: bool | None = None


class ModelConfigOut(ORMModel):
    id: int
    name: str
    provider: str
    base_url: str
    api_key_set: bool
    api_key_masked: str
    model: str
    temperature: float
    enabled: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ModelTestRequest(BaseModel):
    base_url: str
    api_key: str = ""
    model: str
    provider: str = "custom"


class ModelTestResult(BaseModel):
    ok: bool
    message: str
    latency_ms: int | None = None
