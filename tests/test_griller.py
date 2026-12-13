import io
import json
import zipfile

import pytest
from conftest import button

from modules import cv, griller, llm, mock_interviewer, progress, store

CV = """Asha Rao
asha.rao@example.com | +91 98765 43210

PROFESSIONAL SUMMARY
Operations manager with 4 years in manufacturing.

WORK EXPERIENCE
Deputy Manager, Operations, Zylker Motors Ltd (Jul 2022 - May 2025)
• Delivered Rs 5.3 Cr annual business impact through cost reduction
• Led a cross-functional team of 12 to cut changeover time by 35%
Graduate Engineer Trainee, Acme Industries Ltd (Jul 2019 - Jun 2021)

SKILLS
Python, SQL, SAP, Lean
"""


def docx(*paragraphs):
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>')
    return out.getvalue()


def unsafe():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", '<!DOCTYPE d [<!ENTITY a "aaaa">]><d>&a;</d>')
    return out.getvalue()


def claims():
    rows = cv.parse(CV)
    lines = cv.anonymise(rows, False)
    return griller.attention_map(lines, {r["id"]: r["section"] for r in rows}, {"role": "Consultant"}, cv.gaps(rows)), lines


def turn(**kw):
    base = {"quality": "partial", "claim_id": "PROFILE", "dimension": "ownership", "question": "What did you own?"}
    return json.dumps({**base, **kw})


def test_docx_and_sections_keep_the_candidates_words():
    text = cv.read_text("cv.docx", docx("WORK EXPERIENCE", "Led a team of 12", "SKILLS", "Python and SQL"))
    rows = cv.parse(text)
    assert [(r["section"], r["text"]) for r in rows] == [("Experience", "Led a team of 12"), ("Skills", "Python and SQL")]
    for bad in (b"not a file", unsafe()):
        with pytest.raises(ValueError):
            cv.read_text("cv.docx", bad)


def test_identifiers_go_and_skills_stay():
    rows = cv.parse(CV)
    seen = "\n".join(cv.anonymise(rows, False).values())
    for private in ("Asha", "example.com", "98765", "Zylker", "Acme"):
        assert private not in seen
    for wanted in ("5.3 Cr", "35%", "SAP", "Python", "[Org A]", "[Org B]"):
        assert wanted in seen
    assert "Zylker" in "\n".join(cv.anonymise(rows, True).values())


def test_gap_between_jobs_is_found_without_judging_it():
    assert cv.gaps(cv.parse(CV))[0][0] == 12


def test_numbers_and_recent_role_are_read_first():
    ranked, _ = claims()
    top = ranked[0]
    assert "it has a number" in top["cues"] and top["attention"] == "High"
    assert all(c["text"] for c in ranked)
    chosen, note = griller.select(ranked, "Career moves and motivation")
    assert chosen and all(c["category"] in ("transition", "profile") for c in chosen) or note


def test_interview_adapts_and_moves_on():
    ranked, lines = claims()
    s = griller.GrillSession(ranked, "\n".join(lines.values()), "Intense", "Full CV", {})
    assert s.open() == griller.OPENING and s.level == 2
    llm.MOCK_QUEUE[:] = [turn(quality="strong")]
    s.send("I ran the plant schedule myself.")
    assert s.level == 3
    llm.MOCK_QUEUE[:] = [turn(quality="cannot_defend", claim_id=ranked[0]["line_id"], question="Which part was yours?")]
    s.send("I am not sure.")
    assert s.level == 2 and s.current()["line_id"] == ranked[0]["line_id"]
    for q in ("Where did the figure come from?", "Who checked it with finance?"):
        llm.MOCK_QUEUE[:] = [turn(quality="cannot_defend", claim_id=ranked[0]["line_id"], question=q)]
        s.send("I don't know.")
    assert s._allowed() == [ranked[1]["line_id"]]  # two failures in a row: stop pushing that line
    assert s.claim_results()["unclear"][0][0] == ranked[0]["line_id"]
    assert store.events("turn")[0]["quality"] == "strong"
    assert not any("5.3" in json.dumps(e) for e in store.events())


