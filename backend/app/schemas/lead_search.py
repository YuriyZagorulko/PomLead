from __future__ import annotations

import json
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LeadSearchConfig(BaseModel):
    search_query: str = ""
    target_countries: list[str] = Field(default_factory=list)
    source_types: list[str] = Field(default_factory=list)
    max_agencies: int = Field(default=10, ge=1, le=50)
    max_pages: int = Field(default=30, ge=1, le=200)
    industry: str | None = None
    min_case_study_age_days: int | None = Field(default=None, ge=0)
    seed_urls: list[str] = Field(default_factory=list)
    seed_mode: str = Field(default="web_and_manual", pattern="^(web_and_manual|brave_and_manual|manual_only)$")


class LeadSearchProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    config: LeadSearchConfig = Field(default_factory=LeadSearchConfig)


class LeadSearchProfileUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = None
    config: LeadSearchConfig | None = None


class LeadSearchProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    config: LeadSearchConfig
    created_at: datetime
    updated_at: datetime
    jobs_count: int = 0


class QueryPlanOut(BaseModel):
    queries: list[dict]
    planner: str
    exclusions: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class LeadSearchRunRequest(BaseModel):
    auto_start: bool = True


class PlanQueriesRequest(BaseModel):
    description: str = ""
    config: LeadSearchConfig = Field(default_factory=LeadSearchConfig)


class CountryOptionOut(BaseModel):
    id: str
    label: str
    brave_country_code: str | None = None
