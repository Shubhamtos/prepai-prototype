"""Layered redaction of student text before it reaches the model:
1) email / URL / phone patterns, 2) employer denylist, 3) name patterns, 4) spaCy NER (PERSON, ORG).
Plus a warning for figures that look like confidential employer data. None of this is exhaustive."""
import functools
import re
from pathlib import Path

from anonymise_check import PATTERNS, blocklist

ROOT = Path(__file__).resolve().parent.parent
DENYLIST = ROOT / "employer_denylist.txt"

_PATTERNS = {
    "email": PATTERNS["email"],
    "url": PATTERNS["url"],
    "phone": re.compile(r"(?<!\d)(?<!\d[,.])(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)(?![,.]\d)"),
}
_COMPANY_SUFFIX = re.compile(
    r"\b(?:[A-Z][\w&.-]+\s+){1,3}(?:Ltd|Limited|Pvt|Inc|LLP|LLC|Corp|Corporation|GmbH|Technologies)\b\.?")
_NAME_CUE = re.compile(
    r"\b((?i:mentor|manager|boss|colleague|supervisor|client|friend|professor|senior|Mr|Mrs|Ms|Dr|Prof)\.?\s+)"
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)")
# Words NER often mistakes for names or organisations.
ALLOW = {w.lower() for w in (
    "Case Story Sample Short Numbers Reflects PDF FreshCart kirana Kirana metro Metro tier dark capex AOV CAC LTV ROI ROE EBITDA EBIT KPI MECE SWOT STAR PESTLE GMV ARPU NPS SKU B2B B2C D2C FMCG IT HR MBA PGPM "
    "SQL Excel Python Tableau PowerPoint PowerBI Agile Scrum Jira AI ML GenAI API UX UI SaaS CRM ERP India Indian "
    "Product Manager Operations Marketing Finance Sales Strategy Consulting Analyst Engineer Lead Intern Rs INR"
).split()} | {"power bi", "product management"}


def _words(path: Path) -> list:
    if not path.exists():
        return []
    return [l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]


@functools.lru_cache(maxsize=1)
def _nlp():
    try:
        import spacy
        return spacy.load("en_core_web_sm", disable=["lemmatizer"])
    except (ImportError, OSError):
        return None


def ner_available() -> bool:
    return _nlp() is not None


def entities(text: str, labels=("PERSON", "ORG")) -> list:
    nlp = _nlp()
    if nlp is None:
        return []
    out = []
    for ent in nlp(text).ents:
        name = re.sub(r"^(?:the|my|our)\s+|['’]s$", "", ent.text.strip(), flags=re.I)
        tokens = name.lower().split()
        if ent.label_ in labels and len(name) > 2 and not any(c.isdigit() or c in "[]\n" for c in name) \
                and name.lower() not in ALLOW and not all(t in ALLOW for t in tokens):
            out.append((name, ent.label_))
    return out


def _replace_word(text: str, word: str, label: str):
    # Short all-caps names (EY, SAP, ITC) match only as written, so ordinary words survive.
    flags = 0 if len(word) <= 3 or word in ("Meta", "Apple", "Titan", "Ola", "Bain") else re.I
    return re.subn(rf"(?<![\w\[]){re.escape(word)}(?!\w)", label, text, flags=flags)


def redact(text: str, ner_labels=("PERSON", "ORG")):
    """Returns (clean_text, sorted kinds removed)."""
    found = set()

    def note(n, kind):
        if n:
            found.add(kind)

    for kind, pattern in _PATTERNS.items():
        text, n = pattern.subn(f"[{kind}]", text)
        note(n, kind)
    for name in sorted(_words(DENYLIST) + blocklist(), key=len, reverse=True):
        text, n = _replace_word(text, name, "[employer]")
        note(n, "employer")
    text, n = _COMPANY_SUFFIX.subn("[employer]", text)
    note(n, "employer")
    text, n = _NAME_CUE.subn(lambda m: m.group(1) + "[person]" if m.group(2).lower() not in ALLOW else m.group(0), text)
    note(text.count("[person]"), "person")
    for name, label in sorted(entities(text, ner_labels), key=lambda x: -len(x[0])):
        tag, kind = ("[person]", "person") if label == "PERSON" else ("[employer]", "employer")
        text, n = _replace_word(text, name, tag)
        note(n, kind)
    return text, sorted(found)


_OWN = re.compile(r"\b(internal(?:ly)?|confidential|proprietary|NDA|unpublished|(?:my|our)\s+(?:company|firm|client|"
                  r"employer|team|organisation|organization|plant|region|brand)|at work|in my (?:last )?(?:job|role))\b", re.I)
_FIGURE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|percent\b|pts?\b|crore|cr\b|lakh|million|mn\b|bn\b)|(?:Rs\.?|INR|₹|\$)\s*\d", re.I)
_METRIC = re.compile(r"\b(revenue|margin|profit|sales|attrition|churn|market share|cost|volume|data|numbers|target)s?\b", re.I)
_QUARTER = re.compile(r"\bQ[1-4]\b(?:\s*(?:-|to|–)\s*Q[1-4])?", re.I)
CONFIDENTIAL_WARNING = ("This looks like confidential employer data. Generalise it (e.g. 'a large FMCG firm, "
                        "margin fell ~7 pts') before sending.")


def looks_confidential(text: str) -> bool:
    if re.search(r"\b(confidential|proprietary|under NDA|internal (?:data|report|numbers|figures|deck))\b", text, re.I):
        return True
    for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
        if _OWN.search(sentence) and (_FIGURE.search(sentence) or _METRIC.search(sentence) and "internal" in sentence.lower()):
            return True
        if _QUARTER.search(sentence) and (_FIGURE.search(sentence) or re.search(r"\b(data|results|numbers)\b", sentence, re.I)):
            return True
    return False


_JD_COMPANY = (
    re.compile(r"(?im)^\s*(?:company|employer|organisation|organization)(?: name)?\s*[:\-–]\s*([^\n,.(|]+)"),
    re.compile(r"(?m)\b(?:About|Join|At)[ \t]+((?:[A-Z][\w&'’-]*)(?:[ \t]+[A-Z][\w&'’-]*){0,3})"),
    re.compile(r"(?m)^\s*((?:[A-Z][\w&'’-]*)(?:[ \t]+[A-Z][\w&'’-]*){0,3})[ \t]+is[ \t]+(?:hiring|looking|seeking)"),
)
_NOT_COMPANY = {"us", "the", "our", "this", "the role", "the company", "you", "the team", "we"}


def redact_jd(text: str):
    """Job descriptions: every company name becomes [Employer]."""
    names = [m.group(1).strip() for p in _JD_COMPANY for m in p.finditer(text)]
    names += [n for n, label in entities(text, ("ORG",))]
    removed = set()
    for name in sorted(set(names), key=len, reverse=True):
        if len(name) > 1 and name.lower() not in _NOT_COMPANY and name.lower() not in ALLOW:
            text, n = _replace_word(text, name, "[Employer]")
            if n:
                removed.add("employer")
    text, kinds = redact(text, ner_labels=("ORG",))  # NER sees bullet words as people in JDs
    return text.replace("[employer]", "[Employer]"), sorted(removed | set(kinds))
