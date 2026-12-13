"""Rubrics and their versions. Version 1 is built in (rubrics/defaults.json); faculty edits are new versions
in the database. An assessment keeps the version and weights it was scored with."""
import copy
import datetime as dt
import json
from functools import lru_cache

from modules import common, store

LEVELS = ["Poor", "Below expectations", "Meets expectations", "Strong", "Exceptional"]


@lru_cache
def _defaults() -> dict:
    return json.loads((common.ROOT / "rubrics" / "defaults.json").read_text(encoding="utf-8"))


def ids() -> list:
    return list(_defaults()["rubrics"])


def _built_in(rubric_id: str) -> dict:
    data = _defaults()
    base = data["rubrics"][rubric_id]
    return {"id": rubric_id, "version": 1, "name": base["name"],
            "dimensions": {d: {**copy.deepcopy(data["dimensions"][d]), "weight": w} for d, w in base["weights"].items()}}


def versions(rubric_id: str) -> list:
    """[{version, active, created, note}] newest first, including the built-in one."""
    rows = store.query("SELECT version, active, created, note FROM rubric_versions WHERE rubric_id = ? "
                       "ORDER BY version DESC", (rubric_id,))
    saved = [{"version": v, "active": bool(a), "created": c, "note": n} for v, a, c, n in rows]
    return saved + [{"version": 1, "active": not any(s["active"] for s in saved), "created": "built in", "note": ""}]


def get(rubric_id: str, version: int) -> dict:
    if version == 1:
        return _built_in(rubric_id)
    rows = store.query("SELECT data FROM rubric_versions WHERE rubric_id = ? AND version = ?", (rubric_id, version))
    if not rows:
        raise KeyError(f"{rubric_id} v{version}")
    return json.loads(rows[0][0])


def active(rubric_id: str) -> dict:
    return get(rubric_id, next(v["version"] for v in versions(rubric_id) if v["active"]))


def validate(rubric: dict) -> None:
    weights = [d["weight"] for d in rubric["dimensions"].values()]
    if any(w < 0 for w in weights) or sum(weights) != 100:
        raise ValueError(f"Weights must be 0 or more and total 100; they total {sum(weights)}.")
    for d in rubric["dimensions"].values():
        if len(d["anchors"]) != 5 or not all(a.strip() for a in d["anchors"]) or not d["definition"].strip():
            raise ValueError(f"{d['name']}: needs a definition and five scoring descriptions.")


def save(rubric: dict, note: str = "") -> int:
    """Stores a new version and makes it the active one. Old versions are never changed."""
    validate(rubric)
    number = versions(rubric["id"])[0]["version"] + 1
    store.query("UPDATE rubric_versions SET active = 0 WHERE rubric_id = ?", (rubric["id"],))
    store.query("INSERT INTO rubric_versions VALUES (?,?,?,?,?,?)",
                (rubric["id"], number, 1, dt.date.today().isoformat(), note,
                 json.dumps({**rubric, "version": number}, ensure_ascii=False)))
    return number


def activate(rubric_id: str, version: int) -> None:
    """Version 1 (built in) is active when no saved version is."""
    store.query("UPDATE rubric_versions SET active = 0 WHERE rubric_id = ?", (rubric_id,))
    store.query("UPDATE rubric_versions SET active = 1 WHERE rubric_id = ? AND version = ?", (rubric_id, version))
