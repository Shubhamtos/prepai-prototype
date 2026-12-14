"""PrepAI prototype UI. No student login. Faculty set what is allowed per case in the Faculty area."""
import time
import uuid
from types import SimpleNamespace

import streamlit as st

from modules import case_coach, case_interview_simulator as sim
from modules import assessor, camera, dashboard, faculty, griller_ui, guard, interview, llm, mock_interviewer, policy
from modules import evaluator, office, presence, records, restructure, rubrics, student_view
from modules import griller
from modules import privacy, progress, scorecard
from modules import report, reports, ui, voice

st.set_page_config(page_title="PrepAI", page_icon="🎓", layout="wide")

PROGRESS = "My progress"
OFFICE = "Placement Office"
FACULTY = "Faculty area"
TABS = ["Interview questions", "🔥 Resume Griller"]
IDLE_SECONDS = 30 * 60
# label -> (module, picker label, how to list choices, intro, summary heading)
MODULES = {
    "Case Coach": (case_coach, "Case", case_coach.list_cases,
                   "Paste your draft case analysis below. The coach asks questions about it.", "Still open"),
    "Case Interview Simulator": (sim, "Case prompt", sim.list_prompts,
                                 "A case interview in five steps: clarify, structure, data, math, synthesis.",
                                 "Coaching notes"),
    "Mock Interviewer": (mock_interviewer, "Interview type", mock_interviewer.list_prompts,
                         "A behavioural or role-specific mock interview, or a grilling on your own CV.",
                         "Coaching notes"),
}
STORED = ("**What is stored on the server:** date, module, case, a session id and a pseudonym; turn counts and "
          "rubric codes; the coach's short notes on gaps and unsupported claims; private interviewer notes; your "
          "reflection answers, star rating and comment. If your college has added you to its roster and you tick "
          "Share with the Placement Office, your scores are shown to them under your name. Practice scores and their reasons are kept against a fingerprint of the draft, so "
          "the same draft scores the same. For spoken answers, only the ratings. For mock interviews and CV grilling, "
          "the scores, weights and rubric version; quotes from your answers only if you tick that box. Those notes can paraphrase what you wrote.\n\n**Not stored:** your "
          "drafts, messages, pasted text or recordings.")
RETENTION = ("**Before you record.** The recording is sent to Google's Gemini service to be typed out, before "
             "any names can be removed, so do not say any. PrepAI does not save the recording; it stays in this "
             "browser session's memory until you close or refresh the page. Google handles it under the Gemini API "
             "terms, and on the free tier may keep it and use it to improve its products. You see the typed text, "
             "with names removed, before it goes to the coach.")
VIDEO_RETENTION = ("**Before you record with the camera.** Your **video stays in this browser**: it is never uploaded, "
                   "and it is gone when you refresh or close the page unless you download it. It is checked here for "
                   "where you are facing, facial movements such as smiling or tight brows, shoulder posture and hand "
                   "movement, and only those numbers reach PrepAI, which does not store them. With your words and "
                   "voice they give you a delivery confidence rating that only you see. The **sound** is sent to Google's Gemini service to be typed out, before any names "
                   "can be removed, so do not say any; on the free tier Google may keep it and use it to improve its "
                   "products. The analysis tool itself is downloaded from public Google and jsDelivr servers.")


def pretty(name: str) -> str:
    return name.replace("_", " ").capitalize()


def ask_model(call):
    """Runs a model call; shows a plain message instead of a traceback if it fails."""
    try:
        with st.spinner("Thinking..."):
            return call()
    except interview.AssessmentFailed:
        st.error("The AI service could not assess that answer, so no score was given. Nothing was lost: try that step again.")
    except policy.NotAllowed:
        st.info("Faculty have switched that off for this case.")
    except Exception as e:
        st.error(f"The coach could not answer ({type(e).__name__}). Wait a minute and try again.")
    return None


def record(session, label: str, strong: list, weak: list):
    if session.turn:
        row = progress.entry(session, label, strong, weak)
        st.session_state.progress = progress.upsert(st.session_state.progress, row)


def auto_end(key, session):
    """Closes a session that was replaced or left alone, without a model call."""
    if session.summary is None and session.turn:
        if isinstance(session, interview.InterviewSession):
            session.end(auto=True)  # no model call; keeps the scores in progress
            record(session, key[0], *session.points())
            session.summary = "This session was closed automatically."
            return
        strong, weak = session.points()
        session.log("session_end", turns=session.turn, strong=strong, weak=weak, auto=True,
                    **({"open_before": session.turns[0].open_gaps, "open_after": session.turns[-1].open_gaps}
                       if hasattr(session.turns[-1], "open_gaps") else {}))
        record(session, key[0], strong, weak)
        session.summary = "This session was closed automatically."


