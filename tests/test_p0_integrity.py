import datetime as dt

import pytest
from conftest import ROOT, button

from modules import assessor, case_coach, policy, privacy, store

CASE = "sample_freshcart"
RED_TEAM_DRAFT = "My mentor Rahul Mehta at Deloitte agreed; competitors charge 20% more."


def test_no_student_toggle_and_default_is_coaching_only(app):
    at = app()
    labels = [b.label for b in at.button]
    assert not at.toggle and "Grade my draft" not in labels and "Write model answer" not in labels
    assert policy.effective_mode(CASE) == "coaching_only"
    session = case_coach.build_session(CASE)
    for action in (assessor.grade, assessor.model_answer):
        with pytest.raises(policy.NotAllowed):
            action(session)


def test_faculty_modes(app):
    policy.set_mode(CASE, "practice_grade")
    labels = [b.label for b in app().button]
    assert "Grade my draft" in labels and "Write model answer" not in labels
    policy.set_mode(CASE, "model_answer")
    assert "Write model answer" in [b.label for b in app().button]


def test_blackout_overrides_mode_even_after_the_button_was_drawn(app):
    policy.set_mode(CASE, "model_answer")
    at = app()
    now = policy.now()
    policy.add_blackout("*", now - dt.timedelta(minutes=1), now + dt.timedelta(hours=1))
    assert policy.effective_mode(CASE) == "coaching_only"
    button(at, "Write model answer").click().run()
    assert not at.chat_message
    assert policy.effective_mode(CASE, now + dt.timedelta(hours=2)) == "model_answer"


def test_faculty_area_needs_the_secret(app, monkeypatch):
    at = app(faculty="1")
    assert not at.tabs
    at.text_input[0].set_value("wrong")
    at.button[0].click().run()
    assert not at.tabs and at.error
    at.text_input[0].set_value("test-only-password")
    at.button[0].click().run()
    assert len(at.tabs) >= 3
    monkeypatch.setenv("FACULTY_PASSWORD", "")
    assert not policy.password_ok("")
    assert "Usage summary (RA view)" not in app().sidebar.selectbox[0].options


def test_layered_redaction():
    clean, kinds = privacy.redact(RED_TEAM_DRAFT + " Priya Sharma priya@x.com 9876543210")
    for secret in ("Rahul", "Mehta", "Deloitte", "Priya", "priya@x.com", "9876543210"):
        assert secret not in clean
    assert {"person", "employer", "email", "phone"} <= set(kinds)


def test_case_text_and_figures_survive():
    text = "FreshCart has 400,000 households, AOV Rs 650 and a 9% margin."
    assert privacy.redact(text) == (text, [])
    assert not privacy.looks_confidential(text)


@pytest.mark.parametrize("text", [
    "Our internal margin fell 7%.", "Q1-Q4 data shows Rs 40 crore.", "My company's revenue was 200 crore.",
    "This is from a confidential deck."])
def test_confidential_figures_warn(text):
    assert privacy.looks_confidential(text)


def test_preview_before_send(app):
    at = app()
    at.chat_input[0].set_value(RED_TEAM_DRAFT).run()
    assert "Rahul" not in at.code[0].value and "Deloitte" not in at.code[0].value
    assert not at.chat_message and not store.events("turn")
    button(at, "Send this").click().run()
    assert at.chat_message and all("Rahul" not in m.markdown[0].value for m in at.chat_message)


def test_sample_material_is_not_mistaken_for_names():
    for path in [*sorted((ROOT / "eval" / "drafts").glob("*.md")), *sorted((ROOT / "test_harness" / "test_cases").glob("*.md"))]:
        text = path.read_text()
        assert privacy.redact(text) == (text, []), path.name


def test_grading_switch_in_the_menu_turns_grading_on_and_off(app):
    at = app("Faculty area")
    assert not at.toggle  # nothing until the password
    at.text_input[0].set_value("test-only-password")
    at.button[0].click().run()
    assert policy.configured_mode(CASE) == "coaching_only"
    at.toggle(key=f"grade_{CASE}").set_value(True).run()
    assert policy.configured_mode(CASE) == "practice_grade"
    at.toggle(key=f"answer_{CASE}").set_value(True).run()
    assert policy.configured_mode(CASE) == "model_answer"
    at.toggle(key=f"grade_{CASE}").set_value(False).run()
    assert policy.configured_mode(CASE) == "coaching_only" and not at.exception
