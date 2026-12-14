import json

import pytest
from conftest import button, send

from modules import llm, restructure, schemas

QUESTION = "Tell me about a problem you fixed."
ANSWER = "I mapped the handover and agreed one checklist. Missed tasks fell from 6 a week to 1."


def reply(result_text):
    return {"framework": "STAR", "parts": [{"name": n, "text": t} for n, t in (
        ("Situation", "Tasks were missed at handover."), ("Task", "[your responsibility]"),
        ("Action", "I mapped the handover and agreed one checklist."), ("Result", result_text))],
        "add": ["The time period"]}


def test_uses_the_answer_and_leaves_blanks():
    llm.MOCK_QUEUE.append(json.dumps(reply("Missed tasks fell from 6 a week to 1.")))
    text = restructure.build(QUESTION, ANSWER)
    assert "STAR order" in text and "[your responsibility]" in text and "from 6 a week to 1" in text


def test_a_made_up_figure_is_never_shown():
    llm.MOCK_QUEUE.extend([json.dumps(reply("We saved 40 lakh."))] * 2)
    assert restructure.build(QUESTION, ANSWER) == ""
    with pytest.raises(ValueError):
        restructure.check(schemas.StructuredAnswer.model_validate(reply("Down 75%.")), QUESTION, ANSWER)


def test_mock_interview_shows_it_and_case_interview_does_not(app):
    at = send(app("Mock Interviewer"), ANSWER)
    session = at.session_state.sessions[("Mock Interviewer", "behavioural")]
    assert any(role == "structure" for role, _ in session.history) and session.structured
    assert any("structure that answer" in e.label for e in at.expander) and not at.exception
    at = send(app("Case Interview Simulator"), "I would first ask about the objective.")
    case = next(iter(at.session_state.sessions.values()))
    assert not any(role == "structure" for role, _ in case.history)
