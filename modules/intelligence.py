"""Student and batch diagnosis. Pure functions over the same observations the dashboards use: no model, no
storage. Every finding carries the attempts it rests on, so it can be traced back to a record.

"Observed" means the scores show it. A "hypothesis" is a possible cause, never stated as fact."""
import datetime as dt
from statistics import mean

from modules import analytics

VERSION = "rules-1"
TRACK_STATUS = ["Strong preparation evidence", "Developing preparation profile", "Significant development required",
                "Insufficient evidence"]
FOCUS = {"AQ": "Work the numbers aloud: inputs, formula, result, sense check.",
         "CO": "Two-minute summaries: problem, analysis, business impact, recommendation.",
         "PS": "Break the problem into parts and state a hypothesis before analysing.",
         "FK": "Apply each concept to a real decision and name the trade-off.",
         "BA": "End every answer with the effect on revenue, cost or risk.",
         "LB": "Say what you decided, who disagreed and what changed.",
         "IC": "For each quantified claim, give the baseline, the method and your own part.",
         "CC": "Lay out the structure first, then synthesise to one recommendation."}
# (title, strong side, weak side, possible cause). A side is a list of skill ids or category prefixes.
PAIRS = [
    ("Knowledge is stronger than articulation", ["FK"], ["CO"],
     "Answers may not be organised before speaking."),
    ("Communication is stronger than quantitative reasoning", ["CO"], ["AQ"],
     "Calculations may get less practice than talking points."),
    ("Communication is stronger than case solving", ["CO"], ["CC", "PS"],
     "Fluency may be covering for a missing problem structure."),
    ("Functional knowledge is stronger than business judgement", ["FK"], ["BA"],
     "Answers may stop at the process and not reach cost, revenue or risk."),
    ("Own contribution is stronger than stakeholder management", ["LB.OWN", "LB.INIT"], ["LB.STAKE", "LB.CONFLICT", "LB.TEAM"],
     "Examples chosen may be mostly individual work."),
    ("Achievements are stronger than the calculations behind them", ["IC.CVDEF", "IC.ACHIEVE"], ["AQ.CALC", "AQ.NUM", "BA.IMPACT"],
     "Baselines and methods behind resume figures may not be prepared."),
    ("Theory is stronger than applied decisions", ["FK"], ["PS.DECIDE", "PS.ALTS", "PS.CRIT"],
     "Concepts may not have been practised on open decisions."),
]


def _avg(values):
    values = [v for v in values if v is not None]
    return round(mean(values), 2) if values else None


def _refs(rows):
    return sorted({o["attempt"] for o in rows})


def insight(subject: str, category: str, title: str, text: str, rows: list, action: str, hypothesis: str = "",
            skills: tuple = ()) -> dict:
    """One finding. `rows` are the observations behind it."""
    refs = _refs(rows)
    dates = sorted(o["date"] for o in rows)
    n = len(refs)
    return {"id": f"{category}:{subject}:{title}", "subject": subject, "category": category, "title": title,
            "description": text, "hypothesis": hypothesis, "refs": refs, "skills": list(skills),
            "scores": [o["score"] for o in rows][-8:], "observations": n,
            "from": dates[0] if dates else None, "to": dates[-1] if dates else None,
            "confidence": "high" if n >= 4 else "medium" if n >= 2 else "low", "action": action,
            "model": VERSION, "review": "not reviewed"}


def _side(levels: dict, keys: list) -> tuple:
    """(mean level, rows) over the skills matching ids or category prefixes, each needing two attempts."""
    mine = [v for s, v in levels.items() if (s in keys or s.split(".")[0] in keys) and v["attempts"] >= 2]
    return _avg([v["score"] for v in mine]), [o for v in mine for o in v["rows"]]


def _names(cfg, ids):
    return ", ".join(cfg["skills"][s]["name"] for s in ids)


