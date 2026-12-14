"""AI Intelligence Centre (Placement Office) and the student's AI summary and coach.
"From assessment records" is computed by rules; "AI-written" is model wording over those same facts."""
import datetime as dt

import streamlit as st

from modules import advisor, analytics, exports, intelligence, records, render, views

SECTIONS = ["AI Batch Intelligence", "Individual Student Intelligence", "Skill Gap Diagnosis",
            "Role-wise Readiness Intelligence", "Student Risk & Support Identification",
            "Personalised Learning Recommendations", "Training Intervention Advisor", "AI Placement Strategy Advisor"]
OFFICE_EXAMPLES = ["Which 20 students need additional consulting preparation?",
                   "What are the five biggest skill gaps across the batch?",
                   "Which students have improved their analytical reasoning over the last month?",
                   "Which students have strong operations knowledge but weak communication?",
                   "Which students are struggling with resume-based questions?",
                   "How many students have insufficient preparation evidence for consulting?",
                   "What training interventions should we prioritise this week?",
                   "Which specialisation has the largest functional knowledge gap?",
                   "Are students improving after completing case interview workshops?",
                   "Show students whose performance is declining."]
COACH_EXAMPLES = ["What are my three biggest skill gaps?", "Why did I score poorly in my last mock interview?",
                  "How can I improve my consulting preparation?", "Which of my answers were weak?",
                  "Am I improving compared with my previous assessments?", "What should I practise today?",
                  "Which of my resume achievements need better preparation?", "How can I improve my communication?"]
TITLES = {"strengths": "Strengths", "weaknesses": "Development areas", "patterns": "Hidden performance patterns",
          "consistency": "Consistency across formats"}


def _md(text: str) -> str:
    return render.clean(text)


def cards(items: list, obs: list, cfg: dict, limit: int = 6):
    """Findings with the records behind each one."""
    by_attempt = {}
    for o in obs:
        by_attempt.setdefault((o["student"], o["attempt"]), []).append(o)
    for i in items[:limit]:
        with st.container(border=True):
            st.markdown(f"**{_md(i['title'])}** · {_md(i['description'])}")
            if i["hypothesis"]:
                st.markdown(f"*Possible cause, not confirmed:* {_md(i['hypothesis'])}")
            st.caption(f"{i['observations']} assessment(s), {i['from']} to {i['to']} · {i['confidence']} confidence · "
                       f"Next: {i['action']}")
            with st.expander("Records behind this"):
                views.table([{"Assessment": a, "Date": rows[0]["date"], "Module": rows[0]["module"],
                              "Rubric": f"{rows[0]['rubric']} v{rows[0]['version']}",
                              "Scores": ", ".join(f"{cfg['skills'][o['skill']]['name']} {o['score']}" for o in rows
                                                  if not i["skills"] or o["skill"] in i["skills"])}
                             for a in i["refs"] for rows in [by_attempt.get((i["subject"], a))] if rows])


def narrative(subject: str, kind: str, facts: list, meta: dict, label: str, who: str):
    """Generate button, then the stored report with its sources, versions and review state."""
    if st.button(label, type="primary", key=f"gen_{kind}_{subject}"):
        with st.spinner("Writing from the assessment records..."):
            advisor.generate(subject, kind, facts, meta)
        records.log_access(who, f"generated {kind} analysis", "" if subject == "batch" else subject)
    history = records.reports_for(subject, kind)
    if not history:
        return
    report = history[0]
    with st.container(border=True):
        if report["data_hash"] != advisor.data_hash(facts):
            st.warning("The records have changed since this was written. Generate it again.")
        if report["statements"]:
            st.markdown("**AI-written interpretation**")
            text = {f["id"]: f["text"] for f in report["facts"]}
            for s in report["statements"]:
                st.markdown(f"- {_md(s['text'])} `{' '.join(s['cites'])}`")
            with st.expander("Facts it cites"):
                views.table([{"Fact": c, "Record summary": text[c]} for c in
                             sorted({c for s in report["statements"] for c in s["cites"]}, key=lambda c: int(c[1:]))])
        else:
            st.info("No AI wording: the service was unavailable or its reply failed the checks. The findings below "
                    "come directly from the records.")
        st.caption(f"Generated {report['created']} · model {report['model']} · rules {report['engine']} · rubrics "
                   f"{', '.join(report.get('rubrics', [])) or 'none'} · review: {report['review']} · "
                   f"{len(history)} version(s) kept")
        if who != "student":
            a, b = st.columns(2)
            if a.button("Mark reviewed", key=f"ok_{report['id']}"):
                records.review_report(report["id"], "reviewed")
                st.rerun()
            if b.button("Mark disputed", key=f"no_{report['id']}"):
                records.review_report(report["id"], "disputed")
                st.rerun()


