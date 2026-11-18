import re
from urllib.parse import urlparse


def normalize_domain(website: str | None) -> str | None:
    if not website or not website.strip():
        return None
    raw = website.strip().lower()
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    try:
        parsed = urlparse(raw)
        host = parsed.netloc or parsed.path.split("/")[0]
        host = host.split(":")[0]
        if host.startswith("www."):
            host = host[4:]
        return host or None
    except Exception:
        return None


def slugify_tag(name: str) -> str:
    s = name.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")[:64]
