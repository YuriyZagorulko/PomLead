"""Partner outreach messages: remember which model generated a draft.

Revision ID: 024_partner_message_agent_model
Revises: 023_partner_generation_jobs
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "024_partner_message_agent_model"
down_revision = "023_partner_generation_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("partner_outreach_messages", sa.Column("agent_model", sa.String(length=128), nullable=True))


def downgrade() -> None:
    op.drop_column("partner_outreach_messages", "agent_model")
