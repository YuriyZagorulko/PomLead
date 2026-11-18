from __future__ import annotations

from typing import Any

POMVIX_DEFAULT_ICP_ID = "pomvix_default"

POMVIX_DEFAULT_ICP: dict[str, Any] = {
    "id": POMVIX_DEFAULT_ICP_ID,
    "name": "Pomvix default",
    "description": (
        "Solo IT services: AI development, SaaS/MVP/custom web apps. "
        "Target US/Western Europe startups and SMBs building digital products. "
        "Exclude Ukraine as automatic target; treat dev agencies as competitors."
    ),
    "target_geographies": ["US", "United States", "Western Europe", "UK", "Germany", "France", "Netherlands"],
    "excluded_geographies": ["Ukraine"],
    "target_company_types": ["startup", "saas", "product_company", "technology_smb"],
    "excluded_company_types": ["software_agency", "outsourcing_agency", "staffing", "consultancy_only"],
    "scoring_weights": {
        "business_model_and_product_fit": 25,
        "external_development_need": 25,
        "company_size_and_budget": 15,
        "geography_and_market": 15,
        "technology_and_engineering_fit": 10,
        "buying_signals": 10,
    },
    "services_offered": [
        "AI development and integrations",
        "SaaS product development",
        "MVP development for startups",
        "Custom web applications",
        "Full-stack engineering (React, Next.js, TypeScript, Python, FastAPI, PostgreSQL)",
    ],
}


def icp_from_config(cfg: dict[str, Any]) -> dict[str, Any]:
    profile_id = cfg.get("icp_profile_id") or POMVIX_DEFAULT_ICP_ID
    if profile_id == POMVIX_DEFAULT_ICP_ID:
        base = dict(POMVIX_DEFAULT_ICP)
    else:
        base = dict(POMVIX_DEFAULT_ICP)
        base["id"] = profile_id
    overrides = cfg.get("icp_overrides") or {}
    for key, val in overrides.items():
        if val is not None:
            base[key] = val
    if cfg.get("target_industries"):
        base["target_industries"] = cfg["target_industries"]
    if cfg.get("excluded_company_types"):
        base["excluded_company_types"] = cfg["excluded_company_types"]
    if cfg.get("geography_restrictions"):
        base["target_geographies"] = cfg["geography_restrictions"]
    if cfg.get("target_company_size"):
        base["target_company_size"] = cfg["target_company_size"]
    if cfg.get("min_fit_score") is not None:
        base["min_fit_score"] = cfg["min_fit_score"]
    return base
