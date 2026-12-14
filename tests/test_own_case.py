from modules import assessor, case_coach, policy
from tests.conftest import button, send

CASE = ("Meena runs a bakery with two shops. Sales are flat at Rs 40 lakh a year. She must decide whether to open a "
        "third shop near a college or to start home delivery. Rent near the college is Rs 80,000 a month. A delivery "
        "partner charges 22 percent of each order. She has Rs 15 lakh in savings. Contact priya@example.com.")


def open_form(app):
    at = app("Case Coach")
    at.sidebar.selectbox[1].select(case_coach.OWN).run()
    return at


def test_any_case_can_be_coached(app):
    at = open_form(app)
    assert not at.chat_input
    button(at, "Use this case").click().run()
    assert at.info and not at.chat_input  # nothing pasted
    at.text_area(key="case_box").set_value(CASE).run()
    button(at, "Use this case").click().run()
    assert not at.chat_input  # permission not confirmed
    at.checkbox(key="case_ok").check().run()
    button(at, "Use this case").click().run()
    assert at.chat_input and "priya@example.com" not in at.session_state["own_case"]
    send(at, "Meena should start home delivery because it needs less money than a new shop.")
    assert not at.exception and at.chat_message
    system = at.session_state["sessions"][("Case Coach", case_coach.OWN)].chat.system
    assert "bakery" in system and "FreshCart" not in system
    button(at, "Change case").click().run()
    assert at.text_area(key="case_box") and not at.chat_message


def test_own_case_has_its_own_grading_switch(app):
    assert case_coach.OWN in case_coach.list_cases()
    assert policy.effective_mode(case_coach.OWN) == "coaching_only"
    policy.set_mode(case_coach.OWN, "practice_grade")
    assert assessor.score_draft(case_coach.OWN, "Start delivery.", case_text=CASE)["scores"].keys() == {
        "R1", "R2", "R3", "R4", "R5"}
