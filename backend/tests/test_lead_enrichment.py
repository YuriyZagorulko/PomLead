from app.email_enrichment.roles import normalize_role, role_matches_targets
from app.core.enums import NormalizedRole
from app.lead_enrichment.company_resolution import _name_tokens, _domain_name_score


def test_normalize_cpo_role():
    assert normalize_role("Chief Product Officer") == NormalizedRole.CPO


def test_role_matches_default_targets_includes_cpo():
    assert role_matches_targets(NormalizedRole.CPO, [])


def test_domain_name_score_matches_brand():
    html = "<html><head><title>Vinted — Online marketplace</title></head><body></body></html>"
    score = _domain_name_score("Vinted", "vinted.com", html)
    assert score >= 40


def test_name_tokens():
    assert "delivery" in _name_tokens("Delivery Hero")


def test_phone_pattern():
    from app.lead_enrichment.phones import PHONE_RE

    assert PHONE_RE.search("Call us at +370 668 21 211")


def test_wikidata_search_entity(monkeypatch):
    from app.lead_enrichment import wikidata as wd_mod

    monkeypatch.setattr(
        wd_mod,
        "_api",
        lambda params: {
            "search": [{"id": "Q11935495", "label": "Vinted", "description": "marketplace"}]
        }
        if params.get("action") == "wbsearchentities"
        else {},
    )
    hit = wd_mod.search_entity("Vinted")
    assert hit and hit.get("label") == "Vinted"
