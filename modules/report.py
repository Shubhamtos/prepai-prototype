"""The end-of-interview report. Every score, observation and exercise here is worked out by rule from the
per-answer measures, so the report cannot state anything that was not measured. Weights and cut-offs are
our own and have not been validated against faculty or recruiter judgement."""

PACE = (120, 160)  # words a minute

EXERCISES = {
    "structure": ("Answer structure", "Practise two-minute structured answers.",
                  "Take five likely questions. Write one line for each part (for STAR: Situation, Task, Action, "
                  "Result), then answer aloud in two minutes without reading."),
    "star": ("STAR framework", "Rehearse three experience stories in STAR order.",
             "Pick a leadership, a conflict and a failure story. Spend most of the time on your own actions."),
    "outcome": ("Measurable outcomes", "Include measurable outcomes in project explanations.",
                "For each résumé line, note the before figure, the after figure and how you measured it."),
    "relevance": ("Answering the question", "Practise follow-up questions and case-based challenges.",
                  "Before answering, repeat the question in your head and make your first sentence answer it. "
                  "Ask one clarifying question when the question is unclear."),
    "clarity": ("Clarity and language", "Use shorter sentences and plain professional words.",
                "Record one answer, read the typed text and cut every phrase that adds nothing."),
    "pace": ("Speaking pace", f"Aim for {PACE[0]}-{PACE[1]} words a minute.",
             "Read a 140-word paragraph aloud in exactly one minute, then answer a question at the same speed."),
    "fluency": ("Fillers and pauses", "Replace fillers with a short silent pause.",
                "Answer for one minute. Each time you catch a filler, stop, breathe and restart the sentence."),
    "nonverbal": ("On-camera presence", "Practise with the camera at eye level.",
                  "Put a mark beside the lens, keep your shoulders in view and replay one answer with the sound off."),
    "setup": ("Camera and sound setup", "Fix the setup before the next interview.",
              "Use a quiet room, light in front of you, camera at eye level and a ten-second test recording."),
}


def _mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values)) if values else None


def _pace_score(wpm):
    off = max(PACE[0] - wpm, wpm - PACE[1], 0)
    return max(0, round(100 - 1.5 * off))


def _nonverbal(seen: dict):
    if (seen.get("face_missing_pct") or 0) > 80:  # nothing to judge; the setup advice covers it
        return None
    value = lambda name: seen.get(name) or 0
    lost = (0.5 * value("away_pct") + 0.5 * value("face_missing_pct") + 0.2 * value("tilted_pct")
            + 0.3 * value("hand_face_pct") + max(0, value("head_movement") - 25))
    return max(0, round(100 - lost))


def build(answers: list, minutes: float) -> dict:
    out_of_100 = lambda key: _mean([a[key] * 20 for a in answers if key in a])
    cameras = [a["camera"] for a in answers if a.get("camera")]
    count = lambda key: sum(1 for a in answers if a.get(key))
    judged = sum(1 for a in answers if "relevance" in a)
    clarity = _mean([(a["clarity"] + a["professional"]) * 10 for a in answers if "clarity" in a])
    scores = {
        "Answer structure": _mean([a.get("parts") for a in answers]),
        "Communication clarity": clarity,
        "Question relevance": out_of_100("relevance"),
        "Speaking pace": _mean([_pace_score(a["wpm"]) for a in answers if a.get("wpm") and a.get("words", 0) >= 20]),
        "STAR framework usage": _mean([a["parts"] for a in answers if a.get("framework") == "STAR"]),
        "Fluency and hesitation": out_of_100("fluency"),
        "Non-verbal presentation": _mean([_nonverbal(c) for c in cameras]),
    }
    paces = [a["wpm"] for a in answers if a.get("wpm") and a.get("words", 0) >= 20]
    facts = {
        "Answers with an example from experience": f"{count('gave_example')} of {judged}",
        "Answers with a measurable outcome": f"{count('measurable_outcome')} of {judged}",
        "Clarifying questions asked": str(count("asked_clarifying")),
        "Challenges adapted to": (f"{count('adapted')} of {count('challenged')}" if count("challenged")
                                  else "no challenge came up"),
        "Answer completeness": (f"{_mean([a['completeness'] * 20 for a in answers if 'completeness' in a])}/100"
                                if judged else "not measured"),
        "Pace across answers": f"{min(paces)}-{max(paces)} words a minute" if paces else "not measured",
        "Filler words": str(sum(a.get("fillers", 0) for a in answers)),
        "Long pauses": str(sum(a.get("pauses", 0) for a in answers)),
        "Self-corrections": str(sum(a.get("corrections", 0) for a in answers)),
    }
    setup = sorted({p for a in answers for p in a.get("audio_problems", [])})
    setup = [f"The sound was {p}." for p in setup]
    for camera_numbers in cameras:
        setup += [p for p in _setup(camera_numbers) if p not in setup]
    return {"answers": len(answers), "minutes": max(0, round(minutes)),
            "spoken_minutes": round(sum(a.get("seconds", 0) for a in answers) / 60, 1),
            "scores": scores, "overall": _mean([v for k, v in scores.items() if k != "Non-verbal presentation"]),
            "facts": facts, "setup": setup,
            **_advice(scores, answers, judged, setup)}


