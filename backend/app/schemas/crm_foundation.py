from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.schemas.crm_tags import TagOut


class LookupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    name: str
    slug: str
    is_active: bool
    sort_order: int


class LookupCreate(BaseModel):
    kind: str
    name: str = Field(min_length=1, max_length=128)
    sort_order: int = 0


class LookupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    is_active: bool | None = None
    sort_order: int | None = None


class SourceLink(BaseModel):
    label: str = Field(min_length=1, max_length=256)
    url: str | None = None


class StoredEmail(BaseModel):
    email: str
    status: str = "unknown"


def _coerce_email_entries(value):
    if value is None or not isinstance(value, list):
        return value
    return [{"email": item, "status": "unknown"} if isinstance(item, str) else item for item in value]


EmailList = Annotated[list[StoredEmail], BeforeValidator(_coerce_email_entries)]


class CompanyBrief(BaseModel):
    id: int
    name: str


class ProjectBrief(BaseModel):
    id: int
    name: str


class PersonBrief(BaseModel):
    id: int
    full_name: str
    job_title: str | None = None
    primary_email: str | None = None
    linkedin_url: str | None = None


class CompanyWrite(BaseModel):
    name: str = Field(min_length=1, max_length=512)
    website: str | None = None
    description: str | None = None
    business_activity: str | None = None
    company_type_id: int | None = None
    industry_id: int | None = None
    country: str | None = None
    city: str | None = None
    founded_year: int | None = None
    employee_count: int | None = None
    employee_range: str | None = None
    linkedin_url: str | None = None
    general_email: str | None = None
    general_email_status: str | None = None
    additional_emails: EmailList = Field(default_factory=list)
    phone: str | None = None
    notes: str | None = None
    source: str | None = None
    data_status: str = "unconfirmed"
    identification_status: str = "anonymous"
    sources: list[SourceLink] = Field(default_factory=list)
    custom_fields: dict[str, str] = Field(default_factory=dict)
    provenance: dict[str, dict[str, str]] | None = None


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=512)
    website: str | None = None
    description: str | None = None
    business_activity: str | None = None
    company_type_id: int | None = None
    industry_id: int | None = None
    country: str | None = None
    city: str | None = None
    founded_year: int | None = None
    employee_count: int | None = None
    employee_range: str | None = None
    linkedin_url: str | None = None
    general_email: str | None = None
    general_email_status: str | None = None
    additional_emails: EmailList | None = None
    phone: str | None = None
    notes: str | None = None
    source: str | None = None
    data_status: str | None = None
    identification_status: str | None = None
    sources: list[SourceLink] | None = None
    custom_fields: dict[str, str] | None = None
    provenance: dict[str, dict[str, str]] | None = None


class ProjectWrite(BaseModel):
    name: str = Field(min_length=1, max_length=512)
    description: str | None = None
    project_type_id: int | None = None
    website: str | None = None
    industry_id: int | None = None
    technologies: list[str] = Field(default_factory=list)
    status_id: int | None = None
    launch_date: date | None = None
    linkedin_url: str | None = None
    notes: str | None = None
    source: str | None = None
    data_status: str = "unconfirmed"
    identification_status: str = "anonymous"
    sources: list[SourceLink] = Field(default_factory=list)
    custom_fields: dict[str, str] = Field(default_factory=dict)
    provenance: dict[str, dict[str, str]] | None = None


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=512)
    description: str | None = None
    project_type_id: int | None = None
    website: str | None = None
    industry_id: int | None = None
    technologies: list[str] | None = None
    status_id: int | None = None
    launch_date: date | None = None
    linkedin_url: str | None = None
    notes: str | None = None
    source: str | None = None
    data_status: str | None = None
    identification_status: str | None = None
    sources: list[SourceLink] | None = None
    custom_fields: dict[str, str] | None = None
    provenance: dict[str, dict[str, str]] | None = None


