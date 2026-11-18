from datetime import datetime, timezone

from app.discovery.persistence import import_job_results
from app.discovery.source_attribution import discovery_source_label, is_target_company_import_row
from app.models import Company, DiscoveryJob
from app.models.discovery import Agency, CaseStudy, DiscoveryJobResult
from app.models.leads import LeadProvenanceRecord


def _result_row(session, job, *, agency=None, **kwargs):
    if agency is None:
        agency = Agency(name="Ciklum", website="https://www.ciklum.com", normalized_domain="ciklum.com")
        session.add(agency)
        session.flush()
    url = kwargs.get("case_study_url", "https://www.ciklum.com/case-studies/foo/")
    cs = CaseStudy(agency_id=agency.id, title="Client case", url=url)
    session.add(cs)
    session.flush()
    row = DiscoveryJobResult(
        job_id=job.id,
        source_type="agency_case_study",
        agency_id=agency.id,
        case_study_id=cs.id,
        agency_name="Technology and Business Transformation Case Studies",
        customer_name=kwargs.get("customer_name", "FoshTech"),
        customer_domain=kwargs.get("customer_domain"),
        case_study_url=kwargs.get("case_study_url", "https://www.ciklum.com/case-studies/foshtech/"),
        qualification_status=kwargs.get("qualification_status", "confirmed"),
        relationship_confirmed=kwargs.get("relationship_confirmed", True),
        evidence_type="case_study_title",
        evidence_text="Scaling for FoshTech",
        import_status="pending",
    )
    session.add(row)
    session.flush()
    return row


def test_discovery_source_label_from_url():
    label = discovery_source_label(
        agency_name="All clients",
        case_study_url="https://www.netguru.com/clients/vinted-go",
    )
    assert label == "Netguru"


def test_import_creates_target_company_not_agency(db_session):
    job = DiscoveryJob(name="t", status="completed", search_query="x")
    db_session.add(job)
    db_session.flush()
    row = _result_row(db_session, job, customer_name="Vinted")

    out = import_job_results(db_session, [row.id])
    assert out["imported"] == 1
    assert out["rejected"] == 0

    company = db_session.get(Company, out["company_ids"][0])
    assert company.name == "Vinted"
    assert db_session.query(Agency).filter(Agency.name == "Vinted").count() == 0

    prov = db_session.query(LeadProvenanceRecord).filter(LeadProvenanceRecord.entity_id == company.id).all()
    assert len(prov) >= 1
    assert prov[0].source_type == "agency_case_study_client"


def test_import_rejects_unqualified_row(db_session):
    job = DiscoveryJob(name="t", status="completed", search_query="x")
    db_session.add(job)
    db_session.flush()
    row = _result_row(db_session, job, qualification_status="rejected")

    out = import_job_results(db_session, [row.id])
    assert out["imported"] == 0
    assert out["rejected"] == 1


def test_import_dedupes_same_company(db_session):
    job = DiscoveryJob(name="t", status="completed", search_query="x")
    db_session.add(job)
    db_session.flush()
    net = Agency(name="Netguru", website="https://www.netguru.com", normalized_domain="netguru.com")
    db_session.add(net)
    db_session.flush()
    r1 = _result_row(
        db_session,
        job,
        agency=net,
        customer_name="MagicPay",
        case_study_url="https://www.netguru.com/clients/magicpay-a",
    )
    r2 = _result_row(
        db_session,
        job,
        customer_name="MagicPay",
        case_study_url="https://www.ciklum.com/case-studies/magicpay-b",
    )

    out1 = import_job_results(db_session, [r1.id])
    out2 = import_job_results(db_session, [r2.id])
    assert out1["imported"] == 1
    assert out2["imported"] == 0
    assert out2["linked_existing"] == 1
    assert db_session.query(Company).filter(Company.name == "MagicPay").count() == 1


def test_is_target_company_import_row_rejects_agency_name_match():
    assert not is_target_company_import_row(
        customer_name="Ciklum",
        customer_domain="ciklum.com",
        case_study_url="https://www.ciklum.com/case-studies/x",
        agency_name="Ciklum",
        qualification_status="confirmed",
        relationship_confirmed=True,
    )