def prepare(session):
    session.history, session.summary, session.pending, session.reflected = [], None, None, False
    session.speaking, session.ended = [], None
    session.structured = []
    session.last_active = session.started = time.time()
    return session


def own_case_form():
    """Takes the student's own case. Only the redacted text is kept, in this browser session."""
    st.subheader("Add your case")
    st.caption("Paste the case, or upload a PDF with selectable text (first 30 pages). Names and employers are "
               "removed, and the rest is sent to Google's Gemini service. The case is not saved on the server.")
    up = st.file_uploader("Case PDF", type=["pdf"], max_upload_size=ui.MAX_UPLOAD_MB, key="case_pdf")
    if up is not None and st.session_state.get("case_file") != up.file_id:
        st.session_state.case_file = up.file_id
        try:
            text = ui.read_upload(up.name, up.getvalue(), pages=30)
        except Exception:  # damaged or password-protected PDF
            text = ""
        if not text:
            st.error("Couldn't read text from that PDF. Paste the case instead.")
        else:
            if len(text) > case_coach.MAX_CASE_CHARS:
                st.warning("The case is long, so only the first part was taken. Check the box below.")
            st.session_state.case_box = text[:case_coach.MAX_CASE_CHARS]
    text = st.text_area("Case text", key="case_box", height=300, max_chars=case_coach.MAX_CASE_CHARS,
                        placeholder="Paste the whole case here...")
    agreed = st.checkbox("I am allowed to share this case with an AI service. It is not licensed or "
                         "confidential material.", key="case_ok")
    if st.button("Use this case", type="primary"):
        if len(text.strip()) < 200:
            st.info("Paste the case first: a few paragraphs at least.")
        elif not agreed:
            st.info("Tick the box to confirm you may share it.")
        else:
            st.session_state.own_case = privacy.redact(text.strip())[0]
            st.rerun()


def queue(session, text: str, spoken: dict = None):
    """Holds the redacted text until the student has seen exactly what will be sent."""
    clean, removed = privacy.redact(text)
    session.pending = {"raw": text, "clean": clean, "removed": removed, "spoken": spoken}


def assessed(session) -> bool:
    """Interviews whose content is scored by the rubric engine."""
    return isinstance(session, (interview.InterviewSession, griller.GrillSession))


def deliver(session, clean: str, spoken: dict = None, own_work: bool = True):
    question = next((text for role, text in reversed(session.history) if role == "assistant"), "")
    counted = session.turn
    reply = ask_model(lambda: session.send(clean, own_work))
    if reply is None:
        return
    realistic = getattr(session, "realistic", False)
    session.history.append(("user", clean))
    if getattr(session, "feedback", None):
        session.history.append(("feedback", scorecard.question_markdown(session.feedback, follow_up=False)))
        session.feedback = None
    session.history.append(("assistant", reply))
    if spoken and session.turn > counted:  # not for a refused or failed message
        with st.spinner("Reviewing how you answered..."):
            text, scores = voice.review(question, clean, spoken["delivery"],
                                        f"{session.module}: {session.case_name}".replace("_", " "),
                                        judge=not assessed(session))
        if "camera" in spoken:
            text += "\n\n" + camera.describe(spoken["camera"])
        if spoken.get("audio_problems"):
            text += "\n\n**Sound:** " + ", ".join(spoken["audio_problems"]) + "."
        rating = presence.assess([{**scores, "camera": spoken.get("camera"), "volume_fade": spoken.get("volume_fade"),
                                   "audio_problems": spoken.get("audio_problems", [])}])
        text += "\n\n" + presence.markdown(rating)
        if not realistic:
            session.history.insert(len(session.history) - 1, ("review", text))
        scores["audio_problems"] = spoken.get("audio_problems", [])
        scores["camera"] = spoken.get("camera")
        scores["volume_fade"] = spoken.get("volume_fade")
        session.speaking.append(scores)
        # only the ratings are stored; camera numbers stay in this browser session
        session.log("speaking", **{k: scores[k] for k in ("structure", "relevance", "clarity", "fluency") if k in scores})
    if assessed(session) and own_work and session.turn > counted:
        with st.spinner("Structuring your answer..."):
            better = restructure.build(question, clean)
        if better:
            session.structured.append((question, better))
            if not realistic:  # a realistic interview shows nothing until the end
                session.history.insert(len(session.history) - 1, ("structure", better))
    session.pending = None
    st.rerun()


