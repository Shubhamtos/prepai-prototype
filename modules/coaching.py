"""Shared plumbing for the bank-based interview modules."""
from pathlib import Path

from modules import common, llm, render, schemas


def list_prompts(folder: Path) -> list:
    if not folder.exists():
        return []
    return sorted(p.stem for p in folder.glob("*.md") if not p.name.startswith("rubric_"))


def build_from_text(module: str, folder: Path, name: str, system: str, closing_prompt: str,
                    student_id: str = "", temperature: float = 0.3) -> common.Session:
    """`folder` supplies the rubric. `name` is what gets logged, never the prompt text."""
    rubric = common.latest_file(folder, "rubric").read_text(encoding="utf-8")
    chat = llm.get_chat(system + "\n\n=== RUBRIC ===\n" + rubric, schemas.FeedbackTurn, temperature)
    return common.Session(module, name, chat, common.parse_rubric(rubric), schemas.FeedbackTurn, render.feedback,
                          student_id, closing=(closing_prompt, schemas.Notes, render.notes))


def build_session(module: str, folder: Path, prompt_name: str, system_prompt: str, closing_prompt: str,
                  student_id: str = "", temperature: float = 0.3) -> common.Session:
    prompt = (folder / f"{prompt_name}.md").read_text(encoding="utf-8")
    return build_from_text(module, folder, prompt_name, system_prompt + "\n\n=== LOADED PROMPT ===\n" + prompt,
                           closing_prompt, student_id, temperature)
