import json

import pytest
from conftest import ROOT, button, send

from eval import metrics, run_eval
from modules import reports, schemas, store


def test_thirty_plus_drafts_with_blank_faculty_columns():
    assert len(list((ROOT / "eval" / "drafts").glob("*.md"))) >= 30
    assert run_eval.faculty_scores() == {}  # never filled by us


def test_agreement_statistics():
    assert metrics.quadratic_kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]) == 1
    assert metrics.quadratic_kappa([1, 5, 1, 5], [5, 1, 5, 1]) == -1
    shrout_fleiss = [[9, 2, 5, 8], [6, 1, 3, 2], [8, 4, 6, 8], [7, 1, 2, 6], [10, 5, 6, 9], [6, 2, 4, 7]]
    assert metrics.icc_2_1(shrout_fleiss) == pytest.approx(0.29, abs=0.005)
    assert metrics.quadratic_kappa([3, 3], [3, 3]) is None


def test_catch_rates():
    turn = dict(gap="You ignore delivery cost", rubric_code="R3", reasoning="r", question="Why so?", open_gaps=[])
    replies = {"a": schemas.CoachTurn(**turn), "b": schemas.CoachTurn(**turn, invented_facts=["x"])}
    out = run_eval.catch_rates(replies, {"a": ["margin_delivery"], "b": []})
    assert out["margin_delivery"] == {"caught": 1, "of": 1} and out["false_alarms_on_clean"] == {"flagged": 1, "of": 1}


def test_reflection_and_learning_delta(app):
    at = send(app(), "We should enter the city.")
    at.sidebar.button[1].click().run()
    at.radio[0].set_value(4)
    next(t for t in at.text_input if t.label.startswith("What will you do")).input("Ask Rahul at Deloitte less.")
    button(at, "Save reflection").click().run()
    row = reports.learning_deltas(store.events())[0]
    assert row["confidence_1_5"] == 4 and row["turns"] == 1 and "Deloitte" not in row["will_change"]
    assert row["student"] and row["open_before"] == row["open_after"]
    assert json.dumps(row)


def test_pilot_code_gives_a_stable_pseudonym(app):
    ids = []
    for _ in range(2):
        at = app()
        next(t for t in at.sidebar.text_input if t.label.startswith("Pilot")).input("PGPM-014").run()
        ids.append(at.session_state["student_id"])
    assert ids[0] == ids[1] and "PGPM" not in ids[0]


def test_csv_cannot_run_formulas():
    assert "'=1+1" in reports.to_csv([{"will_change": "=1+1"}])
