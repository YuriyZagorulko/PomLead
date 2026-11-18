from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.core.domain import normalize_domain

CUSTOMER_NAME_BLOCKLIST = frozenset(
    {
        "commerce",
        "testimonial",
        "other industries",
        "clients",
        "case study",
        "portfolio",
        "services",
        "careers",
        "global",
        "pakistan",
        "overview",
        "instagram.com",
        "youtube.com",
        "linkedin.com",
        "status",
        "resources",
    }
)


def _is_noise_customer_name(name: str) -> bool:
    low = name.lower().strip()
    if len(low) < 2 or low in CUSTOMER_NAME_BLOCKLIST:
        return True
    if "submenu" in low or low.startswith("s "):
        return True
    if len(name) > 120:
        return True
    return False

CLIENT_LABEL = re.compile(
    r"\b(?:client|customer|our client|partner company)\s*:\s*"
    r"([A-Z][A-Za-z0-9&][A-Za-z0-9&\s.'-]{0,50})",
    re.I,
)
TITLE_FOR_CLIENT = re.compile(
    r"\bfor\s+(?!a\s+)([A-Za-z0-9&][A-Za-z0-9&\s.'-]{0,45}?)"
    r"(?:'s|\s*[,|:]|$|\s+to\s|\s+with\s|\s+—|\s+-|\s+\d)",
    re.I,
)
H1_FOR_CLIENT = re.compile(
    r"\bfor\s+([A-Za-z0-9&][A-Za-z0-9&.\s'-]{1,35})\s*$",
    re.I,
)
H1_LEADING_CLIENT = re.compile(
    r"^(?:How\s+)?([A-Z][A-Za-z0-9&][A-Za-z0-9&.'-]{0,35}?)\s+"
    r"(?:Expanded|Scaled|Built|Partnered|Transformed|Grew|Modernized|Delivered)\b",
    re.I,
)
GENERIC_CLIENT_PHRASES = frozenset(
    {
        "electric vehicles",
        "mobile",
        "smart sorting conveyor",
        "global",
        "local delivery",
        "q-commerce giant",
        "healthcare",
        "claims and profitability",
        "nda",
        "iso-standard",
    }
)
TECH_AND_PARTNER_NOISE = frozenset(
    {
        "aws lambda",
        "amazon connect",
        "azure entra id",
        "microsoft teams",
        "power bi",
        "snowflake",
        "graphql",
        "sql",
        "boost ai",
        "arduino",
        "qualcomm",
        "edge impulse",
        "nordic semiconductor",
        "microsoft azure partner",
        "microsoft solutions partner",
        "aws certified partner",
        "edge ai foundation",
    }
)
PHONE_LIKE = re.compile(r"^\+?\d[\d\s().-]{6,}$")
PROJECT_SLUG_WORDS = frozenset(
    {
        "ai",
        "aws",
        "gcp",
        "data",
        "healthcare",
        "engineering",
        "platform",
        "modernization",
        "transformation",
        "innovation",
        "mobile",
        "security",
        "global",
        "tech",
        "operations",
        "manufacturing",
        "enabled",
        "driven",
        "building",
        "scaling",
        "development",
        "digital",
        "cloud",
        "product",
        "software",
        "services",
        "solutions",
        "fortune",
        "ticketing",
        "reminders",
        "conversion",
        "infrastructure",
        "contact",
        "center",
        "partners",
        "modernizing",
    }
)


@dataclass
class ClientCandidate:
    """Extracted entity with qualification metadata."""

    name: str
    website: str | None = None
    normalized_domain: str | None = None
    evidence_type: str = "unknown"
    evidence_text: str = ""
    confidence: str = "low"
    relationship_confirmed: bool = False
    qualification_status: str = "rejected"  # confirmed | needs_review | rejected
    entity_kind: str = "client_company"  # client_company | project_name | testimonial | unknown


