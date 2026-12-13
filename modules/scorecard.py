"""Question feedback and the interview report. Built by rule from the checked assessments, so every comment
and recommendation traces back to something observed in an answer."""
import json

import streamlit as st

from modules import render, scoring

OBSERVATIONS = {
    "Clarity of thinking": ["structure", "problem_solving", "problem_structuring", "synthesis", "analytical",
                            "decision_making", "hypothesis"],
    "Functional understanding": ["knowledge", "functional_ops", "technical_depth", "process_excellence",
                                 "supply_chain_business"],
    "Ownership": ["ownership", "individual_ownership", "execution"],
    "Quantitative credibility": ["quant_reasoning", "quant_validation", "quant_decision", "credibility"],
    "Business orientation": ["business_judgement", "business_impact", "strategic", "financial_acumen"],
    "Communication effectiveness": ["communication", "influence", "synthesis"],
}
_clean = lambda t: render.clean(str(t)).replace("|", "/").replace("\n", " ")


def _bullets(items, empty="None noted."):
    return "\n".join(f"- {_clean(i)}" for i in items) or f"_{empty}_"


def question_markdown(a: dict, follow_up: bool = True) -> str:
    score = "not scored" if a["score"] is None else f"{a['score']:.0f}/100"
    out = [f"**Question:** {_clean(a['question'])}", "", f"**Your answer:** {_clean(a['answer'])}", "",
           f"**Answer score: {score}** · {a['category'].replace('_', ' ')} question · "
           f"{a['coverage']}% of the relevant rubric assessed", "",
           "**Scores by dimension**"]
    for d in a["dimensions"].values():
        mark = "not enough evidence" if d["score"] is None else f"{d['score']}/5"
        out.append(f"- **{d['dimension']}: {mark}.** {_clean(d['rationale'])}")
    quotes = [f"{d['dimension']}: “{q}”" for d in a["dimensions"].values() for q in d["evidence"][:1]]
    out += ["", "**What went well**", _bullets(a["strengths"]), "", "**What to improve**", _bullets(a["improvements"]),
            "", "**Evidence from your answer**", _bullets(quotes, "No quote could be tied to a score.")]
    for title, items in (("Incorrect", a["incorrect"]), ("Not explained", a["missing"]),
                         ("Claimed without support", a["unsupported"])):
        if items:
            out += ["", f"**{title}**", _bullets(items)]
    if a["contradictions"]:
        out += ["", "**Did not agree**", _bullets([f"“{c['said']}” against “{c['conflicts_with']}”"
                                                   for c in a["contradictions"]])]
    if follow_up:
        out += ["", f"**Likely follow-up:** {_clean(a['follow_up'])}"]
    out += ["", f"**Tip:** {_clean(a['tip'])}"]
    return "\n".join(out)


def observations(report: dict, answers: list) -> dict:
    out = {}
    for title, keys in OBSERVATIONS.items():
        keys = [k for k in keys if k in report["dimensions"] and report["dimensions"][k]["score"] is not None]
        if not keys:
            out[title] = "Not assessed in this interview."
            continue
        mean = sum(report["dimensions"][k]["score"] for k in keys) / len(keys)
        field = "strength" if mean >= 3.5 else "improvement_area"
        notes = [a["dimensions"][k][field] for a in answers for k in keys
                 if a["dimensions"].get(k, {}).get("score") is not None and a["dimensions"][k][field]]
        out[title] = f"{mean:.1f}/5. " + (_clean(notes[0]) if notes else "")
    return out


def roadmap(rubric: dict, report: dict, answers: list) -> dict:
    gaps = sorted(((k, d) for k, d in report["dimensions"].items() if d["score"] is not None and d["score"] < 3.5),
                  key=lambda x: (x[1]["score"], -x[1]["weight"]))[:3]
    study, concepts, questions, projects = [], [], [], []
    for key, d in gaps:
        note = next((a["dimensions"][key]["improvement_area"] for a in answers
                     if a["dimensions"].get(key, {}).get("score") is not None
                     and a["dimensions"][key]["score"] < 4 and a["dimensions"][key]["improvement_area"]), "")
        study.append(f"{d['name']} ({d['score']:.1f}/5): {note or rubric['dimensions'][key]['anchors'][3]}")
        for a in answers:
            if (a["dimensions"].get(key, {}).get("score") or 5) < 3.5:
                questions.append(a["follow_up"])
                if a["category"] in ("resume", "project_deep_dive"):
                    projects.append(a["question"])
    for a in answers:
        concepts += a["incorrect"]
    unique = lambda items: list(dict.fromkeys(items))[:4]
    if gaps:
        hardest = max(a["difficulty"] for a in answers)
        following = (f"Repeat the {report['rubric'].lower()} at about difficulty {hardest}, and aim to lift "
                     f"{gaps[0][1]['name'].lower()} to 4/5.")
    else:
        following = "No clear gap in what was assessed. Try a harder round or a different interview type."
    return {"Topics to study": study, "Concepts to strengthen": unique(concepts),
            "Questions to practise": unique(questions), "Projects to revisit": unique(projects),
            "Next mock interview": [following]}