def diagnosis(row: dict, obs: list, cfg: dict, d: dict):
    st.markdown("**A. Overall assessment** (from assessment records)")
    views.table([{"Item": k, "Finding": v} for k, v in d["summary"].items()])
    for letter, key in zip("BCDE", TITLES):
        st.markdown(f"**{letter}. {TITLES[key]}**")
        if d[key]:
            cards(d[key], obs, cfg)
        else:
            st.caption("Not enough comparable evidence.")
    st.markdown("**F. Improvement**")
    labels = {"improving": "Improving", "declining": "Declining", "stagnant": "Not moving",
              "not_yet_working": "Practised, not yet improved"}
    changes = [{"Status": labels[k], "Change": i["description"], "Holds across formats": "yes" if i.get("persists") else ""}
               for k, v in d["improvement"].items() for i in v]
    views.table(changes)
    st.markdown("**G. Still to be validated**")
    st.write(", ".join(d["validate"]) or "Nothing outstanding.")


def tracks_table(d: dict, cfg: dict):
    views.table([{"Track": t["name"] + (" (target)" if t["target"] else ""), "Status": t["status"],
                  "Coverage %": t["coverage"], "Confidence": t["confidence"], "Trend": t["trend"],
                  "Strongest": ", ".join(cfg["skills"][s]["name"] for s in t["strong"][:3]),
                  "Biggest gaps": ", ".join(cfg["skills"][s]["name"] for s in t["gaps"][:3]),
                  "Practise": analytics.PRACTICE[cfg["skills"][(t["gaps"] or t["missing"] or t["assessed"])[0]]
                                                 ["category"]][0]} for t in d["tracks"].values()])


def _source(ctx) -> str:
    return "live" if ctx["live"] else "sample"


def _meta(obs: list, cfg: dict) -> dict:
    return {"rubrics": sorted({f"{o['rubric']} v{o['version']}" for o in obs}), "settings": cfg["version"]}


def _pick(rows: list, key: str):
    names = {r["id"]: f"{r['name']} {r['roll_no']}" for r in rows}
    start = st.session_state.get("office_student")
    chosen = st.selectbox("Student (type to search)", list(names), format_func=names.get, key=key,
                          index=list(names).index(start) if start in names else 0 if names else None)
    return next((r for r in rows if r["id"] == chosen), None)


def batch_page(ctx):
    cfg, rows, obs = ctx["cfg"], ctx["rows"], ctx["obs"]
    sections = intelligence.batch_report(rows, obs, ctx["gaps"], cfg, ctx["today"])
    st.caption(f"Date range: {intelligence.date_range(obs)}. Change it under Filters.")
    narrative(f"batch:{_source(ctx)}", "batch", advisor.facts_from_report(sections), _meta(obs, cfg),
              "Generate AI batch report", st.session_state.office_role)
    st.subheader("Batch report (from assessment records)")
    for n, (heading, lines) in enumerate(sections, 1):
        st.markdown(f"**{n}. {heading}**")
        st.markdown("\n".join(f"- {_md(x)}" for x in lines if x) or "- Not enough data.")
    report = {"title": "PrepAI: Batch intelligence report",
              "meta": [("Generated", ctx["today"]), ("Data", "LIVE, consented students" if ctx["live"] else
                                                     "FICTIONAL SAMPLE DATA"),
                       ("Assessment period", intelligence.date_range(obs))],
              "sections": [(h, [{"Finding": x} for x in lines]) for h, lines in sections]}
    st.download_button("Download report (PDF)", exports.to_pdf(report), f"prepai_batch_{ctx['today']}.pdf")
    st.subheader("Skill heatmap by specialisation")
    cells = []
    for c, name in cfg["categories"].items():
        for group in sorted({r["specialisation"] for r in rows if r["specialisation"]}):
            values = [r["categories"][c] for r in rows if r["specialisation"] == group and r["categories"][c] is not None]
            cells.append({"category": name, "group": group,
                          "score": round(sum(values) / len(values), 2) if values else None})
    views.heatmap(cells, "group", "category", "score")
    st.subheader("Monthly trend")
    views.lines(analytics.monthly(obs, cfg), "month", "score", "category")


