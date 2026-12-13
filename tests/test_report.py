import array
import io
import wave

from conftest import button

from modules import report, voice

WEAK = {"framework": "STAR", "parts": 50, "relevance": 4, "clarity": 4, "professional": 4, "completeness": 3,
        "fluency": 4, "wpm": 200, "words": 60, "seconds": 18, "fillers": 2, "pauses": 1, "corrections": 0,
        "gave_example": True, "measurable_outcome": False, "audio_problems": [], "camera": None}


def test_scores_come_from_the_measures():
    data = report.build([WEAK], 15)
    assert data["scores"] == {"Answer structure": 50, "Communication clarity": 80, "Question relevance": 80,
                              "Speaking pace": 40, "STAR framework usage": 50, "Fluency and hesitation": 80,
                              "Non-verbal presentation": None}
    assert data["overall"] == 63 and data["minutes"] == 15
    assert "STAR framework is not consistently followed." in data["improve"]
    assert "Some answers lack measurable outcomes." in data["improve"] and len(data["plan"]) == 3
    assert "Good use of examples from experience." in data["strengths"]
    assert "not a faculty grade" in report.document(data, "Mock Interviewer")


def test_camera_and_setup_are_reported_only_when_measured():
    seen = {"samples": 50, "away_pct": 60, "brightness": 30, "others_pct": 20}
    data = report.build([dict(WEAK, camera=seen, audio_problems=["very quiet"])], 2)
    assert data["scores"]["Non-verbal presentation"] == 70
    assert "The sound was very quiet." in data["setup"] and any("dark" in p for p in data["setup"])
    assert any("Another face" in p for p in data["setup"])
    assert report.build([], 0)["overall"] is None


def test_quiet_and_noisy_recordings_are_noticed():
    def wav(*levels):
        samples = array.array("h")
        for level in levels:
            samples.extend([level, -level] * 4000)
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
            w.writeframes(samples.tobytes())
        return out.getvalue()

    assert voice.audio_quality(wav(0, 8000, 8000)) == []
    assert voice.audio_quality(wav(0, 200, 200)) == ["very quiet"]
    assert voice.audio_quality(wav(4000, 8000, 8000)) == ["noticeable background noise"]
    assert voice.audio_quality(b"junk") == []


def test_report_appears_after_finishing_a_spoken_interview(app):
    at = app("Case Interview Simulator")
    session = at.session_state.sessions[("Case Interview Simulator", at.sidebar.selectbox[1].value)]
    session.pending = {"raw": "I led the team.", "clean": "I led the team.", "removed": [],
                       "spoken": {"delivery": voice.delivery("I led the team.", 40), "audio_problems": []}}
    at.run()
    button(at, "Send this").click().run()
    button(at, "🏁 Finish interview and get my report").click().run()
    assert not at.exception
    assert any(s.value == "Mock Interview Performance Report" for s in at.subheader)
    assert "Overall practice score" in [m.label for m in at.metric]
    at.sidebar.selectbox[0].select("My progress").run()
    assert not at.exception


def test_project_storyteller_is_gone(app):
    assert "Project Storyteller" not in app().sidebar.selectbox[0].options


def test_no_face_means_not_measured_rather_than_a_low_score():
    data = report.build([dict(WEAK, camera={"samples": 50, "face_missing_pct": 100})], 1)
    assert data["scores"]["Non-verbal presentation"] is None