def _setup(seen: dict) -> list:
    from modules import camera
    return camera.setup_problems(seen)


def _advice(scores: dict, answers: list, judged: int, setup: list) -> dict:
    good = {"Answer structure": "Answers are generally well structured.",
            "Communication clarity": "Answers are easy to follow and professionally worded.",
            "Question relevance": "Answers generally deal with the question asked.",
            "Speaking pace": "Speaking pace is comfortable to follow.",
            "Fluency and hesitation": "Delivery is fluent, with few hesitation signs.",
            "Non-verbal presentation": "On camera you mostly faced forward and stayed in view."}
    strengths = [text for name, text in good.items() if (scores[name] or 0) >= 75]
    if judged and sum(1 for a in answers if a.get("gave_example")) * 2 > judged:
        strengths.append("Good use of examples from experience.")

    weak = []  # (exercise key, observation)
    low = lambda name: scores[name] is not None and scores[name] < 70
    if low("STAR framework usage"):
        weak.append(("star", "STAR framework is not consistently followed."))
    if low("Answer structure") and not low("STAR framework usage"):
        weak.append(("structure", "Parts of the expected structure are often missing."))
    if judged and sum(1 for a in answers if a.get("measurable_outcome")) * 2 < judged:
        weak.append(("outcome", "Some answers lack measurable outcomes."))
    if low("Question relevance"):
        weak.append(("relevance", "Some answers drift from the question."))
    if low("Communication clarity"):
        weak.append(("clarity", "Wording is sometimes hard to follow or too informal."))
    if low("Speaking pace"):
        weak.append(("pace", "Speaking pace is outside the comfortable range."))
    if scores["Fluency and hesitation"] is not None and scores["Fluency and hesitation"] < 80:
        weak.append(("fluency", "Occasional filler words, pauses or restarts."))
    if low("Non-verbal presentation"):
        weak.append(("nonverbal", "You often looked away, moved a lot or left the frame."))
    if setup:
        weak.append(("setup", "The recording setup can be improved."))
    return {"strengths": strengths, "improve": [text for _, text in weak],
            "plan": [EXERCISES[key][1] for key, _ in weak][:3],
            "exercises": [(EXERCISES[key][0], EXERCISES[key][2]) for key, _ in weak]}


def markdown(data: dict) -> str:
    bullets = lambda items, empty: "\n".join(f"- {i}" for i in items) if items else f"_{empty}_"
    out = ["**Strengths**", bullets(data["strengths"], "Nothing stood out yet."), "",
           "**Areas to improve**", bullets(data["improve"], "Nothing flagged in these answers."), ""]
    if data["plan"]:
        out += ["**Recommended action plan**", "\n".join(f"{n}. {p}" for n, p in enumerate(data["plan"], 1)), ""]
    if data["exercises"]:
        out += ["**Improvement exercises**", bullets([f"**{n}:** {e}" for n, e in data["exercises"]], ""), ""]
    out += ["**What was observed**", "| Measure | Result |", "|---|---|"]
    out += [f"| {name} | {value} |" for name, value in data["facts"].items()]
    if data["setup"]:
        out += ["", "**Setup**", bullets(data["setup"], "")]
    out += ["", "Fluency and camera measures describe what was heard and seen. They do not measure how confident "
            "you are. Accent, pronunciation, appearance and clothing are not judged."]
    return "\n".join(out)


def document(data: dict, label: str) -> str:
    rows = [f"| {name} | {'not measured' if s is None else f'{s}/100'} |" for name, s in data["scores"].items()]
    overall = "not measured" if data["overall"] is None else f"{data['overall']}/100"
    return "\n".join(["# Mock Interview Performance Report", f"{label} · practice scores, not a faculty grade", "",
                      f"Overall practice score: {overall}", f"Interview duration: {data['minutes']} min",
                      f"Spoken answers: {data['answers']}", "", "| Area | Score |", "|---|---|", *rows, "",
                      markdown(data)]) + "\n"
