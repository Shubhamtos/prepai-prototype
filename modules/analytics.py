"""Placement intelligence arithmetic. Pure functions, no model and no storage: the same observations and settings
always give the same numbers.

An observation is one skill in one assessment attempt: the mean of the 1-5 scores that attempt gave the skill, so
five questions on one skill are still one observation. A skill never assessed is absent, never zero."""
import datetime as dt
from statistics import mean

SEGMENTS = ["Strong preparation profile", "Near ready", "Developing", "Requires intensive support",
            "Insufficient assessment evidence"]
INTERVENTIONS = {"AQ": "Quantitative aptitude training", "CO": "Communication and presentation sessions",
                 "PS": "Problem-solving workshop", "FK": "Functional domain boot camp",
                 "BA": "Business acumen clinic", "LB": "Leadership and behavioural interview preparation",
                 "IC": "Resume defence and interview workshop", "CC": "Case interview workshop"}
PRACTICE = {"AQ": ("Quantitative practice in the Case Interview Simulator", "Case Interview Simulator"),
            "CO": ("Recorded mock interview, practice mode", "Mock Interviewer"),
            "PS": ("Structured case exercises", "Case Interview Simulator"),
            "FK": ("Role interview for your target track", "Mock Interviewer"),
            "BA": ("Case with a profit or risk decision", "Case Interview Simulator"),
            "LB": ("Behavioural mock interview", "Mock Interviewer"),
            "IC": ("Resume Griller session", "Resume Griller"),
            "CC": ("Three case simulations", "Case Interview Simulator")}


def _avg(values, places=2):
    values = [v for v in values if v is not None]
    return round(mean(values), places) if values else None


def index(score):
    return None if score is None else round(score / 5 * 100, 1)


def band(score, cfg):
    if score is None:
        return "Not assessed"
    return next(name for floor, name in cfg["settings"]["bands"] if round(score, 1) >= floor)


def comparable(observations: list) -> list:
    """Only scores given under the newest version of each rubric are compared over time."""
    newest = {}
    for o in observations:
        newest[o["rubric"]] = max(o["version"], newest.get(o["rubric"], 0))
    return [o for o in observations if o["version"] == newest[o["rubric"]]]


def by_student(observations: list) -> dict:
    out = {}
    for o in sorted(observations, key=lambda o: (o["date"], o["attempt"])):
        out.setdefault(o["student"], []).append(o)
    return out


def skill_levels(obs: list, cfg: dict) -> dict:
    """{skill: level} for one student. `obs` must be oldest first."""
    same = {id(o) for o in comparable(obs)}
    grouped = {}
    for o in obs:
        grouped.setdefault(o["skill"], []).append(o)
    out = {}
    for skill, rows in grouped.items():
        like = [r for r in rows if id(r) in same] or rows[-1:]
        recent = like[-cfg["settings"]["recent_attempts"]:]
        out[skill] = {"score": _avg([r["score"] for r in recent]), "baseline": like[0]["score"],
                      "previous": like[-2]["score"] if len(like) > 1 else None, "latest": like[-1]["score"],
                      "change": round(like[-1]["score"] - like[0]["score"], 2) if len(like) > 1 else None,
                      "attempts": len(rows), "not_comparable": len(rows) - len([r for r in rows if id(r) in same]),
                      "history": [(r["date"], r["score"]) for r in rows], "rows": rows}
    return out


def categories(levels: dict, cfg: dict) -> dict:
    """{category: mean of its assessed skills, or None}."""
    return {c: _avg([v["score"] for s, v in levels.items() if cfg["skills"][s]["category"] == c])
            for c in cfg["categories"]}


