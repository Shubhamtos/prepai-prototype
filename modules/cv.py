"""Reads a CV into numbered lines with their section, and removes identifiers before a model sees them.
Nothing is rewritten or filled in: every line is the candidate's own text."""
import datetime as dt
import io
import re
import zipfile
from xml.etree import ElementTree

from modules import guard, privacy

MAX_LINES = 120
SECTIONS = ["Header", "Profile", "Experience", "Projects", "Leadership", "Achievements", "Education", "Skills",
            "Certifications", "Other"]
_HEADINGS = [("Profile", r"profile|summary|objective|about me"),
             ("Experience", r"experience|employment|work history|internships?"),
             ("Projects", r"projects?"),
             ("Leadership", r"leadership|positions? of responsibility|extra[- ]?curricular|volunteer"),
             ("Achievements", r"achievements?|awards?|honou?rs|accomplishments?"),
             ("Education", r"education|academic|qualifications?"),
             ("Skills", r"skills?|competenc|tools|technolog|expertise"),
             ("Certifications", r"certifications?|courses?|licen[cs]es?")]
_BULLET = re.compile(r"^\s*[•▪●◦‣·\-–*]\s*")


def _docx(data: bytes) -> str:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.getinfo("word/document.xml").file_size > 5_000_000:
            raise ValueError("That document is too large.")
        xml = z.read("word/document.xml")
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise ValueError("That document can't be read safely.")
    lines = []
    for paragraph in ElementTree.fromstring(xml).iter(ns + "p"):
        text = "".join((e.text or "") if e.tag == ns + "t" else " " for e in paragraph.iter()
                       if e.tag in (ns + "t", ns + "tab", ns + "br"))
        lines.append(("• " if paragraph.find(f"{ns}pPr/{ns}numPr") is not None else "") + text)
    return "\n".join(lines)


def read_text(name: str, data: bytes) -> str:
    """Text of a PDF or DOCX. Empty for a scanned PDF. ValueError if the file can't be read."""
    try:
        if name.lower().endswith(".docx"):
            return _docx(data)
        from pypdf import PdfReader

        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages[:6]).strip()
        return text if len(text) > 80 else ""
    except ValueError:
        raise
    except Exception:
        raise ValueError("That file couldn't be read. Try another copy, or paste the text.")


def _heading(line: str):
    bare = line.strip().strip(":").strip()
    if not bare or len(bare.split()) > 5 or _BULLET.match(line) or re.search(r"\d", bare):
        return None
    for section, pattern in _HEADINGS:
        if re.search(rf"\b(?:{pattern})", bare, re.I) and (bare.isupper() or bare.istitle() or len(bare.split()) <= 3):
            return section
    return None


def parse(text: str) -> list:
    """[{id, section, text, include}]. Lines before the first heading usually hold name and contacts."""
    rows, section = [], "Header"
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            continue
        heading = _heading(line)
        if heading:
            section = heading
            continue
        wrapped = (rows and rows[-1]["section"] == section and line[0].islower() and not _BULLET.match(line)
                   and not rows[-1]["text"].endswith((".", ";", ":")))
        if wrapped:
            rows[-1]["text"] += " " + line
        else:
            rows.append({"section": section, "text": _BULLET.sub("", line)})
    if all(r["section"] == "Header" for r in rows):  # no headings found: keep everything
        for r in rows:
            r["section"] = "Other"
    return [{"id": f"L{n}", "include": r["section"] != "Header", **r} for n, r in enumerate(rows[:MAX_LINES], 1)]


def anonymise(rows: list, keep_names: bool) -> dict:
    """{line id: text the model will see}. Each employer or college keeps its own letter, so the career
    path still makes sense."""
    texts = {r["id"]: guard.strip_instructions(r["text"]).strip() for r in rows if r.get("include") and r["text"]}
    if not keep_names:
        names = set()
        for text in texts.values():
            names.update(n for n, _ in privacy.entities(text, ("ORG",)))
            names.update(m.group(0) for m in privacy._COMPANY_SUFFIX.finditer(text))
            names.update(w for w in privacy._words(privacy.DENYLIST) + privacy.blocklist()
                         if re.search(rf"\b{re.escape(w)}\b", text, re.I))
        names = [n for n in names if len(n) > 2 and not all(w.lower() in privacy.ALLOW for w in n.split())]
        order = sorted(names, key=lambda n: min(i for i, t in enumerate(texts.values()) if n.lower() in t.lower()))
        letters = {n: f"[Org {chr(65 + i % 26)}{i // 26 or ''}]" for i, n in enumerate(order)}
        for name in sorted(letters, key=len, reverse=True):
            for key in texts:
                texts[key] = privacy._replace_word(texts[key], name, letters[name])[0]
    for key, text in texts.items():
        for kind, pattern in privacy._PATTERNS.items():
            text = pattern.sub(f"[{kind}]", text)
        texts[key] = privacy._NAME_CUE.sub(
            lambda m: m.group(1) + "[person]" if m.group(2).lower() not in privacy.ALLOW else m.group(0), text)
    return {k: v for k, v in texts.items() if v}


_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_DATE = rf"(?:(?:{'|'.join(_MONTHS)})[a-z]*\.?\s*)?'?(?:19|20)?\d{{2}}"
_RANGE = re.compile(rf"\b((?:(?:{'|'.join(_MONTHS)})[a-z]*\.?\s*'?(?:(?:19|20))?\d{{2}})|(?:19|20)\d{{2}})"
                    rf"\s*(?:-|–|—|\bto\b)\s*({_DATE}|present|current|till date)", re.I)


def _month(text: str, end: bool) -> int:
    low = text.lower()
    if low in ("present", "current", "till date"):
        today = dt.date.today()
        return today.year * 12 + today.month - 1
    year = int(re.search(r"(\d{2}|\d{4})$", low).group(1))
    year += 2000 if year < 100 else 0
    month = next((i for i, m in enumerate(_MONTHS) if low.startswith(m)), 11 if end else 0)
    return year * 12 + month


def gaps(rows: list) -> list:
    """[(months, line id after the gap)] between dated study or work entries, six months or more."""
    spans = []
    for r in rows:
        if r.get("include") and r["section"] in ("Experience", "Education", "Other"):
            for a, b in _RANGE.findall(r["text"]):
                start, stop = _month(a, False), _month(b, True)
                if stop >= start:
                    spans.append((start, stop, r["id"]))
    spans.sort()
    found, reach = [], None
    for start, stop, line in spans:
        if reach is not None and start - reach - 1 >= 6:
            found.append((start - reach - 1, line))
        reach = max(reach or stop, stop)
    return found
