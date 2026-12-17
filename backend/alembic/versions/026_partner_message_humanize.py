"""Partner outreach messages: keep the draft from before the Humanize pass.

original_subject / original_body hold the generated text before the Humanize pass
(NULL when the pass did not run); humanize_model is the model of the pass.

Revision ID: 026_partner_message_humanize
Revises: 025_partner_partnership_models
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "026_partner_message_humanize"
down_revision = "025_partner_partnership_models"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("partner_outreach_messages", sa.Column("original_subject", sa.String(length=256), nullable=True))
    op.add_column("partner_outreach_messages", sa.Column("original_body", sa.Text(), nullable=True))
    op.add_column("partner_outreach_messages", sa.Column("humanize_model", sa.String(length=128), nullable=True))


def downgrade() -> None:
    op.drop_column("partner_outreach_messages", "humanize_model")
    op.drop_column("partner_outreach_messages", "original_body")
    op.drop_column("partner_outreach_messages", "original_subject")
