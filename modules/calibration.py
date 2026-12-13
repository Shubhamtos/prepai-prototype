"""Compares AI scores with human scores on the same anonymised answers and rubric. Human scores are never
filled in by the app: an empty cell is simply not compared."""
import csv
import io

from eval import metrics
from modules import common, evaluator, privacy

COLUMNS = ["item_id", "rubric_id", "category", "question", "answer", "dimension", "human_score"]


def template(rubric: dict) -> str:
    """One row per example answer and dimension, with the score column blank for the human rater."""
    with open(common.ROOT / "eval" / "calibration_items.csv", encoding="utf-8") as f:
        items = [r for r in csv.DictReader(f) if r["rubric_id"] == rubric["id"]]
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS)
    writer.writeheader()
    for item in items:
        for key in evaluator.applicable(rubric, item["category"], False):
            writer.writerow({**item, "dimension": key, "human_score": ""})
    return out.getvalue()


def read(data: bytes, rubric: dict) -> list:
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    if not rows or set(COLUMNS) - set(rows[0]):
        raise ValueError("The file needs the columns " + ", ".join(COLUMNS))
    scored = []
    for r in rows:
        value = (r["human_score"] or "").strip()
        if value:
            if value not in "12345" or len(value) != 1 or r["dimension"] not in rubric["dimensions"]:
                raise ValueError(f"Bad score or dimension in item {r['item_id']}: scores are whole numbers 1 to 5.")
            scored.append(dict(r, human_score=int(value)))
    if not scored:
        raise ValueError("No human scores were filled in.")
    return scored


def compare(rubric: dict, rows: list) -> tuple:
    """(agreement rows, items the AI could not assess)."""
    pairs, failed = [], 0
    for item in dict.fromkeys(r["item_id"] for r in rows):
        mine = [r for r in rows if r["item_id"] == item]
        first = mine[0]
        category = first["category"] if first["category"] in evaluator.CATEGORIES else None
        result = evaluator.assess(rubric, privacy.redact(first["question"])[0], privacy.redact(first["answer"])[0],
                                  "calibration", {}, category=category)
        if result is None:
            failed += 1
            continue
        for r in mine:
            ai = result["dimensions"].get(r["dimension"], {}).get("score")
            pairs.append((r["dimension"], category or result["category"], r["human_score"], ai))
    out = []
    for group, index in (("dimension", 0), ("question type", 1)):
        for name in dict.fromkeys(p[index] for p in pairs):
            both = [(h, a) for *keys, h, a in pairs if keys[index] == name and a is not None]
            unscored = sum(1 for p in pairs if p[index] == name and p[3] is None)
            human, ai = [h for h, _ in both], [a for _, a in both]
            kappa = metrics.quadratic_kappa(human, ai) if len(both) > 1 else None
            out.append({"by": group, "name": name, "pairs": len(both),
                        "AI minus human": round(sum(a - h for h, a in both) / len(both), 2) if both else None,
                        "mean gap": round(sum(abs(a - h) for h, a in both) / len(both), 2) if both else None,
                        "within 1 point %": round(100 * sum(abs(a - h) <= 1 for h, a in both) / len(both)) if both else None,
                        "weighted kappa": None if kappa is None else round(kappa, 2), "AI did not score": unscored})
    return out, failed