def test_repeats_and_invented_contradictions_are_rejected():
    ranked, lines = claims()
    s = griller.GrillSession(ranked, "\n".join(lines.values()), "Moderate", "Full CV", {})
    s.open()
    llm.MOCK_QUEUE[:] = [turn(question=griller.OPENING), turn(question="What did you own?", contradictions=[
        {"said": "I saved 9 crore", "conflicts_with": "5.3 Cr"}])]
    s.send("I led the cost work.")
    assert s.asked[-1] == "What did you own?" and not s.records[-1]["contradictions"]
    assert "I saved 9 crore" in s.records[-1]["missing"]


def test_scorecard_cannot_add_figures():
    ranked, lines = claims()
    s = griller.GrillSession(ranked, "\n".join(lines.values()), "Moderate", "Full CV", {})
    s.open()
    s.send("I led it.")
    made_up = {"wording": [{"line_id": ranked[0]["line_id"], "suggestion": "Saved Rs 80 Cr"}], "practice_questions": []}
    s._assess_answers()
    llm.MOCK_QUEUE[:] = [json.dumps(made_up)] * 2
    s.end()
    assert s.scorecard is None and s.report["rubric_id"] == "resume" and s.defence == 60
    assert progress.entry(s, "Resume Griller", [], [])["speaking"]["cv_defence"] == 60


def test_weak_areas_reach_the_mock_interviewer_without_cv_text():
    s = mock_interviewer.build_session("behavioural", focus=["Ownership"])
    assert "recently weak on: Ownership" in s.chat.system


def test_screens_from_upload_to_scorecard_and_delete(app):
    at = app("Mock Interviewer")
    at.radio(key="mock_tab").set_value("🔥 Resume Griller").run()
    at.checkbox(key="cv_consent").check().run()
    at.text_area(key="cv_text").set_value(CV).run()
    button(at, "Read my CV").click().run()
    assert at.session_state.cv["step"] == "review" and not at.exception
    assert "Asha" not in at.code[0].value and "Zylker" not in at.code[0].value
    button(at, "Build my interviewer attention map").click().run()
    assert at.session_state.cv["step"] == "map" and at.expander
    button(at, "Set up the interview").click().run()
    at.radio(key="cv_mode").set_value("Stress").run()
    button(at, "Start the interview").click().run()
    assert at.chat_message and not at.exception
    at.chat_input[0].set_value("I led the cost programme.").run()
    button(at, "Send this").click().run()
    button(at, "🏁 Finish and get my CV Defence Scorecard").click().run()
    assert not at.exception and any(h.value == "CV Defence Scorecard" for h in at.subheader)
    assert any(h.value == "Interview scorecard" for h in at.subheader)
    button(at, "🗑️ Delete my CV and results").click().run()
    assert "cv" not in at.session_state and ("Resume Griller", "cv") not in at.session_state.sessions


def test_gap_is_still_shown_when_the_line_is_already_on_the_map():
    ranked, _ = claims()
    line = cv.gaps(cv.parse(CV))[0][1]
    assert any("12 months" in cue for c in ranked if c["line_id"] == line for cue in c["cues"]) or any(
        c["category"] == "transition" for c in ranked if c["line_id"] == line)


def pdf(*lines):
    """A minimal one-page PDF with a text layer."""
    text = "BT /F1 12 Tf 14 TL 50 750 Td " + " ".join(f"({l}) Tj T*" for l in lines) + " ET"
    parts = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources "
             "<< /Font << /F1 5 0 R >> >> >>", f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
             "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = "%PDF-1.4\n", []
    for n, body in enumerate(parts, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n"
    table = "".join(f"{o:010d} 00000 n \n" for o in offsets)
    return (out + f"xref\n0 6\n0000000000 65535 f \n{table}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF"
            ).encode()


def test_pdf_cv_is_read_and_a_scan_returns_nothing():
    data = pdf("WORK EXPERIENCE", "Led a team of 12 and cut changeover time by 35 percent across two plants",
               "SKILLS", "Python and SQL for operations reporting")
    rows = cv.parse(cv.read_text("cv.pdf", data))
    assert [r["section"] for r in rows] == ["Experience", "Skills"] and "35 percent" in rows[0]["text"]
    assert cv.read_text("cv.pdf", pdf("")) == ""
