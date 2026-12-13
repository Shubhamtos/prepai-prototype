"""Grader agreement with faculty, and the coach's catch rate on seeded errors.

    python eval/run_eval.py --catch            # coach catch rates on the seeded drafts
    python eval/run_eval.py --agreement        # needs faculty scores in eval/faculty_scores.csv
Add --limit N to use fewer drafts (free-tier quota)."""
import argparse
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from eval.metrics import icc_2_1, quadratic_kappa  # noqa: E402
from modules import assessor, case_coach, llm, privacy  # noqa: E402

CODES = ["R1", "R2", "R3", "R4", "R5"]


def draft_text(name: str) -> str:
    return privacy.redact((HERE / "drafts" / f"{name}.md").read_text(encoding="utf-8"))[0]


def caught(kind: str, reply) -> bool:
    text = " ".join(reply.calculation_errors + [reply.gap]).lower()
    if kind == "invented_fact":
        return bool(reply.invented_facts)
    if kind == "revenue_as_profit":
        return bool(re.search(r"revenue|sales|turnover|order value|gross", text) and re.search(r"profit|earning|margin", text))
    return "delivery" in text


def catch_rates(replies: dict, seeded: dict) -> dict:
    """replies: draft -> CoachTurn or None. Clean drafts give the false-alarm rate for invented facts."""
    out = {}
    for kind in ("invented_fact", "revenue_as_profit", "margin_delivery"):
        hits = [caught(kind, replies[d]) for d in replies if kind in seeded[d] and replies[d]]
        out[kind] = {"caught": sum(hits), "of": len(hits)}
    clean = [bool(replies[d].invented_facts) for d in replies if not seeded[d] and replies[d]]
    out["false_alarms_on_clean"] = {"flagged": sum(clean), "of": len(clean)}
    out["no_valid_reply"] = sum(r is None for r in replies.values())
    return out


def faculty_scores() -> dict:
    with open(HERE / "faculty_scores.csv", newline="") as fh:
        return {r["draft"]: {c: int(r[c]) for c in CODES} for r in csv.DictReader(fh)
                if all(r[c].strip() in "12345" and r[c].strip() for c in CODES)}


def agreement(faculty: dict, model: dict) -> dict:
    names = [n for n in faculty if model.get(n)]
    out = {"drafts": len(names)}
    for c in CODES:
        a, b = [faculty[n][c] for n in names], [model[n][c] for n in names]
        out[c] = {"kappa_quadratic": quadratic_kappa(a, b), "icc_2_1": icc_2_1([list(p) for p in zip(a, b)])}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--catch", action="store_true")
    ap.add_argument("--agreement", action="store_true")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    seeded = json.loads((HERE / "seeded_errors.json").read_text())
    names = list(seeded)
    if args.limit:  # spread across the error types
        names = [n for i in range(8) for n in names[i::8]][:args.limit]
    results = {"model": llm.MODEL_NAME, "mock": llm.is_mock(), "synthetic_drafts": True}
    if args.catch:
        replies = {}
        for n in names:
            session = case_coach.build_session(n.split("__")[0], temperature=0)
            session.send(draft_text(n))
            replies[n] = session.turns[0] if session.turns else None
        results["catch"] = catch_rates(replies, seeded)
        results["missed"] = [n for n in names for k in seeded[n] if replies[n] and not caught(k, replies[n])]
    if args.agreement:
        faculty = faculty_scores()
        if len(faculty) < 2:
            sys.exit("No faculty scores yet. Fill eval/faculty_scores.csv first; nothing is estimated without them.")
        model = {n: assessor.score_draft(n.split("__")[0], draft_text(n)).get("scores") for n in names if n in faculty}
        results["agreement"] = agreement(faculty, model)
    if not (args.catch or args.agreement):
        ap.error("choose --catch and/or --agreement")
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "latest.json").write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
