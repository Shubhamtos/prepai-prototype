"""The AI Intelligence Centre against the ten scenarios, plus the checks that stop invented claims."""
import json

import pytest
from conftest import button

from modules import advisor, analytics, intelligence, interview, llm, progress, records, schemas

TODAY = "2026-10-01"


def cfg():
    return records.config()


def attempt(n, scores, date=None, module="Mock Interviewer", rubric="operations", student="s", **extra):
    questions = extra.pop("questions", None) or [{"dims": {d: {"score": s} for d, s in scores}}]
    return records.observations_from({"student": student, "attempt": f"{student}-{n}", "date": date or f"2026-0{n}-01",
                                      "module": module, "rubric": rubric, "version": 1, "difficulty": 3,
                                      "questions": questions, **extra}, cfg())


def history(*per_attempt, **extra):
    return [o for n, scores in enumerate(per_attempt, 1) for o in attempt(n, scores, **extra)]


def row(obs, tracks=("operations",), sid="s", name="Person"):
    return analytics.summary({"id": sid, "name": name, "tracks": list(tracks)}, obs, cfg())


def titles(items):
    return [i["title"] for i in items]


def test_1_strong_communication_weak_analysis():
    obs = history(*[[("communication", 5), ("analytical", 2), ("quant_decision", 2)]] * 2)
    d = intelligence.diagnose(row(obs), obs, cfg())
    assert "Communication is stronger than quantitative reasoning" in titles(d["patterns"])
    assert d["strengths"] and d["weaknesses"]
    found = d["patterns"][0]
    assert found["refs"] == ["s-1", "s-2"] and found["hypothesis"] and found["observations"] == 2


def test_2_strong_function_weak_business_judgement():
    obs = history(*[[("functional_ops", 5), ("business_judgement", 2)]] * 2)
    assert "Functional knowledge is stronger than business judgement" in titles(
        intelligence.patterns(row(obs), obs, cfg()))


def test_3_inconsistent_performance_is_flagged_for_practice_only():
    obs = attempt(1, [("communication", 5)]) + attempt(2, [("communication", 2)], module="Resume Griller")
    found = intelligence.consistency(row(obs), cfg())
    assert any(i["differs"] for i in found) and not any(advisor.BANNED.search(i["description"]) for i in found)


def test_follow_ups_and_realistic_mode_are_compared():
    q = [{"dims": {"communication": {"score": 5}}, "follow_up": False},
         {"dims": {"communication": {"score": 2}}, "follow_up": True}]
    obs = history([], [], questions=q)
    assert "Scores drop on follow-up questions" in titles(intelligence.patterns(row(obs), obs, cfg()))
    obs = [o for n, (score, mode) in enumerate([(5, "practice"), (5, "practice"), (2, "realistic"), (2, "realistic")], 1)
           for o in attempt(n, [("communication", score)], mode=mode)]
    assert "Weaker in realistic mode than in practice mode" in titles(intelligence.patterns(row(obs), obs, cfg()))


@pytest.mark.parametrize("scores,label,group", [((2, 3, 4), "Improving", "improving"), ((5, 3, 2), "Declining", "declining")])
def test_4_and_5_change_against_own_baseline(scores, label, group):
    obs = history(*[[("analytical", s)] for s in scores])
    r = row(obs)
    assert r["progress"] == label and intelligence.improvement(r, cfg())[group]
    support = intelligence.support(r, obs, cfg())
    assert any(w.startswith("Declining") for w in support["why"]) == (label == "Declining")


def test_6_insufficient_evidence_is_not_a_weakness():
    obs = history([("communication", 4)])
    d = intelligence.diagnose(row(obs), obs, cfg())
    assert d["tracks"]["finance"]["status"] == "Insufficient evidence" and not d["weaknesses"]
    assert "Functional and domain knowledge" in d["validate"]


def test_7_low_participation_is_not_low_ability():
    obs = history([("communication", 4)])
    s = intelligence.support(row(obs), obs, cfg())
    assert s["priority"] == "Participation follow-up" and "nothing about ability" in s["why"][0]
    assert intelligence.support(row([]), [], cfg())["priority"] == "Participation follow-up"


def cohort(scores_by_month, dim, rubric="consulting", n=10):
    people = [{"id": f"p{i}", "name": f"Person {i}", "tracks": ["consulting"], "specialisation": "Operations"}
              for i in range(n)]
    obs = [o for p in people for m, s in enumerate(scores_by_month, 1)
           for o in attempt(m, [(dim, s)], module="Case Interview Simulator", rubric=rubric, student=p["id"])]
    grouped = analytics.by_student(obs)
    rows = [analytics.summary(p, grouped.get(p["id"], []), cfg()) for p in people]
    return rows, obs, analytics.skill_gaps(rows, cfg())


