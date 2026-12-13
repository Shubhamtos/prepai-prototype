"""Redacts likely identifiers from student text BEFORE it reaches the model (report 4.2, 4.4a).
Pattern-based: it cannot catch every name, so the UI says so."""
import re

from anonymise_check import PATTERNS, blocklist

# Narrower than the file-scan patterns, so case figures and phrases like "Management Consulting" survive.
_REDACT = {
    "email": PATTERNS["email"],
    "url": PATTERNS["url"],
    "phone": re.compile(r"(?<!\d)(?<!\d[,.])(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)(?![,.]\d)"),
    "company": re.compile(r"\b(?:[A-Z][\w&.-]+\s+){1,3}(?:Ltd|Limited|Pvt|Inc|LLP|LLC|Corp|Corporation|GmbH|Technologies)\b\.?"),
    "person": PATTERNS["honorific + name"],
}


def redact(text: str):
    """Returns (clean_text, sorted list of the kinds of item removed)."""
    found = set()
    for name in blocklist():
        text, n = re.subn(rf"(?<!\w){re.escape(name)}(?!\w)", "[employer]", text, flags=re.I)
        if n:
            found.add("employer")
    for kind, pattern in _REDACT.items():
        text, n = pattern.subn(f"[{kind}]", text)
        if n:
            found.add(kind)
    return text, sorted(found)