def track_profile(levels: dict, track: str, cfg: dict) -> dict:
    weights = cfg["tracks"][track]["weights"]
    have = {s: w for s, w in weights.items() if s in levels and w}
    covered = sum(have.values())
    value = round(sum(levels[s]["score"] / 5 * w for s, w in have.items()) / covered * 100, 1) if covered else None
    threshold = cfg["settings"]["threshold"]
    return {"index": value, "coverage": round(100 * covered / sum(weights.values())), "assessed": list(have),
            "missing": [s for s in weights if s not in levels],
            "strong": sorted((s for s in have if levels[s]["score"] >= 4), key=lambda s: -levels[s]["score"]),
            "gaps": sorted((s for s in have if levels[s]["score"] < threshold), key=lambda s: levels[s]["score"])}


def segment(obs: list, track: str, cfg: dict) -> str:
    """Against the student's target track, with coverage and critical gaps, never an overall average alone."""
    st = cfg["settings"]
    levels = skill_levels(obs, cfg)
    p = track_profile(levels, track, cfg)
    if len({o["attempt"] for o in obs}) < st["min_attempts"] or p["coverage"] < st["min_coverage"]:
        return SEGMENTS[4]
    critical = [s for s in p["gaps"] if levels[s]["score"] < st["critical"]]
    if p["index"] >= st["strong_index"] and not p["gaps"]:
        return SEGMENTS[0]
    if p["index"] >= st["near_index"] and not critical and len(p["gaps"]) <= 2:
        return SEGMENTS[1]
    return SEGMENTS[2] if p["index"] >= st["developing_index"] else SEGMENTS[3]


def trend(levels: dict, cfg: dict) -> tuple:
    """(label, mean change in score) over the skills assessed at least twice on comparable rubrics."""
    delta = _avg([v["change"] for v in levels.values()])
    if delta is None:
        return "Not enough attempts", None
    limit = cfg["settings"]["change"]
    return ("Improving" if delta >= limit else "Declining" if delta <= -limit else "No measurable change"), delta


def summary(student: dict, obs: list, cfg: dict) -> dict:
    """One row of the student directory."""
    levels = skill_levels(obs, cfg)
    cats = categories(levels, cfg)
    scored = sorted(levels.items(), key=lambda kv: kv[1]["score"])
    label, delta = trend(levels, cfg)
    track = (student.get("tracks") or ["general_management"])[0]
    weak = [s for s, v in scored if v["score"] < cfg["settings"]["threshold"]]
    return {"id": student["id"], "name": student["name"], "roll_no": student.get("roll_no", ""),
            "batch": student.get("batch", ""), "specialisation": student.get("specialisation", ""),
            "work_experience_years": student.get("work_experience_years", ""),
            "tracks": student.get("tracks", []), "track": track,
            "assessments": len({o["attempt"] for o in obs}),
            "index": index(_avg(list(cats.values()))), "categories": cats,
            "coverage": sum(v is not None for v in cats.values()), "skills_assessed": len(levels),
            "developing": len(weak), "strongest": scored[-1][0] if scored else None,
            "gap": weak[0] if weak else None, "progress": label, "change": delta,
            "segment": segment(obs, track, cfg), "last": max((o["date"] for o in obs), default=None),
            "levels": levels}


def batch(rows: list, cfg: dict, today: str) -> dict:
    total = len(rows)
    since = (dt.date.fromisoformat(today) - dt.timedelta(days=cfg["settings"]["active_days"])).isoformat()
    assessed = [r for r in rows if r["assessments"]]
    scores = [v["score"] for r in rows for v in r["levels"].values()]
    return {"students": total, "active": sum((r["last"] or "") >= since for r in rows), "assessed": len(assessed),
            "completion": round(100 * sum(r["assessments"] >= cfg["settings"]["target_assessments"] for r in rows) / total)
            if total else 0,
            "assessments": sum(r["assessments"] for r in rows), "score": _avg(scores),
            "improving": sum(r["progress"] == "Improving" for r in rows),
            "support": sum(r["segment"] == SEGMENTS[3] for r in rows),
            "categories": {c: _avg([r["categories"][c] for r in rows]) for c in cfg["categories"]},
            "category_students": {c: sum(r["categories"][c] is not None for r in rows) for c in cfg["categories"]}}