def _extremes(answers: list) -> tuple:
    scored = sorted((a for a in answers if a["score"] is not None), key=lambda a: -a["score"])
    best = scored[:3]
    return best, [a for a in reversed(scored) if a not in best][:3]


def document(rubric: dict, report: dict, answers: list, role: str) -> str:
    out = ["# Interview scorecard", "Practice assessment for development. Not a hiring decision or academic grade.",
           "", f"{report['rubric']} (rubric version {report['version']}) · target role: {role or 'not given'}",
           f"Final score: {report['final']} / 100 · {report['band']} · coverage {report['coverage']}% · "
           f"confidence {report['confidence']}", ""]
    for n, a in enumerate(answers, 1):
        out += [f"## Answer {n}", question_markdown(a), ""]
    for title, items in roadmap(rubric, report, answers).items():
        out += [f"## {title}", _bullets(items), ""]
    return "\n".join(out)


def show(rubric: dict, report: dict, answers: list, role: str, session_id: str):
    st.subheader("Interview scorecard")
    st.caption("A practice assessment for development, not a hiring decision or an academic grade. "
               "One interview is not a measure of placement readiness.")
    one, two, three = st.columns(3)
    one.metric("Final score", "–" if report["final"] is None else f"{report['final']:.0f}/100")
    two.metric("Performance band", report["band"])
    three.metric("Assessment coverage", f"{report['coverage']}%")
    st.caption(f"{report['rubric']}, version {report['version']} · target role: {role or 'not given'} · "
               f"{report['questions']} answers scored · confidence {report['confidence']}")
    if not report["comparable"]:
        st.warning(f"Only {report['coverage']}% of the rubric could be assessed, so this score should not be compared "
                   "with a complete interview. Unassessed areas are left out, not counted as zero.")
    st.markdown("**Competency breakdown**")
    for key, d in report["dimensions"].items():
        title = (f"{d['name']} · not assessed · weight {d['weight']}%" if d["score"] is None else
                 f"{d['name']} · {d['score']:.1f}/5 · {d['points']:.1f} of {d['weight']} points")
        with st.expander(title):
            spec = rubric["dimensions"][key]
            st.caption(spec["definition"])
            mine = [a["dimensions"][key] for a in answers if key in a["dimensions"]]
            if d["score"] is None:
                st.write("No answer gave enough evidence. " + spec["insufficient_evidence"])
                continue
            st.write(f"Around this score: {spec['anchors'][max(0, min(4, round(d['score']) - 1))]}")
            st.markdown("**Evidence**\n" + _bullets([f"“{q}”" for m in mine for q in m["evidence"][:2]][:5]))
            st.markdown("**Strengths**\n" + _bullets([m["strength"] for m in mine if m["score"] and m["strength"]][:3]))
            st.markdown("**To improve**\n" + _bullets([m["improvement_area"] for m in mine
                                                       if m["score"] and m["improvement_area"]][:3]))
    best, worst = _extremes(answers)
    for title, items, field in (("Strongest answers", best, "strengths"), ("Weakest answers", worst, "improvements")):
        st.markdown(f"**{title}**")
        st.markdown("\n".join(f"- {a['score']:.0f}/100 · {_clean(a['question'])}\n  - "
                              f"{_clean('; '.join(a[field][:2]) or '')}" for a in items) or "_Too few answers to compare._")
    st.markdown("**Interviewer observations**")
    st.markdown("\n".join(f"- **{k}:** {v}" for k, v in observations(report, answers).items()))
    st.markdown("**Improvement roadmap**")
    for title, items in roadmap(rubric, report, answers).items():
        if items:
            st.markdown(f"_{title}_\n" + _bullets(items))
    with st.expander("Feedback on every answer"):
        for n, a in enumerate(answers, 1):
            st.markdown(f"---\n#### Answer {n}\n" + question_markdown(a))
    left, right = st.columns(2)
    left.download_button("Download scorecard", document(rubric, report, answers, role),
                         f"prepai_scorecard_{session_id}.md")
    right.download_button("Download scores (JSON)",
                          json.dumps({"report": report, "answers": answers, "rubric": rubric}, indent=1,
                                     ensure_ascii=False), f"prepai_scores_{session_id}.json", "application/json")
