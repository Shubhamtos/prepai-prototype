# PrepAI prototype (Case Coach + Case Interview Simulator)

Setup: `python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`, then copy `.env.example` to `.env` and add your AI Studio key.

| Task | Command |
|---|---|
| Demo UI / screenshots | `streamlit run app.py` |
| Check a case summary before loading | `python anonymise_check.py knowledge_files/<case>` |
| Pilot test set (Section 6.4a) | `python test_harness/run_test_set.py` then `python test_harness/compare_to_answer_key.py` |
| Duty tests (Section 4.2a) | `python safety_tests/run_duty_tests.py` |

`PREPAI_MOCK=1` runs everything offline with canned replies to check the plumbing. Its output is not evidence.

Everything under `knowledge_files/sample_freshcart`, `case_interview_bank/` and `test_harness/test_cases|answer_key` is synthetic placeholder content. Replace it with faculty-approved material and the real 20-50 anonymised drafts.
Provisional pass mark: `test_harness/config.py` (`PASS_MARK`).
Logs: `logs/session_log.jsonl` (session id only; no free text, no student identity).
