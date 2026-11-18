from app.discovery.extraction.client_qualification import extract_qualified_clients


def test_foshtech_explicit_in_case_study_title():
    html = """
    <html><body>
    <h1>60% Faster Integrations: Scaling Live Betting for FoshTech</h1>
    <p>FoshTech partnered with us to scale integrations.</p>
    </body></html>
    """
    clients = extract_qualified_clients(
        page_url="https://www.ciklum.com/case-studies/foshtech/",
        html=html,
        agency_name="Ciklum",
        agency_website="https://www.ciklum.com",
        case_title="60% Faster Integrations: Scaling Live Betting for FoshTech",
    )
    names = {c.name for c in clients if c.qualification_status == "confirmed"}
    assert "FoshTech" in names


def test_delivery_hero_from_case_study_title():
    title = "Scaling Core Apps For Delivery Hero, Local Delivery & Q-Commerce Giant"
    html = f"<html><body><h1>{title}</h1><p>Delivery Hero engaged Netguru.</p></body></html>"
    clients = extract_qualified_clients(
        page_url="https://www.netguru.com/clients/scaling-core-apps-for-delivery-hero-q-commerce",
        html=html,
        agency_name="Netguru",
        agency_website="https://www.netguru.com",
        case_title=title,
    )
    names = {c.name for c in clients if c.qualification_status == "confirmed"}
    assert "Delivery Hero" in names


def test_etoro_from_title_with_apostrophe():
    title = "14 Teams, 55 Specialists: Embedded Engineering for eToro’s 40M-User Platform"
    html = f"<html><body><h1>{title}</h1><p>eToro platform work.</p></body></html>"
    clients = extract_qualified_clients(
        page_url="https://www.ciklum.com/case-studies/inside-the-build-how-ciklum-became-part-of-etoros-engineering-organization/",
        html=html,
        agency_name="Ciklum",
        agency_website="https://www.ciklum.com",
        case_title=title,
    )
    names = {c.name for c in clients if c.qualification_status == "confirmed"}
    assert any("eToro" in n for n in names)


def test_footer_partner_links_not_clients():
    html = """
    <html><body><main>
    <h1>Hardware project</h1>
    <p>We delivered firmware.</p>
    </main>
    <footer><a href="https://aws.amazon.com/">AWS Certified Partner</a></footer>
    </body></html>
    """
    clients = extract_qualified_clients(
        page_url="https://www.softeq.com/featured_projects/example",
        html=html,
        agency_name="Softeq",
        agency_website="https://www.softeq.com",
        case_title="Hardware project",
    )
    assert not any(c.qualification_status == "confirmed" for c in clients)
    html = "<html><body><h1>AI Driven Manufacturing Operations Transformation</h1><p>We helped optimize operations.</p></body></html>"
    clients = extract_qualified_clients(
        page_url="https://www.ciklum.com/case-studies/ai-driven-manufacturing-operations-transformation/",
        html=html,
        agency_name="Ciklum",
        agency_website="https://www.ciklum.com",
        case_title="AI Driven Manufacturing Operations Transformation",
    )
    assert not any(c.qualification_status == "confirmed" for c in clients)
