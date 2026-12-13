import io
import json
import zipfile
from collections import Counter
from xml.dom import minidom

import pytest
from conftest import button
from test_griller import claims
from pypdf import PdfReader

from modules import analytics, exports, griller, interview, office, progress, records

ROSTER = b"code,name,roll_no,batch,specialisation,tracks\nalpha-code,Test Student,T1,B1,Operations,operations\n,Second Student,T2,B1,Finance,finance\n"
ANSWER = "I mapped the handover, agreed one checklist and missed tasks fell from six a week to one."


def cfg():
    return records.config()


def attempt(n, date, scores, rubric="operations", version=1, student="s"):
    return records.observations_from(
        {"student": student, "attempt": f"a{n}", "date": date, "module": "Mock Interviewer", "rubric": rubric,
         "version": version, "difficulty": 3, "questions": [{"dims": {d: {"score": s}}} for d, s in scores]}, cfg())


def test_many_questions_on_a_skill_are_one_observation_and_unassessed_is_absent():
    obs = attempt(1, "2026-10-01", [("functional_ops", 2), ("functional_ops", 4), ("analytical", None)])
    assert {o["skill"] for o in obs} == {"FK.OPS", "FK.SCM"} and obs[0]["score"] == 3 and obs[0]["questions"] == 2
    both = attempt(2, "2026-10-02", [("ownership", 4)]) + attempt(3, "2026-10-03", [("credibility", 4), ("cv_consistency", 2)], "resume")
    assert next(o for o in both if o["skill"] == "IC.CVDEF")["questions"] == 2
    row = analytics.summary({"id": "s", "name": "n", "tracks": ["operations"]}, obs, cfg())
    assert row["coverage"] == 1 and row["index"] == 60.0 and row["categories"]["CO"] is None


def test_level_is_recent_mean_and_change_is_against_own_baseline():
    obs = [o for n, s in enumerate((1, 3, 4, 5), 1) for o in attempt(n, f"2026-0{n}-01", [("analytical", s)])]
    level = analytics.skill_levels(obs, cfg())["PS.ROOT"]
    assert level["score"] == 4 and level["baseline"] == 1 and level["change"] == 4 and level["attempts"] == 4


def test_old_rubric_versions_are_not_compared():
    obs = attempt(1, "2026-01-01", [("analytical", 1)]) + attempt(2, "2026-02-01", [("analytical", 5)], version=2)
    level = analytics.skill_levels(obs, cfg())["PS.ROOT"]
    assert level["change"] is None and level["score"] == 5 and level["not_comparable"] == 1


def test_one_strong_area_does_not_make_a_student_ready():
    talk = [o for n in (1, 2) for o in attempt(n, f"2026-0{n}-01", [("communication", 5)])]
    assert analytics.segment(talk, "operations", cfg()) == analytics.SEGMENTS[4]
    low = [("functional_ops", 1), ("quant_decision", 5), ("analytical", 5), ("communication", 5)]
    uneven = [o for n in (1, 2) for o in attempt(n, f"2026-0{n}-01", low)]
    assert analytics.segment(uneven, "operations", cfg()) != analytics.SEGMENTS[0]


def test_sample_batch_is_fictional_and_covers_the_cases():
    people, obs = records.sample(cfg())
    grouped = analytics.by_student(obs)
    rows = [analytics.summary(p, grouped.get(p["id"], []), cfg()) for p in people]
    assert len(rows) == 100 and all("(fictional)" in r["name"] for r in rows)
    assert any(not r["assessments"] for r in rows)
    assert {"Improving", "Declining"} <= set(Counter(r["progress"] for r in rows))
    assert set(analytics.SEGMENTS) <= set(Counter(r["segment"] for r in rows))
    assert records.sample(cfg())[1] == obs and not records.students()


