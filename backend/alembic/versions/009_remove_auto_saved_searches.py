"""Remove auto-created Saved Searches from live E2E script (dev data cleanup)."""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "009_remove_auto_saved_searches"
down_revision: Union[str, None] = "008_unified_leads_agent"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Exact titles created only by scripts/live_e2e_discovery.py (legacy versions).
AUTO_SAVED_SEARCH_NAMES = (
    "Live Direct US/EU SaaS",
    "Live Agency Case Study",
)


def upgrade() -> None:
    conn = op.get_bind()
    placeholders = ", ".join(f":n{i}" for i in range(len(AUTO_SAVED_SEARCH_NAMES)))
    params = {f"n{i}": name for i, name in enumerate(AUTO_SAVED_SEARCH_NAMES)}
    ids = [
        row[0]
        for row in conn.execute(
            sa.text(
                f"SELECT id FROM lead_search_profiles WHERE name IN ({placeholders})"
            ),
            params,
        ).fetchall()
    ]
    if not ids:
        return
    id_list = ", ".join(str(i) for i in ids)
    conn.execute(
        sa.text(
            f"UPDATE discovery_jobs SET lead_search_profile_id = NULL "
            f"WHERE lead_search_profile_id IN ({id_list})"
        )
    )
    conn.execute(
        sa.text(
            f"UPDATE lead_provenance_records SET lead_search_profile_id = NULL "
            f"WHERE lead_search_profile_id IN ({id_list})"
        )
    )
    conn.execute(
        sa.text(f"DELETE FROM lead_search_profiles WHERE id IN ({id_list})")
    )


def downgrade() -> None:
    # Data cleanup is not restored on downgrade.
    pass