def student_page(ctx):
    cfg = ctx["cfg"]
    row = _pick(ctx["rows"], "ai_student")
    if not row:
        st.info("No students in this selection.")
        return
    person = next(p for p in ctx["people"] if p["id"] == row["id"])
    st.caption(" · ".join(f"{label}: {person.get(key) or 'not given'}" for label, key in (
        ("Specialisation", "specialisation"), ("Work experience (years)", "work_experience_years"),
        ("Academics", "academics"), ("Expertise", "expertise"), ("Projects and achievements", "achievements"),
        ("Goals", "goals"))) + f" · Target tracks: {', '.join(cfg['tracks'][t]['name'] for t in row['tracks']) or 'not given'}")
    if not row["assessments"]:
        st.info("No shared assessments, so there is nothing to diagnose. This says nothing about ability.")
        return
    obs = [o for o in ctx["obs"] if o["student"] == row["id"]]
    d = intelligence.diagnose(row, obs, cfg, records.done_activities(row["id"]))
    narrative(row["id"], "student", advisor.facts_from_diagnosis(d), _meta(obs, cfg), "Generate AI Student Analysis",
              st.session_state.office_role)
    diagnosis(row, obs, cfg, d)
    st.markdown("**Career tracks**")
    tracks_table(d, cfg)


