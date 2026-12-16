"""Alembic migration policy tests (graph + PostgreSQL integration)."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from app.db_migrations.drift import compare_models_to_database, current_alembic_revision
from app.db_migrations.graph import analyze_migration_graph

pytest_plugins = ["tests.migration_conftest"]

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _cfg(db_url: str | None = None) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    if db_url:
        cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_migration_graph_single_head_and_linear_chain():
    report = analyze_migration_graph(_cfg())
    assert report.ok, report.errors
    assert len(report.roots) == 1
    assert len(report.heads) == 1
    assert report.roots[0] == "001_initial"
    assert report.heads[0] == "024_partner_message_agent_model"
    assert report.linear_chain[-1] == "024_partner_message_agent_model"


def test_check_migrations_script_exits_zero():
    import subprocess
    import sys

    proc = subprocess.run(
        [sys.executable, "scripts/check_migrations.py"],
        cwd=BACKEND_ROOT,
        env={**__import__("os").environ, "PYTHONPATH": str(BACKEND_ROOT)},
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout


def test_fresh_database_upgrades_to_head(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == "024_partner_message_agent_model"
    diffs = compare_models_to_database(engine)
    assert diffs == [], f"Schema drift after upgrade: {diffs}"
    engine.dispose()


def test_upgrade_from_previous_revision(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    script = ScriptDirectory.from_config(cfg)
    head = script.get_heads()[0]
    head_rev = script.get_revision(head)
    assert head_rev.down_revision is not None
    prev = head_rev.down_revision
    if isinstance(prev, tuple):
        pytest.skip("Head has branched down_revision")
    command.upgrade(cfg, prev)
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == prev
    engine.dispose()
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == head
    diffs = compare_models_to_database(engine)
    assert diffs == []
    engine.dispose()


def test_downgrade_one_step_then_upgrade(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "head")
    script = ScriptDirectory.from_config(cfg)
    head = script.get_heads()[0]
    head_rev = script.get_revision(head)
    prev = head_rev.down_revision
    assert prev and not isinstance(prev, tuple)
    command.downgrade(cfg, prev)
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == prev
    engine.dispose()
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == head
    diffs = compare_models_to_database(engine)
    assert diffs == []
    engine.dispose()


def test_full_downgrade_to_base_and_upgrade(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) is None
    engine.dispose()
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    assert current_alembic_revision(engine) == "024_partner_message_agent_model"
    diffs = compare_models_to_database(engine)
    assert diffs == []
    engine.dispose()


def test_existing_rows_keep_review_status_and_gain_safe_defaults(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "016_crm_foundation")
    engine = create_engine(clean_migration_db)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO crm_companies (name, general_email, additional_emails_json, data_status)
                VALUES
                  ('Has mail', 'desk@example.com', '["ops@example.com"]', 'confirmed'),
                  ('No mail', NULL, NULL, 'unconfirmed')
                """
            )
        )
        conn.execute(text("INSERT INTO crm_projects (name, data_status) VALUES ('Legacy project', 'unconfirmed')"))
        conn.execute(
            text(
                """
                INSERT INTO crm_people (full_name, primary_email, data_status)
                VALUES ('With email', 'ada@example.com', 'unconfirmed'), ('No email', NULL, 'confirmed')
                """
            )
        )
    engine.dispose()
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    with engine.connect() as conn:
        companies = conn.execute(
            text(
                "SELECT name, data_status, identification_status, general_email_status, additional_emails_json "
                "FROM crm_companies ORDER BY name"
            )
        ).all()
        project = conn.execute(text("SELECT identification_status, data_status FROM crm_projects")).one()
        people = conn.execute(text("SELECT full_name, primary_email_status, data_status FROM crm_people ORDER BY full_name")).all()
    engine.dispose()
    stored = {row.name: row for row in companies}
    assert stored["Has mail"].identification_status == "anonymous"
    assert stored["Has mail"].data_status == "confirmed"
    assert stored["Has mail"].general_email_status == "unknown"
    assert '"email": "ops@example.com"' in stored["Has mail"].additional_emails_json
    assert '"status": "unknown"' in stored["Has mail"].additional_emails_json
    assert stored["No mail"].general_email_status == "not_found"
    assert stored["No mail"].identification_status == "anonymous"
    assert project.identification_status == "anonymous"
    assert project.data_status == "unconfirmed"
    people_by_name = {row.full_name: row for row in people}
    assert people_by_name["With email"].primary_email_status == "unknown"
    assert people_by_name["No email"].primary_email_status == "not_found"
    assert people_by_name["No email"].data_status == "confirmed"

    command.downgrade(cfg, "016_crm_foundation")
    engine = create_engine(clean_migration_db)
    with engine.connect() as conn:
        columns = {
            row[0]
            for row in conn.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'crm_companies'"))
        }
        additional = conn.execute(text("SELECT additional_emails_json FROM crm_companies WHERE name = 'Has mail'")).scalar()
    engine.dispose()
    assert "identification_status" not in columns
    assert "general_email_status" not in columns
    assert "ops@example.com" in additional
    assert "status" not in additional


