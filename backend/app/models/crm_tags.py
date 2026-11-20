"""CRM tags shared by companies, people, and projects.

The legacy ``tags`` table stays on the old lead companies and contacts.
These tables are the CRM catalog.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin
from app.models.crm_foundation import CrmCompany, CrmPerson, CrmProject


class CrmTag(Base, TimestampMixin):
    __tablename__ = "crm_tags"
    __table_args__ = (
        UniqueConstraint("normalized_name", name="uq_crm_tags_normalized_name"),
        UniqueConstraint("slug", name="uq_crm_tags_slug"),
        Index("ix_crm_tags_normalized_name", "normalized_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(128), nullable=False)
    slug: Mapped[str | None] = mapped_column(String(128), nullable=True)
    color: Mapped[str | None] = mapped_column(String(16), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tag_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    company_links: Mapped[list["CrmCompanyTag"]] = relationship(back_populates="tag", cascade="all, delete-orphan")
    person_links: Mapped[list["CrmPersonTag"]] = relationship(back_populates="tag", cascade="all, delete-orphan")
    project_links: Mapped[list["CrmProjectTag"]] = relationship(back_populates="tag", cascade="all, delete-orphan")


class CrmCompanyTag(Base):
    __tablename__ = "crm_company_tags"
    __table_args__ = (
        UniqueConstraint("company_id", "tag_id", name="uq_crm_company_tags_company_tag"),
        Index("ix_crm_company_tags_tag_id", "tag_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("crm_companies.id", ondelete="CASCADE"), nullable=False)
    tag_id: Mapped[int] = mapped_column(ForeignKey("crm_tags.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="user", server_default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    company: Mapped[CrmCompany] = relationship(back_populates="tag_links")
    tag: Mapped[CrmTag] = relationship(back_populates="company_links")


class CrmPersonTag(Base):
    __tablename__ = "crm_person_tags"
    __table_args__ = (
        UniqueConstraint("person_id", "tag_id", name="uq_crm_person_tags_person_tag"),
        Index("ix_crm_person_tags_tag_id", "tag_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("crm_people.id", ondelete="CASCADE"), nullable=False)
    tag_id: Mapped[int] = mapped_column(ForeignKey("crm_tags.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="user", server_default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    person: Mapped[CrmPerson] = relationship(back_populates="tag_links")
    tag: Mapped[CrmTag] = relationship(back_populates="person_links")


class CrmProjectTag(Base):
    __tablename__ = "crm_project_tags"
    __table_args__ = (
        UniqueConstraint("project_id", "tag_id", name="uq_crm_project_tags_project_tag"),
        Index("ix_crm_project_tags_tag_id", "tag_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("crm_projects.id", ondelete="CASCADE"), nullable=False)
    tag_id: Mapped[int] = mapped_column(ForeignKey("crm_tags.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="user", server_default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    project: Mapped[CrmProject] = relationship(back_populates="tag_links")
    tag: Mapped[CrmTag] = relationship(back_populates="project_links")
