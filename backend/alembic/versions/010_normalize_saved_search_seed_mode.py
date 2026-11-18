"""Normalize legacy Saved Search config (seed_mode brave_and_manual → web_and_manual)."""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "010_seed_mode_web"
down_revision: Union[str, None] = "009_remove_auto_saved_searches"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "UPDATE lead_search_profiles SET config_json = "
            "REPLACE(config_json, 'brave_and_manual', 'web_and_manual') "
            "WHERE config_json LIKE '%brave_and_manual%'"
        )
    )


def downgrade() -> None:
    pass
