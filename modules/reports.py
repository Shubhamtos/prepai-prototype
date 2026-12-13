"""Rules-based reporting from the session log (report 4.4b, 5.1a): counts only, no model, no free text."""
import csv
import datetime as dt
import io
import json

from modules import common


def read_log() -> list:
    if not common.LOG_PATH.exists():
        return []
    rows = []
    for line in common.LOG_PATH.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def usage_summary(records: list) -> list:
    """One row per ISO week and module: sessions started and student turns."""
    agg = {}
    for r in records:
        if "turn_number" not in r:
            continue
        year, week, _ = dt.date.fromisoformat(r["date"]).isocalendar()
        row = agg.setdefault((f"{year}-W{week:02d}", r["module"]), {"sessions": set(), "turns": 0})
        row["sessions"].add(r["session_id"])
        row["turns"] += 1
    return [{"week": w, "module": m, "sessions": len(v["sessions"]), "turns": v["turns"]}
            for (w, m), v in sorted(agg.items())]


def to_csv(rows: list) -> str:
    if not rows:
        return ""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def session_record(session, module_label: str) -> str:
    """Process evidence for the AI-use declaration (report 5.1a). Holds no transcript and no write-up."""
    used = [name for key, name in (("model_answer", "a model answer"), ("grade", "a practice grade"))
            if key in session.assists]
    statement = (f"PrepAI gave {' and '.join(used)} in this session. Declare this when you submit."
                 if used else "PrepAI asked questions and gave feedback. It did not write or grade any work.")
    return "\n".join([
        "PrepAI session record (for your AI-use declaration)",
        f"Date: {common.today()}",
        f"Module: {module_label}",
        f"Case or prompt: {session.case_name}",
        f"Session id: {session.session_id}",
        f"Turns: {session.turn}",
        statement,
    ]) + "\n"
