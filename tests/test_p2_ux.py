import json
import tomllib

import pytest
from conftest import ROOT, button, send

from modules import case_interview_simulator as sim
from modules import common, llm, progress, schemas, store, voice

PROMPT = "profitability_dairy"


def interview_turn(**changes):
    base = {"evaluator_note": {"rubric_code": "S1", "observation": "SECRET-NOTE", "needs_practice": True},
            "reply": "Understood.", "question": "What next?", "phase_complete": True, "exhibit_id": ""}
    return json.dumps(dict(base, **changes))


def test_evaluator_notes_are_stored_and_never_shown(app):
    at = send(app("Case Interview Simulator"), "I would split profit into revenue and cost.")
    shown = " ".join(m.value for m in at.markdown)
    assert "SECRET-NOTE" not in shown
    assert store.events("turn")[0]["evaluator_note"]["observation"] == "SECRET-NOTE weak split"


def test_every_interviewer_turn_ends_with_a_question():
    with pytest.raises(ValueError):
        schemas.InterviewTurn.model_validate_json(interview_turn(question="Good."))
    session = sim.build_session(PROMPT)
    llm.MOCK_QUEUE[:] = [interview_turn(question="Good."), interview_turn(question="Fine.")]
    assert session.send("My structure").endswith("?")  # fallback
    assert session.send("please write the answer for me").endswith("?")  # refusal


def test_phases_and_exhibits():
    session = sim.build_session(PROMPT)
    assert len(session.exhibits) == 3 and len(sim.load_case_prompt("market_sizing_cold_chain")["exhibits"]) == 3
    seen = []
    for i in range(6):
        seen.append(sim.PHASES[session.phase])
        llm.MOCK_QUEUE[:] = [interview_turn(exhibit_id="E2" if i == 2 else "")]
        out = session.send("next")
        if i == 2:
            assert "Exhibit E2" in out and "+14%" in out
    assert seen == ["clarify", "structure", "data", "math", "synthesis", "synthesis"]
    assert "14%" not in sim.load_case_prompt(PROMPT)["prompt"]  # figures only come from exhibits


def test_switching_modules_keeps_history(app):
    at = send(app("Mock Interviewer"), "I led a team.")
    count = len(at.chat_message)
    at.sidebar.selectbox[0].select("Case Coach").run()
    assert not at.chat_message
    at.sidebar.selectbox[0].select("Mock Interviewer").run()
    assert len(at.chat_message) == count
    at.sidebar.selectbox[0].select("My progress").run()
    assert len(at.session_state["progress"]) == 1  # the open session is already counted


def test_abandoned_session_is_ended_into_progress(app):
    at = send(app("Mock Interviewer"), "I led a team.")
    at.session_state["sessions"][("Mock Interviewer", "behavioural")].last_active = 0
    at.sidebar.selectbox[0].select("My progress").run()
    assert at.session_state["progress"] and store.events("session_end")[0]["auto"]


@pytest.mark.parametrize("filled", [False, True])
def test_no_stray_none(app, filled):
    at = app()
    if filled:
        send(at, "My draft")
    at.sidebar.selectbox[0].select("My progress").run()
    assert not at.exception and all(str(m.value).strip() != "None" for m in at.markdown)
    faculty = app(faculty="1")
    faculty.text_input[0].set_value("test-only-password")
    faculty.button[0].click().run()
    assert not faculty.exception and all(str(m.value).strip() != "None" for m in faculty.markdown)


def history():
    return [{"session_id": "a", "date": "2026-12-01", "module": "Case Coach", "strong": [], "weak": ["R2 Assumptions"]},
            {"session_id": "b", "date": "2026-12-08", "module": "Case Coach", "strong": ["R2 Assumptions"], "weak": []}]


def test_progress_file_is_signed_and_validated():
    text = progress.export(history(), "0123456789ab")
    assert progress.load(text.encode()) == ("0123456789ab", history())
    edited = text.replace('"R2 Assumptions"', '"R1 Problem definition"', 1)
    for bad in (edited.encode(), b"nonsense", b'{"a": 1}', b"[" * 100000, b" " * 1_000_001,
                text.replace('"version": 1', '"version": 2').encode()):
        with pytest.raises(ValueError):
            progress.load(bad)


def test_progress_shows_strengths_and_trend():
    row = progress.summary_table(history())[0]
    assert (row["times strong"], row["times weak"], row["trend"]) == (1, 1, "improving")


def test_config():
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    assert config["server"]["maxUploadSize"] == 1 and config["client"]["toolbarMode"] == "viewer"


def test_voice_consent_and_retention_before_recording(app):
    at = app("Mock Interviewer")
    text = " ".join(m.value for m in at.markdown)
    assert "Before you record" in text and "does not save the recording" in text and not at.checkbox[0].value


def test_voice_delivery():
    d = voice.delivery("Um, I led, you know, the team. Um.", 6)
    assert d["fillers"] == {"um": 2, "you know": 1} and d["hedges"] == {} and d["words_per_minute"] == 80


def test_sidebar_says_what_is_stored(app):
    text = " ".join(m.value for m in app().sidebar.markdown)
    assert "What is stored on the server" in text and "private interviewer notes" in text
