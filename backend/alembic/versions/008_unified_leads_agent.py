"""Unified leads + AI agent job fields

Revision ID: 008_unified_leads_agent
Revises: 007_lead_search_profiles
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "008_unified_leads_agent"
down_revision: Union[str, None] = "007_lead_search_profiles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("discovery_jobs", sa.Column("agent_plan_json", sa.Text(), nullable=True))
    op.add_column("discovery_jobs", sa.Column("completion_detail", sa.String(length=64), nullable=True))
    op.add_column("discovery_jobs", sa.Column("agent_log_json", sa.Text(), nullable=True))

    op.add_column("companies", sa.Column("relevance_score", sa.Integer(), nullable=True))
    op.add_column("companies", sa.Column("qualification_explanation", sa.Text(), nullable=True))
    op.add_column("companies", sa.Column("outreach_readiness", sa.String(length=32), nullable=True))
    op.add_column("companies", sa.Column("possible_software_needs", sa.Text(), nullable=True))
    op.add_column("companies", sa.Column("business_type", sa.String(length=128), nullable=True))
    op.add_column("companies", sa.Column("manually_locked", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("companies", sa.Column("first_discovered_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("companies", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("companies", sa.Column("linkedin_company_url", sa.String(length=1024), nullable=True))

    op.create_table(
        "lead_provenance_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("discovery_job_id", sa.Integer(), nullable=True),
        sa.Column("lead_search_profile_id", sa.Integer(), nullable=True),
        sa.Column("snippet", sa.Text(), nullable=True),
        sa.Column("confidence", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["discovery_job_id"], ["discovery_jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["lead_search_profile_id"], ["lead_search_profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_lead_provenance_entity", "lead_provenance_records", ["entity_type", "entity_id"])

    op.create_table(
        "lead_search_company_links",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("lead_search_profile_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("discovery_job_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["discovery_job_id"], ["discovery_jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["lead_search_profile_id"], ["lead_search_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "lead_search_profile_id",
            "company_id",
            name="uq_lead_search_company_links_profile_company",
        ),
    )

    op.add_column("contacts", sa.Column("phone", sa.String(length=64), nullable=True))
    op.add_column("contacts", sa.Column("phone_source_url", sa.String(length=1024), nullable=True))
    op.add_column("contacts", sa.Column("discovery_confidence", sa.String(length=32), nullable=True))
    op.add_column("contacts", sa.Column("discovery_method", sa.String(length=64), nullable=True))
    op.add_column("contacts", sa.Column("source_urls", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("contacts", "source_urls")
    op.drop_column("contacts", "discovery_method")
    op.drop_column("contacts", "discovery_confidence")
    op.drop_column("contacts", "phone_source_url")
    op.drop_column("contacts", "phone")
    op.drop_table("lead_search_company_links")
    op.drop_index("ix_lead_provenance_entity", table_name="lead_provenance_records")
    op.drop_table("lead_provenance_records")
    op.drop_column("companies", "linkedin_company_url")
    op.drop_column("companies", "last_seen_at")
    op.drop_column("companies", "first_discovered_at")
    op.drop_column("companies", "manually_locked")
    op.drop_column("companies", "business_type")
    op.drop_column("companies", "possible_software_needs")
    op.drop_column("companies", "outreach_readiness")
    op.drop_column("companies", "qualification_explanation")
    op.drop_column("companies", "relevance_score")
    op.drop_column("discovery_jobs", "agent_log_json")
    op.drop_column("discovery_jobs", "completion_detail")
    op.drop_column("discovery_jobs", "agent_plan_json")
