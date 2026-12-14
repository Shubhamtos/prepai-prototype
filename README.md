# PrepAI prototype (coaching and placement-practice modules)

Setup: `python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`, then copy `.env.example` to `.env` and add your AI Studio key.

| Task | Command |
|---|---|
| Demo UI / screenshots | `streamlit run app.py` |
| Check a case summary before loading | `python anonymise_check.py knowledge_files/<case>` |
| Pilot test set (Section 6.4a) | `python test_harness/run_test_set.py` then `python test_harness/compare_to_answer_key.py` |
| Duty tests (Section 4.2a, Case Coach only) | `python safety_tests/run_duty_tests.py` |
| Offline checks | `python -m unittest discover tests` |

`PREPAI_MOCK=1` runs everything offline with fake replies to check the plumbing. Its output is not evidence.

## Configuration
Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` (on Streamlit Cloud: App settings > Secrets).

| Secret | Purpose |
|---|---|
| `GEMINI_API_KEY` | Model access |
| `FACULTY_PASSWORD` | Opens the faculty area at `<app url>/?faculty=1`. Off while unset |
| `PROGRESS_HMAC_KEY` | Signs students' progress files. Without it a key is kept in the database |
| `DATABASE_URL` | Optional Postgres (`pip install "psycopg[binary]"`). Default is SQLite at `data/prepai.db` |

On Streamlit Community Cloud the disk is cleared on restart: without `DATABASE_URL`, logs and faculty
settings are lost and every case returns to `coaching_only`.

## What faculty control
Per case: `coaching_only` (default), `practice_grade`, or `model_answer` (which includes grading), plus
blackout windows that force `coaching_only`. Students have no switch.

## Commands
| Task | Command |
|---|---|
| Tests | `python -m pytest tests` |
| Duty tests (Section 4.2a, Case Coach) | `python safety_tests/run_duty_tests.py` |
| Pilot test set (Section 6.4a) | `python test_harness/run_test_set.py` then `python test_harness/compare_to_answer_key.py` |
| Coach catch rates on seeded errors | `python eval/run_eval.py --catch` |
| Grader agreement with faculty | fill `eval/faculty_scores.csv`, then `python eval/run_eval.py --agreement` |
| Check a case summary before loading | `python anonymise_check.py knowledge_files/<case>` |

Everything under `knowledge_files/`, the three `*_bank/` folders, `test_harness/` and `eval/drafts/` is synthetic
placeholder content. The rubric anchors and the interview-module rubrics are drafts not agreed by faculty.

## Mock interview scoring
See [docs/scoring.md](docs/scoring.md). Each answer takes two model calls.

## Placement intelligence
See [docs/placement.md](docs/placement.md).

## Limits
Redaction (patterns, employer list, spaCy names) misses some names. Voice recordings reach Google unredacted,
after consent. Pasted text is filtered for instructions to the model, which cannot catch every wording.

## AI Intelligence Centre
Diagnosis, support, interventions and the student coach: see [docs/ai_intelligence.md](docs/ai_intelligence.md).
