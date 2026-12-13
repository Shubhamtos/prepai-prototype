"""Percent agreement between Case Coach flagged gaps and the faculty/RA answer key.
Agreement = share of answer-key gaps that Case Coach also flagged (recall).
Matching is by Gemini judge, with a keyword-overlap fallback (mock / API failure).
Usage: python test_harness/compare_to_answer_key.py"""
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules import llm  # noqa: E402
from test_harness import config  # noqa: E402

STOP = set("the a an of to and or is are in on for not no with without that this it as be by from at was were".split())


def _tokens(s):
    return {w for w in re.findall(r"[a-z]+", s.lower()) if w not in STOP and len(w) > 2}


def keyword_match(key_gaps, flagged):
    hit = []
    for i, k in enumerate(key_gaps):
        kt = _tokens(k)
        if any(kt and len(kt & _tokens(f)) / len(kt) >= 0.4 for f in flagged):
            hit.append(i)
    return hit, "keyword"


def judge_match(key_gaps, flagged):
    data = llm.generate_json(
        "You compare two lists of gaps found in a student's case analysis. For each KEY gap, decide "
        "whether any FLAGGED gap identifies the same underlying weakness (wording may differ). "
        'Return JSON {"matched_key_indices": [0-based indices of key gaps that are matched]}.\n\n'
        f"KEY: {json.dumps(key_gaps)}\nFLAGGED: {json.dumps(flagged)}"
    )
    if isinstance(data, dict) and isinstance(data.get("matched_key_indices"), list):
        n = len(key_gaps)
        return sorted({i for i in data["matched_key_indices"] if isinstance(i, int) and 0 <= i < n}), "llm"
    return keyword_match(key_gaps, flagged)


def main():
    rows = []
    for f in sorted(config.RESULTS.glob("*_run*.json")):
        r = json.loads(f.read_text())
        key_file = config.ANSWER_KEY / f"{r['case_id']}.json"
        if not key_file.exists():
            print(f"skip {f.name}: no answer key")
            continue
        key = json.loads(key_file.read_text())["gaps"]
        hit, method = judge_match(key, r["gaps_flagged"])
        pct = len(hit) / len(key) if key else 0.0
        rows.append({
            "case_id": r["case_id"], "run": r["run"], "agreement_pct": round(100 * pct, 1),
            "key_gaps": len(key), "matched": len(hit), "flagged": len(r["gaps_flagged"]),
            "matcher": method, "below_pass_mark": pct < config.PASS_MARK, "mock": r.get("mock", False),
        })
    if not rows:
        sys.exit("No results to compare. Run run_test_set.py first.")
    print(f"{'case id':<28}{'run':>4}{'agree %':>9}{'matched':>9}{'flagged':>9}  matcher  flag")
    for x in rows:
        flag = f"BELOW {config.PASS_MARK:.0%}" if x["below_pass_mark"] else "ok"
        print(f"{x['case_id']:<28}{x['run']:>4}{x['agreement_pct']:>9}{str(x['matched'])+'/'+str(x['key_gaps']):>9}"
              f"{x['flagged']:>9}  {x['matcher']:<8} {flag}")
    mean = sum(x["agreement_pct"] for x in rows) / len(rows)
    below = sum(x["below_pass_mark"] for x in rows)
    print(f"\nMean agreement {mean:.1f}% over {len(rows)} runs; {below} below the provisional pass mark "
          f"({config.PASS_MARK:.0%}, to be set with sponsor).")
    if any(x["mock"] for x in rows):
        print("WARNING: includes MOCK runs. Not evidence for the report.")
    with open(config.RESULTS / "summary.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
