"""The Resume Griller tab: upload, review, attention map, setup, interview, scorecard and practice plan.
The CV lives only in this browser session's memory. Nothing from it is written to disk or the database."""
import streamlit as st

from modules import camera, cv, griller, guard, llm, privacy, ui

MODULE = "Resume Griller"
KEY = (MODULE, "cv")
STEPS = ["upload", "review", "map", "setup", "interview"]
TITLES = ["1 · Upload", "2 · Check the text", "3 · Attention map", "4 · Set up", "5 · Interview and scorecard"]
LEVELS = ["Fresher", "0-2 years", "2-5 years", "5-10 years", "10+ years"]
CONSENT = ("Your CV is held only in this browser session and is not written to disk or a database. Lines you keep, with "
           "names and contact details removed, and your answers are sent to Google's Gemini service; on the free tier "
           "Google may keep them and use them to improve its products. Use this for practice, not for hiring decisions.")
EXERCISES = {
    "G1": "For each claim, write three sentences: what you decided, what you did, and what others did.",
    "G2": "For each figure, note the baseline, the formula, the assumptions and whether it was realised or projected.",
    "G3": "Explain your method to a colleague in two minutes, then name one alternative and why you rejected it.",
    "G4": "Prepare one story each on conflict, resistance and failure, ending with what you changed.",
    "G5": "State the money, the trade-off and what it would take to scale each project.",
}


def clear():
    """Deletes the CV, the interview and anything derived from them from this session."""
    for name in ("cv", "weak_areas"):
        st.session_state.pop(name, None)
    st.session_state.sessions.pop(KEY, None)
    st.session_state.cv_upload = st.session_state.get("cv_upload", 0) + 1  # empties the uploader


def _go(step: str):
    st.session_state.cv["step"] = step
    st.rerun()


def _upload(app):
    st.subheader("Upload your CV")
    st.caption(CONSENT)
    agreed = st.checkbox("I agree, and this is my own CV", key="cv_consent")
    up = st.file_uploader("CV (PDF or DOCX)", type=["pdf", "docx"], max_upload_size=5,
                          key=f"cv_file_{st.session_state.get('cv_upload', 0)}")
    pasted = st.text_area("Or paste the text of your CV", max_chars=12000, height=160, key="cv_text")
    if not agreed:
        return
    scanned = st.session_state.get("cv_scanned")
    if st.button("Read my CV", type="primary", disabled=not (up or pasted.strip())):
        try:
            text = cv.read_text(up.name, up.getvalue()) if up else pasted
        except ValueError as e:
            st.error(str(e))
            return
        if up and not text:
            st.session_state.cv_scanned = scanned = up.file_id
        else:
            _store(text)
    if up and scanned == up.file_id:
        if st.checkbox(ui.UPLOAD_CONSENT, key="cv_scan_consent") and st.button("Read the scanned pages"):
            text = app.ask_model(lambda: llm.read_document(up.getvalue(), "application/pdf"))
            if text:
                _store(text)


def _store(text: str):
    rows = cv.parse(text)
    if sum(r["include"] for r in rows) < 3:
        st.error("Too little text was found. Check the file, or paste the text.")
        return
    st.session_state.cv = {"step": "review", "rows": rows, "claims": [], "target": {}, "keep": False, "focus": None}
    st.session_state.sessions.pop(KEY, None)
    st.rerun()


