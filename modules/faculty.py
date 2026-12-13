"""Faculty area, reached at ?faculty=1. Never listed in the student UI."""
import datetime as dt

import streamlit as st

from modules import case_coach, policy, reports, settings

MAX_ATTEMPTS = 5


def _login() -> bool:
    if st.session_state.get("faculty"):
        return True
    if not settings.secret("FACULTY_PASSWORD"):
        st.error("The faculty area is switched off: no FACULTY_PASSWORD secret is set on the server.")
        return False
    if st.session_state.get("faculty_attempts", 0) >= MAX_ATTEMPTS:
        st.error("Too many attempts. Reload the page later.")
        return False
    with st.form("faculty_login"):
        attempt = st.text_input("Faculty password", type="password")
        if st.form_submit_button("Sign in"):
            if policy.password_ok(attempt):
                st.session_state.faculty = True
                st.rerun()
            st.session_state.faculty_attempts = st.session_state.get("faculty_attempts", 0) + 1
            st.error("Wrong password.")
    return False


def _policy_tab():
    for case in case_coach.list_cases():
        current = policy.configured_mode(case)
        chosen = st.selectbox(f"{case}: what students may get", policy.MODES,
                              index=policy.MODES.index(current), key=f"mode_{case}")
        if chosen != current:
            policy.set_mode(case, chosen)
            st.success("Saved.")
    st.caption("model_answer also allows practice grades. Blackout windows force coaching_only.")


def _blackout_tab():
    with st.form("blackout"):
        case = st.selectbox("Case", ["*"] + case_coach.list_cases(), format_func=lambda c: "All cases" if c == "*" else c)
        start_date = st.date_input("Start date", policy.now().date())
        start_time = st.time_input("Start time", dt.time(9, 0))
        end_date = st.date_input("End date", policy.now().date())
        end_time = st.time_input("End time", dt.time(18, 0))
        if st.form_submit_button("Add window"):
            try:
                policy.add_blackout(case, dt.datetime.combine(start_date, start_time),
                                    dt.datetime.combine(end_date, end_time))
            except ValueError as e:
                st.error(str(e))
    st.caption(f"Times are in {policy.timezone().key}.")
    for w in policy.blackouts():
        st.write(f"{w['case']}: {w['start']} to {w['end']}")
        if st.button("Remove", key=w["id"]):
            policy.remove_blackout(w["id"])
            st.rerun()


def _usage_tab():
    st.caption("Counted from the stored log. No names, transcripts or grades.")
    rows = reports.usage_summary(reports.read_log())
    if not rows:
        st.info("No sessions logged yet.")
    else:
        st.table(rows)
        st.download_button("Download CSV", reports.to_csv(rows), "prepai_usage.csv", "text/csv")


def _learning_tab():
    st.caption("Rubric points the coach held open at the first and last turn of each ended Case Coach session, "
               "with the student's reflection. Students are pseudonyms. This is not a score.")
    ratings = [{"date": r["date"], "module": r["module"], "rating_1_5": r["rating"], "comment": r["comment"]}
               for r in reports.read_log() if r["event"] == "feedback"]
    if ratings:
        st.subheader("Student feedback")
        st.dataframe(ratings)
        st.download_button("Download feedback CSV", reports.to_csv(ratings), "prepai_feedback.csv", "text/csv")
    rows = reports.learning_deltas(reports.read_log())
    if not rows:
        st.info("No ended sessions yet.")
        return
    st.dataframe(rows)
    st.download_button("Download learning CSV", reports.to_csv(rows), "prepai_learning.csv", "text/csv")


def page():
    st.title("Faculty area")
    if not _login():
        return
    tabs = st.tabs(["Assessment policy", "Blackout windows", "Usage summary", "Learning"])
    for tab, render in zip(tabs, (_policy_tab, _blackout_tab, _usage_tab, _learning_tab)):
        with tab:
            render()
    if st.button("Sign out"):
        st.session_state.faculty = False
        st.rerun()
