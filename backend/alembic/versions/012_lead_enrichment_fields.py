"""Company and contact enrichment metadata."""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "012_lead_enrichment"
down_revision: Union[str, None] = "011_client_qualification"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column("enrichment_status", sa.String(32), nullable=False, server_default="not_enriched"),
    )
    op.add_column(
        "companies",
        sa.Column("last_enrichment_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "companies",
        sa.Column("domain_confidence", sa.String(32), nullable=True),
    )
    op.add_column(
        "companies",
        sa.Column("domain_resolution_status", sa.String(32), nullable=True),
    )
    op.add_column("companies", sa.Column("enrichment_detail_json", sa.Text(), nullable=True))
    op.create_index("ix_companies_enrichment_status", "companies", ["enrichment_status"])

    op.add_column("contacts", sa.Column("linkedin_verification_status", sa.String(32), nullable=True))
    op.add_column("contacts", sa.Column("employment_verification_status", sa.String(32), nullable=True))


def downgrade() -> None:
    op.drop_column("contacts", "employment_verification_status")
    op.drop_column("contacts", "linkedin_verification_status")
    op.drop_index("ix_companies_enrichment_status", table_name="companies")
    op.drop_column("companies", "enrichment_detail_json")
    op.drop_column("companies", "domain_resolution_status")
    op.drop_column("companies", "domain_confidence")
    op.drop_column("companies", "last_enrichment_at")
    op.drop_column("companies", "enrichment_status")