def strengths(row: dict, cfg: dict) -> list:
    out = []
    for skill, v in sorted(row["levels"].items(), key=lambda kv: -kv[1]["score"]):
        if v["score"] < 4:
            continue
        modules = sorted({o["module"] for o in v["rows"]})
        tracks = [cfg["tracks"][t]["name"] for t in row["tracks"] if skill in cfg["tracks"][t]["weights"]]
        text = (f"{cfg['skills'][skill]['name']}: {v['score']}/5 over {v['attempts']} attempt(s) in "
                f"{', '.join(modules)}.")
        if len(modules) > 1 and all(o["score"] >= cfg["settings"]["threshold"] for o in v["rows"][-4:]):
            text += " Consistent across formats."
        elif v["attempts"] == 1:
            text += " One observation only: needs confirming."
        if tracks:
            text += " Counts towards " + ", ".join(tracks) + "."
        out.append(insight(row["id"], "strength", cfg["skills"][skill]["name"], text, v["rows"],
                           "Keep it, and test it at a higher difficulty.", skills=(skill,)))
    return out[:6]


def weaknesses(row: dict, cfg: dict) -> list:
    st, out = cfg["settings"], []
    target = {s: w for t in row["tracks"] for s, w in cfg["tracks"][t]["weights"].items()}
    weak = [(s, v) for s, v in row["levels"].items() if v["score"] < st["threshold"]]
    for skill, v in sorted(weak, key=lambda kv: (kv[0] not in target, kv[1]["score"]))[:6]:
        spec = cfg["skills"][skill]
        low = sum(o["score"] < st["threshold"] for o in v["rows"])
        text = f"{spec['name']}: {v['score']}/5. Below {st['threshold']} in {low} of {v['attempts']} attempt(s)."
        if skill in target:
            text += f" It carries {target[skill]}% of a target track."
        comments = list(dict.fromkeys(o["improve"] for o in reversed(v["rows"]) if o.get("improve")))[:2]
        if comments:
            text += " Assessor notes: " + " ".join(comments)
        out.append(insight(row["id"], "weakness", spec["name"], text, v["rows"],
                           analytics.PRACTICE[spec["category"]][0] + ". " + FOCUS[spec["category"]],
                           f"Possibly a gap in: {', '.join(spec['criteria'])}.", (skill,)))
    return out


def patterns(row: dict, obs: list, cfg: dict) -> list:
    """Relationships between skills and conditions that the scores alone don't show. `obs` is this student's."""
    levels, out, sid = row["levels"], [], row["id"]
    threshold = cfg["settings"]["threshold"]
    for title, high_keys, low_keys, cause in PAIRS:
        high, high_rows = _side(levels, high_keys)
        low, low_rows = _side(levels, low_keys)
        if high is None or low is None or high - low < 0.8 or high < threshold + 0.3 or low > threshold + 0.2:
            continue
        out.append(insight(sid, "pattern", title, f"{title}: {high}/5 against {low}/5.", high_rows + low_rows,
                           "Practise the two together: use the strong area as the content for the weak one.", cause,
                           tuple({o["skill"] for o in low_rows})))
    same = analytics.comparable(obs)

    def split(title, a, b, label_a, label_b, cause, action):
        first, second = _avg([v for v, _ in a]), _avg([v for v, _ in b])
        rows = [o for _, o in a] + [o for _, o in b]
        if len(_refs([o for _, o in a])) >= 2 and len(_refs([o for _, o in b])) >= 2 and first - second >= 0.5:
            out.append(insight(sid, "pattern", title, f"{title}: {first}/5 {label_a} against {second}/5 {label_b}.",
                               rows, action, cause))

    both = [o for o in same if o.get("first") is not None and o.get("followed") is not None]
    split("Scores drop on follow-up questions", [(o["first"], o) for o in both], [(o["followed"], o) for o in both],
          "on first answers", "on follow-ups", "Examples may not be prepared beyond the first layer.",
          "Practise defending each example through three follow-up questions.")
    split("Weaker in realistic mode than in practice mode",
          [(o["score"], o) for o in same if o.get("mode") == "practice"],
          [(o["score"], o) for o in same if o.get("mode") == "realistic"], "in practice", "in realistic mode",
          "Feedback between questions may be carrying the practice scores.", "Do full interviews in realistic mode.")
    split("Weaker on harder questions", [(o["score"], o) for o in same if (o.get("difficulty") or 3) <= 2],
          [(o["score"], o) for o in same if (o.get("difficulty") or 3) >= 4], "on easier questions",
          "on harder ones", "Performance may depend on familiar questions.", "Practise unfamiliar cases and topics.")
    try:
        years = float(row.get("work_experience_years") or 0)
    except ValueError:
        years = 0
    impact = levels.get("BA.IMPACT")
    if years >= 3 and impact and impact["attempts"] >= 2 and impact["score"] < threshold:
        out.append(insight(sid, "pattern", "Work experience not yet shown as business impact",
                           f"{years:g} years of work experience, business impact {impact['score']}/5.", impact["rows"],
                           FOCUS["BA"], "Past work may be described as tasks rather than results.", ("BA.IMPACT",)))
    return out