class PersonWrite(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    full_name: str | None = None
    description: str | None = None
    job_title: str | None = None
    responsibilities: str | None = None
    linkedin_url: str | None = None
    primary_email: str | None = None
    primary_email_status: str | None = None
    additional_emails: EmailList = Field(default_factory=list)
    phone: str | None = None
    country: str | None = None
    city: str | None = None
    notes: str | None = None
    source: str | None = None
    data_status: str = "unconfirmed"
    sources: list[SourceLink] = Field(default_factory=list)
    custom_fields: dict[str, str] = Field(default_factory=dict)
    provenance: dict[str, dict[str, str]] | None = None


class PersonUpdate(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    full_name: str | None = None
    description: str | None = None
    job_title: str | None = None
    responsibilities: str | None = None
    linkedin_url: str | None = None
    primary_email: str | None = None
    primary_email_status: str | None = None
    additional_emails: EmailList | None = None
    phone: str | None = None
    country: str | None = None
    city: str | None = None
    notes: str | None = None
    source: str | None = None
    data_status: str | None = None
    sources: list[SourceLink] | None = None
    custom_fields: dict[str, str] | None = None
    provenance: dict[str, dict[str, str]] | None = None


class CompanyPersonLinkOut(BaseModel):
    id: int
    job_title: str | None = None
    department: str | None = None
    relationship_type: str | None = None
    is_current: bool
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = None
    company: CompanyBrief
    person: PersonBrief


class CompanyProjectLinkOut(BaseModel):
    id: int
    relationship_type: str | None = None
    notes: str | None = None
    company: CompanyBrief
    project: ProjectBrief


class ProjectPersonLinkOut(BaseModel):
    id: int
    role: str | None = None
    notes: str | None = None
    project: ProjectBrief
    person: PersonBrief


class CompanyPersonLinkCreate(BaseModel):
    person_id: int | None = None
    person: PersonWrite | None = None
    job_title: str | None = None
    department: str | None = None
    relationship_type: str | None = None
    is_current: bool = True
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def exactly_one_person(self):
        if (self.person_id is None) == (self.person is None):
            raise ValueError("Provide either person_id or person")
        return self


class PersonCompanyLinkCreate(BaseModel):
    company_id: int | None = None
    company: CompanyWrite | None = None
    job_title: str | None = None
    department: str | None = None
    relationship_type: str | None = None
    is_current: bool = True
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def exactly_one_company(self):
        if (self.company_id is None) == (self.company is None):
            raise ValueError("Provide either company_id or company")
        return self


class CompanyPersonLinkUpdate(BaseModel):
    job_title: str | None = None
    department: str | None = None
    relationship_type: str | None = None
    is_current: bool | None = None
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = None


class CompanyProjectLinkCreate(BaseModel):
    project_id: int | None = None
    project: ProjectWrite | None = None
    relationship_type: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def exactly_one_project(self):
        if (self.project_id is None) == (self.project is None):
            raise ValueError("Provide either project_id or project")
        return self


class ProjectCompanyLinkCreate(BaseModel):
    company_id: int | None = None
    company: CompanyWrite | None = None
    relationship_type: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def exactly_one_company(self):
        if (self.company_id is None) == (self.company is None):
            raise ValueError("Provide either company_id or company")
        return self


class CompanyProjectLinkUpdate(BaseModel):
    relationship_type: str | None = None
    notes: str | None = None


class ProjectPersonLinkCreate(BaseModel):
    person_id: int | None = None
    person: PersonWrite | None = None
    role: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def exactly_one_person(self):
        if (self.person_id is None) == (self.person is None):
            raise ValueError("Provide either person_id or person")
        return self


class PersonProjectLinkCreate(BaseModel):
    project_id: int | None = None
    project: ProjectWrite | None = None
    role: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def exactly_one_project(self):
        if (self.project_id is None) == (self.project is None):
            raise ValueError("Provide either project_id or project")
        return self


class ProjectPersonLinkUpdate(BaseModel):
    role: str | None = None
    notes: str | None = None


class CompanyListItem(BaseModel):
    id: int
    name: str
    website: str | None = None
    country: str | None = None
    city: str | None = None
    company_type: LookupOut | None = None
    industry: LookupOut | None = None
    general_email: str | None = None
    general_email_status: str
    source: str | None = None
    data_status: str
    identification_status: str
    tags: list[TagOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CompanyDetail(CompanyListItem):
    description: str | None = None
    business_activity: str | None = None
    founded_year: int | None = None
    employee_count: int | None = None
    employee_range: str | None = None
    linkedin_url: str | None = None
    additional_emails: list[StoredEmail] = Field(default_factory=list)
    phone: str | None = None
    notes: str | None = None
    sources: list[SourceLink] = Field(default_factory=list)
    custom_fields: dict[str, str] = Field(default_factory=dict)
    provenance: dict[str, dict[str, str]] | None = None
    people: list[CompanyPersonLinkOut] = Field(default_factory=list)
    projects: list[CompanyProjectLinkOut] = Field(default_factory=list)


class ProjectListItem(BaseModel):
    id: int
    name: str
    website: str | None = None
    project_type: LookupOut | None = None
    industry: LookupOut | None = None
    status: LookupOut | None = None
    launch_date: date | None = None
    source: str | None = None
    data_status: str
    identification_status: str
    companies: list[CompanyBrief] = Field(default_factory=list)
    tags: list[TagOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ProjectDetail(ProjectListItem):
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    linkedin_url: str | None = None
    notes: str | None = None
    sources: list[SourceLink] = Field(default_factory=list)
    custom_fields: dict[str, str] = Field(default_factory=dict)
    provenance: dict[str, dict[str, str]] | None = None
    company_links: list[CompanyProjectLinkOut] = Field(default_factory=list)
    people: list[ProjectPersonLinkOut] = Field(default_factory=list)


class PersonCompanyRef(BaseModel):
    link_id: int
    id: int
    name: str
    job_title: str | None = None


class PersonListItem(BaseModel):
    id: int
    full_name: str
    first_name: str | None = None
    last_name: str | None = None
    job_title: str | None = None
    primary_email: str | None = None
    primary_email_status: str
    linkedin_url: str | None = None
    country: str | None = None
    city: str | None = None
    source: str | None = None
    data_status: str
    companies: list[PersonCompanyRef] = Field(default_factory=list)
    tags: list[TagOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PersonDetail(PersonListItem):
    description: str | None = None
    responsibilities: str | None = None
    additional_emails: list[StoredEmail] = Field(default_factory=list)
    phone: str | None = None
    notes: str | None = None
    sources: list[SourceLink] = Field(default_factory=list)
    custom_fields: dict[str, str] = Field(default_factory=dict)
    provenance: dict[str, dict[str, str]] | None = None
    company_links: list[CompanyPersonLinkOut] = Field(default_factory=list)
    projects: list[ProjectPersonLinkOut] = Field(default_factory=list)


class PageCompanies(BaseModel):
    items: list[CompanyListItem]
    total: int
    page: int
    page_size: int


class PageProjects(BaseModel):
    items: list[ProjectListItem]
    total: int
    page: int
    page_size: int


class PagePeople(BaseModel):
    items: list[PersonListItem]
    total: int
    page: int
    page_size: int


class ImportRowError(BaseModel):
    row: int
    message: str


class ImportResult(BaseModel):
    created: int
    skipped: int
    errors: list[ImportRowError]


class RecentRecord(BaseModel):
    id: int
    name: str
    data_status: str
    created_at: datetime


class CrmDashboard(BaseModel):
    companies: int
    projects: int
    people: int
    confirmed: int
    unconfirmed: int
    recent_companies: list[RecentRecord]
    recent_projects: list[RecentRecord]
    recent_people: list[RecentRecord]


class CrmFacets(BaseModel):
    countries: list[str]
    job_titles: list[str]
