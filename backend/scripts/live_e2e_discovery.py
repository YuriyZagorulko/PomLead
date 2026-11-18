#!/usr/bin/env python3
"""Live E2E verification using an existing user Saved Search — never creates profiles."""

from __future__ import annotations

import argparse
import json
import sys

from app.database_sync import SessionLocal
from app.discovery.agent.orchestrator import run_agent_discovery
from app.models import Company, DiscoveryJob, LeadSearchProfile
from app.models.leads import LeadSearchCompanyLink, LeadProvenanceRecord


def run_job_for_profile(profile_id: int, *, seed_urls: list[str] | None = None) -> dict:
    session = SessionLocal()
    try:
        profile = session.get(LeadSearchProfile, profile_id)
        if not profile:
            raise SystemExit(f"Saved Search profile {profile_id} not found")

        before_count = session.query(LeadSearchProfile).count()
        config = json.loads(profile.config_json or "{}")
        if seed_urls is not None:
            config["seed_urls"] = seed_urls

        job = DiscoveryJob(
            name=f"Live E2E job for profile {profile_id}",
            status="pending",
            search_query=(profile.description or "")[:2000],
            lead_search_profile_id=profile.id,
            config_json=json.dumps({**config, "description": profile.description or ""}),
        )
        session.add(job)
        session.commit()
        job_id = job.id

        run_agent_discovery(session, job_id, cancel_flag={})
        session.refresh(job)

        after_count = session.query(LeadSearchProfile).count()
        if after_count != before_count:
            raise RuntimeError(
                f"Saved Search count changed during job run ({before_count} -> {after_count})"
            )

        companies = (
            session.query(LeadSearchCompanyLink)
            .filter(LeadSearchCompanyLink.lead_search_profile_id == profile_id)
            .all()
        )
        company_rows = []
        for link in companies:
            c = session.get(Company, link.company_id)
            if not c:
                continue
            prov = (
                session.query(LeadProvenanceRecord)
                .filter(
                    LeadProvenanceRecord.entity_type == "company",
                    LeadProvenanceRecord.entity_id == c.id,
                )
                .limit(3)
                .all()
            )
            company_rows.append(
                {
                    "id": c.id,
                    "name": c.name,
                    "website": c.website,
                    "domain": c.normalized_domain,
                    "relevance_score": c.relevance_score,
                    "sources": [{"type": p.source_type, "url": p.source_url} for p in prov],
                }
            )

        plan = json.loads(job.agent_plan_json) if job.agent_plan_json else {}
        return {
            "profile_id": profile_id,
            "profile_name": profile.name,
            "job_id": job_id,
            "job_status": job.status,
            "raw_candidates_found": job.raw_candidates_found,
            "qualified_customers_found": job.qualified_customers_found,
            "customers_found": job.customers_found,
            "leads_synced": job.companies_found,
            "completion_detail": job.completion_detail,
            "saved_search_count_unchanged": after_count == before_count,
            "planner": plan.get("planner"),
            "strategy_type": plan.get("strategy_type"),
            "companies_linked_to_profile": len(company_rows),
        }
    finally:
        session.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run live discovery against one existing Saved Search")
    parser.add_argument(
        "--profile-id",
        type=int,
        required=True,
        help="Existing Saved Search ID (must already exist; script never creates profiles)",
    )
    parser.add_argument(
        "--seed-url",
        action="append",
        dest="seed_urls",
        help="Optional manual seed URLs merged into job config for this run only",
    )
    args = parser.parse_args()
    result = run_job_for_profile(args.profile_id, seed_urls=args.seed_urls)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("saved_search_count_unchanged") else 1


if __name__ == "__main__":
    sys.exit(main())