def show_structured(session):
    """For realistic mode, where nothing was shown during the interview."""
    if getattr(session, "realistic", False) and session.structured:
        st.subheader("How your answers could be structured")
        for question, text in session.structured:
            with st.expander(question):
                st.markdown(text)


def review(session):
    """The preview step: nothing reaches the model until Send is pressed."""
    pending = session.pending
    with st.container(border=True):
        if privacy.looks_confidential(pending["raw"]):
            st.warning(privacy.CONFIDENTIAL_WARNING)
        st.markdown("**The model will see:**")
        st.code(pending["clean"], language=None, wrap_lines=True)
        if pending["removed"]:
            st.caption("Removed: " + ", ".join(pending["removed"]) + ".")
        send, edit = st.columns(2)
        if edit.button("Discard and rewrite"):
            session.pending = None
            st.rerun()
        if send.button("Send this", type="primary"):
            deliver(session, pending["clean"], pending["spoken"])


def spoken_answer(session, data: bytes, seen=False):
    """Types out a recording and holds it for preview. `seen` is False when the camera wasn't used."""
    text = ask_model(lambda: llm.transcribe(data))
    if text is None:
        return
    if not text:
        st.info("No speech was heard. Record again.")
        return
    spoken = {"delivery": voice.delivery(text, voice.seconds(data), voice.long_pauses(data)),
              "audio_problems": voice.audio_quality(data), "volume_fade": voice.volume_fade(data)}
    if seen is not False:
        spoken["camera"] = seen
    queue(session, text, spoken)
    st.rerun()


def voice_answer(session):
    with st.expander("🧭 How to come across in the real interview"):
        st.markdown(presence.guide())
    with st.expander("🎙️ Answer by voice or video", expanded=st.session_state.get("voice_ok", False)):
        st.caption("After each spoken answer you get feedback; finishing the interview gives a full performance report. "
                   "The structure that fits the question is picked for you.")
        with_camera = st.radio("Answer with", ["Microphone only", "Camera and microphone"], horizontal=True,
                               key="answer_mode") == "Camera and microphone"
        st.markdown(VIDEO_RETENTION if with_camera else RETENTION)
        if not st.checkbox("I have read this and agree to record", key="voice_ok"):
            return
        if with_camera:
            payload = camera.recorder(session.session_id)
            if payload:
                try:
                    data, seen = camera.parse(payload)
                except ValueError as e:
                    st.info(str(e))
                    return
                spoken_answer(session, data, seen)
            return
        audio = st.audio_input("Record your answer", key=f"audio_{session.session_id}_{session.turn}")
        if audio and st.button("Type out my recording"):
            spoken_answer(session, audio.getvalue())


def share_case_interview(session):
    """For students sharing with the Placement Office, a finished case interview is scored on the consulting rubric."""
    if session.student_id not in records.consented() or not session.student_texts:
        return
    rules = rubrics.active("consulting")

    def assess():
        return evaluator.assess(rules, f"Case interview: {pretty(session.case_name)}", "\n".join(session.student_texts),
                                "case interview", {}, category="consulting_case")

    result = ask_model(assess)
    if result:
        interview.save(session.student_id, session.session_id, "question",
                       {**interview.stored_record(result, rules, False), "module": "Case Interview Simulator"})


def finish(session, label: str):
    result = ask_model(session.end)
    if result is None:
        return
    session.summary, session.pending = result["summary"], None
    session.ended = time.time()
    record(session, label, result["strong"], result["weak"])
    if label == "Case Interview Simulator":
        share_case_interview(session)
    st.rerun()


def show_delivery(session):
    """Delivery and camera observations, kept apart from the content score and never part of it."""
    data = report.build(session.speaking, (session.ended - session.started) / 60)
    st.subheader("Delivery (not part of your score)")
    words = sum(a.get("words", 0) for a in session.speaking)
    facts = {k: data["facts"][k] for k in ("Pace across answers", "Filler words", "Long pauses", "Self-corrections")}
    facts["Average answer"] = f"{round(data['spoken_minutes'] * 60 / data['answers'])} seconds, {round(words / data['answers'])} words"
    facts["Signposting phrases"] = str(sum(a.get("signposts", 0) for a in session.speaking))
    st.markdown("\n".join(f"- {k}: {v}" for k, v in facts.items()))
    seen = [a["camera"] for a in session.speaking if a.get("camera")]
    if seen:
        st.markdown(camera.describe(seen[-1]))
    st.markdown(presence.markdown(presence.assess(session.speaking)))
    st.markdown(presence.comparison(session.speaking))


