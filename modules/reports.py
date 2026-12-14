"""Rules-based reporting from the stored log: no model involved."""
import csv
import datetime as dt
import io

from modules import common, store


def read_log() -> list:
    return store.events()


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


def learning_deltas(records: list) -> list:
    """Assurance of learning: rubric points open at the first and last turn of each ended session.
    This is the coach's view of what is unresolved, not a score."""
    reflections = {r["session_id"]: r for r in records if r["event"] == "reflection"}
    rows = []
    for r in records:
        if r["event"] != "session_end" or "open_before" not in r:
            continue
        before, after = set(r["open_before"]), set(r["open_after"])
        reflection = reflections.get(r["session_id"], {})
        rows.append({"student": r["student_id"], "date": r["date"], "case": r["case_name"], "turns": r["turns"],
                     "open_before": " ".join(sorted(before)), "open_after": " ".join(sorted(after)),
                     "closed": len(before - after), "newly_open": len(after - before),
                     "confidence_1_5": reflection.get("confidence", ""), "will_change": reflection.get("change", "")})
    return rows


def to_csv(rows: list) -> str:
    if not rows:
        return ""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    # A leading =, +, - or @ would run as a formula in a spreadsheet.
    writer.writerows({k: f"'{v}" if isinstance(v, str) and v[:1] in "=+-@" else v for k, v in r.items()} for r in rows)
    return out.getvalue()


def session_record(session, module_label: str) -> str:
    """Process evidence for the AI-use declaration. Holds no transcript and no write-up."""
    used = [name for key, name in (("model_answer", "a model answer"), ("grade", "a practice grade"))
            if key in session.assists]
    statement = (f"PrepAI gave {' and '.join(used)} in this session. Declare this when you submit."
                 if used else "PrepAI asked questions and gave feedback. It did not write or grade any work.")
    if getattr(session, "structured", None):
        statement = ("PrepAI asked interview questions, scored the answers and rearranged the student's own words "
                     "into an answer structure. It added no facts.")
    return "\n".join([
        "PrepAI session record (for your AI-use declaration)",
        f"Date: {common.today()}",
        f"Module: {module_label}",
        f"Case or prompt: {session.case_name}",
        f"Session id: {session.session_id}",
        f"Turns: {session.turn}",
        statement,
    ]) + "\n"
