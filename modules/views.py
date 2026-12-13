"""Charts and the individual profile, shared by the Placement Office and student screens so both show the same
numbers. Status is always written out; colour only repeats it."""
import math

import altair as alt
import pandas as pd
import streamlit as st

from modules import analytics, render

BLUE, GREEN, AMBER, RED, GREY = "#4C8DFF", "#3DBE7B", "#E5A93D", "#E5636B", "#8A90A8"


def status(score, cfg) -> str:
    if score is None:
        return "◻ Not assessed"
    st_ = cfg["settings"]
    mark = "🟥" if score < st_["critical"] else "🟧" if score < st_["threshold"] else "🟩"
    return f"{mark} {analytics.band(score, cfg)}"


def table(rows: list, **kw):
    if rows:
        return st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", **kw)
    st.info("No data for this selection.")


def bars(rows: list, label: str, value: str, domain=(0, 5)):
    """Horizontal bars with the number written on each."""
    rows = [r for r in rows if r[value] is not None]
    if not rows:
        st.info("Nothing assessed yet.")
        return
    base = alt.Chart(pd.DataFrame(rows)).encode(
        y=alt.Y(f"{label}:N", sort=None, title=None, axis=alt.Axis(labelLimit=260)),
        x=alt.X(f"{value}:Q", scale=alt.Scale(domain=list(domain)) if domain else alt.Undefined))
    st.altair_chart(base.mark_bar(color=BLUE, cornerRadiusEnd=3) + base.mark_text(
        align="left", dx=4, color="#E8EAFF").encode(text=f"{value}:Q"), width="stretch")


def lines(rows: list, x: str, y: str, series: str = None, domain=(0, 5)):
    if not rows:
        st.info("Not enough data to draw a trend.")
        return
    enc = {"x": alt.X(f"{x}:O", title=None), "y": alt.Y(f"{y}:Q", scale=alt.Scale(domain=list(domain)) if domain else alt.Undefined),
           "tooltip": list(rows[0])}
    if series:
        enc["color"] = alt.Color(f"{series}:N", title=None, legend=alt.Legend(orient="bottom", columns=2, labelLimit=260))
    st.altair_chart(alt.Chart(pd.DataFrame(rows)).mark_line(point=True).encode(**enc).properties(height=320),
                    width="stretch")


def heatmap(rows: list, x: str, y: str, value: str, domain=(1, 5), diverging=False):
    rows = [dict(r, text="–" if r[value] is None else f"{r[value]:+.1f}" if diverging else f"{r[value]:.1f}")
            for r in rows]
    if not rows:
        st.info("Nothing to show.")
        return
    base = alt.Chart(pd.DataFrame(rows)).encode(
        x=alt.X(f"{x}:N", title=None, axis=alt.Axis(labelAngle=0, labelLimit=120, orient="top")),
        y=alt.Y(f"{y}:N", sort=None, title=None, axis=alt.Axis(labelLimit=240)))
    colour = alt.condition(f"datum.{value} == null", alt.value("#3A3F5C"), alt.Color(
        f"{value}:Q", legend=None, scale=alt.Scale(domain=list(domain), range=[RED, AMBER, GREEN], clamp=True)))
    st.altair_chart((base.mark_rect().encode(color=colour) + base.mark_text(color="#0E1020").encode(text="text:N"))
                    .properties(height=max(180, 26 * len({r[y] for r in rows}))), width="stretch")


def radar(values: dict):
    """values: {axis name: score or None}. Unassessed axes are left off the shape, not drawn at zero."""
    names = list(values)
    point = lambda i, r: (r * math.sin(2 * math.pi * i / len(names)), r * math.cos(2 * math.pi * i / len(names)))
    ring = pd.DataFrame([{"x": point(i, r)[0], "y": point(i, r)[1], "ring": r, "o": i}
                         for r in (1, 2, 3, 4, 5) for i in [*range(len(names)), 0]])
    ring["o"] = ring.groupby("ring").cumcount()
    shape = [{"x": point(i, values[n])[0], "y": point(i, values[n])[1], "o": i} for i, n in enumerate(names)
             if values[n] is not None]
    labels = pd.DataFrame([{"x": point(i, 6.1)[0], "y": point(i, 6.1)[1],
                            "t": n.split(" and ")[0] + ("" if values[n] is not None else " (n/a)")}
                           for i, n in enumerate(names)])
    axis = dict(scale=alt.Scale(domain=[-8, 8]), axis=None)
    xy = {"x": alt.X("x:Q", **axis), "y": alt.Y("y:Q", **axis)}
    chart = alt.Chart(ring).mark_line(stroke="#3A3F5C", strokeWidth=1).encode(**xy, order="o:Q", detail="ring:N")
    chart += alt.Chart(labels).mark_text(color="#E8EAFF", fontSize=11).encode(**xy, text="t:N")
    if len(shape) > 2:
        chart += alt.Chart(pd.DataFrame(shape + [dict(shape[0], o=99)])).mark_line(
            color=BLUE, strokeWidth=2.5, point=True).encode(**xy, order="o:Q")
    st.altair_chart(chart.properties(height=380), width="stretch")


def history(row: dict, cfg: dict) -> list:
    """One line per assessment attempt, oldest first."""
    attempts = {}
    for v in row["levels"].values():
        for o in v["rows"]:
            attempts.setdefault(o["attempt"], []).append(o)
    out = []
    for attempt, obs in sorted(attempts.items(), key=lambda kv: (kv[1][0]["date"], kv[0])):
        names = lambda cond: ", ".join(cfg["skills"][o["skill"]]["name"] for o in obs if cond(o)) or "–"
        out.append({"date": obs[0]["date"], "module": obs[0]["module"], "questions": max(o["questions"] for o in obs),
                    "skills": len(obs), "mean score": round(sum(o["score"] for o in obs) / len(obs), 2),
                    "rubric": f"{obs[0]['rubric']} v{obs[0]['version']}",
                    "strengths": names(lambda o: o["score"] >= 4),
                    "to develop": names(lambda o: o["score"] < cfg["settings"]["threshold"])})
    return out


