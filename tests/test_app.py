"""Offline checks (mock model). Run: python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["PREPAI_MOCK"] = "1"
os.environ["PREPAI_LOG"] = str(Path(tempfile.mkdtemp()) / "log.jsonl")

from streamlit.testing.v1 import AppTest  # noqa: E402

from modules import common, privacy, reports  # noqa: E402

LABELS = ["Case Coach", "Case Interview Simulator", "Project Storyteller", "Mock Interviewer"]


class Tests(unittest.TestCase):
    def test_every_module_runs_a_full_session(self):
        for label in LABELS:
            with self.subTest(label):
                at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
                at.sidebar.selectbox[0].select(label).run()
                at.chat_input[0].set_value("My draft answer").run()
                at.sidebar.button[1].click().run()
                self.assertFalse(at.exception)
                self.assertEqual(len(at.subheader), 1)
                self.assertEqual(len(at.chat_input), 0)

    def test_opening_a_module_is_not_counted(self):
        before = len(reports.read_log())
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        at.sidebar.selectbox[0].select("Mock Interviewer").run()
        self.assertEqual(len(reports.read_log()), before)

    def test_multi_line_gaps(self):
        self.assertEqual(common.gaps_still_open_line("**Gaps still open:**\n- cost side\n* risks\n2. break-even."),
                         "cost side; risks; break-even")

    def test_answer_and_grade_are_off_by_default(self):
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        self.assertFalse(at.toggle[0].value)
        self.assertNotIn("Grade my draft", [b.label for b in at.button])

    def test_answer_and_grade_when_allowed(self):
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        at.toggle[0].set_value(True).run()
        button = lambda label: next(b for b in at.button if b.label == label)
        button("Grade my draft").click().run()
        self.assertEqual([i.value for i in at.info], ["Send your draft first."])
        at.chat_input[0].set_value("My draft").run()
        button("Grade my draft").click().run()
        button("Write model answer").click().run()
        self.assertFalse(at.exception)
        session = at.session_state["session"]
        self.assertEqual(session.assists, {"grade", "model_answer"})
        self.assertIn("a model answer and a practice grade", reports.session_record(session, "Case Coach"))
        self.assertNotIn("Practice score", common.LOG_PATH.read_text())

    def test_usage_view(self):
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        at.sidebar.selectbox[0].select("Usage summary (RA view)").run()
        self.assertFalse(at.exception)

    def test_redaction(self):
        clean, removed = privacy.redact(
            "Mail a.b@x.com or 9876543210. I worked at Zenith Consulting and Acme Widgets Pvt Ltd.")
        for secret in ("a.b@x.com", "9876543210", "Zenith", "Acme"):
            self.assertNotIn(secret, clean)
        self.assertTrue(removed)

    def test_case_figures_are_not_redacted(self):
        text = "1,200,000 orders at Rs 650, capex Rs 15000000, 400000 households, Management Consulting."
        self.assertEqual(privacy.redact(text), (text, []))

    def test_empty_gaps_line(self):
        self.assertEqual(common.gaps_still_open_line("Gaps still open."), "")
        self.assertEqual(common.gaps_still_open_line("**Gaps still open:** cost side"), "cost side")

    def test_usage_counts(self):
        rows = reports.usage_summary([
            {"date": "2026-12-07", "module": "case_coach", "session_id": "a", "turn_number": 1},
            {"date": "2026-12-08", "module": "case_coach", "session_id": "a", "turn_number": 2},
            {"date": "2026-12-08", "module": "case_coach", "session_id": "a", "event": "session_end"},
        ])
        self.assertEqual(rows, [{"week": "2026-W50", "module": "case_coach", "sessions": 1, "turns": 2}])


if __name__ == "__main__":
    unittest.main()
