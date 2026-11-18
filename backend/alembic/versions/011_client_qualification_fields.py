"""Client qualification fields on discovery results and job counters."""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "011_client_qualification"
down_revision: Union[str, None] = "010_seed_mode_web"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "discovery_job_results",
        sa.Column("qualification_status", sa.String(32), nullable=False, server_default="raw_candidate"),
    )
    op.add_column("discovery_job_results", sa.Column("evidence_type", sa.String(64), nullable=True))
    op.add_column("discovery_job_results", sa.Column("evidence_text", sa.Text(), nullable=True))
    op.add_column(
        "discovery_job_results",
        sa.Column("relationship_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("discovery_job_results", sa.Column("extraction_confidence", sa.String(16), nullable=True))
    op.add_column(
        "discovery_jobs",
        sa.Column("raw_candidates_found", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "discovery_jobs",
        sa.Column("qualified_customers_found", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("discovery_jobs", "qualified_customers_found")
    op.drop_column("discovery_jobs", "raw_candidates_found")
    op.drop_column("discovery_job_results", "extraction_confidence")
    op.drop_column("discovery_job_results", "relationship_confirmed")
    op.drop_column("discovery_job_results", "evidence_text")
    op.drop_column("discovery_job_results", "evidence_type")
    op.drop_column("discovery_job_results", "qualification_status")
