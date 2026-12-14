"""Placement data: the roster, consent, the one ingestion path from every module's assessments, flags, settings,
access log, retention, and a clearly fictional batch for demonstrations. Uses the same database as the app."""
import copy
import csv
import datetime as dt
import io
import json
import random
import secrets
from functools import lru_cache

from modules import common, progress, rubrics, store

ROSTER_COLUMNS = ["code", "name", "roll_no", "batch", "specialisation", "tracks", "work_experience_years",
                  "academics", "expertise", "achievements", "goals"]
PROFILE_TEXT = ["academics", "expertise", "achievements", "goals"]


@lru_cache
def _defaults() -> dict:
    return json.loads((common.ROOT / "rubrics" / "skills.json").read_text(encoding="utf-8"))


# ---- settings ---------------------------------------------------------------
def config() -> dict:
    cfg = copy.deepcopy(_defaults())
    rows = store.query("SELECT version, data FROM placement_config ORDER BY version DESC LIMIT 1")
    if rows:
        saved = json.loads(rows[0][1])
        cfg["version"] = rows[0][0]
        cfg["settings"].update(saved.get("settings", {}))
        for key, track in saved.get("tracks", {}).items():
            cfg["tracks"][key]["weights"] = track["weights"]
    return cfg


def save_config(cfg: dict, note: str = "") -> int:
    for track in cfg["tracks"].values():
        if sum(track["weights"].values()) != 100 or any(w < 0 for w in track["weights"].values()):
            raise ValueError(f"{track['name']}: weights must be 0 or more and total 100.")
    st = cfg["settings"]
    if not 1 <= st["critical"] <= st["threshold"] <= 5:
        raise ValueError("The critical level must not be above the proficiency threshold.")
    if not st["developing_index"] <= st["near_index"] <= st["strong_index"]:
        raise ValueError("Segment cut-offs must rise from Developing to Near ready to Strong.")
    number = max(config()["version"], 1) + 1
    store.query("INSERT INTO placement_config VALUES (?,?,?,?)", (number, common.today(), note, json.dumps(
        {"settings": st, "tracks": {k: {"weights": v["weights"]} for k, v in cfg["tracks"].items()}})))
    return number


# ---- roster and consent -----------------------------------------------------
def import_roster(data: bytes) -> list:
    """Adds or updates students. A blank code is generated and returned once, for the office to hand out."""
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    if not reader.fieldnames or not {"name"} <= set(reader.fieldnames):
        raise ValueError("The file needs at least a 'name' column. Columns: " + ", ".join(ROSTER_COLUMNS))
    issued, tracks = [], set(config()["tracks"])
    for n, row in enumerate(reader, 2):
        name = (row.get("name") or "").strip()
        chosen = [t.strip() for t in (row.get("tracks") or "").split(";") if t.strip()]
        if not name or set(chosen) - tracks:
            raise ValueError(f"Line {n}: needs a name, and tracks from {', '.join(sorted(tracks))} split by ';'.")
        code = (row.get("code") or "").strip() or secrets.token_hex(5)
        sid = progress.student_id(code)
        record = {"name": name[:80], **{k: (row.get(k) or "").strip()[:60] for k in
                                        ("roll_no", "batch", "specialisation", "work_experience_years")},
                  **{k: (row.get(k) or "").strip()[:300] for k in PROFILE_TEXT},
                  "tracks": chosen}
        store.query("DELETE FROM students WHERE student_id = ?", (sid,))
        store.query("INSERT INTO students VALUES (?,?)", (sid, json.dumps(record, ensure_ascii=False)))
        if not (row.get("code") or "").strip():
            issued.append({"name": name, "roll_no": record["roll_no"], "code": code})
    return issued


def students() -> list:
    return [dict(json.loads(data), id=sid) for sid, data in store.query("SELECT student_id, data FROM students")]


def student(sid: str):
    return next((s for s in students() if s["id"] == sid), None)


def set_goals(sid: str, goals: str) -> None:
    person = student(sid)
    if person:
        person.pop("id")
        store.query("UPDATE students SET data = ? WHERE student_id = ?",
                    (json.dumps({**person, "goals": goals[:300]}, ensure_ascii=False), sid))