def consistency(row: dict, cfg: dict) -> list:
    """Skills seen in two or more assessment formats. A difference is a reason to practise, nothing more."""
    out = []
    for skill, v in row["levels"].items():
        modules = {}
        for o in v["rows"]:
            modules.setdefault(o["module"], []).append(o["score"])
        if len(modules) < 2:
            continue
        means = {m: _avg(s) for m, s in modules.items()}
        spread = max(means.values()) - min(means.values())
        name = cfg["skills"][skill]["name"]
        detail = ", ".join(f"{m} {s}" for m, s in means.items())
        differs = spread >= 1.0
        out.append(insight(row["id"], "consistency", name,
                           f"{name} {'differs by format' if differs else 'is similar across formats'}: {detail}.",
                           v["rows"], "Practise it in the weaker format, or ask a faculty member to review."
                           if differs else "No action.", skills=(skill,)) | {"differs": differs})
    return sorted(out, key=lambda i: (not i["differs"], i["title"]))[:8]


def improvement(row: dict, cfg: dict) -> dict:
    limit = cfg["settings"]["change"]
    groups = {"improving": [], "declining": [], "stagnant": [], "not_yet_working": []}
    for skill, v in row["levels"].items():
        if v["change"] is None:
            continue
        name = cfg["skills"][skill]["name"]
        key = "improving" if v["change"] >= limit else "declining" if v["change"] <= -limit else "stagnant"
        if key != "improving" and v["attempts"] >= 4 and v["score"] < cfg["settings"]["threshold"]:
            key = "not_yet_working"
        dates = [o["date"] for o in v["rows"]]
        item = insight(row["id"], "trend", name, f"{name}: {v['baseline']} on {dates[0]} to {v['latest']} on "
                       f"{dates[-1]} ({v['change']:+.2f}, {v['attempts']} attempts).", v["rows"],
                       "Keep practising." if key == "improving" else "Change the practice method: " +
                       FOCUS[cfg["skills"][skill]["category"]], skills=(skill,))
        item["persists"] = key == "improving" and len({o["module"] for o in v["rows"]}) > 1
        groups[key].append(item)
    return groups


def track_view(row: dict, obs: list, cfg: dict) -> dict:
    """{track: status, coverage, strongest, gaps, trend, confidence}. No selection probability."""
    st, out = cfg["settings"], {}
    attempts = len(_refs(obs))
    for key, track in cfg["tracks"].items():
        p = analytics.track_profile(row["levels"], key, cfg)
        enough = p["coverage"] >= st["min_coverage"] and attempts >= st["min_attempts"]
        critical = [s for s in p["gaps"] if row["levels"][s]["score"] < st["critical"]]
        status = (TRACK_STATUS[3] if not enough else
                  TRACK_STATUS[0] if p["index"] >= st["near_index"] and not critical else
                  TRACK_STATUS[2] if p["index"] < st["developing_index"] else TRACK_STATUS[1])
        change = _avg([row["levels"][s]["change"] for s in p["assessed"]])
        out[key] = {**p, "name": track["name"], "status": status, "target": key in row["tracks"], "trend": change,
                    "confidence": "low" if not enough else "high" if p["coverage"] >= 70 and attempts >= 4 else "medium"}
    return out


