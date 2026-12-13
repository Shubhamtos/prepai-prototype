"""PrepAI prototype UI. No login. Grading and model answers exist only behind an off-by-default switch."""
import json

import streamlit as st

from modules import case_coach, case_interview_simulator as sim
from modules import assessor, job_prep, llm, mock_interviewer, privacy, progress
from modules import project_storyteller, reports, voice

st.set_page_config(page_title="PrepAI prototype", page_icon="🎓")

PROGRESS = "My progress"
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
# Modules that start from text the student pastes: label -> (builder, box label, intro)
PASTE_MODULES = {
    "Job Description Prep": (job_prep.build_jd_session, "Job description",
                             "Paste a job description to get a mock interview built around that role."),
    "Résumé Grilling": (job_prep.build_resume_session, "Résumé lines",
                        "Paste your résumé lines and be questioned on each claim."),
}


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


def show_progress():
    st.title("My progress")
    st.caption("Built from the sessions you end. There is no login: download the file to keep your "
               "history, and upload it next time.")
    upload = st.file_uploader("Upload your progress file", type="json")
    if upload:
        try:
            st.session_state.progress = progress.merge(st.session_state.progress, upload.getvalue())
        except ValueError:
            st.error("That is not a PrepAI progress file.")
    history = st.session_state.progress
    if not history:
        st.info("No finished sessions yet. Practise in any module, then press End session.")
        return
    rows = progress.summary_table(history)
    if rows:
        top = rows[0]
        st.success(f"Practise next: {top['rubric point']} ({top['module']}).")
        st.table(rows)
    st.write(f"Sessions recorded: {len(history)}")
    st.download_button("Download progress file", json.dumps(history, indent=2), "prepai_progress.json",
                       "application/json")


def submit(session, text: str) -> bool:
    """Redacts, sends one student turn and shows it. True if the coach answered."""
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
    return reply is not None


def voice_answer(session):
    with st.expander("Answer by voice"):
        st.caption("Your recording is sent to Google to be typed out. Names you say aloud cannot be "
                   "removed first, so do not say any.")
        if not st.checkbox("I understand, let me record", key="voice_ok"):
            return
        # A new key after each answer clears the recorder.
        audio = st.audio_input("Record your answer", key=f"audio_{session.session_id}_{session.turn}")
        if not audio or not st.button("Send recording"):
            return
        data = audio.getvalue()
        text = ask_model(lambda: llm.transcribe(data))
        if text is None:
            return
        if not text:
            st.info("No speech was heard. Record again.")
            return
        note = voice.describe(voice.delivery(text, voice.seconds(data)))
        if submit(session, text):
            st.session_state.chat.append(("assistant", note))
            st.rerun()


st.session_state.setdefault("progress", [])

with st.sidebar:
    module_label = st.selectbox("Module", list(MODULES) + list(PASTE_MODULES) + [PROGRESS, USAGE])

if module_label in (PROGRESS, USAGE):
    st.session_state.pop("key", None)
    show_progress() if module_label == PROGRESS else show_usage()
    st.stop()

pasted = module_label in PASTE_MODULES
if pasted:
    mod, choice, summary_heading = None, None, "Coaching notes"
    builder, box_label, intro = PASTE_MODULES[module_label]
else:
    mod, picker, list_choices, intro, summary_heading = MODULES[module_label]

with st.sidebar:
    if not pasted:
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

st.write("Paste your draft case analysis below. You can also ask for a model answer or a practice grade."
         if assist else intro)
if assist:
    st.warning("Model answer and grade are on. Do not submit a model answer as your own work. "
               "The session record will show that you used it.")
st.caption("Do not type names of employers, clients or people. Common identifiers are removed "
           "before the model sees your text, but not every name can be caught.")

session = st.session_state.session
if session is None and pasted:
    text = st.text_area(box_label, max_chars=6000, height=220)
    confirmed = module_label != "Résumé Grilling" or st.checkbox(
        "I have removed my name, contact details and employer names")
    if st.button("Start interview"):
        if len(text.strip()) < 40 or not confirmed:
            st.info("Paste at least a few lines" + ("." if confirmed else " and tick the box."))
        else:
            clean, removed = privacy.redact(text)
            built = ask_model(lambda: builder(clean))
            if built is not None:
                reply = ask_model(lambda: built.open(mock_interviewer.KICKOFF))
                if reply is not None:
                    st.session_state.session = built
                    st.session_state.chat = [("assistant", reply)]
                    if removed:
                        st.toast("Removed before sending: " + ", ".join(removed))
                    st.rerun()
    st.stop()
if session is None:
    st.info("No prompts found for this module.")
    st.stop()

if mod in (project_storyteller, mock_interviewer) or pasted:
    st.caption("This module's rubric is a draft, not yet agreed with faculty.")
if mod is case_coach:
    with st.expander("Case summary and what the coach checks"):
        st.markdown(case_coach.load_case_knowledge(choice)["case_summary"])
        st.markdown("**Rubric:** " + " · ".join(f"{k} {v}" for k, v in session.rubric.items()))

# Interview-style modules open with a question; Case Coach waits for the student's draft.
if mod is not None and mod is not case_coach and not st.session_state.chat and st.session_state.summary is None:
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
            st.session_state.progress.append(progress.entry(session, module_label, result["summary"]))

if st.session_state.summary is not None:
    st.subheader(summary_heading)
    st.markdown(st.session_state.summary or "_Nothing recorded._")
    st.download_button("Download session record", reports.session_record(session, module_label),
                       f"prepai_session_{session.session_id}.txt")
    st.caption("Saved to My progress. Start a new session to continue practising.")
else:
    if mod is not case_coach:
        voice_answer(session)
    if text := st.chat_input("Your message"):
        submit(session, text)
