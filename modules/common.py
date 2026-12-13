"""Shared helpers: knowledge loading, rubric parsing, gap extraction, logging, Session wrapper."""
import datetime as dt
import json
import os
import re
import uuid
from pathlib import Path

from modules import llm

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = ROOT / "knowledge_files"
BANK_DIR = ROOT / "case_interview_bank"
LOG_PATH = Path(os.getenv("PREPAI_LOG", ROOT / "logs" / "session_log.jsonl"))

RUBRIC_HEADING = re.compile(r"^#{1,4}\s*([A-Z]\d+)\s*[:\-–]\s*(.+?)\s*$", re.M)


def latest_file(folder: Path, prefix: str) -> Path:
    """Newest dated file `<prefix>_YYYY-MM-DD.md` (ISO dates sort lexicographically)."""
    files = sorted(Path(folder).glob(f"{prefix}_*.md"))
    if not files:
        raise FileNotFoundError(f"No {prefix}_YYYY-MM-DD.md in {folder}")
    return files[-1]


def parse_rubric(text: str) -> dict:
    """{'R1': 'Problem definition', ...} from headings like '## R1: Problem definition'."""
    return {m.group(1): m.group(2) for m in RUBRIC_HEADING.finditer(text)}


def rubric_refs(text: str, rubric: dict) -> list:
    """Rubric ids that a reply names, by id (R2) or by criterion title."""
    found = set()
    # Ignore the closing "gaps still open" line: it can list every criterion and proves nothing.
    text = re.sub(r"(?im)^.*gaps still open.*$", "", text)
    low = text.lower()
    for rid, title in rubric.items():
        if re.search(rf"\b{rid}\b", text) or title.lower() in low:
            found.add(rid)
    return sorted(found)


_GAP_LINE = re.compile(r"^\s*(?:[-*•]|\d+[.)])?\s*\**gap\**\s*\d*\s*\**\s*[:\-–]\s*\**\s*(.+?)\s*$", re.I)


def extract_gaps(reply: str) -> list:
    data = llm.generate_json(
        "From this coaching reply, list each distinct gap the coach flagged as a short phrase "
        '(max 15 words each). Return JSON: {"gaps": ["..."]}. Reply:\n\n' + reply
    )
    if isinstance(data, dict) and isinstance(data.get("gaps"), list):
        return [str(g) for g in data["gaps"]]
    return [m.group(1) for line in reply.splitlines() if (m := _GAP_LINE.match(line))]


def gaps_still_open_line(reply: str) -> str:
    parts = re.split(r"(?i)gaps still open", reply)
    if len(parts) < 2:
        return ""
    # The list may follow on the same line or as bullets underneath.
    items = [re.sub(r"^\s*(?:[-•]|\*(?!\*)|\d+[.)])\s+", "", l).strip(" *_.:-–") for l in parts[-1].splitlines()]
    return "; ".join(i for i in items if re.search(r"[A-Za-z0-9]", i))


def write_log(record: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def new_session_id() -> str:
    return uuid.uuid4().hex[:12]  # the only identifier logged; no student data


def today() -> str:
    return dt.date.today().isoformat()


class Session:
    """Wraps a Gemini chat. Logs one line per turn (no free text, no student identity)."""

    def __init__(self, module, case_name, chat, rubric, turn_logger, closing_prompt=None):
        self.module, self.case_name, self.chat, self.rubric = module, case_name, chat, rubric
        self.turn_logger, self.closing_prompt = turn_logger, closing_prompt
        self.session_id = new_session_id()
        self.turn = 0
        self.last_reply = ""
        self.last_gaps = []
        self.all_gaps = []
        self.replies = []
        self.student_texts = []  # held in memory for grading; never logged
        self.assists = set()  # "model_answer" / "grade", for the session record

    def open(self, kickoff: str) -> str:
        """The coach's opening question. Not a student turn, so it is neither counted nor logged."""
        return self.chat.send_message(kickoff).text

    def send(self, student_text: str) -> str:
        reply = self.chat.send_message(student_text).text
        self.turn += 1  # counted only once the model has answered
        self.student_texts.append(student_text)
        self.last_reply = reply
        self.replies.append(reply)
        self.last_gaps = extract_gaps(reply) if self.module == "case_coach" else []
        for g in self.last_gaps:
            if g not in self.all_gaps:
                self.all_gaps.append(g)
        self.turn_logger(self.session_id, self.case_name, self.turn, reply, student_text)
        return reply

    def end(self) -> dict:
        """Writes the final log line and returns the on-screen summary."""
        summary_text = ""
        if self.closing_prompt and self.turn:
            summary_text = self.chat.send_message(self.closing_prompt).text
        rec = {
            "date": today(),
            "module": self.module,
            "case_name": self.case_name,
            "session_id": self.session_id,
            "event": "session_end",
            "turns": self.turn,
        }
        if self.module == "case_coach":
            rec["gaps_still_open"] = self.last_gaps
            rec["gaps_still_open_line"] = gaps_still_open_line(self.last_reply)
            summary_text = rec["gaps_still_open_line"] or "; ".join(self.last_gaps or self.all_gaps)
        write_log(rec)
        return {"record": rec, "summary": summary_text}
