from __future__ import annotations

import json
import json
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.core.domain import normalize_domain
from app.discovery.crawl.fetcher import HttpFetcher
from app.email_enrichment.providers.base import DiscoveredPerson
from app.email_enrichment.roles import normalize_role, role_matches_targets, split_name

TEAM_PATHS = ("/about", "/team", "/leadership", "/management", "/contact", "/company")


def discover_public_contacts(
    company_website: str,
    fetcher: HttpFetcher,
    target_roles: list[str],
) -> list[DiscoveredPerson]:
    domain = normalize_domain(company_website)
    if not domain:
        return []
    base = company_website if company_website.startswith("http") else f"https://{domain}"
    urls = [urljoin(base, p) for p in TEAM_PATHS]
    status, home_html, _ = fetcher.fetch(base)
    if home_html:
        urls.extend(_team_links(base, home_html, limit=5))

    seen_emails: set[str] = set()
    people: list[DiscoveredPerson] = []

    seen_people: set[str] = set()
    for url in dict.fromkeys(urls):
        st, html, err = fetcher.fetch(url)
        if err or not html:
            continue
        soup = BeautifulSoup(html, "lxml")
        people.extend(_people_from_json_ld(url, soup, domain, target_roles, seen_people, seen_emails))
        for block in soup.find_all(["div", "li", "article", "section", "p", "h2", "h3"]):
            text = block.get_text(" ", strip=True)
            if len(text) > 400 or len(text) < 8:
                continue
            title = _guess_title(text)
            norm = normalize_role(title)
            if title and role_matches_targets(norm, target_roles):
                name = _guess_name(text, title)
                fn, ln = split_name(name) if name else (None, None)
                if fn and ln:
                    pk = f"{fn.lower()}:{ln.lower()}"
                    if pk not in seen_people:
                        seen_people.add(pk)
                        people.append(
                            DiscoveredPerson(
                                first_name=fn,
                                last_name=ln,
                                full_name=name,
                                job_title=title,
                                email=None,
                                linkedin_url=_find_linkedin(block),
                                source_url=url,
                                discovery_provider="public_website",
                                discovery_method="public_website",
                                email_status="unknown",
                                verification_status=None,
                                audit={"excerpt": text[:300], "note": "name/title only — email via finder"},
                            )
                        )
            emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)
            if not emails:
                continue
            if not role_matches_targets(norm, target_roles):
                continue
            name = _guess_name(text, title)
            fn, ln = split_name(name) if name else (None, None)
            for em in emails:
                em_l = em.lower()
                if em_l in seen_emails:
                    continue
                if domain and domain not in em_l and not em_l.endswith(f".{domain}"):
                    continue
                seen_emails.add(em_l)
                people.append(
                    DiscoveredPerson(
                        first_name=fn,
                        last_name=ln,
                        full_name=name,
                        job_title=title,
                        email=em_l,
                        linkedin_url=_find_linkedin(block),
                        source_url=url,
                        discovery_provider="public_website",
                        discovery_method="public_website",
                        email_status="public",
                        verification_status=None,
                        audit={"excerpt": text[:300]},
                    )
                )
    return people


def _people_from_json_ld(
    page_url: str,
    soup: BeautifulSoup,
    domain: str | None,
    target_roles: list[str],
    seen_people: set[str],
    seen_emails: set[str],
) -> list[DiscoveredPerson]:
    out: list[DiscoveredPerson] = []
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if isinstance(node, dict) and "@graph" in node:
                nodes.extend(node["@graph"])
        for node in nodes:
            if not isinstance(node, dict):
                continue
            t = node.get("@type") or ""
            types = t if isinstance(t, list) else [t]
            if "Person" not in types:
                continue
            name = node.get("name")
            title = node.get("jobTitle") or node.get("title")
            if not name or not title:
                continue
            norm = normalize_role(str(title))
            if not role_matches_targets(norm, target_roles):
                continue
            fn, ln = split_name(str(name))
            if not fn or not ln:
                continue
            pk = f"{fn.lower()}:{ln.lower()}"
            if pk in seen_people:
                continue
            seen_people.add(pk)
            email = (node.get("email") or "").lower() or None
            if email:
                seen_emails.add(email)
            out.append(
                DiscoveredPerson(
                    first_name=fn,
                    last_name=ln,
                    full_name=str(name),
                    job_title=str(title),
                    email=email,
                    linkedin_url=node.get("sameAs") if isinstance(node.get("sameAs"), str) else None,
                    source_url=page_url,
                    discovery_provider="public_website",
                    discovery_method="json_ld_person",
                    email_status="public" if email else "unknown",
                    audit={"json_ld": True, "team_page": True, "linkedin_on_team_page": bool(node.get("sameAs"))},
                )
            )
    return out


def _team_links(base: str, html: str, limit: int) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    out: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = (a.get_text() or "").lower()
        path = urlparse(urljoin(base, href)).path.lower()
        if any(k in path or k in text for k in ("team", "about", "leadership", "management")):
            out.append(urljoin(base, href))
        if len(out) >= limit:
            break
    return out


def _guess_title(text: str) -> str | None:
    for line in text.split("."):
        norm = normalize_role(line)
        if norm.value != "other":
            return line.strip()[:256]
    return None


def _guess_name(text: str, title: str | None) -> str | None:
    if title and title in text:
        before = text.split(title)[0].strip()
        words = before.split()
        if 2 <= len(words) <= 4:
            return " ".join(words[-3:])
    return None


def _find_linkedin(el) -> str | None:
    for a in el.find_all("a", href=True):
        if "linkedin.com/in/" in a["href"]:
            return a["href"]
    return None