def extract_qualified_clients(
    *,
    page_url: str,
    html: str,
    agency_name: str,
    agency_website: str | None,
    case_title: str | None,
) -> list[ClientCandidate]:
    soup = BeautifulSoup(html, "lxml")
    agency_domain = normalize_domain(agency_website or page_url)
    index_page = _is_portfolio_index_url(page_url)
    content_root = _main_content_root(soup)
    candidates: list[ClientCandidate] = []
    seen: set[str] = set()
    title_text = (case_title or "").replace("\u2019", "'").replace("\u2018", "'")

    def add(c: ClientCandidate) -> None:
        key = (c.name.lower().strip(), c.normalized_domain or "")
        if key in seen:
            return
        if _is_noise_customer_name(c.name):
            c.qualification_status = "rejected"
            c.entity_kind = "unknown"
        elif not _is_company_like_name(c.name):
            c.qualification_status = "needs_review"
            c.relationship_confirmed = False
            c.confidence = "low"
        if c.name.lower() == (agency_name or "").lower()[:512].lower():
            c.qualification_status = "rejected"
        seen.add(key)
        candidates.append(c)

    if title_text:
        for m in TITLE_FOR_CLIENT.finditer(title_text):
            name = m.group(1).strip(" .,-")
            if len(name) >= 2 and _is_company_like_name(name) and not _looks_like_project_title(name):
                add(
                    ClientCandidate(
                        name=name,
                        evidence_type="case_study_title",
                        evidence_text=title_text[:300],
                        confidence="high",
                        relationship_confirmed=True,
                        qualification_status="confirmed",
                        entity_kind="client_company",
                    )
                )
                break
        else:
            m = H1_FOR_CLIENT.search(title_text.strip())
            if m:
                name = m.group(1).strip(" .,-")
                if _is_company_like_name(name) and not _looks_like_project_title(name):
                    add(
                        ClientCandidate(
                            name=name,
                            evidence_type="case_study_title",
                            evidence_text=title_text[:300],
                            confidence="high",
                            relationship_confirmed=True,
                            qualification_status="confirmed",
                            entity_kind="client_company",
                        )
                    )

    if title_text and not any(c.qualification_status == "confirmed" for c in candidates):
        m = H1_LEADING_CLIENT.search(title_text.strip())
        if m:
            name = m.group(1).strip(" .,-")
            if _is_company_like_name(name) and not _looks_like_project_title(name):
                add(
                    ClientCandidate(
                        name=name,
                        evidence_type="case_study_title",
                        evidence_text=title_text[:300],
                        confidence="high",
                        relationship_confirmed=True,
                        qualification_status="confirmed",
                        entity_kind="client_company",
                    )
                )

    for el in content_root.find_all(["p", "li", "strong", "span", "h2", "h3", "figcaption"]):
        text = el.get_text(" ", strip=True)
        if not text or len(text) > 250:
            continue
        m = CLIENT_LABEL.search(text)
        if m:
            name = m.group(1).strip(" .,-")
            if len(name) >= 2 and _is_company_like_name(name) and not _looks_like_project_title(name):
                add(
                    ClientCandidate(
                        name=name,
                        evidence_type="labeled_client",
                        evidence_text=text[:400],
                        confidence="high",
                        relationship_confirmed=True,
                        qualification_status="confirmed",
                        entity_kind="client_company",
                    )
                )

    for img in content_root.find_all("img", alt=True):
        alt = (img.get("alt") or "").strip()
        if not alt or len(alt) > 80:
            continue
        if re.search(r"\b(logo|client|customer)\b", alt, re.I):
            name = _name_from_logo_alt(alt)
            if name and len(name) >= 2 and _is_company_like_name(name) and not _looks_like_project_title(name):
                add(
                    ClientCandidate(
                        name=name,
                        evidence_type="client_logo_caption",
                        evidence_text=f'img alt="{alt}"',
                        confidence="medium",
                        relationship_confirmed=True,
                        qualification_status="confirmed",
                        entity_kind="client_company",
                    )
                )

    if not index_page:
        slug_name = _slug_client_if_confirmed_in_body(page_url, soup)
        if slug_name:
            add(slug_name)

    return [c for c in candidates if c.qualification_status == "confirmed"]


