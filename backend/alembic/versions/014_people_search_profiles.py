"""People Search saved strategies and job profile linkage."""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "014_people_search_profiles"
down_revision: Union[str, None] = "013_unified_people_search"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "people_search_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("config_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column(
        "people_search_jobs",
        sa.Column("people_search_profile_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_people_search_jobs_profile_id",
        "people_search_jobs",
        ["people_search_profile_id"],
    )
    op.create_foreign_key(
        "fk_people_search_jobs_profile_id",
        "people_search_jobs",
        "people_search_profiles",
        ["people_search_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_people_search_jobs_profile_id", "people_search_jobs", type_="foreignkey")
    op.drop_index("ix_people_search_jobs_profile_id", table_name="people_search_jobs")
    op.drop_column("people_search_jobs", "people_search_profile_id")
    op.drop_table("people_search_profiles")
