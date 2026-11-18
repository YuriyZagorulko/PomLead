"""Lead search profiles (saved campaigns)

Revision ID: 007_lead_search_profiles
Revises: 006_ai_provider_configurations
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "007_lead_search_profiles"
down_revision: Union[str, None] = "006_ai_provider_configurations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "lead_search_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("config_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column(
        "discovery_jobs",
        sa.Column("lead_search_profile_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "discovery_jobs",
        sa.Column("brave_queries_executed", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "discovery_jobs",
        sa.Column("brave_unique_domains", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_foreign_key(
        "fk_discovery_jobs_lead_search_profile_id",
        "discovery_jobs",
        "lead_search_profiles",
        ["lead_search_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_discovery_jobs_lead_search_profile_id",
        "discovery_jobs",
        ["lead_search_profile_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_discovery_jobs_lead_search_profile_id", table_name="discovery_jobs")
    op.drop_constraint("fk_discovery_jobs_lead_search_profile_id", "discovery_jobs", type_="foreignkey")
    op.drop_column("discovery_jobs", "brave_unique_domains")
    op.drop_column("discovery_jobs", "brave_queries_executed")
    op.drop_column("discovery_jobs", "lead_search_profile_id")
    op.drop_table("lead_search_profiles")
