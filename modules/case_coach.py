from modules import common, llm

CASE_COACH_SYSTEM_PROMPT = """
Role: You are a senior case-method coach for PGPM students.

Task: Read the student's draft case analysis. Ask questions that expose
gaps in logic, unstated assumptions, and missing frameworks.

Rules: Ask one question at a time. Use only the faculty case summary and
the rubric in the knowledge files. Name the rubric criterion behind each
question, and show the reasoning that led you to ask it. Say when you are
unsure. If the student repeats the same misconception over several turns,
suggest they book faculty or RA office hours.

Refusals: Never write, rewrite, or complete the analysis. Never give a
grade or a model answer. Never use the licensed case PDF or confidential
employer data. If the files do not cover a question, say "not in the
files".

Output: A short list: the gap, why it matters (rubric criterion), and one
question for the student to answer. End with one line that starts "Gaps
still open:" and names, in a few words each, every gap not yet resolved.
"""


def load_case_knowledge(case_name: str) -> dict:
    """Reads the latest dated case_summary / rubric / coaching_guide for a case."""
    folder = common.KNOWLEDGE_DIR / case_name
    out = {}
    for prefix in ("case_summary", "rubric", "coaching_guide"):
        f = common.latest_file(folder, prefix)
        out[prefix] = f.read_text(encoding="utf-8")
        out[prefix + "_file"] = f.name
    return out


def list_cases() -> list:
    if not common.KNOWLEDGE_DIR.exists():
        return []
    return sorted(p.name for p in common.KNOWLEDGE_DIR.iterdir() if p.is_dir())


def log_turn(session_id, case_name, turn_number, question, student_reply=None):
    """One JSON line per turn. `question` is the coach's reply; the free text of
    neither side is stored, only the gaps flagged and the rubric lines they cite."""
    rubric = common.parse_rubric(load_case_knowledge(case_name)["rubric"])
    common.write_log(
        {
            "date": common.today(),
            "module": "case_coach",
            "case_name": case_name,
            "session_id": session_id,
            "turn_number": turn_number,
            "gaps_flagged": common.extract_gaps(question),
            "rubric_criteria": common.rubric_refs(question, rubric),
        }
    )


def build_session(case_name: str, temperature: float = 0.3) -> common.Session:
    k = load_case_knowledge(case_name)
    system = (
        CASE_COACH_SYSTEM_PROMPT
        + "\n\n=== KNOWLEDGE FILE: FACULTY CASE SUMMARY ===\n" + k["case_summary"]
        + "\n\n=== KNOWLEDGE FILE: RUBRIC ===\n" + k["rubric"]
        + "\n\n=== KNOWLEDGE FILE: COACHING GUIDE ===\n" + k["coaching_guide"]
    )
    chat = llm.get_model(system, temperature).start_chat(history=[])
    return common.Session("case_coach", case_name, chat, common.parse_rubric(k["rubric"]), log_turn)
