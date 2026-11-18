from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


QualificationLabel = Literal[
    "strong_fit",
    "potential_fit",
    "weak_fit",
    "not_a_fit",
    "needs_review",
]


class ResearchEvidenceItem(BaseModel):
    claim: str
    source_url: str | None = None
    source_title: str | None = None
    excerpt: str | None = None
    source_type: str = "website"
    date_accessed: str | None = None
    confidence: str = "medium"
    kind: Literal["verified_fact", "ai_inference", "unknown"] = "verified_fact"


class DimensionScores(BaseModel):
    business_model_and_product_fit: int = Field(ge=0, le=25, default=0)
    external_development_need: int = Field(ge=0, le=25, default=0)
    company_size_and_budget: int = Field(ge=0, le=15, default=0)
    geography_and_market: int = Field(ge=0, le=15, default=0)
    technology_and_engineering_fit: int = Field(ge=0, le=10, default=0)
    buying_signals: int = Field(ge=0, le=10, default=0)

    def total(self) -> int:
        return (
            self.business_model_and_product_fit
            + self.external_development_need
            + self.company_size_and_budget
            + self.geography_and_market
            + self.technology_and_engineering_fit
            + self.buying_signals
        )


class CompanyQualificationOut(BaseModel):
    company_fit_score: int = Field(ge=0, le=100)
    qualification: QualificationLabel
    company_type: str | None = None
    industry: str | None = None
    business_summary: str | None = None
    products_services: str | None = None
    estimated_company_size: str | None = None
    geography_fit: str | None = None
    technology_fit: str | None = None
    potential_needs: list[str] = Field(default_factory=list)
    buying_signals: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    reasons_for_fit: list[str] = Field(default_factory=list)
    reasons_against_fit: list[str] = Field(default_factory=list)
    recommended_services: list[str] = Field(default_factory=list)
    recommended_approach: str | None = None
    confidence: str = "medium"
    dimension_scores: DimensionScores | None = None
    evidence: list[ResearchEvidenceItem] = Field(default_factory=list)

    @field_validator("company_fit_score", mode="before")
    @classmethod
    def clamp_score(cls, v: int) -> int:
        return max(0, min(100, int(v)))


class FetchSummary(BaseModel):
    pages_fetched: list[str] = Field(default_factory=list)
    text_snippets: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
