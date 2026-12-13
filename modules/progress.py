"""Strengths and weak points over time. No login: history lives in the browser session and in a signed
file the student downloads and brings back. An edited file fails the signature and is rejected."""
import hashlib
import hmac
import json

import jsonschema

from modules import common, report, settings, store

MAX_BYTES = 1_000_000
_STRINGS = {"type": "array", "items": {"type": "string", "maxLength": 120}, "maxItems": 40}
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["version", "student_id", "sessions", "signature"],
    "properties": {
        "version": {"const": 1},
        "student_id": {"type": "string", "pattern": "^[0-9a-f]{12}$"},
        "signature": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "sessions": {"type": "array", "maxItems": 2000, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["session_id", "date", "module", "strong", "weak"],
            "properties": {"session_id": {"type": "string", "maxLength": 40},
                           "date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
                           "module": {"type": "string", "maxLength": 60}, "strong": _STRINGS, "weak": _STRINGS,
                           "speaking": {"type": "object", "additionalProperties": False, "properties": {
                               k: {"type": "number"} for k in ("answers", "cv_defence", "overall", "structure", "relevance", "clarity", "fluency", "confidence")}},
                           "assessment": {"type": "object", "additionalProperties": False, "properties": {
                               "rubric_id": {"type": "string", "maxLength": 40}, "version": {"type": "integer"},
                               "final": {"type": ["number", "null"]}, "coverage": {"type": "number"},
                               "difficulty": {"type": "integer"}, "mode": {"type": "string", "maxLength": 20},
                               "dims": {"type": "object", "maxProperties": 40,
                                        "additionalProperties": {"type": "number"}}}}}}},
    },
}


def _key() -> bytes:
    return (settings.secret("PROGRESS_HMAC_KEY") or store.server_key("progress_hmac")).encode()


def _sign(body: dict) -> str:
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hmac.new(_key(), canonical.encode(), hashlib.sha256).hexdigest()


def student_id(pilot_code: str) -> str:
    """A stable pseudonym from a faculty-issued code; the code itself is never stored."""
    return hmac.new(_key(), ("student:" + pilot_code.strip().lower()).encode(), hashlib.sha256).hexdigest()[:12]


def entry(session, module_label: str, strong: list, weak: list) -> dict:
    name = lambda codes: [f"{c} {session.rubric[c]}" if len(c) <= 3 else session.rubric[c] for c in codes]
    row = {"session_id": session.session_id, "date": common.today(), "module": module_label,
           "strong": name(strong), "weak": name(weak)}
    if getattr(session, "assessment", None):
        row["assessment"] = session.assessment
    spoken = getattr(session, "speaking", [])
    if spoken:
        row["speaking"] = {"answers": len(spoken)}
        for measure in ("structure", "relevance", "clarity", "fluency"):
            values = [s[measure] for s in spoken if measure in s]
            if values:
                row["speaking"][measure] = round(sum(values) / len(values), 1)
        overall = report.build(spoken, 0)["overall"]
        if overall is not None and any("relevance" in s for s in spoken):
            row["speaking"]["overall"] = overall
    if getattr(session, "defence", None) is not None:
        row.setdefault("speaking", {"answers": len(spoken)})["cv_defence"] = session.defence
    return row


def upsert(history: list, row: dict) -> list:
    if any(r["session_id"] == row["session_id"] for r in history):
        return [row if r["session_id"] == row["session_id"] else r for r in history]
    return history + [row]


def export(history: list, sid: str) -> str:
    body = {"version": 1, "student_id": sid, "sessions": history}
    return json.dumps(dict(body, signature=_sign(body)), indent=1, ensure_ascii=False)


def load(uploaded: bytes) -> tuple:
    """(student_id, sessions) from a downloaded file. ValueError if malformed, too big or edited."""
    if len(uploaded) > MAX_BYTES:
        raise ValueError("That file is larger than 1 MB.")
    try:
        data = json.loads(uploaded.decode("utf-8"))
        jsonschema.validate(data, SCHEMA)
    except (UnicodeDecodeError, json.JSONDecodeError, jsonschema.ValidationError, RecursionError):
        raise ValueError("That is not a PrepAI progress file.")
    signature = data.pop("signature")
    if not hmac.compare_digest(signature, _sign(data)):
        raise ValueError("That file has been changed since PrepAI created it, or comes from another server.")
    return data["student_id"], data["sessions"]


def merge(history: list, more: list) -> list:
    seen = {r["session_id"] for r in history}
    return sorted(history + [r for r in more if r["session_id"] not in seen], key=lambda r: r["date"])


def summary_table(history: list) -> list:
    """One row per rubric point, weakest first, with the direction of travel."""
    agg = {}
    for r in history:  # oldest first
        for status in ("strong", "weak"):
            for point in r[status]:
                agg.setdefault((r["module"], point), []).append(status)
    trends = {("weak", "strong"): "improving", ("strong", "weak"): "slipping",
              ("weak", "weak"): "still weak", ("strong", "strong"): "holding"}
    rows = [{"module": m, "rubric point": p, "times strong": s.count("strong"), "times weak": s.count("weak"),
             "trend": trends[(s[0], s[-1])] if len(s) > 1 else "first session"} for (m, p), s in agg.items()]
    return sorted(rows, key=lambda x: (-x["times weak"], x["times strong"], x["module"], x["rubric point"]))