def test_8_recurring_case_gap_gets_an_intervention():
    rows, obs, gaps = cohort([2, 2], "problem_structuring")
    # a structuring score counts for case skills and problem solving, so both are proposed
    top = {i["title"]: i for i in intelligence.recommendations(gaps, rows, cfg())}["Case-solving workshops"]
    assert top["affected"] == 10 and top["priority"] == "High" and top["assessed"] == 10
    report = dict(intelligence.batch_report(rows, obs, gaps, cfg(), TODAY))
    assert "10 of 10" in report["Most common development areas"][0]


def test_9_batch_improvement_and_questions_over_real_rows():
    rows, obs, gaps = cohort([2, 4], "communication")
    ctx = {"cfg": cfg(), "rows": rows, "obs": obs, "all_obs": obs, "gaps": gaps, "today": "2026-02-10"}
    plan = advisor.keyword_plan("Which students improved their communication over the last month?", True)
    result = advisor.office_answer(plan, "", ctx)
    assert plan.intent == "improved" and result["answer"].startswith("10 of 10")
    assert result["sample"] and result["coverage"] and result["date_range"] and len(result["students"]) == 10
    assert advisor.office_answer(schemas.QueryPlan(intent="unknown"), "", ctx)["answer"].startswith("I can't answer")


def test_intervention_effect_needs_enough_students_and_compares_with_others():
    rows, obs, gaps = cohort([2, 4], "communication", n=8)
    plan = {"category": "CO", "date": "2026-01-15", "students": [f"p{i}" for i in range(6)]}
    e = intelligence.effect(plan, obs, cfg())
    assert e["participants"]["students"] == 6 and e["others"]["change"] == 2.0 and "cannot credit" in e["verdict"]
    assert "Not enough" in intelligence.effect({**plan, "students": ["p0"]}, obs, cfg())["verdict"]


def test_every_office_example_is_understood():
    wanted = ["students_needing", "top_gaps", "improved", "strong_weak", "weak_in", "insufficient", "interventions",
              "specialisation_gap", "effect", "declining"]
    from modules import ai_views
    assert [advisor.keyword_plan(q, True).intent for q in ai_views.OFFICE_EXAMPLES] == wanted
    assert [advisor.keyword_plan(q, False).intent for q in ai_views.COACH_EXAMPLES] == [
        "gaps", "last", "track", "weak_answers", "progress", "today", "resume", "area"]


def test_narrative_rejects_invented_numbers_citations_and_judgements():
    facts = [{"id": "F1", "text": "Communication is 4.5/5 over 3 attempts.", "refs": ["a"]}]
    good = {"statements": [{"text": "Communication stands at 4.5.", "cites": ["F1"]}]}
    llm.MOCK_QUEUE.append(json.dumps(good))
    assert advisor.narrate(facts) == good["statements"]
    for text, cites in (("Communication is 4.9.", ["F1"]), ("Strong communicator.", ["F7"]),
                        ("Likely to be placed.", ["F1"]), ("Shows low motivation.", ["F1"])):
        bad = json.dumps({"statements": [{"text": text, "cites": cites}]})
        llm.MOCK_QUEUE.extend([bad, bad])
        assert advisor.narrate(facts) == []


def office_ctx(n=10):
    rows, obs, gaps = cohort([2, 4], "communication", n=n)
    for i, r in enumerate(rows):
        r["name"], r["roll_no"] = f"Priyanka Number{i}", f"ROLL-{i}"
    return {"cfg": cfg(), "rows": rows, "obs": obs, "all_obs": obs, "gaps": gaps, "today": "2026-02-10"}


def test_the_model_answers_from_exact_data_and_never_sees_names():
    llm.SENT.clear()
    llm.MOCK_QUEUE.append(json.dumps({"needs_students": True, "limit": 3, "show": ["cat_CO"],
                                      "filters": [{"field": "cat_CO", "op": "gte", "value": "3"}]}))
    llm.MOCK_QUEUE.append(json.dumps({"answer": "S001 is at 3 of 5, one of 10 students.", "action": "Practise."}))
    result = advisor.ask_office("Is Priyanka Number0 among the strong communicators?", office_ctx())
    assert result["ai"] and result["answer"].startswith("Priyanka Number0 is at 3")
    assert result["sample"] == "10 of 10 students matched" and len(result["table"]) == 3
    sent = " ".join(llm.SENT)
    assert "Priyanka" not in sent and "ROLL-" not in sent and "p0" not in sent.split()


