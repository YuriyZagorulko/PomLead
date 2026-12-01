from pydantic import BaseModel, Field


class OutreachCompanyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=256)
    description: str | None = None
    outreach_instructions: str | None = None
    followup_instructions: str | None = None
    followup_enabled: bool = False
    followup_stages: int = Field(default=2, ge=1, le=2)
    followup_days: list[int] = Field(default_factory=lambda: [3, 5])
    mark_open_as_reached: bool = True


class OutreachCompanyUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    outreach_instructions: str | None = None
    followup_instructions: str | None = None
    followup_enabled: bool | None = None
    followup_stages: int | None = Field(default=None, ge=1, le=2)
    followup_days: list[int] | None = None
    mark_open_as_reached: bool | None = None


class OutreachCompanyOut(BaseModel):
    id: int
    name: str
    description: str | None
    outreach_instructions: str | None
    followup_instructions: str | None
    followup_enabled: bool
    followup_stages: int
    followup_days: list[int]
    mark_open_as_reached: bool
    people_count: int = 0


class SelectionIn(BaseModel):
    mode: str = "matching"
    person_ids: list[int] = Field(default_factory=list)
    excluded_ids: list[int] = Field(default_factory=list)
    page: int = 1
    page_size: int = 50
    linkedin: str = "verified"
    job_title: str | None = None
    country: str | None = None
    company_id: int | None = None
    company: str | None = None
    industry_id: int | None = None
    tag_ids: list[int] = Field(default_factory=list)
    status: str | None = None
    contacted: str | None = None
    generated: str | None = None
    q: str | None = None
    include_unverified: bool = False
    regenerate: bool = False
    kind: str = "outreach"
    inline: bool = False


class MemberOut(BaseModel):
    id: int
    person_id: int
    name: str
    job_title: str | None
    employer: str | None
    country: str | None
    linkedin_url: str | None
    linkedin_verified: bool
    status: str
    message_generated: bool
    message_id: int | None = None
    message_body: str | None = None
    message_version: int | None = None
    generation_status: str = "none"
    generation_error: str | None = None


class MessageOut(BaseModel):
    id: int
    member_id: int
    person_id: int
    name: str
    job_title: str | None
    employer: str | None
    linkedin_url: str | None
    body: str
    status: str
    kind: str
    stage: int
    version: int
    created_at: str


class JobOut(BaseModel):
    id: int
    kind: str
    status: str
    total: int
    generated: int
    failed: int
    pending: int
    skipped: int


class StatusIn(BaseModel):
    status: str


class MessageEdit(BaseModel):
    body: str


class AddPeople(BaseModel):
    person_ids: list[int] = Field(default_factory=list)
    q: str | None = None
    all_verified: bool = False
    linkedin: str = "verified"
    include_unverified: bool = False
    industry_id: int | None = None
    tag_ids: list[int] = Field(default_factory=list)
