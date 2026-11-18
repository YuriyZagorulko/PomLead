from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.company_research.icp import icp_from_config
from app.company_research.schemas import (
    CompanyQualificationOut,
    DimensionScores,
    FetchSummary,
    ResearchEvidenceItem,
)
from app.discovery.ai_query_planner import _active_chat_config, _chat_complete


def _extract_json_object(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def _qualification_from_score(score: int, needs_review: bool) -> str:
    if needs_review:
        return "needs_review"
    if score >= 75:
        return "strong_fit"
    if score >= 55:
        return "potential_fit"
    if score >= 35:
        return "weak_fit"
    return "not_a_fit"


def qualify_company_mock(
    *,
    company_name: str | None,
    domain: str | None,
    fetch_summary: FetchSummary,
    icp: dict,
    needs_review: bool,
) -> CompanyQualificationOut:
    blob = " ".join(fetch_summary.text_snippets).lower()
    score = 30
    reasons_for: list[str] = []
    reasons_against: list[str] = []
    if domain:
        score += 5
    if any(k in blob for k in ("saas", "software product", "platform", "startup")):
        score += 20
        reasons_for.append("Public pages mention software product or SaaS positioning")
    if any(k in blob for k in ("agency", "outsourcing", "staff augmentation", "consulting services")):
        score -= 25
        reasons_against.append("Appears to be a services agency (potential competitor)")
    if "ukraine" in blob or (company_name and "ukraine" in company_name.lower()):
        score -= 15
        reasons_against.append("Ukraine mentioned — excluded from default Pomvix targeting")
    score = max(0, min(100, score))
    qual = _qualification_from_score(score, needs_review)
    dims = DimensionScores(
        business_model_and_product_fit=min(25, score // 4),
        external_development_need=min(25, score // 5),
        company_size_and_budget=8,
        geography_and_market=10,
        technology_and_engineering_fit=6,
        buying_signals=4,
    )
    evidence = [
        ResearchEvidenceItem(
            claim="Public website text analyzed (mock qualification)",
            source_url=fetch_summary.pages_fetched[0] if fetch_summary.pages_fetched else None,
            excerpt=(fetch_summary.text_snippets[0][:300] if fetch_summary.text_snippets else None),
            confidence="low",
            kind="ai_inference",
            date_accessed=datetime.now(timezone.utc).isoformat(),
        )
    ]
    return CompanyQualificationOut(
        company_fit_score=dims.total() if score > 0 else score,
        qualification=qual,  # type: ignore[arg-type]
        company_type="unknown",
        industry=None,
        business_summary=f"Mock research for {company_name or domain or 'unknown company'}",
        products_services=None,
        estimated_company_size="unknown",
        geography_fit="unknown",
        technology_fit="unknown",
        potential_needs=["Custom software", "MVP"] if score >= 55 else [],
        buying_signals=[],
        risks=reasons_against,
        reasons_for_fit=reasons_for,
        reasons_against_fit=reasons_against,
        recommended_services=icp.get("services_offered", [])[:2],
        recommended_approach="Review evidence before outreach",
        confidence="low" if needs_review else "medium",
        dimension_scores=dims,
        evidence=evidence,
    )


def qualify_company_with_ai(
    session: Session,
    *,
    company_name: str | None,
    domain: str | None,
    country: str | None,
    fetch_summary: FetchSummary,
    resolution_evidence: str,
    icp: dict,
    needs_review: bool,
) -> tuple[CompanyQualificationOut | None, str | None]:
    if os.environ.get("POMLEAD_MOCK_COMPANY_RESEARCH", "").lower() in ("1", "true", "yes"):
        return qualify_company_mock(
            company_name=company_name,
            domain=domain,
            fetch_summary=fetch_summary,
            icp=icp,
            needs_review=needs_review,
        ), None

    active = _active_chat_config(session)
    if not active:
        return None, "No active AI chat provider configured"

    kind, api_key, model = active
    weights = icp.get("scoring_weights") or {}
    system = (
        "You are a B2B lead qualification analyst for Pomvix, a solo IT services business. "
        "Evaluate ONLY from provided public evidence. Never invent websites, products, employees, or facts. "
        "Distinguish verified facts from inference. Software development agencies are poor fits (competitors). "
        "Return a single JSON object matching the schema fields exactly."
    )
    user_payload = {
        "icp": icp,
        "company": {
            "name": company_name,
            "domain": domain,
            "country": country,
            "resolution_evidence": resolution_evidence,
            "needs_identity_review": needs_review,
        },
        "public_text_snippets": fetch_summary.text_snippets[:6],
        "pages_fetched": fetch_summary.pages_fetched,
        "scoring_weights": weights,
        "required_fields": [
            "company_fit_score",
            "qualification",
            "company_type",
            "industry",
            "business_summary",
            "products_services",
            "estimated_company_size",
            "geography_fit",
            "technology_fit",
            "potential_needs",
            "buying_signals",
            "risks",
            "reasons_for_fit",
            "reasons_against_fit",
            "recommended_services",
            "recommended_approach",
            "confidence",
            "dimension_scores",
            "evidence",
        ],
        "qualification_enum": [
            "strong_fit",
            "potential_fit",
            "weak_fit",
            "not_a_fit",
            "needs_review",
        ],
    }
    user = json.dumps(user_payload, ensure_ascii=False)
    try:
        raw = _chat_complete(kind, api_key, model, system, user)
        data = _extract_json_object(raw)
        if needs_review and data.get("qualification") not in ("needs_review",):
            data["qualification"] = "needs_review"
        if "dimension_scores" in data and isinstance(data["dimension_scores"], dict):
            ds = DimensionScores.model_validate(data["dimension_scores"])
            data["company_fit_score"] = ds.total()
            data["dimension_scores"] = ds
        out = CompanyQualificationOut.model_validate(data)
        return out, None
    except Exception as exc:
        return None, str(exc)[:2000]
