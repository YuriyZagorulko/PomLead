#!/usr/bin/env python3
"""Optional live smoke tests for people-search providers (uses real API keys from Integration settings).

Run inside backend container:
  PYTHONPATH=. python scripts/live_people_provider_smoke.py

Set POMLEAD_LIVE_PROVIDER_SMOKE=1 to execute HTTP calls. Without it, prints configuration status only.
"""

from __future__ import annotations

import os
import sys

from app.database_sync import SessionLocal
from app.people_search.factory import PEOPLE_PROVIDER_IDS, get_people_provider, provider_status
from app.people_search.planner import plan_criteria_from_description


def main() -> int:
    live = os.getenv("POMLEAD_LIVE_PROVIDER_SMOKE", "").lower() in ("1", "true", "yes")
    session = SessionLocal()
    try:
        print("People provider status (no secrets shown):")
        for pid in PEOPLE_PROVIDER_IDS:
            st = provider_status(session, pid)
            print(f"  {pid}: enabled={st['enabled']} configured={st['configured']} health_ok={st['health_ok']}")
            if st.get("last_test_message"):
                print(f"    last_test: {st['last_test_message']}")
        if not live:
            print("\nSet POMLEAD_LIVE_PROVIDER_SMOKE=1 to run one search_people call per connected provider.")
            return 0
        criteria = plan_criteria_from_description(
            "CTO or Founder at B2B SaaS in Germany",
            company_domains=["example.com"],
        )
        for pid in PEOPLE_PROVIDER_IDS:
            provider = get_people_provider(session, pid)
            if not provider:
                print(f"{pid}: skip (not enabled/configured)")
                continue
            health = provider.health_check()
            print(f"{pid}: health ok={health.ok} msg={health.message}")
            if not health.ok:
                continue
            result = provider.search_people(criteria)
            count = len(result.data or []) if result.ok else 0
            print(f"{pid}: search ok={result.ok} count={count} err={result.error_code} msg={result.message}")
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    sys.exit(main())