def plan(row: dict, cfg: dict, done: dict = None) -> list:
    """The personal development plan. Built from observed gaps only; `done` is {skill: date marked complete}."""
    st, done = cfg["settings"], done or {}
    target = {s for t in row["tracks"] for s in cfg["tracks"][t]["weights"]}
    items = []
    for skill, v in row["levels"].items():
        score, mine = v["score"], skill in target
        if score >= st["threshold"] + 0.5 and skill not in done:
            continue
        priority = ("Critical" if score < st["critical"] and mine else
                    "High" if score < st["threshold"] and mine or score < st["critical"] else
                    "Medium" if score < st["threshold"] else "Low")
        spec = cfg["skills"][skill]
        activity, module = analytics.PRACTICE[spec["category"]]
        after = [o["score"] for o in v["rows"] if skill in done and o["date"] > done[skill]]
        before = [o["score"] for o in v["rows"] if skill in done and o["date"] <= done[skill]]
        result = ("Not marked done" if skill not in done else "Done; not reassessed yet" if not after else
                  f"Before {_avg(before[-3:])}, after {_avg(after)}" if before else f"After {_avg(after)}")
        items.append({"skill_id": skill, "priority": priority, "skill": spec["name"], "current": score,
                      "target": st["threshold"] if score < st["threshold"] else 4.0,
                      "diagnosis": f"{score}/5 over {v['attempts']} attempt(s)" +
                                   (", part of a target track" if mine else ""),
                      "activity": f"{activity}. {FOCUS[spec['category']]}", "module": module,
                      "frequency": {"Critical": "3 sessions a week", "High": "2 sessions a week",
                                    "Medium": "1 session a week", "Low": "1 session a fortnight"}[priority],
                      "reassessment": f"Score on {spec['name'].lower()} in your next {module} session",
                      "result": result})
    order = ["Critical", "High", "Medium", "Low"]
    return sorted(items, key=lambda i: (order.index(i["priority"]), i["current"]))[:8]


def support(row: dict, obs: list, cfg: dict) -> dict:
    """Transparent rules for who may need help. Participation is kept apart from ability."""
    st = cfg["settings"]
    flags, ability, participation = [], 0, []
    attempts = len(_refs(obs))
    if attempts < st["min_attempts"]:
        participation.append(f"{attempts} assessment(s) shared, fewer than {st['min_attempts']}. This says nothing "
                             "about ability.")
    views = track_view(row, obs, cfg)
    for t in row["tracks"]:
        if attempts >= st["min_attempts"] and views[t]["coverage"] < st["min_coverage"]:
            participation.append(f"{views[t]['name']}: only {views[t]['coverage']}% of the role skills assessed.")
    repeated = [s for s, v in row["levels"].items() if sum(o["score"] < st["threshold"] for o in v["rows"]) >= 3]
    if repeated:
        ability += 1
        flags.append(("Repeated difficulty", f"Below {st['threshold']} at least three times in "
                      f"{_names(cfg, repeated[:4])}.", repeated))
    if row["progress"] == "Declining":
        ability += 2
        flags.append(("Declining", f"Average change {row['change']:+.2f} against own first attempts.",
                      [s for s, v in row["levels"].items() if (v["change"] or 0) < 0]))
    stuck = [s for s, v in row["levels"].items() if v["attempts"] >= 4 and v["score"] < st["threshold"]
             and (v["change"] or 0) < st["change"]]
    if stuck:
        ability += 1
        flags.append(("No gain after practice", f"Four or more attempts without progress in {_names(cfg, stuck[:4])}.",
                      stuck))
    critical = [s for t in row["tracks"] for s in views[t]["gaps"] if row["levels"][s]["score"] < st["critical"]]
    if critical:
        ability += 1
        flags.append(("Gap in a target track", f"Below {st['critical']} in {_names(cfg, list(dict.fromkeys(critical))[:4])}.",
                      critical))
    priority = ("High" if ability >= 2 else "Medium" if ability else "Participation follow-up" if participation
                else "None")
    skills = list(dict.fromkeys(s for f in flags for s in f[2]))
    return {"id": row["id"], "name": row["name"], "priority": priority,
            "why": [f"{t}: {text}" for t, text, _ in flags] + participation,
            "evidence": _refs([o for s in skills for o in row["levels"][s]["rows"]]),
            "assess": "Assess the unassessed role skills before judging." if participation else
                      "Reassess the flagged skills after practice.",
            "support": ("Remind and book an assessment slot." if not flags else
                        "One-to-one review, then " + analytics.PRACTICE[cfg["skills"][skills[0]]["category"]][0].lower()
                        + ".")}


def support_list(rows: list, grouped: dict, cfg: dict) -> list:
    order = ["High", "Medium", "Participation follow-up"]
    found = [support(r, grouped.get(r["id"], []), cfg) for r in rows]
    return sorted((f for f in found if f["priority"] != "None"), key=lambda f: (order.index(f["priority"]), f["name"]))