def test_live_data_needs_roster_and_consent_and_flags_exclude_a_score():
    issued = records.import_roster(ROSTER)
    assert len(issued) == 1 and len(records.students()) == 2
    sid = progress.student_id("alpha-code")
    s = interview.InterviewSession("behavioural", sid)
    s.open("go")
    s.send(ANSWER)
    obs = records.live_observations(cfg(), {sid})
    assert {"LB.OWN", "LB.LEAD"} <= {o["skill"] for o in obs} and all(o["score"] == 3 for o in obs)
    assert records.live_observations(cfg(), records.consented()) == []
    records.set_consent(sid, True)
    assert records.live_observations(cfg(), records.consented())
    records.raise_flag(sid, s.session_id, "LB.OWN", "wrong")
    records.resolve_flag(records.flags(sid)[0]["id"], "excluded")
    assert "LB.OWN" not in {o["skill"] for o in records.live_observations(cfg(), {sid})}
    records.delete_student(sid)
    assert not records.student(sid) and not records.live_observations(cfg(), {sid})


def test_settings_are_versioned_and_validated():
    edited = cfg()
    edited["settings"]["threshold"] = 3.5
    assert records.save_config(edited) == 2 and records.config()["settings"]["threshold"] == 3.5
    edited["tracks"]["finance"]["weights"]["FK.FIN"] += 1
    with pytest.raises(ValueError):
        records.save_config(edited)


def test_every_report_opens_as_csv_excel_and_pdf():
    people, obs = records.sample(cfg())
    grouped = analytics.by_student(obs)
    rows = [analytics.summary(p, grouped.get(p["id"], []), cfg()) for p in people]
    ctx = {"cfg": cfg(), "rows": rows, "obs": obs, "gaps": analytics.skill_gaps(rows, cfg()), "live": False,
           "today": "2026-12-13"}
    for kind in office.REPORTS:
        report = office.build_report(kind, ctx, rows[0]["id"] if kind == office.REPORTS[0] else None)
        assert "FICTIONAL SAMPLE DATA" in exports.to_csv(report).decode("utf-8-sig")
        book = zipfile.ZipFile(io.BytesIO(exports.to_xlsx(report)))
        for name in book.namelist():
            minidom.parseString(book.read(name))
        assert "Rubric versions" in PdfReader(io.BytesIO(exports.to_pdf(report))).pages[0].extract_text()


def test_spreadsheet_formulas_are_neutralised():
    report = {"title": "t", "meta": [], "sections": [("s", [{"name": "=1+1"}])]}
    assert "'=1+1" in exports.to_csv(report).decode("utf-8-sig")
    assert "<f>" not in zipfile.ZipFile(io.BytesIO(exports.to_xlsx(report))).read("xl/worksheets/sheet2.xml").decode()


def signed_in(app):
    at = app(office="1")
    at.text_input[0].set_value("test-only-password")
    button(at, "Sign in").click().run()
    return at


def test_dashboard_needs_the_password(app):
    at = app(office="1")
    assert not at.radio and not at.metric
    at.text_input[0].set_value("guess")
    button(at, "Sign in").click().run()
    assert at.error and not at.metric


def test_every_page_draws_and_a_profile_opens(app):
    at = signed_in(app)
    for name in office.PAGES:
        at.sidebar.radio(key="office_nav").set_value(name).run()
        assert not at.exception, (name, at.exception)
    at.session_state["office_go"] = "Student Performance"
    assessed = next(o["student"] for o in records.sample(cfg())[1])
    at.session_state["office_student"] = assessed
    at.run()
    assert not at.exception and any("(fictional)" in h.value for h in at.header)
    button(at, "← Back to all students").click().run()
    pick = next(b for b in at.selectbox if b.label == "Open a student's profile")
    pick.set_value(assessed).run()
    assert not at.exception and any("(fictional)" in h.value for h in at.header)
    assert "B. Competency performance" in [s.value for s in at.subheader]
    assert any(e["action"] == "signed in" for e in records.access_log())


def test_filters_change_the_figures(app):
    at = signed_in(app)
    total = lambda: next(m.value for m in at.metric if m.label == "Total students")
    assert total() == "100"
    at.multiselect(key="f_spec").set_value(["Finance"]).run()
    assert not at.exception and 0 < int(total()) < 100


