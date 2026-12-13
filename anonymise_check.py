"""Scan a draft case summary (or folder) for likely employer names / personal identifiers
before it goes into knowledge_files/. Flags for MANUAL review; a clean result is not a guarantee.

Usage: python anonymise_check.py path/to/file_or_folder
Add known real employer names (one per line) to anonymise_blocklist.txt.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLOCKLIST = HERE / "anonymise_blocklist.txt"

PATTERNS = {
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "phone": re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s-]?)?(?:\d[\s-]?){9,11}(?!\d)"),
    "company-suffix": re.compile(r"\b(?:[A-Z][\w&.-]+\s+){1,3}(?:Ltd|Limited|Pvt|Inc|LLP|LLC|Corp|Corporation|GmbH|Technologies|Industries|Consulting|Bank)\b\.?"),
    "honorific + name": re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Prof)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?"),
    "role-at-company": re.compile(r"\b(?:CEO|CFO|COO|CTO|founder|manager|director)\s+(?:of|at)\s+[A-Z]\w+", re.I),
    "url": re.compile(r"https?://\S+|www\.\S+"),
}


def blocklist():
    if not BLOCKLIST.exists():
        return []
    return [l.strip() for l in BLOCKLIST.read_text().splitlines() if l.strip() and not l.startswith("#")]


def scan(text: str):
    hits = []
    for label, pat in PATTERNS.items():
        for m in pat.finditer(text):
            hits.append((label, m.group(0).strip()))
    for name in blocklist():
        for m in re.finditer(re.escape(name), text, re.I):
            hits.append(("blocklisted employer", m.group(0)))
    return hits


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    target = Path(argv[1])
    files = [target] if target.is_file() else sorted(target.rglob("*.md"))
    flagged = 0
    for f in files:
        hits = scan(f.read_text(encoding="utf-8"))
        if hits:
            flagged += 1
            print(f"\n{f}: {len(hits)} item(s) to review manually")
            for label, s in hits:
                print(f"  [{label}] {s}")
    print(f"\n{len(files)} file(s) scanned, {flagged} flagged.")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
