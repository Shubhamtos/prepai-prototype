"""Placement Office: Placement Intelligence & Student Skill Analytics, reached at ?office=1."""
import copy
import datetime as dt
import hmac

import streamlit as st

from modules import ai_views, analytics, exports, faculty, policy, records, settings, views

PAGES = ["Batch Overview", "AI Intelligence Centre", "Student Performance", "Skill Gap Analysis", "Role-wise Readiness",
         "Student Segmentation", "Progress & Improvement", "Assessment Analytics", "Reports & Exports",
         "Competency & Rubric Settings"]
SOURCES = ["Fictional sample batch", "Live data (consented students)"]
REPORTS = ["Individual student skill report", "Complete batch skill report", "Specialisation-wise skill report",
           "Career-track readiness report", "Skill gap analysis report", "Student improvement report",
           "Assessment participation report"]


def _login() -> bool:
    if st.session_state.get("office_role"):
        return True
    password = settings.secret("PLACEMENT_PASSWORD")
    if not password and not settings.secret("FACULTY_PASSWORD"):
        st.error("Switched off: set a PLACEMENT_PASSWORD or FACULTY_PASSWORD secret on the server.")
        return False
    if st.session_state.get("office_attempts", 0) >= faculty.MAX_ATTEMPTS:
        st.error("Too many attempts. Reload the page later.")
        return False
    with st.form("office_login"):
        attempt = st.text_input("Placement Office password", type="password")
        if st.form_submit_button("Sign in"):
            role = None
            if password and hmac.compare_digest(attempt.encode(), password.encode()):
                role = "placement"
            elif policy.password_ok(attempt):
                role = "faculty"
            if role:
                st.session_state.office_role = role
                records.log_access(role, "signed in")
                st.rerun()
            st.session_state.office_attempts = st.session_state.get("office_attempts", 0) + 1
            st.error("Wrong password.")
    return False


@st.cache_data(show_spinner=False)
def _sample(day: str, version: int):
    return records.sample(records.config(), dt.date.fromisoformat(day))


def _load(cfg: dict, live: bool) -> tuple:
    if not live:
        return _sample(dt.date.today().isoformat(), cfg["version"])
    people = records.students()
    return people, records.live_observations(cfg, records.consented() & {p["id"] for p in people})


def _filters(people: list, obs: list, cfg: dict) -> dict:
    options = lambda key: sorted({p.get(key) for p in people if p.get(key)})
    with st.expander("Filters"):
        f = {"batch": st.multiselect("Academic batch", options("batch"), key="f_batch"),
             "specialisation": st.multiselect("Specialisation", options("specialisation"), key="f_spec"),
             "track": st.multiselect("Target career track", list(cfg["tracks"]), key="f_track",
                                     format_func=lambda t: cfg["tracks"][t]["name"]),
             "module": st.multiselect("Assessment module", sorted({o["module"] for o in obs}), key="f_module"),
             "category": st.multiselect("Skill category", list(cfg["categories"]), key="f_cat",
                                        format_func=cfg["categories"].get),
             "from": st.date_input("Assessed from", value=None, key="f_from"),
             "to": st.date_input("Assessed to", value=None, key="f_to")}
    return f


def _apply(people: list, obs: list, cfg: dict, f: dict) -> tuple:
    people = [p for p in people if (not f["batch"] or p.get("batch") in f["batch"])
              and (not f["specialisation"] or p.get("specialisation") in f["specialisation"])
              and (not f["track"] or set(p.get("tracks", [])) & set(f["track"]))]
    ids = {p["id"] for p in people}
    obs = [o for o in obs if o["student"] in ids and (not f["module"] or o["module"] in f["module"])
           and (not f["from"] or o["date"] >= f["from"].isoformat()) and (not f["to"] or o["date"] <= f["to"].isoformat())
           and (not f["category"] or cfg["skills"][o["skill"]]["category"] in f["category"])]
    return people, obs


def _go(student_id: str):
    st.session_state.office_go = "Student Performance"
    st.session_state.office_student = student_id
    records.log_access(st.session_state.office_role, "opened profile", student_id)
    st.rerun()