def test_live_pages_draw_with_real_consented_data(app):
    records.import_roster(ROSTER)
    sid = progress.student_id("alpha-code")
    s = interview.InterviewSession("behavioural", sid)
    s.open("go")
    s.send(ANSWER)
    records.set_consent(sid, True)
    at = signed_in(app)
    at.sidebar.radio(key="office_source").set_value(office.SOURCES[1]).run()
    for name in office.PAGES:
        at.sidebar.radio(key="office_nav").set_value(name).run()
        assert not at.exception, (name, at.exception)


def test_student_sees_own_dashboard_and_controls_sharing(app):
    records.import_roster(ROSTER)
    sid = progress.student_id("alpha-code")
    s = interview.InterviewSession("behavioural", sid)
    s.open("go")
    s.send(ANSWER)
    at = app("My progress")
    at.sidebar.text_input(key="pilot_code").set_value("alpha-code").run()
    assert not at.exception and "My skill dashboard" in [h.value for h in at.subheader]
    assert sid not in records.consented()
    at.sidebar.checkbox(key=f"consent_{sid}").check().run()
    assert sid in records.consented()


def test_case_interview_reaches_the_profile_only_when_shared(app):
    records.import_roster(ROSTER)
    sid = progress.student_id("alpha-code")
    for shared in (False, True):
        records.set_consent(sid, shared)
        at = app("Case Interview Simulator")
        at.sidebar.text_input(key="pilot_code").set_value("alpha-code").run()
        button(at, "Start new session").click().run()
        at.chat_input[0].set_value("I would split profit into revenue and cost first.").run()
        button(at, "Send this").click().run()
        button(at, "End session").click().run()
        assert not at.exception
        found = [o for o in records.live_observations(cfg(), {sid}) if o["module"] == "Case Interview Simulator"]
        assert bool(found) == shared


def test_case_grade_and_cv_grilling_reach_the_profile():
    records.record_case_grade("sid1", "sess1", "sample_freshcart", {"R1": 4, "R3": 2})
    got = {o["skill"]: o["score"] for o in records.live_observations(cfg(), {"sid1"})}
    assert got == {"PS.DECOMP": 4, "AQ.CALC": 2}

    ranked, lines = claims()
    s = griller.GrillSession(ranked, "\n".join(lines.values()), "Moderate", "Full CV", {}, "sid2")
    s.open()
    s.send("I led it.")
    s.end()
    found = records.live_observations(cfg(), {"sid2"})
    assert found and {o["module"] for o in found} == {"Resume Griller"} and "IC.CVDEF" in {o["skill"] for o in found}


def test_a_student_disputes_a_score_and_the_office_excludes_it(app):
    records.import_roster(ROSTER)
    sid = progress.student_id("alpha-code")
    s = interview.InterviewSession("behavioural", sid)
    s.open("go")
    s.send(ANSWER)
    records.set_consent(sid, True)
    at = app("My progress")
    at.sidebar.text_input(key="pilot_code").set_value("alpha-code").run()
    next(t for t in at.text_input if t.label == "Why?").set_value("I did own that decision.")
    button(at, "Ask for a review").click().run()
    assert not at.exception and records.flags(sid)[0]["status"] == "open"
    disputed = records.flags(sid)[0]["skill"]

    office_app = signed_in(app)
    office_app.sidebar.radio(key="office_source").set_value(office.SOURCES[1]).run()
    office_app.session_state["office_go"] = "Student Performance"
    office_app.session_state["office_student"] = sid
    office_app.run()
    button(office_app, "Uphold: exclude this score").click().run()
    assert not office_app.exception
    assert disputed not in {o["skill"] for o in records.live_observations(cfg(), {sid})}


def test_placement_office_is_in_the_menu_and_still_locked(app):
    at = app("Placement Office")
    assert not at.exception and not at.metric and at.text_input[0].label == "Placement Office password"
    at.text_input[0].set_value("test-only-password")
    button(at, "Sign in").click().run()
    assert not at.exception and "Total students" in [m.label for m in at.metric]
