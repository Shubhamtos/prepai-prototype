from pathlib import Path

HERE = Path(__file__).resolve().parent
TEST_CASES = HERE / "test_cases"
ANSWER_KEY = HERE / "answer_key"
RESULTS = HERE / "results"

RUNS_PER_CASE = 3
# PROVISIONAL. Section 6.4a still reads "[pass mark, set with sponsor]". Change once agreed.
PASS_MARK = 0.70