def _is_portfolio_index_url(page_url: str) -> bool:
    path = urlparse(page_url).path.rstrip("/").lower()
    if not path:
        return True
    tail = path.split("/")[-1]
    if tail in ("case-studies", "case-study", "portfolio", "clients", "our-work", "work", "testimonials"):
        return True
    if tail in ("featured_projects", "featured-projects") and path.count("/") <= 2:
        return True
    if "/our-clients/" in path:
        return True
    return False


def _main_content_root(soup: BeautifulSoup):
    root = soup.find("main") or soup.find("article") or soup.body or soup
    for tag in root.find_all(["footer", "nav", "header"]):
        tag.decompose()
    return root


def _name_from_logo_alt(alt: str) -> str:
    raw = alt.strip()
    name = re.split(r"\s+logo\b", raw, maxsplit=1, flags=re.I)[0].strip(" :-")
    name = re.sub(r"\b(client|customer)\b", "", name, flags=re.I).strip(" :-")
    name = re.sub(r"(?i)[-_\s]+(black|white)$", "", name).strip()
    if "--" in name or PHONE_LIKE.match(name):
        return ""
    name = re.sub(r"\s+(overview|on a wall\.?)$", "", name, flags=re.I).strip()
    if name.lower().startswith("nda") or name.lower() in TECH_AND_PARTNER_NOISE:
        return ""
    if re.search(r"logo", name, re.I):
        return ""
    return name[:512]


def _is_company_like_name(name: str) -> bool:
    cleaned = name.strip()
    if not cleaned or len(cleaned) < 2:
        return False
    if cleaned.isdigit() or re.fullmatch(r"\d+", cleaned):
        return False
    if re.match(r"^a\s+[A-Z]", cleaned):
        return False
    low = cleaned.lower()
    if low in GENERIC_CLIENT_PHRASES or low in TECH_AND_PARTNER_NOISE:
        return False
    if low.endswith(" partner") or " solutions partner" in low:
        return False
    if "--" in cleaned or cleaned.startswith(("+", "ISO")):
        return False
    words = cleaned.split()
    if len(words) > 4:
        return False
    if len(words) >= 2 and sum(1 for w in words if w[:1].isupper() or w.isupper()) < max(1, len(words) - 1):
        return False
    return True


def _slug_client_if_confirmed_in_body(page_url: str, soup: BeautifulSoup) -> ClientCandidate | None:
    m = re.search(r"/case-stud(?:y|ies)/([^/?#]+)", page_url, re.I)
    if not m:
        return None
    slug = m.group(1).lower()
    if slug.count("-") >= 4 or slug in ("case-studies", "portfolio", "clients"):
        return None
    name_guess = slug.replace("-", " ")
    body = soup.get_text(" ", strip=True).lower()
    if name_guess.replace(" ", "") not in body.replace(" ", "") and slug not in body:
        compact = slug.replace("-", "")
        if compact not in body.replace(" ", "").replace("-", ""):
            return None
    name = slug.replace("-", " ").title()
    if _looks_like_project_title(name) or _is_noise_customer_name(name):
        return None
    return ClientCandidate(
        name=name,
        evidence_type="url_slug_body_match",
        evidence_text=f"Slug {slug} appears in case study body",
        confidence="medium",
        relationship_confirmed=True,
        qualification_status="confirmed",
        entity_kind="client_company",
    )


def _looks_like_project_title(name: str) -> bool:
    words = re.findall(r"[a-zA-Z0-9]+", name.lower())
    if len(words) >= 6:
        return True
    project_hits = sum(1 for w in words if w in PROJECT_SLUG_WORDS)
    if len(words) >= 3 and project_hits >= 2:
        return True
    if name.lower().startswith(("modernizing ", "building ", "scaling ", "ai ", "fortune ")):
        return True
    return False
