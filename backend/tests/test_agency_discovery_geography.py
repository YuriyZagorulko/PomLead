
def test_agency_query_countries_prefer_ukraine_from_description():
    from app.discovery.query_planner import build_deterministic_plan, resolve_agency_query_country_ids

    desc = (
        "Find software development agencies based in Ukraine that have case studies "
        "with clients from the United States and Germany."
    )
    client_countries = ["united_states", "germany"]
    assert resolve_agency_query_country_ids(desc, client_countries) == ["ukraine"]
    plan = build_deterministic_plan(description=desc, country_ids=client_countries)
    assert plan.queries
    assert all("Ukraine" in q.text for q in plan.queries[:4])


def test_fallback_agency_urls_for_ukraine_description():
    from app.discovery.sources.agency_seed_fallback import fallback_agency_portfolio_urls

    urls = fallback_agency_portfolio_urls("Ukrainian agencies with portfolios")
    assert len(urls) >= 1
    assert any("ciklum.com" in u for u in urls)
