"""How confident a spoken answer comes across, from things that can be counted: words, voice, face, shoulders and
hands. It describes the delivery an interviewer would see, not how the student feels, and it says nothing about
ability. Practice feedback for the student only: it is not stored, not part of any score, and never reaches the
Placement Office. The cut-offs are our own and have not been validated against interviewers' judgement."""

PACE = (120, 160)
GROUPS = ("Speech", "Voice", "Face and eyes", "Shoulders and hands")
NOTE = ("This rates how your delivery comes across, not how you feel or how good your answer is. The cut-offs are "
        "untested estimates, and glasses, lighting, camera angle, disability or your usual way of speaking can skew "
        "it. It is not saved or shared with the Placement Office.")


def _rate(rules: list) -> dict:
    """rules = [(points lost, reason)]. Only rules that cost something are listed."""
    lost = [(round(p), reason) for p, reason in rules if round(p) > 0]
    return {"score": max(0, 100 - sum(p for p, _ in lost)), "reasons": [r for _, r in sorted(lost, reverse=True)]}


def _speech(a: dict):
    words = a.get("words", 0)
    if words < 20:
        return None
    per_100 = lambda key: 100 * a.get(key, 0) / words
    return _rate([(min(30, 5 * max(0, per_100("fillers") - 2)), "filler words"),
                  (min(20, 6 * max(0, per_100("hedges") - 1)), "hedging such as 'I think' or 'maybe'"),
                  (min(20, 8 * a.get("pauses", 0)), "long pauses"),
                  (min(15, 5 * a.get("corrections", 0)), "restarting sentences")])


def _voice(a: dict):
    pace, fade = a.get("wpm"), a.get("volume_fade")
    if not pace or a.get("words", 0) < 20:
        return None
    return _rate([(min(40, max(0, PACE[0] - pace)), "slow pace"), (min(40, max(0, pace - PACE[1])), "rushed pace"),
                  (25 if "very quiet" in a.get("audio_problems", []) else 0, "very quiet voice"),
                  (20 if fade is not None and fade < 0.6 else 0, "voice trailing off towards the end")])


def _face(seen: dict):
    value = lambda name: seen.get(name) or 0
    if not seen or value("face_missing_pct") > 80:
        return None
    return _rate([(0.5 * value("away_pct"), "looking away from the camera"),
                  (0.3 * value("eyes_away_pct"), "eyes turned aside"),
                  (0.4 * max(0, value("tense_face_pct") - 15), "tight brows or lips"),
                  (min(20, max(0, value("head_movement") - 25)), "a restless head")])


def _body(seen: dict):
    value = lambda name: seen.get(name) or 0
    if not seen or value("shoulders_pct") < 30:
        return None
    return _rate([(0.4 * value("tilted_pct"), "tilted shoulders"),
                  (0.4 * max(0, value("raised_shoulders_pct") - 10), "raised shoulders"),
                  (min(20, 80 * max(0, value("shoulder_sway") - 0.15)), "swaying"),
                  (0.3 * value("arms_crossed_pct"), "crossed arms"),
                  (0.6 * max(0, value("hand_face_pct") - 5), "hand near your face"),
                  (0.5 * max(0, value("fast_hands_pct") - 25), "quick hand movements")])


def assess(answers: list) -> dict:
    """Over one or more answers' measures. A group nothing was measured for is None, not zero."""
    found = {name: [] for name in GROUPS}
    for a in answers:
        seen = a.get("camera") or {}
        for name, result in zip(GROUPS, (_speech(a), _voice(a), _face(seen), _body(seen))):
            if result:
                found[name].append(result)
    groups = {}
    for name, results in found.items():
        reasons = [r for result in results for r in result["reasons"]]
        groups[name] = None if not results else {
            "score": round(sum(r["score"] for r in results) / len(results)),
            "reasons": sorted(dict.fromkeys(reasons), key=reasons.count, reverse=True)[:3]}
    scored = [g["score"] for g in groups.values() if g]
    overall = round(sum(scored) / len(scored)) if scored else None
    label = ("Not enough to judge" if overall is None else "Comes across as confident" if overall >= 80
             else "Mostly steady, with some hesitant signals" if overall >= 60 else "Comes across as hesitant")
    return {"overall": overall, "label": label, "groups": groups}


def markdown(result: dict) -> str:
    if result["overall"] is None:
        return "**Delivery confidence:** the answer was too short to judge."
    out = [f"**Delivery confidence: {result['overall']}/100. {result['label']}.**"]
    for name, group in result["groups"].items():
        if group is None:
            out.append(f"- {name}: not measured")
        else:
            why = f". Lowered by {', '.join(group['reasons'])}" if group["reasons"] else ""
            out.append(f"- {name}: {group['score']}/100{why}")
    return "\n".join(out + ["", NOTE])


# ---- what a good interview looks like ---------------------------------------
def _camera(key, needs="face"):
    """Mean of one camera number over the answers where that part of the body was in view."""
    def read(answers):
        values = []
        for a in answers:
            seen = a.get("camera") or {}
            visible = ((seen.get("face_missing_pct") or 0) <= 80 if needs == "face"
                       else (seen.get("shoulders_pct") or 0) >= 30)
            if seen and visible and seen.get(key) is not None:
                values.append(seen[key])
        return sum(values) / len(values) if values else None
    return read


def _per_100(key):
    def read(answers):
        words = sum(a.get("words", 0) for a in answers)
        return 100 * sum(a.get(key, 0) for a in answers) / words if words >= 20 else None
    return read


