from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class RunCreate(BaseModel):
    name: str = "Enrichment"
    company_ids: list[int] = Field(default_factory=list)
    person_ids: list[int] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=lambda: ["public_website", "syntax", "mx"])
    allow_paid: bool = False
    confirm_paid: bool = False
    domain_search: bool = False
    verify_provider: bool = False
    people_providers: list[str] = Field(default_factory=list)
    providers: list[str] = Field(default_factory=lambda: ["hunter"])
    credit_budget: Decimal = Decimal("34")
    inline: bool = False


class FactCreate(BaseModel):
    entity_kind: str
    entity_id: int
    field_name: str
    value_text: str
    source: str
    source_url: str | None = None
    confidence: str = "probable"
    evidence: str | None = None


class FactReject(BaseModel):
    note: str | None = None


class FactOut(BaseModel):
    id: int
    entity_kind: str
    entity_id: int
    field_name: str
    value_text: str | None
    current_value: str | None = None
    source: str
    source_url: str | None
    retrieved_at: datetime
    confidence: str
    review_status: str
    tool_name: str | None
    evidence_json: str | None
    review_note: str | None
    reviewed_at: datetime | None


class CheckOut(BaseModel):
    id: int
    method: str
    provider: str | None
    result: str
    checked_at: datetime
    credit_cost: Decimal


class ObservationOut(BaseModel):
    id: int
    email: str | None
    discovery_source: str
    source_url: str | None
    retrieved_at: datetime
    observation_status: str
    checks: list[CheckOut]


class EstimateOut(BaseModel):
    hunter_credits: float
    credit_cap: float
    within_cap: bool
    allow_paid: bool
    companies: int
    people: int


class RunOut(BaseModel):
    id: int
    name: str
    status: str
    target_kind: str
    progress_percent: int
    progress_message: str | None
    error_message: str | None
    entities_total: int
    entities_done: int
    entities_failed: int
    entities_skipped: int
    credits_used: Decimal
    credit_budget: Decimal | None
    estimate: EstimateOut
    created_at: datetime


class CoverageOut(BaseModel):
    missing_fields: list[str]
    facts: list[FactOut]
    emails: list[ObservationOut]