def test_crm_lookup_seed_on_fresh_database(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT kind, count(*) FROM crm_lookup_values GROUP BY kind")).all()
    engine.dispose()
    counts = {kind: count for kind, count in rows}
    assert counts == {
        "company_type": 6,
        "industry": 14,
        "project_type": 5,
        "project_status": 6,
    }


def test_enrichment_schema_preserves_crm_rows_and_accepts_facts(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "017_crm_identification")
    engine = create_engine(clean_migration_db)
    with engine.begin() as conn:
        company_id = conn.execute(
            text(
                """
                INSERT INTO crm_companies (
                    name, website, general_email, general_email_status, data_status,
                    identification_status, provenance_json
                )
                VALUES (
                    'Kept Company', 'https://kept.example', 'desk@kept.example', 'unknown',
                    'unconfirmed', 'confirmed', '{"name": {"source": "research", "confidence": "confirmed"}}'
                )
                RETURNING id
                """
            )
        ).scalar_one()
        person_id = conn.execute(
            text(
                """
                INSERT INTO crm_people (
                    full_name, primary_email, primary_email_status, data_status, job_title
                )
                VALUES ('Kept Person', NULL, 'not_found', 'unconfirmed', 'Founder')
                RETURNING id
                """
            )
        ).scalar_one()
        before = conn.execute(
            text(
                """
                SELECT name, website, general_email, general_email_status, data_status,
                       identification_status, provenance_json
                FROM crm_companies WHERE id = :id
                """
            ),
            {"id": company_id},
        ).one()
    engine.dispose()

    command.upgrade(cfg, "018_crm_enrichment")
    engine = create_engine(clean_migration_db)
    with engine.begin() as conn:
        after = conn.execute(
            text(
                """
                SELECT name, website, general_email, general_email_status, data_status,
                       identification_status, provenance_json, normalized_domain, technologies_json
                FROM crm_companies WHERE id = :id
                """
            ),
            {"id": company_id},
        ).one()
        assert after.name == before.name
        assert after.website == before.website
        assert after.general_email == before.general_email
        assert after.general_email_status == before.general_email_status
        assert after.data_status == before.data_status
        assert after.identification_status == before.identification_status
        assert after.provenance_json == before.provenance_json
        assert after.normalized_domain is None
        assert after.technologies_json is None

        conn.execute(
            text(
                """
                INSERT INTO crm_enrichment_facts (
                    entity_kind, entity_id, company_id, field_name, value_text, source,
                    source_url, retrieved_at, confidence, review_status
                )
                VALUES
                  ('company', :company_id, :company_id, 'city', 'Austin', 'public site',
                   'https://kept.example/about', now(), 'probable', 'proposed'),
                  ('company', :company_id, :company_id, 'city', 'Dallas', 'second source',
                   'https://kept.example/contact', now(), 'low', 'needs_review')
                """
            ),
            {"company_id": company_id},
        )
        fact_count = conn.execute(
            text("SELECT count(*) FROM crm_enrichment_facts WHERE company_id = :id AND field_name = 'city'"),
            {"id": company_id},
        ).scalar_one()
        assert fact_count == 2

        observation_id = conn.execute(
            text(
                """
                INSERT INTO crm_email_observations (
                    owner_kind, owner_id, person_id, email, discovery_source, source_url,
                    retrieved_at, observation_status
                )
                VALUES (
                    'person', :person_id, :person_id, 'ada@kept.example', 'manual',
                    'https://kept.example/team', now(), 'found'
                )
                RETURNING id
                """
            ),
            {"person_id": person_id},
        ).scalar_one()
        conn.execute(
            text(
                """
                INSERT INTO crm_email_checks (observation_id, method, provider, result, checked_at)
                VALUES
                  (:observation_id, 'syntax', NULL, 'unknown', now()),
                  (:observation_id, 'mx', NULL, 'unknown', now())
                """
            ),
            {"observation_id": observation_id},
        )
        person = conn.execute(
            text("SELECT primary_email, primary_email_status, job_title, data_status FROM crm_people WHERE id = :id"),
            {"id": person_id},
        ).one()
        assert person.primary_email is None
        assert person.primary_email_status == "not_found"
        assert person.job_title == "Founder"
        assert person.data_status == "unconfirmed"
        company = conn.execute(
            text("SELECT city, general_email, data_status FROM crm_companies WHERE id = :id"),
            {"id": company_id},
        ).one()
        assert company.city is None
        assert company.general_email == "desk@kept.example"
        assert company.data_status == "unconfirmed"

        with pytest.raises(Exception):
            with conn.begin_nested():
                conn.execute(
                    text(
                        """
                        INSERT INTO crm_enrichment_facts (
                            entity_kind, entity_id, company_id, field_name, value_text, source,
                            retrieved_at, confidence
                        )
                        VALUES ('company', 999999, 999999, 'city', 'Nowhere', 'bad', now(), 'low')
                        """
                    )
                )
    engine.dispose()

    command.downgrade(cfg, "017_crm_identification")
    engine = create_engine(clean_migration_db)
    with engine.connect() as conn:
        tables = {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND (tablename LIKE 'crm_enrichment%' OR tablename LIKE 'crm_email%' OR tablename = 'crm_provider_usage')"
                )
            )
        }
        columns = {
            row[0]
            for row in conn.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_name = 'crm_companies'")
            )
        }
        restored = conn.execute(
            text(
                """
                SELECT name, website, general_email, data_status, identification_status, provenance_json
                FROM crm_companies WHERE id = :id
                """
            ),
            {"id": company_id},
        ).one()
    engine.dispose()
    assert tables == set()
    assert "normalized_domain" not in columns
    assert "technologies_json" not in columns
    assert restored.name == "Kept Company"
    assert restored.website == "https://kept.example"
    assert restored.general_email == "desk@kept.example"
    assert restored.data_status == "unconfirmed"
    assert restored.identification_status == "confirmed"
    assert restored.provenance_json == before.provenance_json