def overall(row: dict, cfg: dict):
    a, b, c, d, e = st.columns(5)
    a.metric("Skill index", "–" if row["index"] is None else f"{row['index']:.0f}/100")
    b.metric("Categories assessed", f"{row['coverage']}/{len(cfg['categories'])}")
    c.metric("Skills assessed", row["skills_assessed"])
    d.metric("Developing skills", row["developing"])
    e.metric("Change from baseline", "–" if row["change"] is None else f"{row['change']:+.2f}")
    st.caption(f"The index is the mean of assessed categories out of 100; unassessed ones are left out, not scored "
               f"zero. Scores are out of 5. Status against own baseline: {row['progress']}.")


def competencies(row: dict, cfg: dict, key: str):
    cats = {cfg["categories"][c]: v for c, v in row["categories"].items()}
    left, right = st.columns(2)
    with left:
        radar(cats)
    with right:
        bars([{"category": n, "score": v} for n, v in cats.items()], "category", "score")
    for c, name in cfg["categories"].items():
        score = row["categories"][c]
        with st.expander(f"{name}: {'not assessed' if score is None else f'{score}/5'} · {status(score, cfg)}"):
            table([{"skill": s["name"], "score": row["levels"].get(k, {}).get("score"),
                    "status": status(row["levels"].get(k, {}).get("score"), cfg),
                    "attempts": row["levels"].get(k, {}).get("attempts", 0),
                    "change": row["levels"].get(k, {}).get("change")}
                   for k, s in cfg["skills"].items() if s["category"] == c])
    skill = st.selectbox("Evidence for a skill", list(row["levels"]), key=key + "skill",
                         format_func=lambda s: cfg["skills"][s]["name"])
    if skill:
        spec = cfg["skills"][skill]
        st.caption(f"{spec['definition']} Looked for: {', '.join(spec['criteria'])}.")
        for o in reversed(row["levels"][skill]["rows"]):
            with st.container(border=True):
                st.markdown(f"**{o['date']} · {o['module']} · {o['score']}/5** ({o['questions']} question(s), "
                            f"{o['confidence']} confidence, rubric {o['rubric']} v{o['version']})")
                for label, text in (("Strength", o["strength"]), ("To improve", o["improve"])):
                    if text:
                        st.markdown(f"- {label}: {render.clean(text)}")
                for quote in o["evidence"]:
                    st.markdown(f"- Quote: “{render.clean(quote)}”")
                if not o["evidence"]:
                    st.caption("No quote saved: the student did not opt to store quotes.")


def trend_section(row: dict, cfg: dict, key: str):
    past = history(row, cfg)
    since = st.date_input("Show from", value=None, key=key + "since")
    shown = [p for p in past if not since or p["date"] >= since.isoformat()]
    points = [{"date": d, "category": cfg["categories"][cfg["skills"][s]["category"]], "score": v}
              for s, level in row["levels"].items() for d, v in level["history"]
              if not since or d >= since.isoformat()]
    grouped = {}
    for p in points:
        grouped.setdefault((p["date"], p["category"]), []).append(p["score"])
    lines([{"date": d, "category": c, "score": round(sum(v) / len(v), 2)} for (d, c), v in sorted(grouped.items())],
          "date", "score", "category")
    if len(shown) > 1:
        marks = {"First": shown[0], "Previous": shown[-2], "Most recent": shown[-1]}
        table([{"attempt": k, "date": v["date"], "module": v["module"], "mean score": v["mean score"],
                "skills": v["skills"]} for k, v in marks.items()])
        st.caption("Attempts cover different skills, so compare skill by skill above before drawing conclusions.")


def insight_section(row: dict, cfg: dict):
    found = analytics.insights(row, cfg)
    if not found:
        st.info("Insufficient evidence to assess.")
    for i in found[:8]:
        with st.container(border=True):
            st.markdown(f"**{i['title']}** · {i['description']}")
            st.caption(f"{i['observations']} observation(s) · {i['confidence']} confidence · Next: {i['action']}")
            st.markdown("\n".join(f"- {render.clean(e)}" for e in i["evidence"]))
    unassessed = [cfg["categories"][c] for c, v in row["categories"].items() if v is None]
    if unassessed:
        st.caption("Not yet assessed: " + ", ".join(unassessed) + ".")


def readiness(row: dict, cfg: dict):
    st.caption("Preparation indicators from assessed skills. Not a probability of selection.")
    for key, track in cfg["tracks"].items():
        p = analytics.track_profile(row["levels"], key, cfg)
        with st.container(border=True):
            name = lambda ids: ", ".join(cfg["skills"][s]["name"] for s in ids) or "none yet"
            target = " · target" if key in row["tracks"] else ""
            index = "not assessed" if p["index"] is None else f"{p['index']:.0f}/100"
            st.markdown(f"**{track['name']}**{target} · index {index} · coverage {p['coverage']}% of role weight")
            if p["coverage"] < cfg["settings"]["min_coverage"]:
                st.caption("Insufficient assessment evidence for this track.")
            st.markdown(f"- Strongest: {name(p['strong'][:3])}\n- Gaps: {name(p['gaps'][:4])}\n"
                        f"- Not yet assessed: {name(p['missing'])}")
