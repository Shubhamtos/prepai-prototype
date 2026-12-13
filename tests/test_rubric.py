import json

import pytest
from conftest import button

from modules import calibration, dashboard, evaluator, interview, llm, progress, rubrics, scoring, store, voice

STRONG = "I mapped the handover, agreed one checklist and missed tasks fell from six a week to one."


def spec(**weights):
    return {"id": "t", "version": 1, "name": "T", "dimensions": {k: {"name": k, "weight": w} for k, w in weights.items()}}


def answer(**scores):
    return {"score": 50, "dimensions": {k: {"score": v} for k, v in scores.items()}}


def evaluation(keys, score=4, quote=STRONG[:30], **kw):
    dims = [{"id": k, "insufficient_evidence": False, "score": score, "evidence": [quote], "rationale": "r"} for k in keys]
    return json.dumps({"dimensions": dims, "strengths": ["s"], "improvements": ["i"], "tip": "t",
                       "follow_up": "How did you check it lasted?", "new_question": "Why this role?", **kw})


def assess(answer_text=STRONG, category="behavioural", context=None, rubric="default"):
    return evaluator.assess(rubrics.active(rubric), "Tell me about a problem you fixed?", answer_text, "behavioural",
                            context or {}, category=category)


def keys(category="behavioural", follow=False, rubric="default"):
    return evaluator.applicable(rubrics.active(rubric), category, follow)


def test_weighted_points_and_interview_aggregation():
    assert scoring.points(4, 15) == 12
    out = scoring.interview(spec(a=60, b=40), [answer(a=4, b=None), answer(a=2, b=5)])
    assert out["dimensions"]["a"]["score"] == 3 and out["final"] == 76.0 and out["coverage"] == 100


def test_missing_evidence_is_left_out_not_zeroed():
    out = scoring.interview(spec(a=60, b=40), [answer(a=4, b=None)])
    assert out["final"] == 80.0 and out["coverage"] == 60 and not out["comparable"]
    assert scoring.interview(spec(a=100), [answer(a=None)])["final"] is None


def test_every_rubric_has_its_own_weights_and_five_anchors():
    expected = {"default": 9, "consulting": 7, "operations": 7, "general_management": 8, "resume": 8, "behavioural": 8}
    for rubric_id, count in expected.items():
        rubric = rubrics.active(rubric_id)
        rubrics.validate(rubric)
        assert len(rubric["dimensions"]) == count
    assert rubrics.active("consulting")["dimensions"]["quant_reasoning"]["weight"] == 20
    assert interview.rubric_for("role_operations")["id"] == "operations"


def test_question_type_decides_what_is_judged():
    assert "knowledge" not in keys("career_motivation") and "examples" not in keys("quantitative")
    assert "adaptability" not in keys() and "adaptability" in keys(follow=True)
    result = evaluator.classify("Why this role?", rubrics.active("default"), "behavioural")
    assert result.category in evaluator.CATEGORIES


def test_scores_need_a_real_quote():
    llm.MOCK_QUEUE[:] = [evaluation(keys(), quote="I doubled revenue")] * 2
    result = assess()
    assert result["score"] is None and all(d["insufficient_evidence"] for d in result["dimensions"].values())


def test_short_strong_and_long_irrelevant_answers_follow_the_judgement_not_length():
    llm.MOCK_QUEUE[:] = [evaluation(keys(), score=5, quote="Cut it by 40%")]
    assert assess("Cut it by 40%.")["score"] == 100
    long = "Cricket is a wonderful sport and I enjoy it. " * 30
    llm.MOCK_QUEUE[:] = [evaluation(keys(), score=1, quote="Cricket is a wonderful sport")]
    assert assess(long)["score"] == 20


def test_contradictions_need_both_quotes_and_unsupported_claims_are_kept_apart():
    context = {"cv_line": "Led a team of 12 to cut changeover by 35%", "is_follow_up": True}
    text = "I did all of it alone."
    llm.MOCK_QUEUE[:] = [evaluation(keys("resume", True, "resume"), quote="I did all of it alone", unsupported=["alone"],
                                    contradictions=[{"said": "I did all of it alone", "conflicts_with": "Led a team of 12"},
                                                    {"said": "I saved 9 crore", "conflicts_with": "35%"}])]
    result = assess(text, "resume", context, "resume")
    assert len(result["contradictions"]) == 1 and "I saved 9 crore" in result["missing"]
    assert result["unsupported"] == ["alone"] and not result["incorrect"]


def test_the_guidance_accepts_alternatives_and_probing():
    assert "sound alternative approach" in evaluator.RULES and "hard question by itself lowers nothing" in evaluator.RULES