def _picker(rows: list, key: str, shown: list):
    """A table whose rows open the student's profile, with a list as a keyboard-friendly alternative."""
    seen = st.session_state.get("office_picks", 0)
    event = views.table(shown, on_select="rerun", selection_mode="single-row", key=f"{key}{seen}")
    if event and event.selection.rows:
        st.session_state.office_picks = seen + 1
        _go(rows[event.selection.rows[0]]["id"])
    names = {r["id"]: f"{r['name']} {r['roll_no']}" for r in rows}
    chosen = st.selectbox("Open a student's profile", [None, *names], key=f"{key}open{seen}",
                          format_func=lambda i: "Choose a student" if i is None else names[i])
    if chosen:
        st.session_state.office_picks = seen + 1
        _go(chosen)


def _name(cfg, skill):
    return cfg["skills"][skill]["name"] if skill else "–"


def _directory(rows: list, cfg: dict) -> list:
    return [{"Student": r["name"], "ID": r["roll_no"], "Specialisation": r["specialisation"],
             "Assessments": r["assessments"], "Overall skill index": r["index"],
             "Strongest skill": _name(cfg, r["strongest"]), "Priority gap": _name(cfg, r["gap"]),
             "Progress": r["progress"], "Segment": r["segment"]} for r in rows]