def gap_page(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    gaps = [g for g in ctx["gaps"] if g["below"]]
    views.bars([{"skill": g["name"], "students below threshold": g["below"]} for g in gaps[:12]], "skill",
               "students below threshold", domain=None)
    views.table([{"Skill": g["name"], "Below": g["below"], "Assessed": g["assessed"], "Below %": g["below_pct"],
                  "Coverage %": g["coverage"], "Priority": intelligence.priority(g["below"], g["assessed"])}
                 for g in gaps])
    unmeasured = [g["name"] for g in ctx["gaps"] if not g["assessed"]]
    st.caption(f"Not assessed, so neither strong nor weak: {', '.join(unmeasured) or 'none'}.")
    st.subheader("Patterns across students")
    found = intelligence.batch_patterns(rows, analytics.by_student(ctx["obs"]), cfg)
    names = {r["id"]: r["name"] for r in rows}
    if not found:
        st.info("No pattern is shared by three or more students with comparable evidence.")
    for p in found:
        with st.expander(f"{p['pattern']}: {p['students']} of {p['of assessed']} students ({p['share %']}%)"):
            views.table([{"Student": names[i]} for i in p["ids"]])
            st.caption(f"Rests on {len(p['refs'])} assessments. Open a student to see the records.")


def role_page(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    st.caption("Preparation evidence, not a probability of selection or placement.")
    track = st.selectbox("Career track", list(cfg["tracks"]), key="ai_track",
                         format_func=lambda t: cfg["tracks"][t]["name"])
    grouped = analytics.by_student(ctx["obs"])
    pool = [r for r in rows if track in r["tracks"]]
    views_ = {r["id"]: intelligence.track_view(r, grouped.get(r["id"], []), cfg)[track] for r in pool}
    views.bars([{"status": s, "students": sum(v["status"] == s for v in views_.values())}
                for s in intelligence.TRACK_STATUS], "status", "students", domain=None)
    name = lambda ids: ", ".join(cfg["skills"][s]["name"] for s in ids[:3])
    views.table([{"Student": r["name"], "Status": views_[r["id"]]["status"], "Coverage %": views_[r["id"]]["coverage"],
                  "Confidence": views_[r["id"]]["confidence"], "Trend": views_[r["id"]]["trend"],
                  "Strongest": name(views_[r["id"]]["strong"]), "Biggest gaps": name(views_[r["id"]]["gaps"]),
                  "Not assessed": name(views_[r["id"]]["missing"])} for r in pool])


def support_page(ctx):
    cfg, rows = ctx["cfg"], ctx["rows"]
    st.caption("For offering help early. Low participation is not low ability, and none of this is a placement "
               "prediction.")
    milestone = st.date_input("Next preparation milestone (optional)", value=None, key="ai_milestone")
    if milestone:
        st.write(f"{(milestone - dt.date.fromisoformat(ctx['today'])).days} days to the milestone.")
    found = intelligence.support_list(rows, analytics.by_student(ctx["obs"]), cfg)
    for col, level in zip(st.columns(3), ("High", "Medium", "Participation follow-up")):
        col.metric(level, sum(f["priority"] == level for f in found), border=True)
    level = st.selectbox("Show", ["High", "Medium", "Participation follow-up"], key="ai_level")
    mine = [f for f in found if f["priority"] == level]
    views.table([{"Student": f["name"], "Why flagged": " ".join(f["why"]), "Evidence (assessments)": len(f["evidence"]),
                  "Further assessment": f["assess"], "Recommended support": f["support"]} for f in mine])
    with st.expander("The rules"):
        st.markdown(f"- Repeated difficulty: a skill below {cfg['settings']['threshold']} three times.\n- Declining: "
                    "average fall against own first attempts (counts double).\n- No gain: four or more attempts, still "
                    f"below threshold.\n- Target-track gap: a role skill below {cfg['settings']['critical']}.\n- High: "
                    "two or more points. Medium: one. Participation follow-up: only too little evidence.")


def learning_page(ctx):
    cfg = ctx["cfg"]
    row = _pick([r for r in ctx["rows"] if r["assessments"]], "ai_learn")
    if row:
        views.table([{k.capitalize(): v for k, v in s.items() if k != "skill_id"}
                     for s in intelligence.plan(row, cfg, records.done_activities(row["id"]))])
    st.subheader("Most common next activity across the selection")
    tally = {}
    for r in ctx["rows"]:
        steps = intelligence.plan(r, cfg)
        if steps:
            tally.setdefault((steps[0]["module"], steps[0]["skill"]), []).append(r["id"])
    views.table([{"Module": m, "Skill": s, "Students with this as first priority": len(v)}
                 for (m, s), v in sorted(tally.items(), key=lambda kv: -len(kv[1]))][:12])


def intervention_page(ctx):
    cfg, rows, source = ctx["cfg"], ctx["rows"], _source(ctx)
    items = intelligence.recommendations(ctx["gaps"], rows, cfg)
    st.subheader("Recommended")
    views.table([{"Priority": i["priority"], "Skill gap": i["gap"], "Intervention": i["title"],
                  "Students affected": i["affected"], "% of assessed": i["share"], "Coverage %": i["coverage"],
                  "Expected outcome": i["outcome"], "Reassess by": i["reassess"]} for i in items])
    names = {r["id"]: f"{r['name']} {r['roll_no']}" for r in ctx["rows"]}
    if items:
        st.subheader("Approve or modify")
        pick = st.selectbox("Recommendation", range(len(items)), format_func=lambda i: items[i]["title"], key="ai_rec")
        item = items[pick]
        with st.form(f"approve_{item['category']}"):
            title = st.text_input("Intervention", item["title"], max_chars=120)
            trainer = st.text_input("Faculty member or trainer", max_chars=80)
            day = st.date_input("Date held or planned")
            chosen = st.multiselect("Students", list(names), [s for s in item["students"] if s in names],
                                    format_func=names.get)
            if st.form_submit_button("Approve intervention"):
                if not chosen:
                    st.info("Choose at least one student.")
                else:
                    records.save_intervention(source, {"title": title, "category": item["category"], "trainer": trainer,
                                                       "date": day.isoformat(), "students": chosen, "attended": []})
                    records.log_access(st.session_state.office_role, "approved an intervention")
                    st.success("Saved.")
    st.subheader("Recorded interventions")
    saved = records.interventions(source)
    if not saved:
        st.info("None yet.")
    for p in saved:
        with st.expander(f"{p['date']} · {p['title']} · {len(p['students'])} students · {p['trainer'] or 'unassigned'}"):
            attended = st.multiselect("Attended", [s for s in p["students"] if s in names],
                                      [s for s in p.get("attended", []) if s in names], format_func=names.get,
                                      key=f"att_{p['id']}")
            if st.button("Save attendance", key=f"saveatt_{p['id']}"):
                records.save_intervention(source, {**p, "attended": attended}, p["id"])
                st.rerun()
            e = intelligence.effect(p, ctx["all_obs"], cfg)
            st.markdown(f"**{e['verdict']}**")
            views.table([{"Group": "Participants" if p.get("attended") else "Selected students", **e["participants"]},
                         {"Group": "Other students", **e["others"]}])
            views.bars([{"measure": f"{who} {when}", "score": e[key][when]}
                        for who, key in (("Participants", "participants"), ("Others", "others"))
                        for when in ("before", "after") if e[key][when] is not None], "measure", "score")


def _show_answer(result: dict):
    if result["ai"]:
        st.markdown(result["answer"])
        st.caption("Written by AI from your assessment records. Figures and students are checked against them.")
    else:
        st.warning("The AI could not answer this one (service unavailable, or its reply failed the checks), so this "
                   "is the rule-based answer.")
        st.markdown(f"**{_md(result['answer'])}**")
    if result["table"]:
        views.table(result["table"])
    for label, key in (("Sample", "sample"), ("Coverage", "coverage"), ("Date range", "date_range"),
                       ("Competency", "competency"), ("How this was worked out", "explanation"),
                       ("Recommended action", "action")):
        if result.get(key):
            st.markdown(f"- **{label}:** {_md(str(result[key]))}")


def _ask(key: str, examples: list, label: str):
    example = st.selectbox("Example questions", ["", *examples], key=f"{key}_eg")
    with st.form(f"{key}_form"):
        typed = st.text_input(label, max_chars=300, key=f"{key}_q")
        sent = st.form_submit_button("Ask")
    return (typed.strip() or example) if sent else ""


def strategy_page(ctx):
    st.subheader("Ask PrepAI — Placement Intelligence Assistant")
    st.caption("Ask anything about the students in your filters, and follow up. Your question and the records are "
               "sent to Google's Gemini with names and roll numbers replaced by codes such as S001.")
    question = _ask("ask", OFFICE_EXAMPLES, "Or type a question")
    thread = st.session_state.setdefault(f"office_chat_{_source(ctx)}", [])
    if question:
        records.log_access(st.session_state.office_role, "asked the assistant")
        with st.spinner("Looking through the records..."):
            full = {**ctx, "interventions": records.interventions(_source(ctx))}
            thread.append((question, advisor.ask_office(question, full, [(q, r["query"]) for q, r in thread])))
    if not thread:
        return
    question, result = thread[-1]
    st.markdown(f"**You asked:** {_md(question)}")
    _show_answer(result)
    names = {r["id"]: f"{r['name']} {r['roll_no']}" for r in ctx["rows"]}
    found = [s for s in result["students"] if s in names]
    if found:
        chosen = st.selectbox("Open an affected student's profile", [None, *found], key="ai_open",
                              format_func=lambda i: "Choose a student" if i is None else names[i])
        if chosen:
            st.session_state.office_go, st.session_state.office_student = "Student Performance", chosen
            st.session_state.pop("ai_open")
            records.log_access(st.session_state.office_role, "opened profile", chosen)
            st.rerun()
    _earlier(thread)
    if st.button("Clear conversation", key="ask_clear"):
        thread.clear()
        st.rerun()


def _earlier(thread: list):
    if len(thread) > 1:
        with st.expander(f"Earlier in this conversation ({len(thread) - 1})"):
            for question, result in reversed(thread[:-1]):
                st.markdown(f"**{_md(question)}**")
                st.markdown(result["answer"])


PAGES = [batch_page, student_page, gap_page, role_page, support_page, learning_page, intervention_page, strategy_page]


def centre(ctx):
    section = st.radio("Section", SECTIONS, horizontal=True, key="ai_section", label_visibility="collapsed")
    st.subheader(section)
    PAGES[SECTIONS.index(section)](ctx)


# ---- student ----------------------------------------------------------------
def summary_tab(row: dict, obs: list, cfg: dict):
    d = intelligence.diagnose(row, obs, cfg, records.done_activities(row["id"]))
    narrative(row["id"], "own", advisor.facts_from_diagnosis(d), _meta(obs, cfg), "Write my AI summary", "student")
    diagnosis(row, obs, cfg, d)


def plan_tab(row: dict, cfg: dict):
    st.caption("Tick an activity when you have done it. It counts as progress only when a later assessment shows it.")
    done = records.done_activities(row["id"])
    steps = intelligence.plan(row, cfg, done)
    if not steps:
        st.info("No gap in the skills assessed so far.")
    for s in steps:
        with st.container(border=True):
            st.markdown(f"**{s['priority']}: {s['skill']}** · {s['current']}/5, target {s['target']}")
            st.markdown(f"- Why: {s['diagnosis']}\n- Do: {s['activity']}\n- Where: {s['module']}, {s['frequency']}\n"
                        f"- Measured by: {s['reassessment']}\n- Result: {s['result']}")
            was = s["skill_id"] in done
            now = st.checkbox("I have done this", value=was, key=f"done_{row['id']}_{s['skill_id']}")
            if now != was:
                records.mark_done(row["id"], s["skill_id"], now)
                st.rerun()


def coach_tab(row: dict, obs: list, cfg: dict):
    st.subheader("My PrepAI Coach")
    st.caption("Ask anything about your preparation, and follow up. Only your own assessment records are used; they "
               "and your question are sent to Google's Gemini with names removed.")
    question = _ask("coach", COACH_EXAMPLES, "Or type a question")
    thread = st.session_state.setdefault(f"coach_chat_{row['id']}", [])
    if question:
        with st.spinner("Checking your records..."):
            thread.append((question, advisor.ask_coach(question, row, obs, cfg, records.done_activities(row["id"]),
                                                       [(q, r["answer"]) for q, r in thread])))
    if thread:
        st.markdown(f"**You asked:** {_md(thread[-1][0])}")
        _show_answer(thread[-1][1])
        _earlier(thread)