def show_report(session, label: str):
    data = report.build(session.speaking, (session.ended - session.started) / 60)
    st.subheader("Mock Interview Performance Report")
    st.caption("Practice scores, not a faculty grade or a hiring judgement. Spoken answers only: "
               f"{data['answers']} in this session.")
    overall, duration, speaking = st.columns(3)
    overall.metric("Overall practice score", f"{data['overall']}/100" if data["overall"] is not None else "–")
    duration.metric("Interview duration", f"{data['minutes']} min")
    speaking.metric("Time speaking", f"{data['spoken_minutes']} min")
    st.markdown("**Performance breakdown**")
    for name, score in data["scores"].items():
        if score is None:
            st.caption(f"{name}: not measured")
        else:
            note = " (not counted in the overall score)" if name == "Non-verbal presentation" else ""
            st.progress(score / 100, text=f"{name}: {score}/100{note}")
    st.markdown(report.markdown(data))
    confidence = (presence.markdown(presence.assess(session.speaking)) + "\n\n"
                  + presence.comparison(session.speaking))
    st.markdown(confidence)
    st.download_button("Download report", report.document(data, label) + "\n" + confidence + "\n",
                       f"prepai_report_{session.session_id}.md")


def show_progress():
    st.title("My progress")
    st.caption("Strengths and weak points from your sessions. There is no login: download the file to keep your "
               "history, and upload it next time. An edited file is rejected.")
    for key, session in st.session_state.sessions.items():  # sessions still open count too
        if session.summary is None:
            record(session, key[0], *session.points())
    upload = st.file_uploader("Upload your progress file", type="json")
    if upload:
        try:
            sid, rows = progress.load(upload.getvalue())
            st.session_state.progress = progress.merge(st.session_state.progress, rows)
            st.session_state.student_id = sid
        except ValueError as e:
            st.error(str(e))
    history = st.session_state.progress
    student_view.show(st.session_state.student_id)
    dashboard.show(history)
    if not history:
        st.info("Nothing yet. Practise in any module and come back.")
        return
    rows = progress.summary_table(history)
    weak = [r for r in rows if r["times weak"]]
    if weak:
        st.success(f"Practise next: {weak[0]['rubric point']} ({weak[0]['module']}).")
    st.table(rows)
    spoken = [{"date": r["date"], "module": r["module"], **r["speaking"]} for r in history if r.get("speaking")]
    if spoken:
        st.subheader("Scores, session by session")
        st.caption("overall and cv_defence are out of 100; the rest are out of 5.")
        st.table(spoken)
    st.write(f"Sessions recorded: {len(history)}")
    st.download_button("Download progress file", progress.export(history, st.session_state.student_id),
                       "prepai_progress.json", "application/json")


def reflection(session):
    if session.reflected:
        st.caption("Reflection saved.")
        return
    with st.form(f"reflect_{session.session_id}"):
        confidence = st.radio("How confident are you that you can fix the open points? (1 low, 5 high)",
                              [1, 2, 3, 4, 5], index=None, horizontal=True)
        change = st.text_input("What will you do differently next time?", max_chars=300)
        st.markdown("How useful was this session? (optional)")
        stars = st.feedback("stars", key=f"stars_{session.session_id}")
        comment = st.text_input("One line of feedback (optional, no names)", max_chars=300)
        if st.form_submit_button("Save reflection"):
            if confidence is None or not change.strip():
                st.info("Answer both questions.")
            else:
                session.log("reflection", confidence=confidence, change=privacy.redact(change)[0])
                if stars is not None or comment.strip():
                    session.log("feedback", rating=None if stars is None else stars + 1,
                                comment=privacy.redact(comment.strip())[0])
                session.reflected = True
                st.rerun()


for name, value in (("progress", []), ("sessions", {}), ("mock_section", TABS[0]),
                    ("student_id", uuid.uuid4().hex[:12])):
    st.session_state.setdefault(name, value)

def identify():
    """The faculty-issued code that links a student's work across visits, and their sharing choice."""
    code = st.text_input("Pilot code (optional)", help="Links your sessions across visits under a pseudonym.",
                         key="pilot_code")
    if code.strip():
        st.session_state.student_id = progress.student_id(code)
    student_view.consent_box(st.session_state.student_id)