def diagnose(row: dict, obs: list, cfg: dict, done: dict = None) -> dict:
    """The full profile of one student, in the sections stored and shown."""
    tracks = track_view(row, obs, cfg)
    st = cfg["settings"]
    weak, strong = weaknesses(row, cfg), strengths(row, cfg)
    missing = [name for c, name in cfg["categories"].items() if row["categories"][c] is None]
    ready = [t["name"] for t in tracks.values() if t["target"] and t["status"] != TRACK_STATUS[3]]
    unready = [t["name"] for t in tracks.values() if t["target"] and t["status"] == TRACK_STATUS[3]]
    steps = plan(row, cfg, done)
    conclusion = {
        "Where you stand": f"{row['assessments']} assessments, {row['coverage']} of {len(cfg['categories'])} skill "
                           f"categories assessed. {row['progress']}.",
        "Doing well": ", ".join(i["title"] for i in strong[:3]) or "No skill has reached 4/5 yet.",
        "Holding back": ", ".join(i["title"] for i in weak[:3]) or
                        f"No assessed skill is below {st['threshold']}/5.",
        "Next priority": f"{steps[0]['skill']}: {steps[0]['activity']}" if steps else "Widen assessment coverage.",
        "Tracks with enough evidence": ", ".join(ready) or "none yet",
        "Tracks needing assessment": ", ".join(unready) or "none"}
    return {"summary": conclusion, "strengths": strong, "weaknesses": weak, "patterns": patterns(row, obs, cfg),
            "consistency": consistency(row, cfg), "improvement": improvement(row, cfg), "tracks": tracks,
            "plan": steps, "validate": missing +
            [f"{cfg['skills'][s]['name']} (one observation)" for s, v in row["levels"].items()
             if v["attempts"] == 1 and v["score"] < st["threshold"]][:6]}


def batch_patterns(rows: list, grouped: dict, cfg: dict) -> list:
    """How many students show each individual pattern, out of those assessed at least twice."""
    pool = [r for r in rows if r["assessments"] >= 2]
    found = {}
    for r in pool:
        for p in patterns(r, grouped.get(r["id"], []), cfg):
            found.setdefault(p["title"], []).append((r["id"], p))
    return [{"pattern": title, "students": len(items), "of assessed": len(pool),
             "share %": round(100 * len(items) / len(pool)), "ids": [i for i, _ in items],
             "refs": sorted({a for _, p in items for a in p["refs"]})}
            for title, items in sorted(found.items(), key=lambda kv: -len(kv[1])) if len(items) >= 3]


def priority(below: int, assessed: int) -> str:
    share = below / assessed if assessed else 0
    return "High" if share >= 0.4 and assessed >= 10 else "Medium" if share >= 0.2 else "Low"


RECOMMENDED = {"AQ": ("Quantitative aptitude boot camp", "Numerical questions in interviews and case math"),
               "CO": ("Structured communication sessions", "A recorded two-minute summary, scored on communication"),
               "PS": ("Problem-solving workshop", "A structured case one to two weeks later"),
               "FK": ("Specialisation-wise functional training", "A role interview on the same rubric"),
               "BA": ("Business simulation exercises", "A case with a profit or risk decision"),
               "LB": ("Behavioural interview practice", "A behavioural mock interview"),
               "IC": ("Resume and achievement validation sessions", "A new Resume Griller session"),
               "CC": ("Case-solving workshops", "A case interview simulation")}


def recommendations(gaps: list, rows: list, cfg: dict) -> list:
    """One proposed intervention per skill category with a gap."""
    out = []
    for category, (title, reassess) in RECOMMENDED.items():
        mine = [g for g in gaps if g["category"] == category and g["below"]]
        students = sorted({s for g in mine for s in g["students"]})
        if not students:
            continue
        assessed = sum(r["categories"][category] is not None for r in rows)
        main = ", ".join(g["name"] for g in mine[:3])
        out.append({"category": category, "title": title, "gap": main, "students": students, "affected": len(students),
                    "assessed": assessed, "share": round(100 * len(students) / assessed) if assessed else 0,
                    "coverage": round(100 * assessed / len(rows)) if rows else 0,
                    "priority": priority(len(students), assessed),
                    "outcome": f"Fewer of these students below {cfg['settings']['threshold']}/5 in {main}.",
                    "reassess": reassess})
    order = ["High", "Medium", "Low"]
    return sorted(out, key=lambda r: (order.index(r["priority"]), -r["affected"]))