def skill_gaps(rows: list, cfg: dict) -> list:
    """Every skill in the dictionary, largest number of students below the threshold first."""
    threshold = cfg["settings"]["threshold"]
    out = []
    for skill, spec in cfg["skills"].items():
        have = [r for r in rows if skill in r["levels"]]
        below = [r for r in have if r["levels"][skill]["score"] < threshold]
        changes = [r["levels"][skill]["change"] for r in have]
        out.append({"skill": skill, "name": spec["name"], "category": spec["category"], "assessed": len(have),
                    "below": len(below), "below_pct": round(100 * len(below) / len(have)) if have else None,
                    "average": _avg([r["levels"][skill]["score"] for r in have]),
                    "coverage": round(100 * len(have) / len(rows)) if rows else 0, "change": _avg(changes),
                    "students": [r["id"] for r in below],
                    "intervention": INTERVENTIONS[spec["category"]]})
    return sorted(out, key=lambda g: (-g["below"], g["average"] or 9, g["name"]))


def interventions(gaps: list, rows: list) -> list:
    """Grouped by intervention, so each student is counted once however many of its skills they miss."""
    out = []
    for category, title in INTERVENTIONS.items():
        mine = [g for g in gaps if g["category"] == category and g["below"]]
        students = {s for g in mine for s in g["students"]}
        if students:
            out.append({"intervention": title, "students": len(students),
                        "share of batch %": round(100 * len(students) / len(rows)),
                        "main skills": ", ".join(g["name"] for g in mine[:3])})
    return sorted(out, key=lambda x: -x["students"])


def actions(rows: list, gaps: list, cfg: dict) -> list:
    """Sentences for the action centre, each built from a count in the data."""
    out = []
    for g in [g for g in gaps if g["below"]][:3]:
        out.append(f"{g['below']} of {g['assessed']} assessed students are below {cfg['settings']['threshold']}/5 in "
                   f"{g['name'].lower()}. Plan: {g['intervention'].lower()}.")
    never = sum(not r["assessments"] for r in rows)
    if never:
        out.append(f"{never} students have no shared assessment. Follow up on participation before judging ability.")
    thin = [c for c, name in cfg["categories"].items()
            if rows and sum(r["categories"][c] is not None for r in rows) / len(rows) < 0.25]
    if thin:
        out.append("Coverage is under 25% for: " + ", ".join(cfg["categories"][c].lower() for c in thin) + ".")
    better = sorted((g for g in gaps if (g["change"] or 0) >= cfg["settings"]["change"] and g["assessed"] >= 5),
                    key=lambda g: -g["change"])[:2]
    for g in better:
        out.append(f"{g['name']} has improved by {g['change']:+.2f} points on average since students' first attempts.")
    falling = sum(r["progress"] == "Declining" for r in rows)
    if falling:
        out.append(f"{falling} students are declining against their own baseline. Review them individually.")
    return out


def insights(row: dict, cfg: dict) -> list:
    """Observations about one student. Nothing is said without attempts behind it."""
    out = []
    threshold, change = cfg["settings"]["threshold"], cfg["settings"]["change"]

    def add(title, skill, text, n, action):
        rows = row["levels"][skill]["rows"]
        evidence = [e for r in rows for e in r.get("evidence", [])][-2:] or [
            f"{r['date']} {r['module']}: {r['score']}/5" for r in rows[-3:]]
        out.append({"title": title, "description": text, "evidence": evidence, "observations": n,
                    "confidence": "high" if n >= 3 else "medium" if n == 2 else "low", "action": action})

    for skill, v in sorted(row["levels"].items(), key=lambda kv: kv[1]["score"]):
        name, category = cfg["skills"][skill]["name"], cfg["skills"][skill]["category"]
        low = sum(s < threshold for _, s in v["history"])
        if low >= 2:
            add("Repeated weakness", skill, f"{name} was below {threshold}/5 in {low} attempts.", v["attempts"],
                PRACTICE[category][0])
        elif v["change"] is not None and v["change"] <= -change:
            add("Declining", skill, f"{name} fell from {v['baseline']} to {v['latest']}.", v["attempts"],
                PRACTICE[category][0])
        elif v["change"] is not None and v["change"] >= change:
            add("Improving", skill, f"{name} rose from {v['baseline']} to {v['latest']}.", v["attempts"],
                "Keep practising; check it holds at a harder level")
        elif v["attempts"] == 1 and v["score"] < threshold:
            add("Needs validation", skill, f"{name} was low in one attempt only.", 1,
                "Assess again in " + PRACTICE[category][1])
    return out


