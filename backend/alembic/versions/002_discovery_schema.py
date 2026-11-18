"""discovery engine schema

Revision ID: 002_discovery
Revises: 001_initial
Create Date: 2026-11-04

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002_discovery"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("discovery_jobs", sa.Column("config_json", sa.Text(), nullable=True))
    op.add_column("discovery_jobs", sa.Column("progress_percent", sa.Integer(), server_default="0", nullable=False))
    op.add_column("discovery_jobs", sa.Column("progress_message", sa.Text(), nullable=True))
    op.add_column("discovery_jobs", sa.Column("celery_task_id", sa.String(length=255), nullable=True))
    op.add_column("discovery_jobs", sa.Column("agencies_found", sa.Integer(), server_default="0", nullable=False))
    op.add_column("discovery_jobs", sa.Column("case_studies_found", sa.Integer(), server_default="0", nullable=False))
    op.add_column("discovery_jobs", sa.Column("customers_found", sa.Integer(), server_default="0", nullable=False))
    op.add_column("discovery_jobs", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("discovery_jobs", sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "agencies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=512), nullable=False),
        sa.Column("website", sa.String(length=1024), nullable=True),
        sa.Column("normalized_domain", sa.String(length=255), nullable=True),
        sa.Column("country", sa.String(length=128), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("normalized_domain", name="uq_agencies_normalized_domain"),
    )
    op.create_index("ix_agencies_normalized_domain", "agencies", ["normalized_domain"])

    op.create_table(
        "agency_websites",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("agency_id", sa.Integer(), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("page_type", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agency_websites_agency_id", "agency_websites", ["agency_id"])

    op.create_table(
        "case_studies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("agency_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("project_description", sa.Text(), nullable=True),
        sa.Column("source_excerpt", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("url", name="uq_case_studies_url"),
    )
    op.create_index("ix_case_studies_agency_id", "case_studies", ["agency_id"])

    op.create_table(
        "case_study_customers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("case_study_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("customer_name", sa.String(length=512), nullable=False),
        sa.Column("customer_website", sa.String(length=1024), nullable=True),
        sa.Column("normalized_domain", sa.String(length=255), nullable=True),
        sa.Column("source_url", sa.String(length=2048), nullable=False),
        sa.Column("source_excerpt", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_study_id"], ["case_studies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_study_id", "normalized_domain", name="uq_case_study_customer_domain"),
    )
    op.create_index("ix_case_study_customers_case_study_id", "case_study_customers", ["case_study_id"])
    op.create_index("ix_case_study_customers_normalized_domain", "case_study_customers", ["normalized_domain"])

    op.create_table(
        "discovery_source_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("items_found", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["discovery_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_discovery_source_records_job_id", "discovery_source_records", ["job_id"])

    op.create_table(
        "discovery_job_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("agency_id", sa.Integer(), nullable=True),
        sa.Column("case_study_id", sa.Integer(), nullable=True),
        sa.Column("agency_name", sa.String(length=512), nullable=True),
        sa.Column("customer_name", sa.String(length=512), nullable=False),
        sa.Column("customer_domain", sa.String(length=255), nullable=True),
        sa.Column("customer_website", sa.String(length=1024), nullable=True),
        sa.Column("case_study_url", sa.String(length=2048), nullable=True),
        sa.Column("project_description", sa.Text(), nullable=True),
        sa.Column("source_excerpt", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("existing_company_id", sa.Integer(), nullable=True),
        sa.Column("import_status", sa.String(length=32), nullable=False),
        sa.Column("discovered_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["discovery_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_study_id"], ["case_studies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["existing_company_id"], ["companies.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_discovery_job_results_job_id", "discovery_job_results", ["job_id"])


def downgrade() -> None:
    op.drop_index("ix_discovery_job_results_job_id", table_name="discovery_job_results")
    op.drop_table("discovery_job_results")
    op.drop_index("ix_discovery_source_records_job_id", table_name="discovery_source_records")
    op.drop_table("discovery_source_records")
    op.drop_index("ix_case_study_customers_normalized_domain", table_name="case_study_customers")
    op.drop_index("ix_case_study_customers_case_study_id", table_name="case_study_customers")
    op.drop_table("case_study_customers")
    op.drop_index("ix_case_studies_agency_id", table_name="case_studies")
    op.drop_table("case_studies")
    op.drop_index("ix_agency_websites_agency_id", table_name="agency_websites")
    op.drop_table("agency_websites")
    op.drop_index("ix_agencies_normalized_domain", table_name="agencies")
    op.drop_table("agencies")
    op.drop_column("discovery_jobs", "finished_at")
    op.drop_column("discovery_jobs", "started_at")
    op.drop_column("discovery_jobs", "customers_found")
    op.drop_column("discovery_jobs", "case_studies_found")
    op.drop_column("discovery_jobs", "agencies_found")
    op.drop_column("discovery_jobs", "celery_task_id")
    op.drop_column("discovery_jobs", "progress_message")
    op.drop_column("discovery_jobs", "progress_percent")
    op.drop_column("discovery_jobs", "config_json")
