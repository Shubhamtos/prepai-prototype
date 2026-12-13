"""Shared plumbing for the bank-based coaching modules (Project Storyteller, Mock Interviewer)."""
from pathlib import Path

from modules import common, llm


def list_prompts(folder: Path) -> list:
    if not folder.exists():
        return []
    return sorted(p.stem for p in folder.glob("*.md") if not p.name.startswith("rubric_"))


def build_session(module: str, folder: Path, prompt_name: str, system_prompt: str,
                  closing_prompt: str, temperature: float = 0.3) -> common.Session:
    prompt = (folder / f"{prompt_name}.md").read_text(encoding="utf-8")
    return build_from_text(module, folder, prompt_name, prompt, system_prompt, closing_prompt, temperature)


def build_from_text(module: str, folder: Path, name: str, prompt: str, system_prompt: str,
                    closing_prompt: str, temperature: float = 0.3) -> common.Session:
    """`folder` supplies the rubric. `name` is what gets logged, never the prompt text."""
    rubric = common.latest_file(folder, "rubric").read_text(encoding="utf-8")
    refs = common.parse_rubric(rubric)

    def log_turn(session_id, case_name, turn_number, question, student_reply=None):
        common.write_log({
            "date": common.today(),
            "module": module,
            "case_name": case_name,
            "session_id": session_id,
            "turn_number": turn_number,
            "criteria_feedback": common.rubric_refs(question, refs),
        })

    system = system_prompt + "\n\n=== LOADED PROMPT ===\n" + prompt + "\n\n=== RUBRIC ===\n" + rubric
    chat = llm.get_model(system, temperature).start_chat(history=[])
    return common.Session(module, name, chat, refs, log_turn, closing_prompt=closing_prompt)