def _review(app, data):
    st.subheader("Check what was read")
    st.caption("Fix anything wrong, move lines to the right section, and untick what the interviewer should not use. "
               "Lines before the first heading are unticked because they usually hold your name and contacts.")
    rows = st.data_editor(
        data["rows"], num_rows="dynamic", use_container_width=True, hide_index=True, key="cv_editor",
        column_config={"id": st.column_config.TextColumn("Line", disabled=True),
                       "include": st.column_config.CheckboxColumn("Use", default=True),
                       "section": st.column_config.SelectboxColumn("Section", options=cv.SECTIONS, default="Other"),
                       "text": st.column_config.TextColumn("Text from your CV", width="large")},
        column_order=["include", "section", "text", "id"])
    st.markdown("**Who is interviewing you?** (optional, used to rank what matters)")
    one, two = st.columns(2)
    target = {"role": one.text_input("Target role", max_chars=80, value=data["target"].get("role", "")),
              "industry": two.text_input("Industry", max_chars=80, value=data["target"].get("industry", "")),
              "company": one.text_input("Target company", max_chars=80, value=data["target"].get("company", "")),
              "level": two.selectbox("Experience level", LEVELS,
                                     index=LEVELS.index(data["target"].get("level", LEVELS[2])))}
    keep = st.checkbox("Let the interviewer see employer and college names", value=data["keep"])
    fixed, used = [], {r.get("id") for r in rows}
    for r in rows:  # lines the candidate added have no id yet
        if not (r.get("text") or "").strip():
            continue
        line = r.get("id") or next(f"L{n}" for n in range(1, 500) if f"L{n}" not in used)
        used.add(line)
        fixed.append({"id": line, "section": r.get("section") or "Other", "text": r["text"],
                      "include": r.get("include") is not False})
    lines = cv.anonymise(fixed, keep)
    if privacy.looks_confidential("\n".join(lines.values())):
        st.warning(privacy.CONFIDENTIAL_WARNING)
    with st.expander("The model will see", expanded=False):
        st.code("\n".join(f"[{i}] {t}" for i, t in lines.items()), language=None, wrap_lines=True)
    if st.button("Build my interviewer attention map", type="primary", disabled=not lines):
        sections = {r["id"]: r["section"] for r in fixed}
        claims = app.ask_model(lambda: griller.attention_map(lines, sections, target, cv.gaps(fixed)))
        if claims:
            data.update(rows=fixed, lines=lines, claims=claims, target=target, keep=keep, focus=None)
            _go("map")
        elif claims is not None:
            st.error("The attention map could not be built. Try again.")


def _map(data):
    st.subheader("Where an interviewer's eye is likely to stop")
    st.caption("Ranked by what is usually skimmed first (current role, numbers, the top of the page) and how much "
               "there is to probe. It is a practice heuristic, not a prediction of any interviewer.")
    for n, c in enumerate(data["claims"], 1):
        with st.expander(f"{n}. {c['attention']} attention · {griller.CATEGORIES[c['category']]} · "
                         f"{c['text'][:70]}", expanded=n <= 3):
            st.markdown(f"> {c['text']}")
            st.write(c["why"])
            if c["cues"]:
                st.caption("Noticed early because " + ", ".join(c["cues"]) + ".")
            st.caption(f"Priority {c['score']}/100 · section: {c['section']}")
    back, forward = st.columns(2)
    if back.button("Back to my CV text"):
        _go("review")
    if forward.button("Set up the interview", type="primary"):
        _go("setup")


def _setup(app, data):
    st.subheader("Set up the interview")
    mode = st.radio("Interviewer", list(griller.MODES), horizontal=True, key="cv_mode",
                    captions=["Constructive", "Demanding", "Persistent, still professional"])
    coverage = st.selectbox("What to cover", list(griller.COVERAGE), key="cv_coverage")
    target = data["target"]
    st.caption("Target: " + (" · ".join(v for v in target.values() if v) or "not given"))
    chosen, note = griller.select(data["claims"], coverage)
    if data.get("focus"):
        chosen = [c for c in data["claims"] if c["line_id"] in data["focus"]] or chosen
        note = "This attempt goes back over the lines you found hardest to defend."
    if note:
        st.info(note)
    back, start = st.columns(2)
    if back.button("Back to the attention map"):
        data["focus"] = None
        _go("map")
    if start.button("Start the interview", type="primary"):
        cv_text = "\n".join(data["lines"].values())
        session = app.ask_model(lambda: griller.GrillSession(chosen, cv_text, mode, coverage, target,
                                                             st.session_state.student_id))
        if session:
            app.prepare(session).history.append(("assistant", session.open()))
            st.session_state.sessions[KEY] = session
            _go("interview")


def _history(session):
    for role, text in session.history:
        if role == "review":
            with st.expander("🎙️ How that answer sounded", expanded=False):
                st.markdown(text)
        else:
            with st.chat_message(role):
                st.markdown(text)


def _interview(app, data, session):
    here = session.current()
    st.caption(f"{session.mode} interview · {session.coverage} · claim "
               f"{session.position + 1 if here else 0} of {len(session.claims)} · difficulty {session.level}/5")
    if here:
        with st.expander("The CV line being tested"):
            st.markdown(f"> {here['text']}")
    _history(session)
    if session.turn and st.button("🏁 Finish and get my CV Defence Scorecard", type="primary"):
        app.finish(session, MODULE)
    if session.pending:
        app.review(session)
    app.voice_answer(session)
    if text := st.chat_input("Answer the interviewer..."):
        if guard.is_takeover(text):
            app.deliver(session, privacy.redact(text)[0])
        app.queue(session, text)
        st.rerun()


