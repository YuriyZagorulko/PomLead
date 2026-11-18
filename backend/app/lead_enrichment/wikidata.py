from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "PomLead/1.0 (lead enrichment; Wikidata API)"

P856_WEBSITE = "P856"
EXECUTIVE_PROPERTIES: tuple[tuple[str, str], ...] = (
    ("P169", "ceo"),
    ("P1789", "coo"),
    ("P488", "chairperson"),
)


def _api(params: dict) -> dict:
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({**params, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
    return {}


def search_entity(company_name: str) -> dict | None:
    data = _api({"action": "wbsearchentities", "search": company_name, "language": "en", "limit": 5})
    tokens = {w.lower() for w in company_name.split() if len(w) > 2}
    best = None
    best_score = 0
    for item in data.get("search", []):
        label = (item.get("label") or "").lower()
        score = sum(1 for t in tokens if t in label)
        if label == company_name.lower():
            score += 5
        if score > best_score:
            best_score = score
            best = item
    if best and best_score >= 1:
        return best
    return None


def _entity_labels(entity_ids: list[str]) -> dict[str, str]:
    if not entity_ids:
        return {}
    data = _api(
        {
            "action": "wbgetentities",
            "ids": "|".join(entity_ids[:50]),
            "props": "labels",
            "languages": "en",
        }
    )
    out: dict[str, str] = {}
    for eid, ent in (data.get("entities") or {}).items():
        labels = ent.get("labels") or {}
        if "en" in labels:
            out[eid] = labels["en"]["value"]
    return out


def wikidata_company_profile(company_name: str) -> dict | None:
    hit = search_entity(company_name)
    if not hit:
        return None
    eid = hit["id"]
    data = _api({"action": "wbgetentities", "ids": eid, "props": "claims"})
    ent = (data.get("entities") or {}).get(eid) or {}
    claims = ent.get("claims") or {}

    website = None
    p856 = claims.get(P856_WEBSITE) or []
    if p856:
        val = p856[0].get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(val, str):
            website = val

    people: list[dict] = []
    person_ids: list[str] = []
    for prop, role in EXECUTIVE_PROPERTIES:
        for claim in claims.get(prop, [])[:2]:
            val = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
            if isinstance(val, dict) and val.get("entity-type") == "item":
                pid = val.get("id")
                if pid:
                    person_ids.append(pid)
                    people.append({"wikidata_id": pid, "normalized_role": role, "property": prop})

    labels = _entity_labels(person_ids)
    for p in people:
        p["name"] = labels.get(p["wikidata_id"], "")
        p["source_url"] = f"https://www.wikidata.org/wiki/{eid}"
        p["evidence_type"] = "wikidata_executive"

    return {
        "wikidata_id": eid,
        "label": hit.get("label"),
        "website": website,
        "source_url": f"https://www.wikidata.org/wiki/{eid}",
        "people": [p for p in people if p.get("name")],
    }
