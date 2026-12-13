"""Which rubric points keep coming up as weak. There is no login, so the history lives in the
browser session and in a file the student downloads and brings back."""
import json

from modules import common, llm


def weak_points(session, summary: str) -> list:
    """Rubric points to practise after one session, as 'R2 Assumptions'."""
    feedback = "\n\n".join(session.replies + [summary or ""])
    data = llm.generate_json(
        "From this coaching feedback, list the ids of rubric criteria where the student still needs "
        'practice (not the ones praised). Return JSON {"weak": ["..."]}.\n'
        f"RUBRIC: {json.dumps(session.rubric)}\nFEEDBACK:\n{feedback}"
    )
    if isinstance(data, dict) and isinstance(data.get("weak"), list):
        ids = [i for i in session.rubric if i in data["weak"]]
    else:
        ids = common.rubric_refs(feedback, session.rubric)
    return [f"{i} {session.rubric[i]}" for i in ids]


def entry(session, module_label: str, summary: str) -> dict:
    return {"session_id": session.session_id, "date": common.today(), "module": module_label,
            "weak": weak_points(session, summary)}


def merge(history: list, uploaded: bytes) -> list:
    """Adds the sessions from a downloaded file. Raises ValueError if it is not one."""
    rows = json.loads(uploaded.decode("utf-8"))
    keys = ("session_id", "date", "module")
    if not isinstance(rows, list) or not all(
            isinstance(r, dict) and all(isinstance(r.get(k), str) for k in keys)
            and isinstance(r.get("weak"), list) and all(isinstance(w, str) for w in r["weak"])
            for r in rows):
        raise ValueError("not a PrepAI progress file")
    seen = {r["session_id"] for r in history}
    return history + [r for r in rows if r["session_id"] not in seen]


def summary_table(history: list) -> list:
    """Most frequently weak first."""
    agg = {}
    for r in history:
        for point in r["weak"]:
            row = agg.setdefault((r["module"], point), {"times": 0, "last": ""})
            row["times"] += 1
            row["last"] = max(row["last"], r["date"])
    rows = [{"module": m, "rubric point": p, "sessions weak": v["times"], "last seen": v["last"]}
            for (m, p), v in agg.items()]
    return sorted(rows, key=lambda x: (-x["sessions weak"], x["module"], x["rubric point"]))