def roadmap(row: dict, cfg: dict) -> list:
    """Priority from the observed score; skills of the target track come first at equal priority."""
    st, weights = cfg["settings"], cfg["tracks"][row["track"]]["weights"]
    gaps = [(s, v["score"]) for s, v in row["levels"].items() if v["score"] < st["threshold"] + 0.5]
    gaps.sort(key=lambda x: (x[1] >= st["threshold"], x[0] not in weights, x[1]))
    return [{"priority": "High" if score < st["threshold"] else "Medium", "skill": cfg["skills"][s]["name"],
             "current score": score, "recommended activity": PRACTICE[cfg["skills"][s]["category"]][0]}
            for s, score in gaps[:6]]


def segment_movement(rows: list, grouped: dict, cfg: dict, cutoff: str) -> list:
    """Students whose segment on `cutoff` differs from today's."""
    out = []
    for r in rows:
        then = segment([o for o in grouped.get(r["id"], []) if o["date"] <= cutoff], r["track"], cfg)
        if then != r["segment"]:
            up = SEGMENTS.index(r["segment"]) < SEGMENTS.index(then)
            direction = ("Newly assessed" if then == SEGMENTS[4] else
                         "Evidence no longer sufficient" if r["segment"] == SEGMENTS[4] else
                         "Stronger" if up else "Weaker")
            out.append({"id": r["id"], "name": r["name"], "then": then, "now": r["segment"], "movement": direction})
    return out


def monthly(observations: list, cfg: dict) -> list:
    """Cohort trend: mean skill score per month and category, with how many students it rests on."""
    cells = {}
    for o in comparable(observations):
        cells.setdefault((o["date"][:7], cfg["skills"][o["skill"]]["category"]), []).append(o)
    return [{"month": m, "category": cfg["categories"][c], "score": _avg([o["score"] for o in rows]),
             "students": len({o["student"] for o in rows})} for (m, c), rows in sorted(cells.items())]


def activity(observations: list) -> dict:
    """Practice behaviour: by module, week, difficulty, and which skills each module covers."""
    attempts = {}
    for o in observations:
        a = attempts.setdefault((o["student"], o["attempt"]), {**o, "skills": set()})
        a["skills"].add(o["skill"])
    modules, weeks, levels = {}, {}, {}
    for (student, _), a in attempts.items():
        m = modules.setdefault(a["module"], {"attempts": 0, "students": set(), "skills": set()})
        m["attempts"] += 1
        m["students"].add(student)
        m["skills"] |= a["skills"]
        day = dt.date.fromisoformat(a["date"])
        week = (day - dt.timedelta(days=day.weekday())).isoformat()
        weeks[week] = weeks.get(week, 0) + 1
        level = a.get("difficulty")
        name = "Not recorded" if not level else "Beginner" if level <= 2 else "Intermediate" if level == 3 else "Advanced"
        levels[name] = levels.get(name, 0) + 1
    students = {s for s, _ in attempts}
    return {"modules": [{"module": k, "assessments": v["attempts"], "students": len(v["students"]),
                         "attempts per student": round(v["attempts"] / len(v["students"]), 1),
                         "skills covered": len(v["skills"])}
                        for k, v in sorted(modules.items(), key=lambda kv: -kv[1]["attempts"])],
            "weeks": [{"week": w, "assessments": n} for w, n in sorted(weeks.items())],
            "difficulty": [{"difficulty": d, "assessments": n} for d, n in levels.items()],
            "per_student": round(len(attempts) / len(students), 1) if students else 0}