def consented() -> set:
    return {r[0] for r in store.query("SELECT student_id FROM consents WHERE active = 1")}


def set_consent(sid: str, on: bool) -> None:
    store.query("DELETE FROM consents WHERE student_id = ?", (sid,))
    store.query("INSERT INTO consents VALUES (?,?,?)", (sid, common.today(), int(on)))


def delete_student(sid: str) -> None:
    """Removes the roster entry, consent, scores and flags. Anonymous event counts keep only the pseudonym."""
    for table in ("students", "consents", "assessments", "flags", "plan_done"):
        store.query(f"DELETE FROM {table} WHERE student_id = ?", (sid,))
    store.query("DELETE FROM ai_reports WHERE subject = ?", (sid,))


def purge_older_than(days: int) -> int:
    limit = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    count = store.query("SELECT COUNT(*) FROM assessments WHERE date < ?", (limit,))[0][0]
    store.query("DELETE FROM assessments WHERE date < ?", (limit,))
    return count


# ---- ingestion --------------------------------------------------------------
MODULE_NAMES = {"resume": "Resume Griller"}


def observations_from(attempt: dict, cfg: dict) -> list:
    """The one ingestion path. attempt = {student, attempt, date, module, rubric, version, difficulty,
    questions: [{dims: {dimension: {score, confidence, strength, improvement_area, evidence}}}]}.
    A future assessment type only has to produce this shape and map its dimensions in skills.json.
    Optional: mode ("practice"/"realistic") on the attempt and follow_up (True/False) on each question."""
    found = {}
    asked = {}
    split = {}
    for number, q in enumerate(attempt["questions"]):
        for dim, d in q["dims"].items():
            if d.get("score") is None:
                continue  # not assessed is absent, never zero
            for skill in cfg["sources"].get(dim, []):
                found.setdefault(skill, []).append(d)
                asked.setdefault(skill, set()).add(number)
                if q.get("follow_up") is not None:
                    split.setdefault((skill, bool(q["follow_up"])), []).append(d["score"])
    base = {k: attempt[k] for k in ("student", "attempt", "date", "module", "rubric", "version", "difficulty")}
    order = ["low", "medium", "high"]
    avg = lambda v: round(sum(v) / len(v), 2) if v else None
    return [{**base, "skill": skill, "mode": attempt.get("mode"), "first": avg(split.get((skill, False))),
             "followed": avg(split.get((skill, True))), "score": round(sum(d["score"] for d in ds) / len(ds), 2), "questions": len(asked[skill]),
             "confidence": order[min(order.index(d.get("confidence", "medium")) for d in ds)],
             "strength": next((d["strength"] for d in ds if d.get("strength")), ""),
             "improve": next((d["improvement_area"] for d in ds if d.get("improvement_area")), ""),
             "evidence": [e for d in ds for e in d.get("evidence", [])][:2]} for skill, ds in found.items()]


def _stored_attempts() -> list:
    out = {}
    for date, sid, session, rubric, version, data in store.query(
            "SELECT date, student_id, session_id, rubric_id, version, data FROM assessments WHERE kind = 'question' "
            "ORDER BY date"):
        record = json.loads(data)
        a = out.setdefault((sid, session, rubric), {
            "student": sid, "attempt": session, "date": date, "rubric": rubric, "version": version, "questions": [],
            "module": record.get("module") or MODULE_NAMES.get(rubric, "Mock Interviewer"),
            "difficulty": record.get("difficulty")})
        a["mode"] = record.get("mode") or a.get("mode")
        a["questions"].append({"dims": record["dimensions"], "follow_up": record.get("follow_up")})
    return list(out.values())


def excluded() -> set:
    """(student, attempt, skill) a reviewer has set aside after a dispute."""
    return {tuple(r) for r in store.query("SELECT student_id, session_id, skill_id FROM flags WHERE status = 'excluded'")}


def live_observations(cfg: dict, only: set) -> list:
    skip = excluded()
    return [o for a in _stored_attempts() if a["student"] in only for o in observations_from(a, cfg)
            if (o["student"], o["attempt"], o["skill"]) not in skip]


