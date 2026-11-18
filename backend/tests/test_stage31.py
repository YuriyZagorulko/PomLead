import httpx

from app.core.enums import NormalizedRole
from app.email_enrichment.email_selection import is_generic_email, pick_preferred_email
from app.email_enrichment.providers.hunter import MockHunterProvider
from app.email_enrichment.providers.hunter_errors import classify_hunter_error
from app.email_enrichment.roles import compute_priority_score, make_person_key


def test_generic_email_detection():
    assert is_generic_email("sales@company.com") is True
    assert is_generic_email("jane.doe@company.com") is False


def test_hunter_authentication_classification():
    resp = httpx.Response(401, request=httpx.Request("GET", "https://api.hunter.io/v2/account"))
    err = classify_hunter_error(httpx.HTTPStatusError("x", request=resp.request, response=resp))
    assert err.error_type == "authentication"


def test_pick_preferred_over_generic():
    candidates = [
        {"email": "info@acme.com", "role": "ceo", "verification_status": "valid", "method": "public_website", "has_name": False},
        {"email": "ceo@acme.com", "role": "ceo", "verification_status": "valid", "method": "hunter_email_finder", "has_name": True},
    ]
    idx = pick_preferred_email(candidates)
    assert candidates[idx]["email"] == "ceo@acme.com"


def test_mock_email_finder_in_batch():
    provider = MockHunterProvider()
    hit = provider.email_finder(domain="acme.example", first_name="Jane", last_name="Doe")
    assert hit is not None
    assert hit.discovery_method == "hunter_email_finder"
    assert hit.audit.get("is_mock") is True


def test_hunter_insufficient_credits_classification():
    resp = httpx.Response(402, request=httpx.Request("GET", "https://api.hunter.io/v2/email-finder"))
    err = classify_hunter_error(httpx.HTTPStatusError("x", request=resp.request, response=resp))
    assert err.error_type == "insufficient_credits"


def test_hunter_rate_limit_classification():
    resp = httpx.Response(429, request=httpx.Request("GET", "https://api.hunter.io/v2/email-finder"))
    err = classify_hunter_error(httpx.HTTPStatusError("x", request=resp.request, response=resp))
    assert err.error_type == "rate_limit"


def test_provider_reuse_skips_duplicate_finder(db_session):
    from datetime import datetime, timezone

    from app.email_enrichment.provider_cache import recent_finder_success
    from app.models import Company
    from app.models.enrichment import ContactDiscoveryJob, ContactDiscoveryResult

    company = Company(name="Reuse Co", normalized_domain="reuse.example", website="https://reuse.example")
    db_session.add(company)
    db_session.flush()
    job = ContactDiscoveryJob(name="J", status="completed", config_json="{}")
    db_session.add(job)
    db_session.flush()
    pk = f"{company.id}:jane:doe"
    db_session.add(
        ContactDiscoveryResult(
            job_id=job.id,
            company_id=company.id,
            first_name="Jane",
            last_name="Doe",
            email="cached@reuse.example",
            email_status="provider_discovered",
            discovery_method="hunter_email_finder",
            person_key=pk,
            discovered_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()
    row = recent_finder_success(db_session, domain="reuse.example", person_key=pk, force_refresh=False)
    assert row is not None
    assert row.email == "cached@reuse.example"
    assert recent_finder_success(db_session, domain="reuse.example", person_key=pk, force_refresh=True) is None


def test_priority_penalizes_generic():
    score_generic, _ = compute_priority_score(
        normalized_role=NormalizedRole.CEO,
        email_status="public",
        verification_status="valid",
        discovery_method="public_website",
        email="info@co.com",
        job_title="CEO",
    )
    score_named, _ = compute_priority_score(
        normalized_role=NormalizedRole.CEO,
        email_status="provider_discovered",
        verification_status="valid",
        discovery_method="hunter_email_finder",
        email="jane@co.com",
        job_title="CEO",
    )
    assert score_named > score_generic


def test_person_key_requires_full_name():
    assert make_person_key(1, "Jane", "Doe") == "1:jane:doe"
    assert make_person_key(1, "Jane", None) is None


def test_pipeline_email_finder_flow(db_session, monkeypatch):
    from app.email_enrichment.pipeline import run_contact_discovery_job
    from app.models import Company
    from app.models.enrichment import ContactDiscoveryJob

    company = Company(name="Acme", normalized_domain="acme.example", website="https://acme.example", company_size="1-10")
    db_session.add(company)
    db_session.flush()
    job = ContactDiscoveryJob(
        name="Test",
        status="pending",
        config_json=(
            '{"company_ids": [%d], "target_roles": ["ceo", "founder"], '
            '"providers": ["hunter"], "use_public_website": true, '
            '"use_hunter_domain_search": false, "verify_emails": false, "force_refresh": true}'
        )
        % company.id,
    )
    db_session.add(job)
    db_session.commit()

    html_team = """
    <html><body><div><h3>Jane Doe</h3><p>Chief Executive Officer</p></div></body></html>
    """

    def fake_public(*args, **kwargs):
        from app.email_enrichment.providers.base import DiscoveredPerson

        return [
            DiscoveredPerson(
                first_name="Jane",
                last_name="Doe",
                full_name="Jane Doe",
                job_title="Chief Executive Officer",
                email=None,
                linkedin_url=None,
                source_url="https://acme.example/team",
                discovery_provider="public_website",
                discovery_method="public_website",
                email_status="unknown",
                audit={},
            )
        ]

    monkeypatch.setattr("app.email_enrichment.pipeline.discover_public_contacts", fake_public)
    monkeypatch.setenv("POMLEAD_MOCK_PROVIDERS", "1")

    run_contact_discovery_job(db_session, job.id)
    db_session.refresh(job)
    assert job.status == "completed"
    from app.models.enrichment import ContactDiscoveryResult

    rows = db_session.query(ContactDiscoveryResult).filter_by(job_id=job.id).all()
    assert any(r.email_finder_called for r in rows)
    assert any(r.discovery_method == "hunter_email_finder" for r in rows)
