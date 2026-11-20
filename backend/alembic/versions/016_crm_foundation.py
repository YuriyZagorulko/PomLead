"""CRM foundation: companies, projects, people, lookups, and relationships."""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "016_crm_foundation"
down_revision: Union[str, None] = "015_ps_company_research"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


COMPANY_TYPES = [
    "Private Company",
    "Public Company",
    "Government",
    "Non-profit",
    "Startup",
    "Other",
]
INDUSTRIES = [
    "Software & Technology",
    "Healthcare",
    "Fintech",
    "E-commerce",
    "Retail",
    "Food & Beverage",
    "Logistics & Transportation",
    "Education",
    "Real Estate",
    "Manufacturing",
    "Media & Entertainment",
    "Professional Services",
    "Government",
    "Other",
]
PROJECT_TYPES = ["Product", "Client Project", "Internal", "Research", "Other"]
PROJECT_STATUSES = ["Planned", "Active", "Launched", "On Hold", "Completed", "Archived"]


def _slug(name: str) -> str:
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    return slug or "value"


def _rows(kind: str, names: list[str]) -> list[dict]:
    return [
        {
            "kind": kind,
            "name": name,
            "slug": _slug(name),
            "is_active": True,
            "sort_order": (index + 1) * 10,
        }
        for index, name in enumerate(names)
    ]


