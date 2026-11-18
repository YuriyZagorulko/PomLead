#!/usr/bin/env python3
"""Enrich the five Job-28 qualified companies (Saved Search profile 2)."""

from __future__ import annotations

import argparse
import json

from app.database_sync import SessionLocal
from app.lead_enrichment.orchestrator import enrich_companies_batch

JOB28_NAMES = ("FoshTech", "Delivery Hero", "Vinted", "MagicPay", "ARC Europe")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--company-id", type=int, action="append", dest="company_ids")
    args = parser.parse_args()

    session = SessionLocal()
    try:
        from sqlalchemy import select

        from app.models import Company

        if args.company_ids:
            ids = args.company_ids
        else:
            rows = session.execute(
                select(Company.id, Company.name).where(Company.name.in_(JOB28_NAMES))
            ).all()
            ids = [r[0] for r in rows]

        reports = enrich_companies_batch(session, ids, use_hunter=True, verify_emails=True)
        out = []
        for r in reports:
            out.append(
                {
                    "company": r.company_name,
                    "website": r.website,
                    "status": r.status,
                    "decision_makers": r.decision_makers,
                    "linkedin": r.linkedin_count,
                    "emails": r.email_count,
                    "verified_emails": r.verified_email_count,
                    "phones": r.phone_count,
                    "resolution": r.resolution,
                    "people": r.people,
                    "sources_tried": r.sources_tried,
                    "notes": r.notes,
                }
            )
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
