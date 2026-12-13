"""All arithmetic for interview scores. No model is involved here.

Question score  = sum(score/5 x weight) over assessed dimensions, scaled by the weight assessed.
Dimension score = mean of its integer scores over the questions that assessed it.
Final score     = sum(dimension/5 x weight) over assessed dimensions, scaled by the weight assessed.
Coverage        = weight assessed / 100. Below COMPARABLE, a score is marked not comparable.
A dimension without enough evidence is left out; it is never counted as zero."""

COMPARABLE = 70
BANDS = [(85, "Exceptional"), (70, "Strong"), (55, "Meets expectations"), (40, "Developing"), (0, "Needs significant work")]


def points(score, weight):
    return round(score / 5 * weight, 2)


def band(final):
    return next(name for floor, name in BANDS if final >= floor) if final is not None else "Not assessed"


def question(rows: list) -> dict:
    """rows: [{"weight", "score" (None if not assessed)}], only for dimensions that fit the question."""
    used = [r for r in rows if r["score"] is not None]
    assessed = sum(r["weight"] for r in used)
    applicable = sum(r["weight"] for r in rows)
    earned = sum(points(r["score"], r["weight"]) for r in used)
    return {"score": round(100 * earned / assessed, 1) if assessed else None,
            "coverage": round(100 * assessed / applicable) if applicable else 0}


def confidence(coverage: int, answers: int) -> str:
    if coverage >= 80 and answers >= 5:
        return "high"
    return "medium" if coverage >= COMPARABLE and answers >= 3 else "low"


def interview(rubric: dict, assessments: list) -> dict:
    """assessments: per-question results, each with "dimensions": {id: {"score": int or None, ...}}."""
    dims, earned, assessed = {}, 0.0, 0
    for key, spec in rubric["dimensions"].items():
        scores = [a["dimensions"][key]["score"] for a in assessments
                  if a["dimensions"].get(key, {}).get("score") is not None]
        mean = sum(scores) / len(scores) if scores else None
        dims[key] = {"name": spec["name"], "weight": spec["weight"], "scores": scores,
                     "score": None if mean is None else round(mean, 2),
                     "points": None if mean is None else points(mean, spec["weight"])}
        if mean is not None:
            earned += mean / 5 * spec["weight"]
            assessed += spec["weight"]
    final = round(100 * earned / assessed, 1) if assessed else None
    done = [a for a in assessments if a.get("score") is not None]
    return {"rubric_id": rubric["id"], "version": rubric["version"], "rubric": rubric["name"], "final": final,
            "earned": round(earned, 1), "assessed_weight": assessed, "coverage": assessed, "band": band(final),
            "comparable": assessed >= COMPARABLE, "confidence": confidence(assessed, len(done)),
            "questions": len(done), "dimensions": dims}
