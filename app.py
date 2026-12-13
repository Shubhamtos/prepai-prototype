"""PrepAI prototype UI. No login. Grading and model answers exist only behind an off-by-default switch."""
import streamlit as st

from modules import case_coach, case_interview_simulator as sim
from modules import assessor, mock_interviewer, privacy, project_storyteller, reports

st.set_page_config(page_title="PrepAI prototype", page_icon="🎓")

USAGE = "Usage summary (RA view)"
# label -> (module, picker label, how to list choices, intro, summary heading)
MODULES = {
    "Case Coach": (case_coach, "Case", case_coach.list_cases,
                   "Paste your draft case analysis below. The coach will ask questions; it will not write or grade it.",
                   "Gaps still open"),
    "Case Interview Simulator": (sim, "Case prompt", sim.list_prompts,
                                 "A case-style practice interview. Structure your approach before asking for data.",
                                 "Coaching notes"),
    "Project Storyteller": (project_storyteller, "Story type", project_storyteller.list_prompts,
                            "Rehearse how you present your own work. The coach will not write the story for you.",
                            "Coaching notes"),
    "Mock Interviewer": (mock_interviewer, "Interview type", mock_interviewer.list_prompts,
                         "A behavioural or role-specific mock interview.", "Coaching notes"),
}
DRAFT_RUBRIC = (project_storyteller, mock_interviewer)


def pretty(name: str) -> str:
    return name.replace("_", " ").capitalize()


def ask_model(call):
    """Runs a model call; shows a plain message instead of a traceback if it fails."""
    try:
        with st.spinner("Thinking..."):
            return call()
    except Exception as e:
        st.error(f"The coach could not answer ({type(e).__name__}). Wait a minute and try again.")
        return None


def show_usage():
    st.title("Usage summary")
    st.caption("Counted from the session log. No names, no transcripts, no grades. "
               "Review before using it in any report.")
    rows = reports.usage_summary(reports.read_log())
    if not rows:
        st.info("No sessions logged yet.")
        return
    st.table(rows)
    st.download_button("Download CSV", reports.to_csv(rows), "prepai_usage.csv", "text/csv")
    st.caption("On free hosting the log is cleared when the app restarts.")


with st.sidebar:
    module_label = st.selectbox("Module", list(MODULES) + [USAGE])

if module_label == USAGE:
    show_usage()
    st.stop()

mod, picker, list_choices, intro, summary_heading = MODULES[module_label]

with st.sidebar:
    choice = st.selectbox(picker, list_choices(), format_func=pretty)
    assist = mod is case_coach and st.toggle("Allow model answer and grade", value=False)
    st.caption("Practice grades are shown on screen and not stored." if assist
               else "Coaching only. No grades are given or stored.")
    start = st.button("Start new session")
    end = st.button("End session")

st.title("PrepAI prototype")

key = (module_label, choice)
if start or st.session_state.get("key") != key:
    st.session_state.key = key
    st.session_state.chat = []
    st.session_state.summary = None
    st.session_state.session = mod.build_session(choice) if choice else None

session = st.session_state.session
if session is None:
    st.info("No prompts found for this module.")
    st.stop()

st.write("Paste your draft case analysis below. You can also ask for a model answer or a practice grade."
         if assist else intro)
if assist:
    st.warning("Model answer and grade are on. Do not submit a model answer as your own work. "
               "The session record will show that you used it.")
st.caption("Do not type names of employers, clients or people. Common identifiers are removed "
           "before the model sees your text, but not every name can be caught.")
if mod in DRAFT_RUBRIC:
    st.caption("This module's rubric is a draft, not yet agreed with faculty.")
if mod is case_coach:
    with st.expander("Case summary and what the coach checks"):
        st.markdown(case_coach.load_case_knowledge(choice)["case_summary"])
        st.markdown("**Rubric:** " + " · ".join(f"{k} {v}" for k, v in session.rubric.items()))

# Interview-style modules open with a question; Case Coach waits for the student's draft.
if mod is not case_coach and not st.session_state.chat and st.session_state.summary is None:
    reply = ask_model(lambda: session.open(mod.KICKOFF))
    if reply is not None:
        st.session_state.chat.append(("assistant", reply))

for role, text in st.session_state.chat:
    with st.chat_message(role):
        st.markdown(text)

if assist and st.session_state.summary is None:
    left, right = st.columns(2)
    request = None
    if left.button("Write model answer"):
        request = ("Show me a model answer.", assessor.model_answer)
    if right.button("Grade my draft"):
        if session.turn:
            request = ("Grade my draft.", assessor.grade)
        else:
            st.info("Send your draft first.")
    if request:
        reply = ask_model(lambda: request[1](session))
        if reply is not None:
            st.session_state.chat += [("user", request[0]), ("assistant", reply)]
            st.rerun()

if st.session_state.summary is None and end:
    if not session.turn:
        st.info("Nothing to summarise yet.")
    else:
        result = ask_model(session.end)
        if result is not None:
            st.session_state.summary = result["summary"]

if st.session_state.summary is not None:
    st.subheader(summary_heading)
    st.markdown(st.session_state.summary or "_Nothing recorded._")
    st.download_button("Download session record", reports.session_record(session, module_label),
                       f"prepai_session_{session.session_id}.txt")
    st.caption("Start a new session to continue practising.")
elif text := st.chat_input("Your message"):
    clean, removed = privacy.redact(text)
    with st.chat_message("user"):
        st.markdown(clean)
    with st.chat_message("assistant"):
        reply = ask_model(lambda: session.send(clean))
        if reply is not None:
            st.markdown(reply)
    if reply is not None:
        st.session_state.chat += [("user", clean), ("assistant", reply)]
    if removed:
        st.warning("Removed before sending: " + ", ".join(removed) + ".")
