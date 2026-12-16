"""Partner agencies: background jobs that generate outreach drafts.

New table only. Downgrade drops it with its job history (generated messages stay).

Revision ID: 023_partner_generation_jobs
Revises: 022_partner_agencies
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "023_partner_generation_jobs"
down_revision = "022_partner_agencies"
branch_labels = None
depends_on = None

_STATUSES = ("queued", "running", "completed", "failed", "cancelled")
_PROVIDERS = ("cursor", "claude_code")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    op.create_table(
        "partner_generation_jobs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'queued'")),
        sa.Column("provider", sa.String(length=16), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("done_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("messages_created", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("cost_usd", sa.Numeric(10, 4), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("celery_task_id", sa.String(length=64), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(_in("status", _STATUSES), name="ck_partner_generation_jobs_status"),
        sa.CheckConstraint(_in("provider", _PROVIDERS), name="ck_partner_generation_jobs_provider"),
    )
    op.create_index("ix_partner_generation_jobs_status", "partner_generation_jobs", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_partner_generation_jobs_status", table_name="partner_generation_jobs")
    op.drop_table("partner_generation_jobs")
