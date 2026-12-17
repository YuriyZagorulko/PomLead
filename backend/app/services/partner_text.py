"""Hard text rules for partner outreach messages, checked in code after every generation.

- fix_typography: curly quotes, guillemets, the ellipsis character and non-breaking spaces are
  replaced automatically.
- text_violations: what cannot be fixed safely and needs a rewrite: long and medium dashes,
  banned phrases, formal sign-offs, emoji and markdown.
- apply_signature: the sender's name on its own line (emails only).
"""

from __future__ import annotations

import re

DEFAULT_BANNED_PHRASES: list[str] = [
    "I hope this email finds you well",
    "I hope you're doing well",
    "I wanted to reach out",
    "just reaching out",
    "I came across",
    "Looking forward to hearing from you",
    "leverage",
    "seamless",
    "elevate",
    "delve",
    "unlock",
    "empower",
    "streamline",
    "robust",
    "cutting-edge",
    "game-changer",
    "synergy",
    "testament",
    "landscape",
    "passionate",
    "excited to",
    "not just",
]

MAX_BANNED_PHRASES = 200

# The rules as the agents read them (generation prompt and Humanize pass).
TEXT_RULES = """\
Hard text rules (they override any other style advice):
- No long or medium dashes (— or –). Use a period, comma or colon instead. A normal hyphen inside a word (follow-up, white-label) is fine.
- Only straight quotes and apostrophes (" and '). Write an ellipsis as three dots. No emoji, no markdown, no bold, no bullet or numbered lists.
- No formal closing such as "Best regards", "Kind regards", "Warm regards", "Cheers", "Thanks in advance", and do not sign the message: the sender's name is added automatically.
- Never use these words and phrases: {banned}."""

_TYPOGRAPHY = str.maketrans(
    {
        "“": '"', "”": '"', "„": '"', "‟": '"', "«": '"', "»": '"', "″": '"',
        "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
        " ": " ", " ": " ", " ": " ", " ": " ", " ": " ",
        "​": None, "⁠": None, "﻿": None,
    }
)

DASH_RE = re.compile(r"[—–]")
_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF\U0001F900-\U0001F9FF️‍]"
)
_MARKDOWN_RES = (
    re.compile(r"\*\*[^*\n]+\*\*|__[^_\n]+__"),  # bold
    re.compile(r"^\s*(?:[-*•▪◦]|\d+[.)])\s+\S", re.MULTILINE),  # list items
    re.compile(r"^\s*#{1,6}\s", re.MULTILINE),  # headings
    re.compile(r"\[[^\]\n]+\]\([^)\s]+\)"),  # [text](url)
)

# A whole line that is a formal closing ("Best regards," "Cheers!" "Thanks,").
_SIGN_OFF_LINE_RE = re.compile(
    r"^(?:(?:best|kind|warm|warmest|kindest|many|with)\s+(?:regards|wishes|thanks)|best|regards|cheers|thanks|thank you|"
    r"sincerely|yours sincerely|yours truly|yours|all the best|all best|talk soon|take care|respectfully)[\s,.!]*$",
    re.IGNORECASE,
)
_SIGN_OFF_ANYWHERE_RE = re.compile(
    r"\b(?:best|kind|warm|warmest)\s+regards\b|\bthanks?\s+(?:you\s+)?in\s+advance\b|\bthank\s+you\s+in\s+advance\b",
    re.IGNORECASE,
)

SUBJECT_RULE = (
    "2 to 5 plain words, no jargon (never white-label, white label or referral), never our company name, no clickbait"
)
SUBJECT_JARGON = ("white-label", "white label", "whitelabel", "referral", "referrals")

