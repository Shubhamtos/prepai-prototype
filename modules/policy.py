"""Faculty policy per case, stored server-side. Anything unset or unknown means coaching_only."""
import datetime as dt
import hmac
import uuid
import zoneinfo

from modules import settings, store

MODES = ("coaching_only", "practice_grade", "model_answer")
# Cumulative: model_answer also allows practice grades.
ALLOWED = {"coaching_only": set(), "practice_grade": {"grade"}, "model_answer": {"grade", "model_answer"}}


class NotAllowed(PermissionError):
    pass


def timezone():
    return zoneinfo.ZoneInfo(settings.secret("PREPAI_TZ", "Asia/Kolkata"))


def now() -> dt.datetime:
    return dt.datetime.now(timezone()).replace(tzinfo=None)


def set_mode(case_name: str, mode: str) -> None:
    if mode not in MODES:
        raise ValueError(mode)
    store.query("DELETE FROM policy WHERE case_name = ?", (case_name,))
    store.query("INSERT INTO policy VALUES (?,?)", (case_name, mode))


def configured_mode(case_name: str) -> str:
    rows = store.query("SELECT mode FROM policy WHERE case_name = ?", (case_name,))
    return rows[0][0] if rows and rows[0][0] in MODES else "coaching_only"


def add_blackout(case_name: str, start: dt.datetime, end: dt.datetime) -> None:
    """case_name '*' covers every case."""
    if end <= start:
        raise ValueError("The window must end after it starts.")
    store.query("INSERT INTO blackout VALUES (?,?,?,?)",
                (uuid.uuid4().hex[:8], case_name, start.isoformat(), end.isoformat()))


def blackouts() -> list:
    rows = store.query("SELECT id, case_name, starts, ends FROM blackout ORDER BY starts")
    return [{"id": i, "case": c, "start": s, "end": e} for i, c, s, e in rows]


def remove_blackout(window_id: str) -> None:
    store.query("DELETE FROM blackout WHERE id = ?", (window_id,))


def effective_mode(case_name: str, at: dt.datetime = None) -> str:
    at = at or now()
    for w in blackouts():
        if w["case"] in ("*", case_name) and dt.datetime.fromisoformat(w["start"]) <= at < dt.datetime.fromisoformat(w["end"]):
            return "coaching_only"
    return configured_mode(case_name)


def require(case_name: str, action: str) -> None:
    """Checked at the moment of the request, not only when the button was drawn."""
    if action not in ALLOWED[effective_mode(case_name)]:
        raise NotAllowed(f"{action} is not allowed for this case now")


def password_ok(attempt: str) -> bool:
    real = settings.secret("FACULTY_PASSWORD")
    return bool(real) and hmac.compare_digest(attempt.encode(), real.encode())
