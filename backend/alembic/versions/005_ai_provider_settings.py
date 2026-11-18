"""Stage 4.0 AI provider settings

Revision ID: 005_ai_provider_settings
Revises: 004_enrichment_v31
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "005_ai_provider_settings"
down_revision: Union[str, None] = "004_enrichment_v31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_provider_settings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("config_json", sa.Text(), nullable=True),
        sa.Column("encrypted_secrets", sa.Text(), nullable=True),
        sa.Column("last_test_status", sa.String(length=32), nullable=True),
        sa.Column("last_test_message", sa.Text(), nullable=True),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", name="uq_ai_provider_settings_provider"),
    )
    op.create_index("ix_ai_provider_settings_provider", "ai_provider_settings", ["provider"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_ai_provider_settings_provider", table_name="ai_provider_settings")
    op.drop_table("ai_provider_settings")