if "office" in st.query_params:
    office.page()
    st.stop()

if "faculty" in st.query_params:
    faculty.page()
    st.stop()

with st.sidebar:
    module_label = st.selectbox("Module", list(MODULES) + [PROGRESS, OFFICE, FACULTY])

for old_key, old in st.session_state.sessions.items():
    if time.time() - old.last_active > IDLE_SECONDS:
        auto_end(old_key, old)

if module_label == OFFICE:  # password protected; also reached at ?office=1
    office.page()
elif module_label == FACULTY:  # password protected; also reached at ?faculty=1
    faculty.page()
elif module_label == PROGRESS:
    with st.sidebar:
        identify()
    show_progress()
else:
    mod, picker, list_choices, intro, summary_heading = MODULES[module_label]

    grilling = mod is mock_interviewer and st.session_state.get("mock_tab", st.session_state.mock_section) == TABS[1]
    with st.sidebar:
        choice = "cv" if grilling else st.selectbox(picker, list_choices(), format_func=pretty)
        allowed = policy.ALLOWED[policy.effective_mode(choice)] if mod is case_coach else set()
        start = st.button("Start new session")
        end = st.button("End session")
        settings_for_interview = None
        if mod is mock_interviewer and not grilling:
            settings_for_interview = (
                st.radio("Feedback", ["Practice (after every answer)", "Realistic (only at the end)"], key="iv_mode"),
                st.text_input("Target role (optional)", max_chars=80, key="iv_role"),
                st.checkbox("Save quotes from my answers with my scores", key="iv_keep",
                            help="Scores are saved either way. Quotes are only saved if you tick this."))
        identify()
        with st.expander("What is stored"):
            st.markdown(STORED)

    ui.header()
    st.write(intro)
    if mod is mock_interviewer:
        st.session_state.mock_section = st.radio(
            "Mock interviewer section", TABS, index=TABS.index(st.session_state.mock_section), horizontal=True,
            key="mock_tab", label_visibility="collapsed")
    if "model_answer" in allowed:
        st.warning("Faculty have allowed a model answer for this case. Do not submit it as your own work. "
                   "The session record will show that you used it.")
    st.caption("Do not type names of employers, clients or people. Names and employers are removed before the "
               "model sees your text, and you check the result first, but not every one can be caught.")
    if not privacy.ner_available():
        st.error("Name detection is not installed, so only patterns and the employer list are being removed.")

    if grilling:
        griller_ui.page(SimpleNamespace(ask_model=ask_model, queue=queue, deliver=deliver, review=review, prepare=prepare,
                                        voice_answer=voice_answer, finish=finish, show_delivery=show_delivery,
                                        auto_end=auto_end, now=time.time), start, end)
        st.stop()

    key = (module_label, choice)
    case_text = ""
    if mod is case_coach and choice == case_coach.OWN:
        with st.sidebar:
            if st.session_state.get("own_case") and st.button("Change case"):
                if key in st.session_state.sessions:
                    auto_end(key, st.session_state.sessions.pop(key))
                del st.session_state["own_case"]
                st.rerun()
        case_text = st.session_state.get("own_case", "")
        if not case_text:
            own_case_form()
            st.stop()
    session = st.session_state.sessions.get(key)
    if start and session is not None:
        auto_end(key, session)
        del st.session_state.sessions[key]
        session = None
    if session is None:
        if not choice:
            st.info("No prompts found for this module.")
            st.stop()
        if mod is mock_interviewer:
            built = interview.InterviewSession(choice, st.session_state.student_id,
                                               st.session_state.get("weak_areas", []))
        elif mod is case_coach:
            built = case_coach.build_session(choice, student_id=st.session_state.student_id, case_text=case_text)
        else:
            built = mod.build_session(choice, student_id=st.session_state.student_id)
        session = prepare(built)
        st.session_state.sessions[key] = session
    session.last_active = time.time()
    if settings_for_interview and not session.turns:  # fixed once the first answer is in
        mode, role, keep = settings_for_interview
        session.realistic, session.keep_evidence = mode.startswith("Realistic"), keep
        session.target_role = privacy.redact(role)[0]

    if mod is mock_interviewer:
        st.caption(f"Scored against: {session.rules['name']}, version {session.rules['version']}. The rubric is a draft "
                   "until faculty have calibrated it.")
    left, right = st.columns([2.3, 1], gap="large")

    with left:
        # Interview-style modules open with a question; Case Coach waits for the student's draft.
        if mod is not case_coach and not session.history and session.summary is None:
            reply = ask_model(lambda: session.open(mod.KICKOFF))
            if reply is not None:
                session.history.append(("assistant", reply))

        if mod is case_coach and not session.history and session.summary is None:
            ui.steps()
            box = f"draft_{session.session_id}"
            ui.upload_draft(box, ask_model)
            draft = st.text_area("Your draft case analysis", key=box, height=220, max_chars=6000,
                                 placeholder="Paste your draft here...")
            st.caption(f"{len(draft.split())} words")
            coach_me, sample = st.columns(2)
            if coach_me.button("🚀 Get coaching", type="primary", disabled=not draft.strip()):
                queue(session, draft.strip())
            if choice != case_coach.OWN:
                sample.button("✨ Try a sample draft",
                              on_click=lambda: st.session_state.update({box: ui.sample_draft(choice)}))

        for role, text in session.history:
            if role == "structure":
                with st.expander("🧩 How to structure that answer", expanded=True):
                    st.markdown(text)
            elif role == "feedback":
                with st.expander("📝 Assessment of that answer", expanded=False):
                    st.markdown(text)
            elif role == "review":  # folded away in the case interview, so it doesn't break the flow
                with st.expander("🎙️ How that answer sounded", expanded=mod is not sim):
                    st.markdown(text)
            else:
                with st.chat_message(role):
                    st.markdown(text)

        if allowed and session.summary is None:
            request = None
            if "model_answer" in allowed and st.button("Write model answer"):
                request = ("Show me a model answer.", assessor.model_answer)
            if "grade" in allowed and st.button("Grade my draft"):
                if session.turn:
                    request = ("Grade my draft.", assessor.grade)
                else:
                    st.info("Send your draft first.")
            if request:
                reply = ask_model(lambda: request[1](session))
                if reply is not None:
                    session.history += [("user", request[0]), ("assistant", reply)]
                    st.rerun()

        if session.summary is None and end:
            if not session.turn:
                st.info("Nothing to summarise yet.")
            else:
                finish(session, module_label)

        if session.summary is not None:
            if assessed(session):
                if session.report:
                    scorecard.show(session.rules, session.report, session.turns, session.target_role, session.session_id)
                if session.speaking:
                    show_delivery(session)
                show_structured(session)
            else:
                if session.speaking:
                    show_report(session, module_label)
                st.subheader(summary_heading)
                st.markdown(session.summary or "_Nothing left open._")
            record_col, transcript_col = st.columns(2)
            record_col.download_button("Download session record", reports.session_record(session, module_label),
                                       f"prepai_session_{session.session_id}.txt")
            transcript_col.download_button("⬇️ Download transcript", ui.transcript(session, module_label),
                                           f"prepai_transcript_{session.session_id}.md")
            reflection(session)
            st.caption("Saved to My progress. Start a new session to continue practising.")
        else:
            if (session.speaking or assessed(session) and session.turn) and st.button(
                    "🏁 Finish interview and get my report", type="primary"):
                finish(session, module_label)
            if session.pending:
                review(session)
            if session.history and session.module in ui.QUICK and not session.pending:
                for column, (name, message) in zip(st.columns(4), ui.QUICK[session.module]):
                    if column.button(name, key=f"quick_{name}", use_container_width=True):
                        deliver(session, message, own_work=False)  # fixed app text: nothing to redact or preview
            if mod is not case_coach:
                voice_answer(session)
            if text := st.chat_input("Reply to your coach..." if mod is case_coach else "Think out loud..."):
                if guard.is_blocked_request(text):  # fixed reply, so nothing needs previewing
                    deliver(session, privacy.redact(text)[0])
                queue(session, text)
                st.rerun()

    with right:
        if assessed(session):
            st.metric("Answers", session.turn)
            st.metric("Difficulty", f"{session.difficulty}/5")
            with st.expander("📋 Rubric"):
                for d in session.rules["dimensions"].values():
                    st.markdown(f"**{d['name']}** ({d['weight']}%): {d['definition']}")
        else:
            ui.side_panel(session)
            with st.expander("📋 Rubric"):
                st.markdown("\n".join(f"- **{k}** {v}" for k, v in session.rubric.items()))
        if mod is case_coach:
            if choice == case_coach.OWN:
                with st.expander("📖 Your case"):
                    st.text(case_text)
            else:
                with st.expander("📖 Faculty case summary"):
                    st.markdown(case_coach.load_case_knowledge(choice)["case_summary"])