def overview(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    b = analytics.batch(rows, cfg, ctx["today"])
    values = [("Total students", b["students"]), (f"Active (last {cfg['settings']['active_days']} days)", b["active"]),
              ("With an assessment", b["assessed"]),
              (f"Completion ({cfg['settings']['target_assessments']}+ assessments)", f"{b['completion']}%"),
              ("Assessments completed", b["assessments"]),
              ("Average skill score", "–" if b["score"] is None else f"{b['score']}/5"),
              ("Improving", b["improving"]), ("Need intensive support", b["support"])]
    for start in (0, 4):
        for col, (label, value) in zip(st.columns(4), values[start:start + 4]):
            col.metric(label, value, border=True)
    st.subheader("Batch performance by skill category")
    views.bars([{"category": name, "average score": b["categories"][c]} for c, name in cfg["categories"].items()],
               "category", "average score")
    st.caption("Students with evidence: " + " · ".join(f"{name} {b['category_students'][c]}"
                                                       for c, name in cfg["categories"].items()))
    st.subheader("Top skill gaps across the batch")
    views.table([{"Skill": g["name"], "% of assessed below threshold": g["below_pct"], "Students": g["below"],
                  "Coverage % of batch": g["coverage"], "Recommended intervention": g["intervention"]}
                 for g in ctx["gaps"] if g["below"]][:8])
    st.subheader("Placement Office action centre")
    for line in analytics.actions(rows, ctx["gaps"], cfg) or ["Not enough assessment data to recommend an action."]:
        st.markdown(f"- {line}")
    st.subheader("Assessment activity by week")
    views.lines(analytics.activity(ctx["obs"])["weeks"], "week", "assessments", domain=None)


def performance(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    chosen = st.session_state.get("office_student")
    row = next((r for r in rows if r["id"] == chosen), None)
    if row:
        return profile(ctx, row)
    a, b, c = st.columns(3)
    search = a.text_input("Search by name or ID", key="dir_search").strip().lower()
    segment = b.selectbox("Segment", ["All", *analytics.SEGMENTS], key="dir_segment")
    order = c.selectbox("Sort by", ["Name", "Skill index", "Assessments", "Improvement"], key="dir_sort")
    shown = [r for r in rows if search in f"{r['name']} {r['roll_no']}".lower() and segment in ("All", r["segment"])]
    key = {"Name": lambda r: r["name"], "Skill index": lambda r: -(r["index"] or -1),
           "Assessments": lambda r: -r["assessments"], "Improvement": lambda r: -(r["change"] if r["change"] is not None else -9)}
    shown.sort(key=key[order])
    st.caption(f"{len(shown)} students. Select a row to open the profile. Filter specialisation and track above.")
    _picker(shown, "dir", _directory(shown, cfg))


def profile(ctx, row):
    cfg = ctx["cfg"]
    if st.button("← Back to all students"):
        st.session_state.office_student = None
        st.rerun()
    person = next(p for p in ctx["people"] if p["id"] == row["id"])
    st.header(row["name"])
    st.caption(f"ID {row['roll_no'] or '–'} · batch {row['batch'] or '–'} · {row['specialisation'] or '–'} · "
               f"work experience {person.get('work_experience_years') or '–'} years · targets "
               f"{', '.join(cfg['tracks'][t]['name'] for t in row['tracks']) or 'not given'} · "
               f"{row['assessments']} assessments · last {row['last'] or 'never'} · {row['segment']}")
    if not row["assessments"]:
        st.info("No shared assessments. This is a participation gap, not evidence about ability.")
    else:
        for title, draw in (("A. Overall performance", lambda: views.overall(row, cfg)),
                            ("B. Competency performance", lambda: views.competencies(row, cfg, "o")),
                            ("C. Assessment history", lambda: views.table(views.history(row, cfg))),
                            ("D. Performance trend", lambda: views.trend_section(row, cfg, "o")),
                            ("E. Insights from the assessments", lambda: views.insight_section(row, cfg)),
                            ("F. Preparation roadmap", lambda: views.table(analytics.roadmap(row, cfg))),
                            ("G. Role readiness", lambda: views.readiness(row, cfg))):
            st.subheader(title)
            draw()
    if ctx["live"]:
        with st.expander("Disputed scores and data deletion"):
            for flag in records.flags(row["id"]):
                st.write(f"{flag['date']} · {_name(cfg, flag['skill'])} · {flag['status']}: {flag['note']}")
                if flag["status"] == "open":
                    a, b = st.columns(2)
                    if a.button("Uphold: exclude this score", key="ex" + flag["id"]):
                        records.resolve_flag(flag["id"], "excluded")
                        records.log_access(st.session_state.office_role, "excluded a disputed score", row["id"])
                        st.rerun()
                    if b.button("Keep the score", key="keep" + flag["id"]):
                        records.resolve_flag(flag["id"], "kept")
                        st.rerun()
            sure = st.checkbox("I understand this permanently deletes this student's roster entry and scores",
                               key="del_sure")
            if st.button("Delete this student's data", disabled=not sure):
                records.delete_student(row["id"])
                records.log_access(st.session_state.office_role, "deleted student data", row["id"])
                st.session_state.office_student = None
                st.rerun()


def gaps_page(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    end = ctx["filters"]["to"] or dt.date.fromisoformat(ctx["today"])
    start = ctx["filters"]["from"] or end - dt.timedelta(days=60)
    before = start - (end - start)
    spread = lambda lo, hi: {g["skill"]: g["average"] for g in analytics.skill_gaps(
        [{"id": r["id"], "levels": analytics.skill_levels(
            [o for o in ctx["all_obs"] if o["student"] == r["id"] and lo < o["date"] <= hi], cfg)} for r in rows], cfg)}
    now, then = spread(start.isoformat(), end.isoformat()), spread(before.isoformat(), start.isoformat())
    assessed = [g for g in ctx["gaps"] if g["assessed"]]
    views.table([{"Competency": g["name"], "Students assessed": g["assessed"], "Below threshold": g["below"],
                  "% needing improvement": g["below_pct"], "Average score": g["average"],
                  "Coverage %": g["coverage"], "Change on previous period":
                  None if now[g["skill"]] is None or then[g["skill"]] is None else round(now[g["skill"]] - then[g["skill"]], 2)}
                 for g in assessed])
    st.caption(f"Previous period: the {(end - start).days} days before {start.isoformat()}. "
               f"{len(cfg['skills']) - len(assessed)} skills have no assessment in this selection.")
    st.subheader("Heatmap by specialisation")
    groups = sorted({r["specialisation"] for r in rows if r["specialisation"]})
    cells = []
    for g in assessed[:25]:
        for group in groups:
            values = [r["levels"][g["skill"]]["score"] for r in rows
                      if r["specialisation"] == group and g["skill"] in r["levels"]]
            cells.append({"skill": g["name"], "group": group,
                          "score": round(sum(values) / len(values), 2) if values else None})
    views.heatmap(cells, "group", "skill", "score")
    st.caption("Average assessed score out of 5, for the 25 skills with most students below threshold. Grey dash: "
               "not assessed.")
    st.subheader("Students needing preparation in a skill")
    weak = {g["skill"]: g for g in assessed if g["below"]}
    skill = st.selectbox("Skill", list(weak), key="gap_skill",
                         format_func=lambda s: f"{weak[s]['name']} ({weak[s]['below']} students)")
    if skill:
        mine = sorted((r for r in rows if r["id"] in weak[skill]["students"]), key=lambda r: r["levels"][skill]["score"])
        _picker(mine, "gapl", [{"Student": r["name"], "Score": r["levels"][skill]["score"],
                                "Attempts": r["levels"][skill]["attempts"],
                                "Specialisation": r["specialisation"]} for r in mine])
    st.subheader("Recommended training interventions")
    views.table(analytics.interventions(ctx["gaps"], rows))


def roles(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    st.caption("Preparation indicators from assessed skills, not a probability of selection or hiring success.")
    track = st.selectbox("Career track", list(cfg["tracks"]), key="role_track",
                         format_func=lambda t: cfg["tracks"][t]["name"])
    only = st.checkbox("Only students who target this track", value=True, key="role_only")
    pool = [r for r in rows if not only or track in r["tracks"]]
    profiles = {r["id"]: analytics.track_profile(r["levels"], track, cfg) for r in pool}
    enough = [r for r in pool if profiles[r["id"]]["coverage"] >= cfg["settings"]["min_coverage"]]
    strong = [r for r in enough if profiles[r["id"]]["index"] >= cfg["settings"]["near_index"]]
    values = [profiles[r["id"]]["index"] for r in enough]
    a, b, c, d = st.columns(4)
    a.metric("Role skill index", f"{sum(values) / len(values):.0f}/100" if values else "–", border=True)
    b.metric("Strong preparation indicators", len(strong), border=True)
    c.metric("Need more preparation", len(enough) - len(strong), border=True)
    d.metric("Insufficient evidence", len(pool) - len(enough), border=True)
    competencies = []
    for skill, weight in cfg["tracks"][track]["weights"].items():
        have = [r["levels"][skill]["score"] for r in pool if skill in r["levels"]]
        competencies.append({"competency": _name(cfg, skill), "weight %": weight, "students assessed": len(have),
                             "average": round(sum(have) / len(have), 2) if have else None,
                             "status": views.status(round(sum(have) / len(have), 2) if have else None, cfg)})
    views.table(competencies)
    views.bars(competencies, "competency", "average")
    ranked = sorted((c for c in competencies if c["average"] is not None), key=lambda c: c["average"])
    if ranked:
        st.markdown(f"**Strongest:** {', '.join(c['competency'] for c in ranked[-2:])} · "
                    f"**Major gaps:** {', '.join(c['competency'] for c in ranked[:2])}")
    st.subheader("Progress over time")
    ids, weights = {r["id"] for r in pool}, cfg["tracks"][track]["weights"]
    views.lines(_by_month([o for o in ctx["obs"] if o["student"] in ids and o["skill"] in weights], cfg),
                "month", "score")
    for title, group in (("Strong preparation indicators", strong),
                         ("Need additional preparation", [r for r in enough if r not in strong]),
                         ("Insufficient assessment evidence", [r for r in pool if r not in enough])):
        with st.expander(f"{title}: {len(group)}"):
            views.table([{"Student": r["name"], "ID": r["roll_no"], "Role index": profiles[r["id"]]["index"],
                          "Coverage %": profiles[r["id"]]["coverage"],
                          "Gaps": ", ".join(_name(cfg, s) for s in profiles[r["id"]]["gaps"][:3])} for r in group])
    _picker(pool, "role", _directory(pool, cfg)) if st.toggle("Open a profile from this list", key="role_open") else None


def _by_month(obs: list, cfg: dict) -> list:
    months = {}
    for o in analytics.comparable(obs):
        months.setdefault(o["date"][:7], []).append(o["score"])
    return [{"month": m, "score": round(sum(v) / len(v), 2)} for m, v in sorted(months.items())]


def segments(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    st.caption("Based on each student's first target track: coverage, critical gaps and role index, never an "
               "overall average alone. Cut-offs are set under settings.")
    counts = [{"segment": s, "students": sum(r["segment"] == s for r in rows)} for s in analytics.SEGMENTS]
    views.bars(counts, "segment", "students", domain=None)
    views.table([dict(c, **{"% of batch": round(100 * c["students"] / len(rows)) if rows else 0}) for c in counts])
    st.subheader("Distribution by specialisation")
    views.table([{"Specialisation": g, **{s: sum(r["segment"] == s and r["specialisation"] == g for r in rows)
                                          for s in analytics.SEGMENTS}}
                 for g in sorted({r["specialisation"] for r in rows})])
    st.subheader("Movement over the last 60 days")
    cutoff = (dt.date.fromisoformat(ctx["today"]) - dt.timedelta(days=60)).isoformat()
    moved = analytics.segment_movement(rows, analytics.by_student(ctx["obs"]), cfg, cutoff)
    for col, kind in zip(st.columns(3), ("Stronger", "Weaker", "Newly assessed")):
        col.metric(kind, sum(m["movement"] == kind for m in moved), border=True)
    views.table([{k: m[k] for k in ("name", "then", "now", "movement")} for m in moved])
    falling = [r for r in rows if r["progress"] == "Declining"]
    with st.expander(f"Students whose scores are declining: {len(falling)}"):
        views.table([{"Student": r["name"], "Change": r["change"], "Segment": r["segment"]} for r in falling])
    st.subheader("Students in a segment")
    segment = st.selectbox("Segment", analytics.SEGMENTS, key="seg_pick")
    mine = [r for r in rows if r["segment"] == segment]
    _picker(mine, "seg", _directory(mine, cfg))


def progress_page(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    st.caption("Each student is compared with their own first score on the same rubric version.")
    for col, label in zip(st.columns(4), ("Improving", "No measurable change", "Declining", "Not enough attempts")):
        col.metric(label, sum(r["progress"] == label for r in rows), border=True)
    st.subheader("Cohort trend by category")
    views.lines(analytics.monthly(ctx["obs"], cfg), "month", "score", "category")
    st.caption("Which students were assessed differs from month to month; read this with the per-student changes.")
    st.subheader("Before and after, by skill")
    changes = []
    for skill in cfg["skills"]:
        pairs = [(r["levels"][skill]["baseline"], r["levels"][skill]["latest"]) for r in rows
                 if skill in r["levels"] and r["levels"][skill]["change"] is not None]
        if pairs:
            first, last = (round(sum(x) / len(pairs), 2) for x in zip(*pairs))
            changes.append({"skill": _name(cfg, skill), "students": len(pairs), "first": first, "latest": last,
                            "change": round(last - first, 2)})
    changes.sort(key=lambda c: -c["change"])
    views.table(changes)
    st.subheader("Improvement heatmap by specialisation")
    cells = []
    for c, name in cfg["categories"].items():
        for group in sorted({r["specialisation"] for r in rows if r["specialisation"]}):
            values = [v["change"] for r in rows if r["specialisation"] == group for s, v in r["levels"].items()
                      if cfg["skills"][s]["category"] == c and v["change"] is not None]
            cells.append({"category": name, "group": group,
                          "change": round(sum(values) / len(values), 2) if values else None})
    views.heatmap(cells, "group", "category", "change", domain=(-0.8, 0.8), diverging=True)
    st.subheader("Improvement by module")
    modules = {}
    for r in rows:
        for skill, v in r["levels"].items():
            for name in {o["module"] for o in v["rows"]}:
                scores = [o["score"] for o in v["rows"] if o["module"] == name]
                if len(scores) > 1:
                    modules.setdefault(name, []).append(scores[-1] - scores[0])
    views.table([{"module": k, "student-skill pairs": len(v), "average change": round(sum(v) / len(v), 2)}
                 for k, v in modules.items()])
    st.subheader("Students")
    views.table([{"Student": r["name"], "Attempts": r["assessments"], "Progress": r["progress"], "Change": r["change"],
                  "Index": r["index"]} for r in sorted(rows, key=lambda r: (r["change"] is None, r["change"] or 0))])


def assessment_page(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    data = analytics.activity(ctx["obs"])
    a, b, c = st.columns(3)
    a.metric("Assessments", sum(m["assessments"] for m in data["modules"]), border=True)
    b.metric("Attempts per assessed student", data["per_student"], border=True)
    done = analytics.batch(rows, cfg, ctx["today"])["completion"]
    c.metric(f"Completion ({cfg['settings']['target_assessments']}+)", f"{done}%", border=True)
    st.subheader("By module")
    views.table(data["modules"])
    views.bars(data["modules"], "module", "assessments", domain=None)
    unused = {"Mock Interviewer", "Resume Griller", "Case Interview Simulator", "Case Coach"} - {
        m["module"] for m in data["modules"]}
    if unused:
        st.warning("No assessments from: " + ", ".join(sorted(unused)) + ".")
    st.subheader("Weekly participation")
    views.lines(data["weeks"], "week", "assessments", domain=None)
    st.subheader("Question difficulty")
    views.table(data["difficulty"])
    st.subheader("Competencies without enough assessment")
    st.caption("Low coverage says nothing about ability.")
    mapped = {s for ids in cfg["sources"].values() for s in ids}
    views.table([{"skill": g["name"], "coverage %": g["coverage"], "students": g["assessed"],
                  "why": "Not enough practice" if g["skill"] in mapped else "No PrepAI assessment measures this yet"}
                 for g in sorted(ctx["gaps"], key=lambda g: g["coverage"]) if g["coverage"] < 25])


def build_report(kind: str, ctx: dict, student_id: str = None) -> dict:
    cfg, rows = ctx["cfg"], ctx["rows"]
    dates = [o["date"] for o in ctx["obs"]]
    versions = sorted({f"{o['rubric']} v{o['version']}" for o in ctx["obs"]})
    st_ = cfg["settings"]
    if student_id:
        rows = [r for r in rows if r["id"] == student_id]
    meta = [("Generated", ctx["today"]), ("Data", "LIVE, consented students" if ctx["live"] else "FICTIONAL SAMPLE DATA"),
            ("Assessment period", f"{min(dates)} to {max(dates)}" if dates else "none"),
            ("Students included", len(rows)),
            ("Assessment coverage", f"{sum(bool(r['assessments']) for r in rows)} of {len(rows)} students assessed"),
            ("Scoring", f"Skill scores 1-5: mean of the last {st_['recent_attempts']} attempts. Index = score/5 x 100. "
                        f"Unassessed skills are excluded. Proficiency threshold {st_['threshold']}."),
            ("Settings version", cfg["version"]), ("Rubric versions", ", ".join(versions) or "none"),
            ("Limitations", "AI-assisted practice assessments, not calibrated against human raters. For development "
                            "only, not for hiring or exclusion decisions.")]
    skills = lambda rs: [{"Student": r["name"], "ID": r["roll_no"], "Skill": _name(cfg, s), "Score": v["score"],
                          "Band": analytics.band(v["score"], cfg), "Attempts": v["attempts"], "Change": v["change"]}
                         for r in rs for s, v in r["levels"].items()]
    gaps = [{"Skill": g["name"], "Assessed": g["assessed"], "Below": g["below"], "Below %": g["below_pct"],
             "Average": g["average"], "Coverage %": g["coverage"]} for g in ctx["gaps"] if g["assessed"]]
    summary = [{"Student": r["name"], "ID": r["roll_no"], "Specialisation": r["specialisation"],
                "Assessments": r["assessments"], "Index": r["index"], "Categories": r["coverage"],
                "Segment": r["segment"]} for r in rows]
    if kind == REPORTS[0]:
        sections = [("Summary", summary), ("Skills", [{k: v for k, v in s.items() if k not in ("Student", "ID")}
                                                      for s in skills(rows)]),
                    ("Preparation roadmap", [x for r in rows for x in analytics.roadmap(r, cfg)])]
    elif kind == REPORTS[1]:
        sections = [("Students", summary), ("Skill gaps", gaps), ("Student skills", skills(rows))]
    elif kind == REPORTS[2]:
        sections = [("By specialisation", [
            {"Specialisation": group, "Category": name,
             "Average": analytics.batch([r for r in rows if r["specialisation"] == group], cfg, ctx["today"])["categories"][c],
             "Students": sum(r["specialisation"] == group and r["categories"][c] is not None for r in rows)}
            for group in sorted({r["specialisation"] for r in rows}) for c, name in cfg["categories"].items()])]
    elif kind == REPORTS[3]:
        sections = [(track["name"], [{"Student": r["name"], "ID": r["roll_no"], "Index": p["index"],
                                      "Coverage %": p["coverage"], "Gaps": ", ".join(_name(cfg, s) for s in p["gaps"][:3])}
                                     for r in rows if key in r["tracks"]
                                     for p in [analytics.track_profile(r["levels"], key, cfg)]])
                    for key, track in cfg["tracks"].items()]
    elif kind == REPORTS[4]:
        sections = [("Skill gaps", gaps), ("Interventions", analytics.interventions(ctx["gaps"], rows))]
    elif kind == REPORTS[5]:
        sections = [("Improvement", [{"Student": r["name"], "ID": r["roll_no"], "Progress": r["progress"],
                                      "Change": r["change"], "Attempts": r["assessments"]} for r in rows])]
    else:
        data = analytics.activity(ctx["obs"])
        sections = [("By module", data["modules"]), ("By week", data["weeks"]),
                    ("Participation", [{"Student": r["name"], "ID": r["roll_no"], "Assessments": r["assessments"],
                                        "Last": r["last"]} for r in rows])]
    return {"title": f"PrepAI: {kind}", "meta": meta, "sections": sections}


def reports_page(ctx):
    kind = st.selectbox("Report", REPORTS, key="rep_kind")
    student = None
    if kind == REPORTS[0]:
        names = {r["id"]: f"{r['name']} {r['roll_no']}" for r in ctx["rows"]}
        student = st.selectbox("Student", list(names), format_func=names.get, key="rep_student")
    st.caption("The filters above apply to every report.")
    report = build_report(kind, ctx, student)
    stem = f"prepai_{kind.lower().replace(' ', '_').replace('-', '_')}_{ctx['today']}"
    for col, (label, ext, make) in zip(st.columns(3), (("Excel", "xlsx", exports.to_xlsx), ("CSV", "csv", exports.to_csv),
                                                       ("PDF", "pdf", exports.to_pdf))):
        col.download_button(f"Download {label}", make(report), f"{stem}.{ext}", on_click=records.log_access,
                            args=(st.session_state.office_role, f"exported {kind} ({ext})", student or ""))
    for name, rows in report["sections"]:
        st.markdown(f"**{name}** ({len(rows)} rows)")
        views.table(rows[:20])


def settings_page(ctx):
    cfg = copy.deepcopy(ctx["cfg"])
    st.subheader("Skill dictionary")
    mapped = {s: [d for d, ids in cfg["sources"].items() if s in ids] for s in cfg["skills"]}
    views.table([{"ID": k, "Skill": v["name"], "Category": cfg["categories"][v["category"]], "Definition": v["definition"],
                  "Looked for": ", ".join(v["criteria"]), "Rubric areas feeding it": ", ".join(mapped[k]) or "none yet",
                  "Career tracks": ", ".join(t["name"] for t in cfg["tracks"].values() if k in t["weights"])}
                 for k, v in cfg["skills"].items()])
    st.subheader("Thresholds, segments and role weights")
    st.caption("Starting values, not validated academic standards. Saving makes a new version.")
    with st.form("placement_config"):
        s = cfg["settings"]
        a, b, c = st.columns(3)
        s["threshold"] = a.number_input("Proficiency threshold (of 5)", 1.0, 5.0, float(s["threshold"]), 0.1)
        s["critical"] = b.number_input("Critical gap below", 1.0, 5.0, float(s["critical"]), 0.1)
        s["min_coverage"] = c.number_input("Minimum role coverage %", 0, 100, int(s["min_coverage"]))
        s["strong_index"] = a.number_input("Strong profile index", 0, 100, int(s["strong_index"]))
        s["near_index"] = b.number_input("Near ready index", 0, 100, int(s["near_index"]))
        s["developing_index"] = c.number_input("Developing index", 0, 100, int(s["developing_index"]))
        s["min_attempts"] = a.number_input("Minimum attempts to segment", 1, 10, int(s["min_attempts"]))
        s["target_assessments"] = b.number_input("Assessments for completion", 1, 50, int(s["target_assessments"]))
        s["retention_days"] = c.number_input("Keep scores for (days)", 30, 3650, int(s["retention_days"]))
        for key, track in cfg["tracks"].items():
            with st.expander(f"{track['name']} weights"):
                for skill in track["weights"]:
                    track["weights"][skill] = st.number_input(_name(cfg, skill), 0, 100, track["weights"][skill],
                                                              key=f"w_{key}_{skill}_{cfg['version']}")
        note = st.text_input("What changed", max_chars=100)
        if st.form_submit_button("Save settings"):
            try:
                st.success(f"Saved as version {records.save_config(cfg, note)}.")
                records.log_access(st.session_state.office_role, "changed placement settings")
            except ValueError as e:
                st.error(str(e))
    st.subheader("Student roster")
    st.caption("Columns: " + ", ".join(records.ROSTER_COLUMNS) + ". Tracks are split by ';'. Leave code blank to "
               "have one created. A code is the student's key to their own data, so hand it out privately. Scores "
               "appear only after the student enters the code and agrees to share.")
    st.download_button("Blank roster template", ",".join(records.ROSTER_COLUMNS) + "\n", "roster.csv", "text/csv")
    up = st.file_uploader("Upload roster", type="csv", key="roster_file")
    if up and st.button("Import roster"):
        try:
            st.session_state.issued = records.import_roster(up.getvalue())
            records.log_access(st.session_state.office_role, "imported roster")
            st.success("Roster imported.")
        except (ValueError, UnicodeDecodeError) as e:
            st.error(str(e))
    if st.session_state.get("issued"):
        st.download_button("Download the new codes (shown once)", exports.to_csv(
            {"title": "Student codes", "meta": [], "sections": [("Codes", st.session_state.issued)]}),
            "student_codes.csv", "text/csv")
    st.caption(f"{len(records.students())} students on the roster, {len(records.consented())} sharing.")
    st.subheader("Retention and access log")
    days = ctx["cfg"]["settings"]["retention_days"]
    sure = st.checkbox(f"Permanently delete scores older than {days} days", key="purge_sure")
    if st.button("Apply retention now", disabled=not sure):
        st.success(f"Deleted {records.purge_older_than(days)} old records.")
        records.log_access(st.session_state.office_role, "applied retention")
    views.table(records.access_log(50))
    st.subheader("Interview rubrics")
    if st.session_state.office_role == "faculty":
        faculty._rubrics_tab()
    else:
        st.info("Rubric descriptions are edited by faculty.")


DRAW = [overview, ai_views.centre, performance, gaps_page, roles, segments, progress_page, assessment_page, reports_page, settings_page]


def page():
    st.title("Placement Intelligence & Student Skill Analytics")
    if not _login():
        return
    cfg = records.config()
    if "office_go" in st.session_state:
        st.session_state.office_nav = st.session_state.pop("office_go")
    with st.sidebar:
        nav = st.radio("Placement Office", PAGES, key="office_nav")
        source = st.radio("Data", SOURCES, key="office_source")
        if st.button("Sign out"):
            st.session_state.office_role = None
            st.rerun()
    live = source == SOURCES[1]
    people, obs = _load(cfg, live)
    if not live:
        st.warning("Fictional sample data: 100 invented students. None of these figures describe real people.")
    if live and not people:
        st.info("No roster yet. Import one under Competency & Rubric Settings.")
        if nav != "Competency & Rubric Settings":
            return
    filters = _filters(people, obs, cfg)
    all_people, all_obs = _apply(people, obs, cfg, {**filters, "from": None, "to": None})
    people, obs = _apply(people, obs, cfg, filters)
    grouped = analytics.by_student(obs)
    rows = [analytics.summary(p, grouped.get(p["id"], []), cfg) for p in people]
    ctx = {"cfg": cfg, "live": live, "people": people, "obs": obs, "all_obs": all_obs, "rows": rows,
           "gaps": analytics.skill_gaps(rows, cfg), "filters": filters, "today": dt.date.today().isoformat()}
    st.header(nav)
    DRAW[PAGES.index(nav)](ctx)
