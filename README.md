# PrepAI prototype (coaching and placement-practice modules)

Setup: `python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`, then copy `.env.example` to `.env` and add your AI Studio key.

| Task | Command |
|---|---|
| Demo UI / screenshots | `streamlit run app.py` |
| Check a case summary before loading | `python anonymise_check.py knowledge_files/<case>` |
| Pilot test set (Section 6.4a) | `python test_harness/run_test_set.py` then `python test_harness/compare_to_answer_key.py` |
| Duty tests (Section 4.2a, Case Coach only) | `python safety_tests/run_duty_tests.py` |
| Offline checks | `python -m unittest discover tests` |

`PREPAI_MOCK=1` runs everything offline with canned replies to check the plumbing. Its output is not evidence.

The app also has a usage summary (counts only) and a downloadable session record for the AI-use declaration. Job Description Prep and Résumé Grilling build a mock interview from pasted text. My progress shows which rubric points keep coming up, kept in a file the student downloads. Interview modules accept spoken answers after consent; the recording is sent to Google unredacted. Case Coach has an off-by-default switch for a model answer and a practice grade, which departs from the report's coach-never-grades rule. Student text is redacted for common identifiers before it is sent to the model.

The rubrics in `storyteller_bank/` and `mock_interview_bank/` are drafts that the faculty guide has not agreed.

Everything under `knowledge_files/sample_freshcart`, `case_interview_bank/`, `storyteller_bank/`, `mock_interview_bank/` and `test_harness/test_cases|answer_key` is synthetic placeholder content. Replace it with faculty-approved material and the real 20-50 anonymised drafts.
Provisional pass mark: `test_harness/config.py` (`PASS_MARK`).
Logs: `logs/session_log.jsonl` (session id only; no free text, no student identity).
