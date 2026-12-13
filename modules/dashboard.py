"""Progress across mock interviews, from the stored scores. Nothing is rescored."""
import statistics

import streamlit as st


def attempts(history: list) -> list:
    return [dict(r["assessment"], date=r["date"], module=r["module"]) for r in history if r.get("assessment")]


def analyse(rows: list) -> dict:
    """`rows` are oldest first. Changes are only computed between attempts on the same rubric."""
    latest = rows[-1]
    same = [r for r in rows if r["rubric_id"] == latest["rubric_id"]]
    previous = same[-2] if len(same) > 1 else None
    change = []
    for name, score in latest["dims"].items():
        before = previous["dims"].get(name) if previous else None
        change.append({"competency": name, "previous": before, "current": score,
                       "change": None if before is None else round(score - before, 2)})
    low = {}
    for r in rows:
        for name, score in r["dims"].items():
            if score < 3:
                low[name] = low.get(name, 0) + 1
    repeated = sorted((n for n, c in low.items() if c >= 2), key=lambda n: -low[n])
    finals = [r["final"] for r in same if r["final"] is not None]
    weakest = min(latest["dims"], key=latest["dims"].get) if latest["dims"] else None
    return {"change": change, "repeated": repeated,
            "spread": round(statistics.pstdev(finals), 1) if len(finals) > 1 else None,
            "version_changed": bool(previous) and previous["version"] != latest["version"],
            "next": (f"Another {latest['rubric_id'].replace('_', ' ')} interview, concentrating on {weakest.lower()}."
                     if weakest else "Complete an interview with at least one assessed answer.")}


def show(history: list):
    rows = attempts(history)
    if not rows:
        return
    st.subheader("Mock interview assessments")
    st.caption("A single score is not placement readiness. Look at the pattern over several interviews.")
    st.table([{"date": r["date"], "rubric": f"{r['rubric_id']} v{r['version']}", "score": r["final"],
               "coverage %": r["coverage"], "difficulty": r["difficulty"], "mode": r["mode"]} for r in rows])
    data = analyse(rows)
    if data["version_changed"]:
        st.warning("The rubric changed between your last two attempts, so compare them with care.")
    st.markdown("**Latest attempt against the previous one on the same rubric**")
    show_number = lambda v, sign="": "–" if v is None else f"{v:{sign}.1f}"
    st.table([{"competency": c["competency"], "previous": show_number(c["previous"]),
               "current": show_number(c["current"]), "change": show_number(c["change"], "+")} for c in data["change"]])
    if data["spread"] is not None:
        st.write(f"Consistency: your scores on this rubric vary by about {data['spread']} points.")
    if data["repeated"]:
        st.warning("Weak more than once: " + ", ".join(data["repeated"]) + ".")
    st.success("Recommended next: " + data["next"])
