"""Stage 3.1 enrichment fields

Revision ID: 004_enrichment_v31
Revises: 003_enrichment
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004_enrichment_v31"
down_revision: Union[str, None] = "003_enrichment"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("contact_discovery_results", sa.Column("person_key", sa.String(length=128), nullable=True))
    op.add_column(
        "contact_discovery_results",
        sa.Column("is_preferred_email", sa.Boolean(), server_default="true", nullable=False),
    )
    op.add_column(
        "contact_discovery_results",
        sa.Column("email_finder_called", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("contact_discovery_results", sa.Column("discovery_outcome", sa.String(length=32), nullable=True))
    op.add_column("contact_discovery_results", sa.Column("methods_used", sa.Text(), nullable=True))
    op.add_column("contact_discovery_results", sa.Column("alternate_emails_json", sa.Text(), nullable=True))
    op.create_index("ix_contact_discovery_results_person_key", "contact_discovery_results", ["person_key"])

    op.create_table(
        "provider_api_calls",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=True),
        sa.Column("person_key", sa.String(length=128), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_type", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("reused", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_provider_api_calls_lookup", "provider_api_calls", ["provider", "operation", "domain"])


def downgrade() -> None:
    op.drop_index("ix_provider_api_calls_lookup", table_name="provider_api_calls")
    op.drop_table("provider_api_calls")
    op.drop_index("ix_contact_discovery_results_person_key", table_name="contact_discovery_results")
    op.drop_column("contact_discovery_results", "alternate_emails_json")
    op.drop_column("contact_discovery_results", "methods_used")
    op.drop_column("contact_discovery_results", "discovery_outcome")
    op.drop_column("contact_discovery_results", "email_finder_called")
    op.drop_column("contact_discovery_results", "is_preferred_email")
    op.drop_column("contact_discovery_results", "person_key")