def upgrade() -> None:
    op.create_table(
        "crm_lookup_values",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("slug", sa.String(length=128), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("kind", "slug", name="uq_crm_lookup_values_kind_slug"),
    )
    op.create_index("ix_crm_lookup_values_kind", "crm_lookup_values", ["kind"])

    op.create_table(
        "crm_companies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=512), nullable=False),
        sa.Column("website", sa.String(length=1024), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("business_activity", sa.Text(), nullable=True),
        sa.Column("company_type_id", sa.Integer(), nullable=True),
        sa.Column("industry_id", sa.Integer(), nullable=True),
        sa.Column("country", sa.String(length=128), nullable=True),
        sa.Column("city", sa.String(length=128), nullable=True),
        sa.Column("founded_year", sa.Integer(), nullable=True),
        sa.Column("employee_count", sa.Integer(), nullable=True),
        sa.Column("employee_range", sa.String(length=64), nullable=True),
        sa.Column("linkedin_url", sa.String(length=1024), nullable=True),
        sa.Column("general_email", sa.String(length=320), nullable=True),
        sa.Column("additional_emails_json", sa.Text(), nullable=True),
        sa.Column("phone", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=256), nullable=True),
        sa.Column("data_status", sa.String(length=32), nullable=False),
        sa.Column("sources_json", sa.Text(), nullable=True),
        sa.Column("custom_fields_json", sa.Text(), nullable=True),
        sa.Column("provenance_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["company_type_id"], ["crm_lookup_values.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["industry_id"], ["crm_lookup_values.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_crm_companies_name", "crm_companies", ["name"])
    op.create_index("ix_crm_companies_country", "crm_companies", ["country"])
    op.create_index("ix_crm_companies_company_type_id", "crm_companies", ["company_type_id"])
    op.create_index("ix_crm_companies_industry_id", "crm_companies", ["industry_id"])

    op.create_table(
        "crm_projects",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=512), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("project_type_id", sa.Integer(), nullable=True),
        sa.Column("website", sa.String(length=1024), nullable=True),
        sa.Column("industry_id", sa.Integer(), nullable=True),
        sa.Column("technologies_json", sa.Text(), nullable=True),
        sa.Column("status_id", sa.Integer(), nullable=True),
        sa.Column("launch_date", sa.Date(), nullable=True),
        sa.Column("linkedin_url", sa.String(length=1024), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=256), nullable=True),
        sa.Column("data_status", sa.String(length=32), nullable=False),
        sa.Column("sources_json", sa.Text(), nullable=True),
        sa.Column("custom_fields_json", sa.Text(), nullable=True),
        sa.Column("provenance_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["industry_id"], ["crm_lookup_values.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_type_id"], ["crm_lookup_values.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["status_id"], ["crm_lookup_values.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_crm_projects_name", "crm_projects", ["name"])
    op.create_index("ix_crm_projects_project_type_id", "crm_projects", ["project_type_id"])
    op.create_index("ix_crm_projects_industry_id", "crm_projects", ["industry_id"])
    op.create_index("ix_crm_projects_status_id", "crm_projects", ["status_id"])

    op.create_table(
        "crm_people",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("first_name", sa.String(length=128), nullable=True),
        sa.Column("last_name", sa.String(length=128), nullable=True),
        sa.Column("full_name", sa.String(length=256), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("job_title", sa.String(length=256), nullable=True),
        sa.Column("responsibilities", sa.Text(), nullable=True),
        sa.Column("linkedin_url", sa.String(length=1024), nullable=True),
        sa.Column("primary_email", sa.String(length=320), nullable=True),
        sa.Column("additional_emails_json", sa.Text(), nullable=True),
        sa.Column("phone", sa.String(length=64), nullable=True),
        sa.Column("country", sa.String(length=128), nullable=True),
        sa.Column("city", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=256), nullable=True),
        sa.Column("data_status", sa.String(length=32), nullable=False),
        sa.Column("sources_json", sa.Text(), nullable=True),
        sa.Column("custom_fields_json", sa.Text(), nullable=True),
        sa.Column("provenance_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_crm_people_full_name", "crm_people", ["full_name"])
    op.create_index("ix_crm_people_country", "crm_people", ["country"])
    op.create_index("ix_crm_people_job_title", "crm_people", ["job_title"])
    op.create_index("ix_crm_people_primary_email", "crm_people", ["primary_email"])

    op.create_table(
        "crm_company_people",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("job_title", sa.String(length=256), nullable=True),
        sa.Column("department", sa.String(length=128), nullable=True),
        sa.Column("relationship_type", sa.String(length=128), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=1024), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["crm_companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["person_id"], ["crm_people.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedupe_key", name="uq_crm_company_people_dedupe"),
    )
    op.create_index("ix_crm_company_people_company_id", "crm_company_people", ["company_id"])
    op.create_index("ix_crm_company_people_person_id", "crm_company_people", ["person_id"])

    op.create_table(
        "crm_company_projects",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("relationship_type", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=1024), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["crm_companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["crm_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedupe_key", name="uq_crm_company_projects_dedupe"),
    )
    op.create_index("ix_crm_company_projects_company_id", "crm_company_projects", ["company_id"])
    op.create_index("ix_crm_company_projects_project_id", "crm_company_projects", ["project_id"])

    op.create_table(
        "crm_project_people",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=256), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=1024), nullable=False),
        sa.ForeignKeyConstraint(["person_id"], ["crm_people.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["crm_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedupe_key", name="uq_crm_project_people_dedupe"),
    )
    op.create_index("ix_crm_project_people_project_id", "crm_project_people", ["project_id"])
    op.create_index("ix_crm_project_people_person_id", "crm_project_people", ["person_id"])

    lookup = sa.table(
        "crm_lookup_values",
        sa.column("kind", sa.String),
        sa.column("name", sa.String),
        sa.column("slug", sa.String),
        sa.column("is_active", sa.Boolean),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(
        lookup,
        _rows("company_type", COMPANY_TYPES)
        + _rows("industry", INDUSTRIES)
        + _rows("project_type", PROJECT_TYPES)
        + _rows("project_status", PROJECT_STATUSES),
    )


def downgrade() -> None:
    op.drop_table("crm_project_people")
    op.drop_table("crm_company_projects")
    op.drop_table("crm_company_people")
    op.drop_table("crm_people")
    op.drop_table("crm_projects")
    op.drop_table("crm_companies")
    op.drop_table("crm_lookup_values")
