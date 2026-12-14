"""The student's own skill dashboard, from the same observations the Placement Office sees. No comparison with
other students."""
import streamlit as st

from modules import ai_views, analytics, privacy, records, views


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
    person = records.student(sid)
    if person:
        with st.expander("My career goals"):
            goals = st.text_area("What I am preparing for", person.get("goals", ""), max_chars=300, key=f"goals_{sid}")
            if st.button("Save goals"):
                records.set_goals(sid, privacy.redact(goals.strip())[0])
                st.success("Saved.")
    if not obs:
        st.caption("Your skill profile appears here after an assessed interview or CV grilling. Enter your code in "
                   "the sidebar to keep it across visits.")
        return
    person = person or {"id": sid, "name": "Me", "tracks": []}
    row = analytics.summary(dict(person, id=sid), obs, cfg)
    st.subheader("My skill dashboard")
    summary, coach, performance, growth, plan, career = st.tabs(
        ["AI Summary", "My PrepAI Coach", "My Performance", "My Progress", "My Preparation Plan",
         "My Career Readiness"])
    with summary:
        ai_views.summary_tab(row, obs, cfg)
    with coach:
        ai_views.coach_tab(row, obs, cfg)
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
        ai_views.plan_tab(row, cfg)
        missing = [name for c, name in cfg["categories"].items() if row["categories"][c] is None]
        if missing:
            st.write("Still to be assessed: " + ", ".join(missing) + ".")
    with career:
        views.readiness(row, cfg)