VIOLATION_LABELS = {
    "subject_terms": "Subject uses partnership jargon (white-label, referral) or our company name",
    "dashes": "Contains a long or medium dash (— or –)",
    "sign_off": "Contains a formal closing (Best regards, Cheers, Thanks in advance…)",
    "emoji": "Contains emoji",
    "markdown": "Contains markdown, bold text or a list",
    "first_line": "First line should be one sentence of at most 20 words, a reaction to a detail; no retelling, quotes, \"works because\" or \"stands out because\"",
}
BANNED_PREFIX = "banned_phrase:"


_GREETING_LINE_RE = re.compile(r"^(?:hi|hello|hey|dear|hiya)\s+([^\s,.!:;]+(?:\s+[^\s,.!:;]+)?)\s*[,.!:;-]*\s*$", re.IGNORECASE)
_GREETING_INLINE_RE = re.compile(r"^(?i:hi|hello|hey|dear|hiya)\s+([A-Z][\w'-]*|there)\s*[,.!:;-]*\s+(?=\S)")
_FIRST_LINE_BANNED_RE = re.compile(r"\b(?:works|stands\s+out)\s+because\b", re.IGNORECASE)
_ABBREVIATION_RE = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|St|Jr|Sr|Inc|Ltd|Co|vs|etc|e\.g|i\.e|No)\.", re.IGNORECASE)
_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'])")


def normalize_greeting(body: str) -> str:
    """The same greeting everywhere: "Hi <Name>," ("Hello Ann!" → "Hi Ann,"; "Hi there" → "Hi there,")."""
    if not body:
        return body
    first, sep, rest = body.partition("\n")
    match = _GREETING_LINE_RE.match(first.strip())
    if match:
        return f"Hi {match.group(1)},{sep}{rest}"
    match = _GREETING_INLINE_RE.match(body)  # "Hi Ann - saw your..." in a short LinkedIn message
    if match:
        return f"Hi {match.group(1)}, {body[match.end():]}"
    return body


def first_line(body: str) -> str:
    """The first sentence after the greeting line."""
    lines = [line.strip() for line in (body or "").splitlines() if line.strip()]
    if lines and _GREETING_LINE_RE.match(lines[0]):
        lines = lines[1:]
    if not lines:
        return ""
    text = _ABBREVIATION_RE.sub(lambda m: m.group(0)[:-1] + "\x00", lines[0])  # "Dr. Lime" is not a sentence end
    return _SENTENCE_END_RE.split(text, maxsplit=1)[0].replace("\x00", ".")


def first_line_problems(body: str, max_words: int = 20) -> bool:
    """True when the first sentence is too long, explains why something "works because"/"stands out because",
    or quotes the agency's own text."""
    sentence = first_line(body)
    if not sentence:
        return False
    return (
        len(sentence.split()) > max_words
        or bool(_FIRST_LINE_BANNED_RE.search(sentence))
        or bool(re.search(r'"[^"]{3,}"', sentence))
    )


def subject_problems(subject: str | None, company_name: str | None) -> bool:
    """True when the subject uses partnership jargon or our company name."""
    text = (subject or "").lower()
    if not text:
        return False
    if any(re.search(rf"(?<![\w-]){re.escape(term)}(?![\w-])", text) for term in SUBJECT_JARGON):
        return True
    name = (company_name or "").strip().lower()
    return bool(name) and bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text))


def fix_typography(text: str | None) -> str:
    """Straight quotes and apostrophes, three dots for an ellipsis, ordinary spaces."""
    if not text:
        return text or ""
    return text.translate(_TYPOGRAPHY).replace("…", "...")


def banned_phrases(config: dict) -> list[str]:
    stored = config.get("banned_phrases")
    phrases = DEFAULT_BANNED_PHRASES if stored is None else stored
    return [phrase.strip() for phrase in phrases if isinstance(phrase, str) and phrase.strip()]


