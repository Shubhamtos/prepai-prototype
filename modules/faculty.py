"""Faculty area: in the Module menu and at ?faculty=1, behind the faculty password."""
import datetime as dt

import streamlit as st

from modules import calibration, case_coach, policy, reports, rubrics, settings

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
    st.caption("Off by default. A change saves as soon as you flip a switch.")
    for case in case_coach.list_cases():
        current = policy.configured_mode(case)
        with st.container(border=True):
            st.markdown(f"**{case.replace('_', ' ').capitalize()}**")
            grade = st.toggle("Grading", value=current != "coaching_only", key=f"grade_{case}",
                              help="Students can get a practice grade on their draft.")
            answer = grade and st.toggle("Model answer too", value=current == "model_answer", key=f"answer_{case}",
                                         help="Students can also ask for a model answer.")
            chosen = "model_answer" if answer else "practice_grade" if grade else "coaching_only"
            if chosen != current:
                policy.set_mode(case, chosen)
                st.success("Saved.")
            if grade and policy.effective_mode(case) == "coaching_only":
                st.warning("Switched off right now by a blackout window.")
    st.caption("Blackout windows switch both off for their duration.")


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


def _rubrics_tab():
    rubric_id = st.selectbox("Rubric", rubrics.ids(), format_func=lambda r: rubrics.active(r)["name"], key="rb_id")
    saved = rubrics.versions(rubric_id)
    version = st.selectbox("Version", [v["version"] for v in saved], key=f"rb_v_{rubric_id}", format_func=lambda n: next(
        f"v{n}{' (active)' if v['active'] else ''} · {v['created']} {v['note']}" for v in saved if v["version"] == n))
    rubric = rubrics.get(rubric_id, version)
    st.caption("Saving makes a new active version. Past scores keep the version they were given under.")
    with st.form(f"rb_form_{rubric_id}_{version}"):
        for key, d in rubric["dimensions"].items():
            with st.expander(f"{d['name']} · {d['weight']}%"):
                k = f"rb_{rubric_id}_{version}_{key}"
                d["weight"] = st.number_input("Weight %", 0, 100, d["weight"], key=k + "w")
                d["definition"] = st.text_area("Definition", d["definition"], key=k + "d")
                for n, level in enumerate(rubrics.LEVELS):
                    d["anchors"][n] = st.text_input(f"{n + 1} · {level}", d["anchors"][n], key=f"{k}a{n}")
                d["strong_evidence"] = st.text_input("Strong example", d["strong_evidence"], key=k + "s")
                d["weak_evidence"] = st.text_input("Weak example", d["weak_evidence"], key=k + "x")
        note = st.text_input("What changed", max_chars=100)
        if st.form_submit_button("Save as a new version"):
            try:
                st.success(f"Saved and activated version {rubrics.save(rubric, note)}.")
            except ValueError as e:
                st.error(str(e))
    current = next(v for v in saved if v["version"] == version)
    if not current["active"] and st.button("Make this version active"):
        rubrics.activate(rubric_id, version)
        st.rerun()
    if version != 1 and current["active"] and st.button("Deactivate (go back to the built-in version)"):
        rubrics.activate(rubric_id, 1)
        st.rerun()


def _calibration_tab():
    st.caption("Ask experienced interviewers to score the same anonymised answers independently, then compare. "
               "The examples supplied are invented; add real anonymised ones before relying on the result.")
    rubric = rubrics.active(st.selectbox("Rubric", rubrics.ids(), key="cal_id"))
    st.download_button("Download blank scoring sheet", calibration.template(rubric),
                       f"calibration_{rubric['id']}.csv", "text/csv")
    up = st.file_uploader("Upload the sheet with human scores", type="csv", key="cal_file")
    if up and st.button("Compare with AI scores"):
        try:
            rows = calibration.read(up.getvalue(), rubric)
        except (ValueError, UnicodeDecodeError) as e:
            st.error(str(e))
            return
        try:
            with st.spinner("Assessing each answer..."):
                result, failed = calibration.compare(rubric, rows)
        except Exception as e:
            st.error(f"The AI service failed ({type(e).__name__}). No comparison was made.")
            return
        st.dataframe(result)
        if failed:
            st.warning(f"{failed} answer(s) could not be assessed and are not in the figures.")
        st.download_button("Download comparison", reports.to_csv(result), "calibration_result.csv", "text/csv")


def page():
    st.title("Faculty area")
    if not _login():
        return
    tabs = st.tabs(["Assessment policy", "Blackout windows", "Usage summary", "Learning", "Interview rubrics",
                    "Calibration"])
    for tab, render in zip(tabs, (_policy_tab, _blackout_tab, _usage_tab, _learning_tab, _rubrics_tab, _calibration_tab)):
        with tab:
            render()
    if st.button("Sign out"):
        st.session_state.faculty = False
        st.rerun()