def record_case_grade(student_id: str, session_id: str, case_name: str, scores: dict) -> None:
    """A faculty-enabled practice grade on a case (1-5 per rubric point) joins the same store."""
    store.query("DELETE FROM assessments WHERE session_id = ? AND rubric_id = ?", (session_id, "case"))
    dims = {f"case.{code}": {"score": score, "confidence": "medium"} for code, score in scores.items()}
    store.query("INSERT INTO assessments VALUES (?,?,?,?,?,?,?)",
                (common.today(), student_id, session_id, "case", 1, "question",
                 json.dumps({"module": "Case Coach", "dimensions": dims}, ensure_ascii=False)))


# ---- flags and access log ---------------------------------------------------
def raise_flag(sid: str, attempt: str, skill: str, note: str) -> None:
    store.query("INSERT INTO flags VALUES (?,?,?,?,?,?,?)",
                (secrets.token_hex(6), sid, attempt, skill, note[:300], "open", common.today()))


def flags(sid: str = None) -> list:
    rows = store.query("SELECT id, student_id, session_id, skill_id, note, status, date FROM flags")
    keys = ("id", "student", "attempt", "skill", "note", "status", "date")
    return [dict(zip(keys, r)) for r in rows if sid is None or r[1] == sid]


def resolve_flag(flag_id: str, status: str) -> None:
    store.query("UPDATE flags SET status = ? WHERE id = ?", (status, flag_id))


def log_access(role: str, action: str, sid: str = "") -> None:
    store.query("INSERT INTO access_log VALUES (?,?,?,?)",
                (dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), role, action, sid))


def access_log(limit: int = 200) -> list:
    rows = store.query("SELECT ts, role, action, student_id FROM access_log ORDER BY ts DESC LIMIT ?", (limit,))
    return [dict(zip(("time", "role", "action", "student"), r)) for r in rows]


# ---- AI reports, practice plan and interventions ------------------------------
def save_report(subject: str, kind: str, data_hash: str, model: str, data: dict) -> str:
    """Every generation is kept, so an old report still shows the rubric and model versions it used."""
    rid = secrets.token_hex(6)
    store.query("INSERT INTO ai_reports VALUES (?,?,?,?,?,?,?,?)",
                (rid, subject, kind, dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), model, data_hash,
                 "not reviewed", json.dumps(data, ensure_ascii=False)))
    return rid


def reports_for(subject: str, kind: str) -> list:
    """Newest first."""
    rows = store.query("SELECT id, created, model, data_hash, review, data FROM ai_reports WHERE subject = ? AND "
                       "kind = ? ORDER BY created DESC", (subject, kind))
    return [{"id": i, "created": c, "model": m, "data_hash": h, "review": r, **json.loads(d)}
            for i, c, m, h, r, d in rows]


def review_report(report_id: str, status: str) -> None:
    store.query("UPDATE ai_reports SET review = ? WHERE id = ?", (status, report_id))


def done_activities(sid: str) -> dict:
    """{skill: date marked done}."""
    return dict(store.query("SELECT skill_id, date FROM plan_done WHERE student_id = ?", (sid,)))


def mark_done(sid: str, skill: str, done: bool) -> None:
    store.query("DELETE FROM plan_done WHERE student_id = ? AND skill_id = ?", (sid, skill))
    if done:
        store.query("INSERT INTO plan_done VALUES (?,?,?)", (sid, skill, common.today()))


def interventions(source: str) -> list:
    """`source` keeps plans made against the fictional batch apart from live ones."""
    rows = store.query("SELECT id, data FROM interventions WHERE source = ?", (source,))
    return sorted((dict(json.loads(d), id=i) for i, d in rows), key=lambda x: x["date"])


def save_intervention(source: str, data: dict, iid: str = None) -> str:
    iid = iid or secrets.token_hex(6)
    data = {k: v for k, v in data.items() if k != "id"}
    store.query("DELETE FROM interventions WHERE id = ?", (iid,))
    store.query("INSERT INTO interventions VALUES (?,?,?)", (iid, source, json.dumps(data, ensure_ascii=False)))
    return iid


