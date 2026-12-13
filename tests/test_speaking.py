import array
import io
import wave

from conftest import button

from modules import llm, mock_interviewer, progress, voice

JUNK = ["junk", "junk"]


def wav(*blocks, rate=8000):
    """blocks: (seconds, loudness)"""
    samples = array.array("h")
    for secs, level in blocks:
        samples.extend([level, -level] * (int(secs * rate) // 2))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return out.getvalue()


def test_long_pauses_are_counted_between_speech_only():
    audio = wav((3, 0), (2, 5000), (3, 0), (2, 5000), (0.5, 0), (2, 5000), (4, 0))
    assert voice.long_pauses(audio) == 1 and voice.long_pauses(b"not audio") == 0


def test_fluency_drops_with_hesitation():
    sure = voice.delivery("I led the team and we shipped the plan on time " * 6, 30)
    unsure = voice.delivery("Um I think maybe um we sort of um did it I guess", 20, pauses=3)
    assert voice.fluency(sure) == (5, [])
    score, signs = voice.fluency(unsure)
    assert score == 1 and len(signs) == 4


def test_review_scores_structure_and_only_shows_real_quotes():
    d = voice.delivery("I led the team and we finished.", 40)
    text, scores = voice.review("Tell me about a time you led.", "I led the team and we finished.", d)
    assert scores["structure"] == 3 and scores["relevance"] == 4
    assert "✅ Situation: “I led the team”" in text and "❌ Result" in text and "not a grade" in text
    text, _ = voice.review("Q", "Something else entirely.", d)
    assert "“I led the team”" not in text


def test_no_structure_needed_and_when_the_model_fails():
    d = voice.delivery("Is that total profit?", 4)
    llm.MOCK_QUEUE[:] = ['{"framework": "None", "parts": [], "relevance": 5, "relevance_reason": "r", "improve": "i", "clarity": 4, '
                          '"professional": 4, "completeness": 3, "gave_example": false, "measurable_outcome": false, '
                          '"asked_clarifying": true, "challenged": false, "adapted": false}']
    text, scores = voice.review("Q", "Is that total profit?", d)
    assert "structure" not in scores and "Structure," not in text and "Under 30" not in text
    llm.MOCK_QUEUE[:] = list(JUNK)
    text, scores = voice.review("Q", "A", d)
    assert "relevance" not in scores and scores["fluency"] and "could not be checked" in text


def test_parts_must_match_the_structure_the_model_chose():
    wrong = ('{"framework": "PREP", "parts": [{"name": "Situation", "present": true}], "relevance": 5, '
             '"relevance_reason": "r", "improve": "i"}')
    llm.MOCK_QUEUE[:] = [wrong, wrong]
    assert "structure" not in voice.review("Q", "A", voice.delivery("A", 40))[1]


def test_spoken_answer_is_reviewed_after_the_preview(app):
    at = app("Mock Interviewer")
    session = at.session_state.sessions[("Mock Interviewer", "behavioural")]
    session.pending = {"raw": "I led the team.", "clean": "I led the team.", "removed": [],
                       "spoken": {"delivery": voice.delivery("I led the team.", 40)}}
    at.run()
    button(at, "Send this").click().run()
    assert not at.exception
    session = at.session_state.sessions[("Mock Interviewer", "behavioural")]
    assert [r for r, _ in session.history][-1] == "review" and session.speaking[0]["structure"] == 3
    at.sidebar.selectbox[0].select("My progress").run()
    assert not at.exception and any(s.value.startswith("Speaking") for s in at.subheader)


def test_speaking_scores_survive_the_signed_file():
    session = mock_interviewer.build_session("behavioural")
    session.speaking = [{"structure": 3, "relevance": 4, "fluency": 5}, {"fluency": 3}]
    row = progress.entry(session, "Mock Interviewer", [], [])
    assert row["speaking"] == {"answers": 2, "structure": 3, "relevance": 4, "fluency": 4, "overall": 80}
    assert progress.load(progress.export([row], "a" * 12).encode())[1] == [row]


def test_menu_has_one_interview_module_and_no_jd(app):
    at = app()
    options = at.sidebar.selectbox[0].options
    assert "Job Description Prep" not in options and "Résumé Grilling" not in options
    at.sidebar.selectbox[0].select("Mock Interviewer").run()
    assert "My résumé (grilling)" in at.sidebar.selectbox[1].options


def test_one_slip_does_not_lower_confidence():
    d = voice.delivery("Um, I think we had late deliveries and I mapped the process to fix it, you know.", 6)
    assert voice.fluency(d) == (5, [])


def test_student_is_not_asked_to_pick_a_structure(app):
    at = app("Mock Interviewer")
    assert not [b for b in at.selectbox if "tructure" in b.label]