def test_follow_ups_adapt_without_repeating():
    s = interview.InterviewSession("behavioural")
    s.open("go")
    llm.MOCK_QUEUE[:] = [json.dumps({"category": "behavioural", "primary_competency": "ownership", "difficulty": 2,
                                     "expected_criteria": ["x"]}), evaluation(keys(rubric="behavioural"), score=2)]
    assert s.send(STRONG) == "How did you check it lasted?" and s.difficulty == 1
    llm.MOCK_QUEUE[:] = [json.dumps({"category": "behavioural", "primary_competency": "ownership", "difficulty": 2,
                                     "expected_criteria": ["x"]}), evaluation(keys(follow=True, rubric="behavioural"), score=5)]
    assert s.send(STRONG) == "Why this role?" and s.follow_ups == 0


def test_ai_failure_gives_no_score_and_can_be_retried():
    s = interview.InterviewSession("behavioural")
    s.open("go")
    llm.MOCK_QUEUE[:] = ["junk"] * 2
    with pytest.raises(interview.AssessmentFailed):
        s.send(STRONG)
    assert not s.turns and not store.query("SELECT * FROM assessments")
    assert s.send(STRONG) and s.turn == 1


def test_history_keeps_scores_and_versions():
    s = interview.InterviewSession("behavioural")
    s.open("go")
    s.send(STRONG)
    s.end()
    row = progress.entry(s, "Mock Interviewer", [], [])
    assert row["assessment"]["version"] == 1 and progress.load(progress.export([row], "a" * 12).encode())[1] == [row]
    stored = [json.loads(r[0]) for r in store.query("SELECT data FROM assessments WHERE kind = 'question'")]
    assert "evidence" not in json.dumps(stored) and STRONG not in json.dumps(stored)

    edited = rubrics.active("behavioural")
    weights = list(edited["dimensions"].values())
    weights[0]["weight"] += 5
    weights[1]["weight"] -= 5
    assert rubrics.save(edited, "heavier ownership") == 2 and rubrics.active("behavioural")["version"] == 2
    assert s.assessment["version"] == 1 and s.rules["version"] == 1
    assert interview.InterviewSession("behavioural").rules["version"] == 2
    rubrics.activate("behavioural", 1)
    assert rubrics.active("behavioural")["version"] == 1
    weights[0]["weight"] += 1
    with pytest.raises(ValueError):
        rubrics.save(edited)


def test_dashboard_compares_like_with_like():
    def row(final, dims, rubric="default", version=1):
        return {"rubric_id": rubric, "version": version, "final": final, "coverage": 90, "difficulty": 2,
                "mode": "practice", "dims": dims}
    out = dashboard.analyse([row(50, {"Ownership": 2}), row(90, {"x": 5}, "consulting"), row(60, {"Ownership": 2.5}, version=2)])
    assert out["change"][0]["change"] == 0.5 and out["repeated"] == ["Ownership"] and out["version_changed"]


def test_calibration_never_fills_human_scores():
    rubric = rubrics.active("default")
    sheet = calibration.template(rubric)
    assert all(line.endswith(",") for line in sheet.strip().splitlines()[1:])
    with pytest.raises(ValueError):
        calibration.read(sheet.encode(), rubric)
    filled = "\n".join([sheet.splitlines()[0]] + [l + "3" for l in sheet.strip().splitlines()[1:]])
    result, failed = calibration.compare(rubric, calibration.read(filled.encode(), rubric))
    assert not failed and all(r["AI minus human"] in (0, None) for r in result)


@pytest.mark.parametrize("mode,shown", [("Practice (after every answer)", True), ("Realistic (only at the end)", False)])
def test_full_interview_on_screen(app, mode, shown):
    at = app("Mock Interviewer")
    at.sidebar.radio(key="iv_mode").set_value(mode).run()
    at.chat_input[0].set_value(STRONG).run()
    button(at, "Send this").click().run()
    assert any(e.label.startswith("📝 Assessment") for e in at.expander) == shown
    button(at, "🏁 Finish interview and get my report").click().run()
    assert not at.exception and "Interview scorecard" in [h.value for h in at.subheader]
    assert "Final score" in [m.label for m in at.metric]
    at.sidebar.selectbox[0].select("My progress").run()
    assert not at.exception and "Mock interview assessments" in [h.value for h in at.subheader]


def test_faculty_rubric_screen(app):
    at = app(faculty="1")
    at.text_input[0].set_value("test-only-password")
    button(at, "Sign in").click().run()
    assert not at.exception and at.selectbox(key="rb_id")


def test_finishing_a_spoken_interview_shows_delivery_outside_the_score(app):
    at = app("Mock Interviewer")
    session = at.session_state.sessions[("Mock Interviewer", "behavioural")]
    session.pending = {"raw": STRONG, "clean": STRONG, "removed": [],
                       "spoken": {"delivery": voice.delivery(STRONG, 30), "audio_problems": []}}
    at.run()
    button(at, "Send this").click().run()
    button(at, "🏁 Finish interview and get my report").click().run()
    assert not at.exception
    titles = [h.value for h in at.subheader]
    assert "Interview scorecard" in titles and "Delivery (not part of your score)" in titles
    assert session.report["final"] == 60.0