def effect(plan_: dict, obs: list, cfg: dict) -> dict:
    """Affected students' scores in the category before and after the intervention date, with everyone else in the
    same windows alongside, because a change on its own does not show the session caused it."""
    mine = [o for o in analytics.comparable(obs) if cfg["skills"][o["skill"]]["category"] == plan_["category"]]
    chosen, day = set(plan_["students"]), plan_["date"]

    def change(pool):
        pairs = []
        for sid in pool:
            before = [o["score"] for o in mine if o["student"] == sid and o["date"] < day]
            after = [o["score"] for o in mine if o["student"] == sid and o["date"] > day]
            if before and after:
                pairs.append((mean(before), mean(after)))
        if not pairs:
            return {"students": 0, "before": None, "after": None, "change": None}
        before, after = (round(mean(x), 2) for x in zip(*pairs))
        return {"students": len(pairs), "before": before, "after": after, "change": round(after - before, 2)}

    took = change(chosen & set(plan_.get("attended") or chosen))
    others = change({o["student"] for o in mine} - chosen)
    verdict = ("Not enough students reassessed to say" if took["students"] < 5 else
               "Improved, more than other students" if took["change"] >= cfg["settings"]["change"]
               and (others["change"] is None or took["change"] - others["change"] >= 0.2) else
               "Improved, but so did others: cannot credit the intervention" if took["change"] >= cfg["settings"]["change"]
               else "No measurable improvement yet")
    return {"participants": took, "others": others, "verdict": verdict}


def batch_report(rows: list, obs: list, gaps: list, cfg: dict, today: str) -> list:
    """[(heading, [sentences])] for the selected data and dates."""
    b = analytics.batch(rows, cfg, today)
    scored = sorted(((v, c) for c, v in b["categories"].items() if v is not None), reverse=True)
    name = cfg["categories"].get
    grouped = analytics.by_student(obs)
    dates = sorted(o["date"] for o in obs)
    status = {}
    for r in rows:
        for key, t in track_view(r, grouped.get(r["id"], []), cfg).items():
            if t["target"]:
                status.setdefault(t["name"], []).append(t["status"])
    thin = [n for c, n in cfg["categories"].items() if rows and b["category_students"][c] / len(rows) < 0.5]
    return [
        ("Overall preparation status", [
            f"{b['assessed']} of {b['students']} students have shared assessments"
            + (f", dated {dates[0]} to {dates[-1]}." if dates else "."),
            f"Average skill score {b['score']}/5." if b["score"] is not None else "No scores in this selection."]),
        ("Strongest competencies", [f"{name(c)}: {v}/5 ({b['category_students'][c]} students)." for v, c in scored[:3]]),
        ("Weakest competencies", [f"{name(c)}: {v}/5 ({b['category_students'][c]} students)."
                                  for v, c in scored[::-1][:3]]),
        ("Most common development areas", [f"{g['name']}: {g['below']} of {g['assessed']} assessed below "
                                           f"{cfg['settings']['threshold']}." for g in gaps if g["below"]][:5]),
        ("Role-wise preparation", [f"{track}: " + ", ".join(f"{s.lower()} {v.count(s)}" for s in TRACK_STATUS if s in v)
                                   + "." for track, v in status.items()]),
        ("Participation and coverage", [f"{b['completion']}% have {cfg['settings']['target_assessments']}+ assessments.",
                                        f"{sum(not r['assessments'] for r in rows)} students have none."]),
        ("Improvement", [f"{b['improving']} improving, {sum(r['progress'] == 'Declining' for r in rows)} declining, "
                         "each against their own first attempts."]),
        ("Patterns across students", [f"{p['pattern']}: {p['students']} of {p['of assessed']} students with two or "
                                      "more assessments." for p in batch_patterns(rows, grouped, cfg)[:5]]),
        ("Priority interventions", [f"{x['priority']}: {x['title']} for {x['affected']} students ({x['gap']})."
                                    for x in recommendations(gaps, rows, cfg)[:4]]),
        ("Areas needing more assessment", [", ".join(thin) + ": fewer than half the students assessed." if thin
                                           else "Every category has at least half the students assessed."]),
    ]


def date_range(obs: list) -> str:
    dates = [o["date"] for o in obs]
    return f"{min(dates)} to {max(dates)}" if dates else "no assessments"


def days_ago(today: str, days: int) -> str:
    return (dt.date.fromisoformat(today) - dt.timedelta(days=days)).isoformat()
