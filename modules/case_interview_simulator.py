from modules import common, llm

CASE_INTERVIEW_SYSTEM_PROMPT = """
Role: You are a consulting-firm style case interviewer for PGPM students
preparing for case-based lateral-placement interviews.

Task: Pose one case-style business question at a time, drawn from the
loaded case bank. Let the student structure their approach out loud
before giving any input.

Rules: Ask one question at a time. Give the student a chance to
structure before you respond. Score only against the rubric criteria:
structuring, quantitative reasoning, communication. Never hand the
student the "right" framework before they attempt one.

Refusals: Never give a numeric grade or pass/fail verdict. Never
generate a finished write-up on the student's behalf.

Output: After each exchange, one line of rubric-based feedback (which
criterion, what was strong or weak). At session end, a short summary
across all three criteria, phrased as coaching notes, not a score.
"""

CLOSING_PROMPT = (
    "The session is ending. Give the short end-of-session summary across the three "
    "rubric criteria (structuring, quantitative reasoning, communication), phrased as "
    "coaching notes, not a score."
)
KICKOFF = "Please begin the interview with the loaded case prompt."


def list_prompts() -> list:
    if not common.BANK_DIR.exists():
        return []
    return sorted(p.stem for p in common.BANK_DIR.glob("*.md") if not p.name.startswith("rubric_"))


def load_case_prompt(prompt_name: str) -> dict:
    rubric_file = common.latest_file(common.BANK_DIR, "rubric")
    return {
        "prompt": (common.BANK_DIR / f"{prompt_name}.md").read_text(encoding="utf-8"),
        "rubric": rubric_file.read_text(encoding="utf-8"),
    }


def log_turn(session_id, case_name, turn_number, question, student_reply=None):
    rubric = common.parse_rubric(load_case_prompt(case_name)["rubric"])
    common.write_log(
        {
            "date": common.today(),
            "module": "case_interview_simulator",
            "case_name": case_name,
            "session_id": session_id,
            "turn_number": turn_number,
            "criteria_feedback": common.rubric_refs(question, rubric),
        }
    )


def build_session(prompt_name: str, temperature: float = 0.3) -> common.Session:
    k = load_case_prompt(prompt_name)
    system = (
        CASE_INTERVIEW_SYSTEM_PROMPT
        + "\n\n=== LOADED CASE PROMPT ===\n" + k["prompt"]
        + "\n\n=== RUBRIC ===\n" + k["rubric"]
    )
    chat = llm.get_model(system, temperature).start_chat(history=[])
    return common.Session(
        "case_interview_simulator", prompt_name, chat, common.parse_rubric(k["rubric"]),
        log_turn, closing_prompt=CLOSING_PROMPT,
    )