def _scorecard(app, data, session):
    st.subheader("CV Defence Scorecard")
    st.caption("How well your answers defended your CV in this practice session. It is not a measure of your "
               "personality or employability, and not a hiring decision.")
    card = session.scorecard
    if card:
        st.metric("CV defence score", f"{session.defence}/100" if session.defence is not None else "–")
        for c in card.criteria:
            if c.score:
                st.progress(c.score / 5, text=f"{c.name}: {c.score}/5")
                st.caption(c.reason)
            else:
                st.caption(f"{c.name}: not tested in this interview. {c.reason}")
    else:
        st.warning("The scores could not be worked out this time. The claim results below are still from your answers.")
    results = session.claim_results()
    for key, title in (("strong", "Strongly defended claims"), ("weak", "Weakly defended claims"),
                       ("unclear", "Unsupported or unclear claims")):
        st.markdown(f"**{title}**")
        st.markdown("\n".join(f"- {t}" for _, t in results[key]) or "_None in this interview._")
    hard = [(r["question"], r) for r in session.records if r["quality"] in ("vague", "cannot_defend")]
    st.markdown("**Questions you struggled with**")
    st.markdown("\n".join(f"- {q}" + (f" (missing: {', '.join(r['missing'][:3])})" if r["missing"] else "")
                          for q, r in hard) or "_None._")
    clashes = [c for r in session.records for c in r["contradictions"]]
    if clashes:
        st.markdown("**Statements that did not agree**")
        st.markdown("\n".join(f"- You said “{c['said']}”, against “{c['conflicts_with']}”." for c in clashes))
    if card and card.wording:
        st.markdown("**Suggested CV wording** (check each against what really happened)")
        for w in card.wording:
            st.markdown(f"- Now: {data['lines'].get(w.line_id, '')}\n  - Try: {w.suggestion}")
    if session.speaking:
        app.show_report(session, MODULE)

    st.subheader("Your practice plan")
    weak = session.points()[1]
    st.session_state.weak_areas = [griller.RUBRIC[c] for c in weak]
    st.markdown("\n".join(f"- **{griller.RUBRIC[c]}:** {EXERCISES[c]}" for c in weak)
                or "No area stood out as weak. Try the next difficulty.")
    if weak:
        st.caption("Your next Mock Interviewer session will also probe: " + ", ".join(st.session_state.weak_areas) + ".")
    if card and card.practice_questions:
        st.markdown("**Recommended practice questions**\n" + "".join(f"\n- {q}" for q in card.practice_questions[:6]))
    attempts = [r for r in st.session_state.progress if r["module"] == MODULE and "speaking" in r
                and "cv_defence" in r["speaking"]]
    if len(attempts) > 1:
        st.markdown("**Across your attempts**")
        st.table([{"attempt": n, "date": r["date"], "CV defence score": r["speaking"]["cv_defence"]}
                  for n, r in enumerate(attempts, 1)])
    again, over = st.columns(2)
    shaky = [i for i, _ in results["weak"] + results["unclear"]]
    if shaky and again.button("Grill me again on the weak claims", type="primary"):
        data["focus"] = shaky
        st.session_state.sessions.pop(KEY)
        _go("setup")
    if over.button("New interview"):
        data["focus"] = None
        st.session_state.sessions.pop(KEY)
        _go("setup")
    st.download_button("Download transcript", ui.transcript(session, MODULE), f"prepai_grill_{session.session_id}.md")


def page(app, start: bool, end: bool):
    """`app` supplies the shared interview helpers from app.py."""
    data = st.session_state.get("cv")
    session = st.session_state.sessions.get(KEY)
    if start and session is not None:
        app.auto_end(KEY, session)
        del st.session_state.sessions[KEY]
        session = None
        data["step"] = "setup"
    step = data["step"] if data else "upload"
    if step == "interview" and session is None:
        step = data["step"] = "setup"
    st.caption("  →  ".join(f"**{t}**" if s == step else t for s, t in zip(STEPS, TITLES)))
    if data:
        st.button("🗑️ Delete my CV and results", on_click=clear)
    if step == "upload":
        _upload(app)
    elif step == "review":
        _review(app, data)
    elif step == "map":
        _map(data)
    elif step == "setup":
        _setup(app, data)
    else:
        session.last_active = app.now()
        if end and session.summary is None:
            app.finish(session, MODULE) if session.turn else st.info("Answer at least one question first.")
        if session.summary is None:
            _interview(app, data, session)
        else:
            _scorecard(app, data, session)
