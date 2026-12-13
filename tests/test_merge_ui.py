import io

from conftest import button, send

from modules import case_coach, common, guard, store, ui

CASE = "sample_freshcart"


def test_quick_replies_are_never_refused_or_counted_as_the_draft():
    for replies in ui.QUICK.values():
        for _, message in replies:
            assert not guard.is_blocked_request(message), message
    session = case_coach.build_session(CASE)
    session.send("My draft.")
    session.send(ui.QUICK["case_coach"][0][1], own_work=False)
    assert session.student_texts == ["My draft."] and session.turn == 2


def test_quick_reply_and_side_panel(app):
    at = send(app(), "We should enter.")
    button(at, "🔁 Rephrase").click().run()
    assert not at.exception and [m.value for m in at.metric][0] == "2"


def test_sample_draft_still_goes_through_the_preview(app):
    at = app()
    button(at, "✨ Try a sample draft").click().run()
    assert at.text_area[0].value.startswith("We should enter")
    button(at, "🚀 Get coaching").click().run()
    assert at.code and not at.chat_message and not store.events("turn")


def test_simulator_panel_hides_private_notes(app):
    at = send(app("Case Interview Simulator"), "Revenue and cost.")
    chips = " ".join(m.value for m in at.markdown if 'class="chip' in m.value)
    assert chips and 'chip on' not in chips


def test_model_answer_is_left_out_of_the_transcript():
    session = case_coach.build_session(CASE)
    session.history = [("user", "Show me a model answer."), ("assistant", "SECRET MODEL ANSWER"), ("user", "ok")]
    session.summary = ""
    out = ui.transcript(session, "Case Coach")
    assert "SECRET" not in out and "not included" in out and "ok" in out


def test_upload_reads_text_pdfs_locally_only():
    from pypdf import PdfWriter
    blank = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    writer.write(blank)
    assert ui.read_upload("scan.pdf", blank.getvalue()) == "" and ui.read_upload("photo.jpg", b"x") == ""


def test_side_panel_escapes_model_text(app):
    from modules import llm
    llm.MOCK_QUEUE[:] = ['{"gap": "<img src=x onerror=alert(1)>", "rubric_code": "R1", "reasoning": "r",'
                         ' "question": "Why so?", "open_gaps": []}']
    at = send(app(), "We should enter.")
    boxes = [m.value for m in at.markdown if 'class="gap"' in m.value]
    assert boxes and "<img" not in boxes[0] and "&lt;img" in boxes[0]


def test_rating_and_comment_are_stored_redacted(app):
    at = send(app(), "We should enter.")
    at.sidebar.button[1].click().run()
    at.radio[0].set_value(3)
    next(t for t in at.text_input if t.label.startswith("What will")).input("Check numbers")
    next(t for t in at.text_input if t.label.startswith("One line")).input("Helpful, ask Priya Sharma")
    button(at, "Save reflection").click().run()
    saved = store.events("feedback")[0]
    assert "Priya" not in saved["comment"] and saved["rating"] is None


def test_quick_reply_is_answered_and_not_praised():
    from modules import llm
    llm.MOCK_QUEUE[:] = ['{"reply": "It matters because entry must pay off.", "strength": "Nice question.", "gap": '
                         '"No target", "rubric_code": "R1", "reasoning": "r", "question": "Why so?", "open_gaps": []}']
    out = case_coach.build_session(CASE).send(ui.QUICK["case_coach"][1][1], own_work=False)
    assert out.startswith("It matters because") and "Nice question" not in out
