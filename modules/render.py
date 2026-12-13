"""Fixed templates. All labels and disclaimers come from here, never from the model."""
import math
import re

_LABEL = re.compile(r"^\s*(?:gap|question|feedback|reasoning|why it matters|strength|note)\s*[:\-–]\s*", re.I)


def clean(text: str) -> str:
    text = re.sub(r"(?i)\bnot in the files\b", "not given in the case", text)
    return _LABEL.sub("", text.replace("**", "")).strip()


def _named(session, code: str) -> str:
    return f"{code} {session.rubric[code]}" if code in session.rubric else ""


def coach(session, r) -> str:
    out = [clean(r.reply)] if r.reply else []
    if r.invented_facts:
        out.append("**Check these first: the case does not give them**")
        out += [f"- {clean(f)}" for f in r.invented_facts]
    if r.calculation_errors:
        out.append("**Check the numbers**")
        out += [f"- {clean(e)}" for e in r.calculation_errors]
    if r.strength and not r.invented_facts:  # never praise a draft that invents facts
        out.append(f"**What works:** {clean(r.strength)}")
    out += [f"**Gap:** {clean(r.gap)}", f"**Rubric point:** {_named(session, r.rubric_code)}",
            f"**Why I ask:** {clean(r.reasoning)}", f"**Question:** {clean(r.question)}"]
    if r.repeated_misconception:
        out.append("We keep returning to this. Consider booking faculty or RA office hours.")
    if r.open_gaps:
        out.append("**Still open:** " + ", ".join(_named(session, c) for c in r.open_gaps))
    return "\n\n".join(out).replace("\n\n- ", "\n- ")


def feedback(session, r) -> str:
    out = []
    if r.feedback:
        label = f"Feedback ({_named(session, r.rubric_code)})" if r.rubric_code else "Feedback"
        out.append(f"**{label}:** {clean(r.feedback)}")
    out.append(f"**Question:** {clean(r.question)}")
    return "\n\n".join(out)


def notes(session, n) -> str:
    out = []
    for note in n.notes:
        if note.rubric_code not in session.rubric:
            continue
        out.append(f"**{_named(session, note.rubric_code)}**")
        if note.strength:
            out.append(f"- Worked: {clean(note.strength)}")
        if note.practise:
            out.append(f"- Practise: {clean(note.practise)}")
    return "\n".join(out)


def grade(session, scores: dict, reasons: dict, spread: list) -> str:
    out = ["**Practice score, not a faculty grade**", "| Rubric point | Score | Why |", "|---|---|---|"]
    out = [out[0], "", *out[1:]]
    for code, score in scores.items():
        flag = " ⚠️" if code in spread else ""
        out.append(f"| {_named(session, code)} | {score}/5{flag} | {clean(reasons[code]).replace('|', '/')} |")
    out.append(f"\nTotal: {sum(scores.values())} out of {5 * len(scores)}. Each score is the middle of three runs.")
    if spread:
        out.append(f"⚠️ The runs differed by more than 1 point on {', '.join(spread)}. Ask faculty to check.")
    return "\n".join(out)


def break_even(s) -> tuple:
    """(contribution per order after delivery, break-even orders a month or None)."""
    per_order = s.order_value_rs * s.margin_pct_before_delivery / 100 - s.delivery_cost_rs
    return round(per_order, 2), math.ceil(s.monthly_fixed_cost_rs / per_order) if per_order > 0 else None


def model_answer(m) -> str:
    out = ["**Model answer (practice only, do not submit it as your work)**", "", clean(m.objective), "",
           "**Assumptions**", *[f"- {clean(a)}" for a in m.assumptions], "",
           "**Break-even by scenario**", "",
           "| Scenario | Order value | Margin | Delivery | Net per order | Fixed cost a month | Break-even orders a month |",
           "|---|---|---|---|---|---|---|"]
    for s in sorted(m.scenarios, key=lambda x: ("low", "base", "high").index(x.name)):
        per_order, orders = break_even(s)
        out.append(f"| {s.name} | Rs {s.order_value_rs:,.0f} | {s.margin_pct_before_delivery:g}% | "
                   f"Rs {s.delivery_cost_rs:,.0f} | Rs {per_order:,.2f} | Rs {s.monthly_fixed_cost_rs:,.0f} | "
                   f"{format(orders, ',') if orders else 'never breaks even'} |")
    out += ["", "Net per order = order value × margin − delivery. Break-even = fixed cost ÷ net per order.", "",
            "**Risks**", *[f"- {clean(r)}" for r in m.risks], "", f"**Recommendation:** {clean(m.recommendation)}"]
    return "\n".join(out)
