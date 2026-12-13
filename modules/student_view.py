"""The student's own skill dashboard, from the same observations the Placement Office sees. No comparison with
other students."""
import streamlit as st

from modules import analytics, records, views


def consent_box(sid: str):
    """Shown once a student's code matches the roster."""
    person = records.student(sid)
    if not person:
        return
    now = sid in records.consented()
    agreed = st.checkbox("Share my assessment scores with the Placement Office", value=now, key=f"consent_{sid}",
                         help="Scores, rubric versions and the coach's short comments, under your name. Untick to "
                              "stop sharing.")
    if agreed != now:
        records.set_consent(sid, agreed)
        records.log_access("student", "gave consent" if agreed else "withdrew consent", sid)


def show(sid: str):
    cfg = records.config()
    obs = records.live_observations(cfg, {sid})
    if not obs:
        st.caption("Your skill profile appears here after an assessed interview or CV grilling. Enter your code in "
                   "the sidebar to keep it across visits.")
        return
    person = records.student(sid) or {"id": sid, "name": "Me", "tracks": []}
    row = analytics.summary(dict(person, id=sid), obs, cfg)
    st.subheader("My skill dashboard")
    performance, growth, plan, career = st.tabs(["My Performance", "My Progress", "My Preparation Plan",
                                                 "My Career Readiness"])
    with performance:
        views.overall(row, cfg)
        views.competencies(row, cfg, "s")
        with st.expander("Think a score is wrong?"):
            with st.form("flag"):
                skill = st.selectbox("Skill", list(row["levels"]), format_func=lambda s: cfg["skills"][s]["name"])
                attempts = {o["attempt"]: f"{o['date']} {o['module']} · {o['score']}/5"
                            for o in row["levels"][skill]["rows"]} if skill else {}
                every = {o["attempt"]: f"{o['date']} {o['module']}" for v in row["levels"].values() for o in v["rows"]}
                attempt = st.selectbox("Assessment", list(every), format_func=every.get)
                note = st.text_input("Why?", max_chars=300)
                if st.form_submit_button("Ask for a review"):
                    if attempt not in attempts:
                        st.info("That assessment did not score this skill.")
                    elif not note.strip():
                        st.info("Say what you think is wrong.")
                    else:
                        records.raise_flag(sid, attempt, skill, note.strip())
                        st.success("Sent for human review.")
    with growth:
        views.table(views.history(row, cfg))
        views.trend_section(row, cfg, "s")
        views.insight_section(row, cfg)
    with plan:
        st.caption("Start with one or two items. Progress is measured against your own earlier attempts.")
        views.table(analytics.roadmap(row, cfg))
        missing = [name for c, name in cfg["categories"].items() if row["categories"][c] is None]
        if missing:
            st.write("Still to be assessed: " + ", ".join(missing) + ".")
    with career:
        views.readiness(row, cfg)