def test_other_company_case_tag_migration_assigns_by_discovery_source(clean_migration_db):
    cfg = _cfg(clean_migration_db)
    command.upgrade(cfg, "020_crm_linkedin_outreach")
    engine = create_engine(clean_migration_db)
    with engine.begin() as conn:
        clever_id = conn.execute(
            text(
                """
                INSERT INTO crm_companies (
                    name, website, source, sources_json, data_status, identification_status, general_email_status
                )
                VALUES (
                    'Prime Path', 'https://prime.example', 'Cleveroad research 2026-11-18',
                    :sources, 'unconfirmed', 'anonymous', 'not_found'
                )
                RETURNING id
                """
            ),
            {"sources": '[{"label": "www.cleveroad.com", "url": "https://www.cleveroad.com/portfolio/quality-management-system/"}]'},
        ).scalar_one()
        conn.execute(
            text(
                """
                INSERT INTO crm_company_tags (company_id, tag_id, source)
                SELECT :company_id, id, 'import' FROM crm_tags WHERE normalized_name = 'cleveroad'
                """
            ),
            {"company_id": clever_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO crm_companies (
                    name, website, source, sources_json, data_status, identification_status, general_email_status
                )
                VALUES
                  ('Widget Co', 'https://widget.example', 'Softeq case study', :softeq, 'unconfirmed', 'anonymous', 'not_found'),
                  ('Own Portfolio', 'https://own.example', 'Company website', :own, 'unconfirmed', 'anonymous', 'not_found')
                """
            ),
            {
                "softeq": '[{"label": "Softeq", "url": "https://www.softeq.com/featured_projects/widget"}]',
                "own": '[{"label": "own", "url": "https://own.example/portfolio"}]',
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO crm_people (full_name, source, custom_fields_json, provenance_json, data_status, primary_email_status)
                VALUES
                  ('Linked Person', 'LinkedIn', :association, NULL, 'unconfirmed', 'not_found'),
                  ('Case Person', 'Netguru', :association, :provenance, 'unconfirmed', 'not_found')
                """
            ),
            {
                "association": '{"source_company": "Widget Co"}',
                "provenance": '{"name": {"source": "Netguru", "source_url": "https://www.netguru.com/clients/widget", "checked_at": "2026-11-18", "confidence": "probable"}}',
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO crm_projects (name, source, sources_json, data_status, identification_status)
                VALUES
                  ('Widget Build', 'Ciklum case study', :sources, 'unconfirmed', 'anonymous'),
                  ('Unsourced Build', NULL, NULL, 'unconfirmed', 'anonymous')
                """
            ),
            {"sources": '[{"label": "Ciklum", "url": "https://www.ciklum.com/case-studies/widget/"}]'},
        )
    engine.dispose()

    command.upgrade(cfg, "head")
    engine = create_engine(clean_migration_db)
    with engine.connect() as conn:
        cleveroad = conn.execute(text("SELECT name, slug, is_system FROM crm_tags WHERE normalized_name = 'cleveroad'")).one()
        other = conn.execute(
            text("SELECT name, normalized_name, slug, is_system FROM crm_tags WHERE slug = 'from_other_companies_cases'")
        ).one()
        company_tags = conn.execute(
            text(
                """
                SELECT company.name, tag.slug, tag.normalized_name
                FROM crm_companies AS company
                LEFT JOIN crm_company_tags AS link ON link.company_id = company.id
                LEFT JOIN crm_tags AS tag ON tag.id = link.tag_id
                ORDER BY company.name, tag.normalized_name
                """
            )
        ).all()
        people_tags = conn.execute(
            text(
                """
                SELECT person.full_name, tag.slug
                FROM crm_people AS person
                LEFT JOIN crm_person_tags AS link ON link.person_id = person.id
                LEFT JOIN crm_tags AS tag ON tag.id = link.tag_id
                ORDER BY person.full_name
                """
            )
        ).all()
        project_tags = conn.execute(
            text(
                """
                SELECT project.name, tag.slug
                FROM crm_projects AS project
                LEFT JOIN crm_project_tags AS link ON link.project_id = project.id
                LEFT JOIN crm_tags AS tag ON tag.id = link.tag_id
                ORDER BY project.name
                """
            )
        ).all()
    engine.dispose()

    assert cleveroad.name == "Cleveroad"
    assert cleveroad.slug is None
    assert cleveroad.is_system is True
    assert other.name == "From Other Companies' Cases"
    assert other.normalized_name == "from other companies' cases"
    assert other.slug == "from_other_companies_cases"
    assert other.is_system is True
    by_company = {}
    for row in company_tags:
        by_company.setdefault(row.name, []).append(row.slug or row.normalized_name)
    assert by_company["Prime Path"] == ["cleveroad"]
    assert by_company["Widget Co"] == ["from_other_companies_cases"]
    assert by_company["Own Portfolio"] == [None]
    assert [(row.full_name, row.slug) for row in people_tags] == [
        ("Case Person", "from_other_companies_cases"),
        ("Linked Person", None),
    ]
    assert [(row.name, row.slug) for row in project_tags] == [
        ("Unsourced Build", None),
        ("Widget Build", "from_other_companies_cases"),
    ]

    command.downgrade(cfg, "020_crm_linkedin_outreach")
    engine = create_engine(clean_migration_db)
    with engine.connect() as conn:
        columns = {
            row[0]
            for row in conn.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'crm_tags'"))
        }
        remaining = conn.execute(text("SELECT name FROM crm_tags ORDER BY name")).scalars().all()
        clever_links = conn.execute(text("SELECT count(*) FROM crm_company_tags")).scalar_one()
    engine.dispose()
    assert "slug" not in columns
    assert remaining == ["Cleveroad"]
    assert clever_links == 1
