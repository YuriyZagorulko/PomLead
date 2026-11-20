from datetime import datetime

from pydantic import BaseModel, Field


class TagOut(BaseModel):
    id: int
    name: str
    slug: str | None = None
    color: str | None = None
    description: str | None = None
    tag_type: str | None = None
    is_system: bool
    company_count: int = 0
    person_count: int = 0
    project_count: int = 0


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    slug: str | None = Field(default=None, max_length=128)
    color: str | None = None
    description: str | None = None
    tag_type: str | None = None


class TagUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    color: str | None = None
    description: str | None = None
    tag_type: str | None = None


class TagAssign(BaseModel):
    company_ids: list[int] = Field(default_factory=list)
    person_ids: list[int] = Field(default_factory=list)
    project_ids: list[int] = Field(default_factory=list)


class TagLinkOut(BaseModel):
    tag: TagOut
    created_at: datetime | None = None
