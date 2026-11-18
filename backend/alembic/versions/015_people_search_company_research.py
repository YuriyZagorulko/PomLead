"""People Search company research and ICP qualification."""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "015_ps_company_research"
down_revision: Union[str, None] = "014_people_search_profiles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "people_search_company_research_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("people_search_job_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("config_json", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("total_companies", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processed_companies", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["people_search_job_id"], ["people_search_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_people_search_company_research_jobs_ps_job",
        "people_search_company_research_jobs",
        ["people_search_job_id"],
    )

    op.create_table(
        "people_search_company_research_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("research_job_id", sa.Integer(), nullable=False),
        sa.Column("company_key", sa.String(length=128), nullable=False),
        sa.Column("original_name", sa.String(length=512), nullable=True),
        sa.Column("normalized_name", sa.String(length=512), nullable=True),
        sa.Column("country", sa.String(length=128), nullable=True),
        sa.Column("linkedin_reference_url", sa.String(length=1024), nullable=True),
        sa.Column("resolved_domain", sa.String(length=255), nullable=True),
        sa.Column("website_url", sa.String(length=1024), nullable=True),
        sa.Column("resolution_method", sa.String(length=64), nullable=True),
        sa.Column("resolution_confidence", sa.String(length=32), nullable=True),
        sa.Column("research_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("qualification", sa.String(length=32), nullable=True),
        sa.Column("company_fit_score", sa.Integer(), nullable=True),
        sa.Column("qualification_json", sa.Text(), nullable=True),
        sa.Column("evidence_json", sa.Text(), nullable=True),
        sa.Column("fetch_summary_json", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("researched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["research_job_id"], ["people_search_company_research_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ps_company_research_job_key",
        "people_search_company_research_results",
        ["research_job_id", "company_key"],
    )

    op.add_column(
        "people_search_results",
        sa.Column("company_research_key", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "people_search_results",
        sa.Column("company_research_result_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_people_search_results_company_research",
        "people_search_results",
        "people_search_company_research_results",
        ["company_research_result_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_people_search_results_company_research_key", "people_search_results", ["company_research_key"])


def downgrade() -> None:
    op.drop_index("ix_people_search_results_company_research_key", table_name="people_search_results")
    op.drop_constraint("fk_people_search_results_company_research", "people_search_results", type_="foreignkey")
    op.drop_column("people_search_results", "company_research_result_id")
    op.drop_column("people_search_results", "company_research_key")
    op.drop_index("ix_ps_company_research_job_key", table_name="people_search_company_research_results")
    op.drop_table("people_search_company_research_results")
    op.drop_index("ix_people_search_company_research_jobs_ps_job", table_name="people_search_company_research_jobs")
    op.drop_table("people_search_company_research_jobs")