def clean_phrases(phrases: list[str]) -> list[str]:
    """Settings form input: trimmed, typography fixed, without duplicates (case ignored)."""
    out, seen = [], set()
    for phrase in phrases:
        value = " ".join(fix_typography(str(phrase)).split())
        if not value or value.lower() in seen:
            continue
        if len(value) > 120:
            raise ValueError(f"Banned phrase is too long (120 characters max): {value[:40]}…")
        seen.add(value.lower())
        out.append(value)
    if len(out) > MAX_BANNED_PHRASES:
        raise ValueError(f"At most {MAX_BANNED_PHRASES} banned phrases")
    return out


def _phrase_re(phrase: str) -> re.Pattern[str]:
    """One word also matches its forms (leverage → leveraging, unlock → unlocks); a phrase matches as written."""
    words = fix_typography(phrase).split()
    if len(words) == 1:
        word = words[0]
        stem = word[:-1] if len(word) > 4 and word.lower()[-1] in "ey" else word  # synergy → synergies
        return re.compile(rf"(?<![\w-]){re.escape(stem)}[\w]*", re.IGNORECASE)
    return re.compile(r"(?<![\w-])" + r"\s+".join(re.escape(word) for word in words) + r"(?![\w-])", re.IGNORECASE)


def find_banned(text: str, phrases: list[str]) -> list[str]:
    plain = fix_typography(text or "")
    return [phrase for phrase in phrases if _phrase_re(phrase).search(plain)]


def text_violations(text: str, phrases: list[str]) -> list[str]:
    """Rule violations as warning codes: dashes, sign_off, emoji, markdown, banned_phrase:<phrase>."""
    text = text or ""
    found: list[str] = []
    if DASH_RE.search(text):
        found.append("dashes")
    if _SIGN_OFF_ANYWHERE_RE.search(text) or any(_SIGN_OFF_LINE_RE.match(line.strip()) for line in text.splitlines() if line.strip()):
        found.append("sign_off")
    if _EMOJI_RE.search(text):
        found.append("emoji")
    if any(pattern.search(text) for pattern in _MARKDOWN_RES):
        found.append("markdown")
    found.extend(BANNED_PREFIX + phrase for phrase in find_banned(text, phrases))
    return found


def is_violation(warning: str) -> bool:
    return warning in VIOLATION_LABELS or warning.startswith(BANNED_PREFIX)


def describe(violations: list[str]) -> str:
    parts = []
    for item in violations:
        if item.startswith(BANNED_PREFIX):
            parts.append(f'the banned phrase "{item[len(BANNED_PREFIX):]}"')
        else:
            parts.append(VIOLATION_LABELS.get(item, item).lower())
    return "; ".join(parts)


def rules_text(config: dict) -> str:
    phrases = banned_phrases(config)
    banned = ", ".join(f'"{phrase}"' for phrase in phrases) if phrases else "(none)"
    return TEXT_RULES.format(banned=banned)


def signature_for(config: dict) -> str:
    """The Signature setting; empty means the sender name from Our offer."""
    signature = (config.get("signature") or "").strip()
    if signature:
        return signature
    return ((config.get("offer") or {}).get("sender_name") or "").strip()


def apply_signature(body: str, signature: str, opt_out_line: str | None) -> str:
    """Put the signature on its own line: before the opt-out line when that ends the email, else at the end."""
    signature = (signature or "").strip()
    if not signature or not body:
        return body
    lines = body.rstrip().split("\n")
    if any(line.strip() == signature for line in lines):
        return body
    opt_out = " ".join((opt_out_line or "").split()).lower()
    last = " ".join(lines[-1].split()).lower()
    if opt_out and last == opt_out:
        head = "\n".join(lines[:-1]).rstrip()
        return f"{head}\n\n{signature}\n\n{lines[-1].strip()}"
    return f"{body.rstrip()}\n\n{signature}"


def word_count(body: str, *, exclude: tuple[str, ...] = ()) -> int:
    """Words of the message text without the opt-out line and the signature."""
    skip = {" ".join(item.split()).lower() for item in exclude if item}
    lines = [line for line in (body or "").splitlines() if " ".join(line.split()).lower() not in skip]
    return len(" ".join(lines).split())