# ---- fictional demonstration batch ------------------------------------------
_FIRST = ("Aarav Diya Kabir Meera Rohan Isha Vivaan Anaya Arjun Sara Neil Tara Dev Riya Yash Nisha Om Kavya "
          "Ishaan Pooja").split()
_LAST = "Sample Demo Fiction Testwala Example".split()
_SPECS = {"Operations": "operations", "Finance": "finance", "Marketing": "marketing",
          "Consulting": "consulting", "General Management": "general_management"}
_PLANS = {"Mock Interviewer": ["behavioural", "consulting", "operations", "general_management", "default"],
          "Resume Griller": ["resume"], "Case Interview Simulator": ["consulting"], "Case Coach": ["case"]}


def sample(cfg: dict, today: dt.date = None, seed: int = 7) -> tuple:
    """(students, observations): 100 invented students. Generated in memory, never written to the database."""
    today, rng = today or dt.date.today(), random.Random(seed)
    dims = {r: list(rubrics._defaults()["rubrics"][r]["weights"]) for r in rubrics.ids()}
    dims["case"] = [f"case.R{n}" for n in range(1, 6)]
    kinds = ["strong"] * 15 + ["uneven"] * 20 + ["rising"] * 15 + ["falling"] * 8 + ["steady"] * 27 \
        + ["sparse"] * 9 + ["none"] * 6
    rng.shuffle(kinds)
    people, observations = [], []
    for n, kind in enumerate(kinds):
        spec = rng.choice(list(_SPECS))
        tracks = [_SPECS[spec]] + ([rng.choice(list(cfg["tracks"]))] if rng.random() < 0.4 else [])
        person = {"id": f"demo{n:03d}", "name": f"{_FIRST[n % 20]} {_LAST[n // 20]} (fictional)",
                  "roll_no": f"DEMO-{n + 1:03d}", "batch": "PGPM sample batch", "specialisation": spec,
                  "tracks": list(dict.fromkeys(tracks)), "work_experience_years": str(rng.randint(2, 7))}
        people.append(person)
        base = {"strong": 4.2, "uneven": 3.2, "rising": 2.4, "falling": 3.7}.get(kind, rng.uniform(2.6, 3.6))
        slope = {"rising": 1.5, "falling": -1.2}.get(kind, rng.uniform(-0.15, 0.4))
        spread = 1.1 if kind == "uneven" else 0.35
        bias = {d: rng.uniform(-spread, spread) for keys in dims.values() for d in keys}
        count = 0 if kind == "none" else 1 if kind == "sparse" else rng.randint(4, 9)
        start = rng.randint(120, 170)
        for i in range(count):
            share = i / max(count - 1, 1)
            day = today - dt.timedelta(days=round(start * (1 - share)) + rng.randint(0, 4))
            module = rng.choices(list(_PLANS), weights=[6, 3, 3, 1])[0]
            own = {"consulting": "consulting", "operations": "operations", "finance": "general_management",
                   "general_management": "general_management", "marketing": "default"}[tracks[0]]
            rubric = own if module == "Mock Interviewer" and rng.random() < 0.65 else rng.choice(_PLANS[module])
            questions = []
            for _ in range(1 if module.startswith("Case") else rng.randint(3, 5)):
                marks = {}
                for d in rng.sample(dims[rubric], max(2, round(len(dims[rubric]) * 0.7))):
                    score = max(1, min(5, round(base + bias[d] + slope * share + rng.gauss(0, 0.35))))
                    marks[d] = {"score": score, "confidence": "medium", "evidence": [],
                                "strength": "Fictional sample comment.", "improvement_area": "Fictional sample comment."}
                questions.append({"dims": marks})
            observations += observations_from(
                {"student": person["id"], "attempt": f"{person['id']}-{i}", "date": day.isoformat(), "module": module,
                 "rubric": rubric, "version": 1, "difficulty": max(1, min(5, round(2 + share * 2))),
                 "questions": questions}, cfg)
    return people, observations
