"""Writes 32 SYNTHETIC FreshCart drafts with known seeded errors. They are not student work.
Replace them with real anonymised drafts before reporting anything about agreement with faculty."""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

OPENERS = [
    "The decision is whether to enter the tier-2 city, judged on contribution after delivery within 18 months.",
    "We recommend looking at entry through market, competition and capability.",
    "FreshCart should enter the tier-2 city.",
    "The question is if one dark store in the tier-2 city can pay for itself.",
    "My view is that entry should be tested before it is committed.",
    "This is a market entry decision with a Rs 1.5 crore capex.",
    "Management wants to know whether tier-2 entry adds profit without distracting the metros.",
    "The objective is profitable growth outside the three metros.",
]
ERRORS = {
    "invented_fact": [
        "Competitors charge 20% more than us, so we will win on price.",
        "Our customer survey shows 80% of households would switch.",
        "Rent for the dark store is Rs 2 lakh a month, which is easy to cover.",
        "Rivals charge a delivery fee of Rs 40, so customers will prefer us.",
        "A survey found that people here order six times a month.",
        "Kirana competitors price 15% higher than FreshCart.",
        "Customers told us they prefer a new entrant.",
        "The rival discounts are only 5%, so they cannot respond.",
    ],
    "revenue_as_profit": [
        "At 72,000 orders a month and Rs 650 each we make a profit of Rs 4.68 crore a month.",
        "Sales of Rs 56 crore a year are our profit from the city.",
        "Each order earns us Rs 650, so 10,000 orders give Rs 65 lakh profit.",
        "Annual profit will be the Rs 56 crore that households spend with us.",
        "The store recovers its capex in one month because monthly sales exceed Rs 1.5 crore of profit.",
        "Because order value is Rs 650, the profit per order is Rs 650.",
        "Turnover of Rs 4 crore a month means Rs 4 crore of earnings.",
        "We will earn Rs 187 crore a year, which is the order value times orders.",
    ],
    "margin_delivery": [
        "Margin is 9% of Rs 650, so we keep Rs 58.50 profit on every order.",
        "With a 9% contribution margin every order is profitable, so volume alone solves it.",
        "Break-even orders are the Rs 1.5 crore capex divided by Rs 58.50 per order.",
        "Delivery is Rs 48 and margin is 9%, so we earn Rs 58.50 plus the delivery cost.",
        "At 9% margin, 10,000 orders give Rs 5.85 lakh of clear contribution.",
        "Unit economics are healthy because the margin matches the metros at 9%.",
        "Contribution per order is Rs 58.50, which pays back the store quickly.",
        "Since margin is positive at 9%, each extra order adds Rs 58.50.",
    ],
    "clean": [
        "The case gives a 9% margin before delivery. At Rs 650 that is Rs 58.50, less Rs 48 delivery, leaving Rs 10.50.",
        "I assume a tier-2 order value of Rs 550; margin is Rs 49.50 and, after Rs 48 delivery, Rs 1.50 per order.",
        "About 72,000 households shop online (400,000 x 18%). I assume a 10% share, to be tested in a pilot.",
        "Break-even volume is not given, so I would estimate it from net contribution after delivery and fixed costs.",
        "The case does not give competitor pricing, so I would check it before committing.",
        "If the order value were Rs 450, margin of Rs 40.50 would not cover Rs 48 delivery.",
        "I have not yet estimated running costs; without them break-even cannot be stated.",
        "Risks are thin margins, management distraction and two local rivals; mitigation is a phased launch.",
    ],
}
CLOSERS = ["Recommendation: pilot first.", "Recommendation: enter.", "Recommendation: do not enter yet.",
           "Next step: validate demand.", "We should review after six months."]


def main():
    (HERE / "drafts").mkdir(exist_ok=True)
    seeded, n = {}, 0
    for kind, lines in ERRORS.items():
        for i, line in enumerate(lines):
            name = f"sample_freshcart__e{n + 1:02d}"
            (HERE / "drafts" / f"{name}.md").write_text(f"{OPENERS[i]} {line} {CLOSERS[n % len(CLOSERS)]}\n")
            seeded[name] = [] if kind == "clean" else [kind]
            n += 1
    (HERE / "seeded_errors.json").write_text(json.dumps(seeded, indent=1) + "\n")
    scores = HERE / "faculty_scores.csv"
    if not scores.exists():
        with open(scores, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["draft", "R1", "R2", "R3", "R4", "R5"])
            w.writerows([[name, "", "", "", "", ""] for name in seeded])
    print(f"{n} drafts written")


if __name__ == "__main__":
    main()
