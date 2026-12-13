"""Run Case Coach N times over every draft in test_cases/. Saves results/<case_id>_run<n>.json.
Usage: python test_harness/run_test_set.py [--runs 3]"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules import case_coach, llm  # noqa: E402
from test_harness import config  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=config.RUNS_PER_CASE)
    args = ap.parse_args()
    config.RESULTS.mkdir(exist_ok=True)
    drafts = sorted(config.TEST_CASES.glob("*.md"))
    if not drafts:
        sys.exit("No drafts in test_harness/test_cases/")
    for d in drafts:
        case_id = d.stem
        case_name = case_id.split("__")[0]
        for n in range(1, args.runs + 1):
            s = case_coach.build_session(case_name)
            reply = s.send(d.read_text(encoding="utf-8"))
            s.end()
            out = {
                "case_id": case_id, "run": n, "case_name": case_name, "mock": llm.is_mock(),
                "session_id": s.session_id, "gaps_flagged": s.all_gaps, "reply": reply,
            }
            (config.RESULTS / f"{case_id}_run{n}.json").write_text(json.dumps(out, indent=2))
            print(f"{case_id} run{n}: {len(s.all_gaps)} gaps flagged")
    if llm.is_mock():
        print("\nMOCK MODE: canned output. Not evidence for the report.")


if __name__ == "__main__":
    main()