@pytest.mark.parametrize("bad", ["There are 47 such students.", "S099 needs help.", "S001 lacks motivation."])
def test_an_invented_figure_student_or_judgement_falls_back_to_rules(bad):
    llm.MOCK_QUEUE.append(json.dumps({"needs_students": False}))
    llm.MOCK_QUEUE.extend([json.dumps({"answer": bad})] * 2)
    result = advisor.ask_office("What are the biggest skill gaps?", office_ctx())
    assert not result["ai"] and "Biggest gaps" in result["answer"]


def test_query_rejects_unknown_fields_and_missing_scores_never_match():
    table = advisor.student_table(office_ctx())
    with pytest.raises(ValueError):
        advisor.run_query(schemas.DataQuery(needs_students=True, sort_by="salary"), table)
    none = advisor.run_query(schemas.DataQuery(needs_students=True, filters=[
        {"field": "cat_FK", "op": "lt", "value": "3"}]), table)
    assert none["matched"] == 0


def test_coach_answers_freely_from_own_record():
    llm.SENT.clear()
    llm.MOCK_QUEUE.append(json.dumps({"answer": "Your communication moved from 2 to 4.", "action": "Keep going."}))
    obs = history([("communication", 2)], [("communication", 4)])
    result = advisor.ask_coach("Am I getting anywhere?", row(obs), obs, cfg())
    assert result["ai"] and result["answer"].endswith("2 to 4.")


def live_student(code, name):
    records.import_roster(f"code,name,tracks\n{code},{name},operations\n".encode())
    sid = progress.student_id(code)
    session = interview.InterviewSession("behavioural", sid)
    session.open("go")
    session.send("I mapped the handover and missed tasks fell from six a week to one.")
    return sid


def test_10_no_access_without_password_consent_or_own_code(app):
    sid = live_student("alpha-code", "Alpha Private")
    other = live_student("beta-code", "Beta Private")
    records.set_consent(sid, True)
    at = app(office="1")
    assert not at.radio and "Alpha Private" not in str([m.value for m in at.markdown])
    at.text_input[0].set_value("wrong")
    button(at, "Sign in").click().run()
    assert at.error and not at.radio
    # consent: the office query layer only ever receives consenting students
    assert {o["student"] for o in records.live_observations(cfg(), records.consented())} == {sid}
    # a student's coach is given only their own observations
    obs = records.live_observations(cfg(), {other})
    result = advisor.coach_answer(schemas.QueryPlan(intent="gaps"), row(obs, sid=other), obs, cfg())
    assert "Alpha" not in json.dumps(result)


def test_records_keep_mode_and_reports_are_versioned_and_deleted_with_the_student():
    sid = live_student("alpha-code", "Alpha Private")
    obs = records.live_observations(cfg(), {sid})
    assert obs[0]["mode"] == "practice" and obs[0]["first"] is not None
    facts = advisor.facts_from_diagnosis(intelligence.diagnose(row(obs, sid=sid), obs, cfg()))
    advisor.generate(sid, "student", facts, {"rubrics": ["behavioural v1"]})
    advisor.generate(sid, "student", facts, {"rubrics": ["behavioural v1"]})
    saved = records.reports_for(sid, "student")
    assert len(saved) == 2 and saved[0]["rubrics"] == ["behavioural v1"] and saved[0]["statements"]
    records.mark_done(sid, "LB.OWN", True)
    records.delete_student(sid)
    assert not records.reports_for(sid, "student") and not records.done_activities(sid)


def test_office_centre_sections_and_student_tabs_render(app):
    from modules import ai_views
    at = app(office="1")
    at.text_input[0].set_value("test-only-password")
    button(at, "Sign in").click().run()
    at.sidebar.radio[0].set_value("AI Intelligence Centre").run()
    for section in ai_views.SECTIONS:
        next(r for r in at.radio if r.key == "ai_section").set_value(section).run()
        assert not at.exception, (section, at.exception)
    next(r for r in at.radio if r.key == "ai_section").set_value(ai_views.SECTIONS[1]).run()
    button(at, "Generate AI Student Analysis").click().run()
    assert not at.exception
    next(r for r in at.radio if r.key == "ai_section").set_value(ai_views.SECTIONS[7]).run()
    at.selectbox(key="ask_eg").select(ai_views.OFFICE_EXAMPLES[1]).run()
    button(at, "Ask").click().run()
    assert not at.exception and any("Offline sample answer" in m.value for m in at.markdown)


def test_student_summary_coach_and_plan_render(app):
    sid = live_student("alpha-code", "Alpha Private")
    at = app()
    at.session_state["student_id"] = sid
    at.sidebar.selectbox[0].select("My progress").run()
    assert not at.exception
    at.selectbox(key="coach_eg").select("What should I practise today?").run()
    button(at, "Ask").click().run()
    button(at, "Write my AI summary").click().run()
    assert not at.exception
