from __future__ import annotations

from app.core.enums import NormalizedRole

# Human-readable titles for Apollo `person_titles` (not internal enum slugs).
ROLE_TO_APOLLO_TITLE: dict[str, str] = {
    NormalizedRole.FOUNDER.value: "Founder",
    NormalizedRole.CO_FOUNDER.value: "Co-Founder",
    NormalizedRole.CEO.value: "Chief Executive Officer",
    NormalizedRole.CTO.value: "Chief Technology Officer",
    NormalizedRole.COO.value: "Chief Operating Officer",
    NormalizedRole.CPO.value: "Chief Product Officer",
    NormalizedRole.HEAD_OF_ENGINEERING.value: "Head of Engineering",
    NormalizedRole.VP_ENGINEERING.value: "VP Engineering",
    NormalizedRole.HEAD_OF_PRODUCT.value: "Head of Product",
    NormalizedRole.VP_PRODUCT.value: "VP Product",
    NormalizedRole.MANAGING_DIRECTOR.value: "Managing Director",
}


def person_titles_for_apollo(roles: list[str]) -> list[str]:
    out: list[str] = []
    for role in roles:
        mapped = ROLE_TO_APOLLO_TITLE.get(role)
        if mapped:
            out.append(mapped)
        elif role and role not in out:
            out.append(role.replace("_", " "))
    return out[:25]


def person_seniorities_for_apollo(roles: list[str]) -> list[str]:
    seniorities: list[str] = []
    if any(r in roles for r in (NormalizedRole.FOUNDER.value, NormalizedRole.CO_FOUNDER.value)):
        seniorities.append("founder")
    if any(r in roles for r in (NormalizedRole.CEO.value, NormalizedRole.CTO.value, NormalizedRole.COO.value, NormalizedRole.CPO.value)):
        seniorities.append("c_suite")
    if any("vp_" in r or "head_" in r for r in roles):
        seniorities.extend(["vp", "head"])
    return list(dict.fromkeys(seniorities))