def _spoken(key):
    def read(answers):
        values = [a[key] for a in answers if a.get(key) is not None and a.get("words", 0) >= 20]
        return sum(values) / len(values) if values else None
    return read


_pct = lambda v: f"{v:.0f}% of the time"
# (area, signal, what to do in the interview, target, read the measure, within target?, how to show it)
GUIDE = [
    ("Speech", "Pace", "Speak a little slower than in conversation and finish your words.",
     f"{PACE[0]}-{PACE[1]} words a minute", _spoken("wpm"), lambda v: PACE[0] <= v <= PACE[1],
     lambda v: f"{v:.0f} words a minute"),
    ("Speech", "Filler words", "Replace 'um', 'you know' and 'basically' with a silent beat.",
     "2 or fewer per 100 words", _per_100("fillers"), lambda v: v <= 2, lambda v: f"{v:.1f} per 100 words"),
    ("Speech", "Hedging", "State what you did: 'I decided', not 'I think I sort of decided'.",
     "1 or fewer per 100 words", _per_100("hedges"), lambda v: v <= 1, lambda v: f"{v:.1f} per 100 words"),
    ("Speech", "Pauses", "Pause briefly to think before you start, then keep going.",
     "no silence of 2 seconds or more mid-answer", _spoken("pauses"), lambda v: v < 1,
     lambda v: f"{v:.1f} long pauses per answer"),
    ("Speech", "Restarts", "Finish the sentence you started rather than beginning again.",
     "about none", _spoken("corrections"), lambda v: v < 1, lambda v: f"{v:.1f} per answer"),
    ("Speech", "Voice to the end", "Say the result of your story as firmly as the opening.",
     "the ending at least 60% as loud as the start", _spoken("volume_fade"), lambda v: v >= 0.6,
     lambda v: f"{100 * v:.0f}% of the starting loudness"),
    ("Facial expression", "Eye contact", "Look at the interviewer; on video, at the lens. Glancing away to think is fine.",
     "looking away 20% of the time or less", _camera("away_pct"), lambda v: v <= 20, _pct),
    ("Facial expression", "Brows and lips", "Let the forehead and jaw relax, especially on a hard question.",
     "tight 15% of the time or less", _camera("tense_face_pct"), lambda v: v <= 15, _pct),
    ("Facial expression", "Smile", "Smile at the greeting, when a story went well, and when you thank them.",
     "some of the time, not fixed", _camera("smile_pct"), lambda v: 3 <= v <= 60, _pct),
    ("Facial expression", "Head", "Nod to show you are following; otherwise keep your head settled.",
     "little restless movement", _camera("head_movement"), lambda v: v <= 25,
     lambda v: "settled" if v <= 25 else "moving a lot"),
    ("Shoulders", "Level", "Sit back fully in the chair with both shoulders even.",
     "tilted 15% of the time or less", _camera("tilted_pct", "body"), lambda v: v <= 15, _pct),
    ("Shoulders", "Relaxed", "Drop your shoulders and breathe out before you answer.",
     "raised 10% of the time or less", _camera("raised_shoulders_pct", "body"), lambda v: v <= 10, _pct),
    ("Shoulders", "Still", "Plant your feet; do not rock or swivel.",
     "no noticeable swaying", _camera("shoulder_sway", "body"), lambda v: v <= 0.15,
     lambda v: "steady" if v <= 0.15 else "swaying"),
    ("Shoulders", "Posture", "Stay upright, leaning slightly forward to make a point and then holding it.",
     "large leaning changes 30% of the time or less", _camera("lean_change_pct", "body"), lambda v: v <= 30, _pct),
    ("Hand gestures", "Open arms", "Rest your hands on the table or lap, arms uncrossed.",
     "crossed 5% of the time or less", _camera("arms_crossed_pct", "body"), lambda v: v <= 5, _pct),
    ("Hand gestures", "Away from the face", "Keep hands off your face, hair and neck.",
     "near the face 5% of the time or less", _camera("hand_face_pct", "body"), lambda v: v <= 5, _pct),
    ("Hand gestures", "Calm movement", "Use a few open gestures to mark points, at chest height, then rest.",
     "quick movements 25% of the time or less", _camera("fast_hands_pct", "body"), lambda v: v <= 25, _pct),
]
CAVEAT = ("These are common interview-coaching habits, and the targets are our own estimates, not a standard any "
          "employer publishes. Norms differ between people and places; what you say matters most.")


def guide() -> str:
    out = []
    for area in dict.fromkeys(row[0] for row in GUIDE):
        out += [f"**{area}**", "| What to do | Target |", "|---|---|"]
        out += [f"| {todo} | {target} |" for a, _, todo, target, *_ in GUIDE if a == area] + [""]
    return "\n".join(out + [CAVEAT])


def comparison(answers: list) -> str:
    """The same targets against what was measured, so the student sees what to change."""
    out = ["**Against what a strong interview looks like**", "", "| Signal | Target | You | |", "|---|---|---|---|"]
    fixes = []
    for area, signal, todo, target, read, good, show in GUIDE:
        value = read(answers)
        if value is None:
            out.append(f"| {area}: {signal} | {target} | not measured | |")
            continue
        ok = good(value)
        out.append(f"| {area}: {signal} | {target} | {show(value)} | {'✅ on target' if ok else '🔸 work on this'} |")
        if not ok:
            fixes.append(f"- **{signal}:** {todo}")
    if fixes:
        out += ["", "**Do this next time**", *fixes[:5]]
    return "\n".join(out + ["", CAVEAT])
