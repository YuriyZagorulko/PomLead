from app.discovery.query_planner import (
    build_deterministic_plan,
    plan_search_queries,
    planned_queries_from_dicts,
)


def test_deterministic_plan_multiple_countries():
    plan = build_deterministic_plan(
        description="Find SaaS agencies in Germany and Netherlands. Exclude marketing-only agencies.",
        country_ids=["germany", "netherlands"],
        industry="SaaS",
    )
    assert plan.planner == "deterministic"
    assert plan.exclusions
    country_codes = {q.brave_country_code for q in plan.queries}
    assert "DE" in country_codes
    assert "NL" in country_codes
    texts = [q.text.lower() for q in plan.queries]
    assert any("saas" in t for t in texts)
    assert len(plan.queries) >= 4


def test_russian_description_exclusions():
    plan = build_deterministic_plan(
        description="Ищем IT-агентства в Украине. Исключить маркетинговые студии без разработки.",
        country_ids=["ukraine"],
    )
    assert plan.exclusions
    assert any(q.brave_country_code == "UA" for q in plan.queries)


def test_query_deduplication():
    plan = build_deterministic_plan(
        description="software agencies",
        country_ids=["germany"],
        keyword_override="custom software agency",
    )
    keys = [f"{q.brave_country_code}|{q.text.lower()}" for q in plan.queries]
    assert len(keys) == len(set(keys))


def test_planned_queries_roundtrip():
    plan = build_deterministic_plan(description="MVP agencies", country_ids=["united_states"])
    restored = planned_queries_from_dicts([q.to_dict() for q in plan.queries])
    assert len(restored) == len(plan.queries)
    assert restored[0].text == plan.queries[0].text


def test_plan_without_session_uses_deterministic():
    plan = plan_search_queries(
        None,
        description="AI development agencies in Poland",
        country_ids=[],
        allow_ai=False,
    )
    assert plan.planner == "deterministic"
    assert any(q.brave_country_code == "PL" for q in plan.queries)


def test_description_only_geography():
    plan = build_deterministic_plan(
        description="Find SaaS companies in the United States with case studies",
        country_ids=[],
    )
    assert any(q.country_id == "united_states" for q in plan.queries)
