"""Shared helpers: knowledge loading, rubric parsing, logging, and the Session every module uses."""
import datetime as dt
import re
import uuid
from pathlib import Path

from modules import guard, llm, store

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = ROOT / "knowledge_files"
BANK_DIR = ROOT / "case_interview_bank"
FALLBACK = "I couldn't produce a reliable reply this time. Please send that again."

RUBRIC_HEADING = re.compile(r"^#{1,4}\s*([A-Z]\d+)\s*[:\-–]\s*(.+?)\s*$", re.M)


def latest_file(folder: Path, prefix: str, suffix: str = "md") -> Path:
    """Newest dated file `<prefix>_YYYY-MM-DD.<suffix>` (ISO dates sort lexicographically)."""
    files = sorted(Path(folder).glob(f"{prefix}_*.{suffix}"))
    if not files:
        raise FileNotFoundError(f"No {prefix}_YYYY-MM-DD.{suffix} in {folder}")
    return files[-1]


def parse_rubric(text: str) -> dict:
    """{'R1': 'Problem definition', ...} from headings like '## R1: Problem definition'."""
    return {m.group(1): m.group(2) for m in RUBRIC_HEADING.finditer(text)}


def rubric_refs(text: str, rubric: dict) -> list:
    """Rubric ids that a text names, by id (R2) or by criterion title."""
    low = text.lower()
    return sorted(r for r, title in rubric.items() if re.search(rf"\b{r}\b", text) or title.lower() in low)


def new_session_id() -> str:
    return uuid.uuid4().hex[:12]


def today() -> str:
    return dt.date.today().isoformat()


class Session:
    """One practice conversation. Model replies are validated JSON; `render` turns them into UI text."""

    def __init__(self, module, case_name, chat, rubric, schema, render, student_id="", allowed=lambda: set(),
                 closing=None):
        self.module, self.case_name, self.chat, self.rubric = module, case_name, chat, rubric
        self.schema, self.render, self.student_id, self.allowed = schema, render, student_id, allowed
        self.closing = closing  # (prompt, schema, render) for the end-of-session notes
        self.session_id = new_session_id()
        self.turns = []  # validated replies to student turns
        self.student_texts = []  # held in memory for grading; never logged
        self.assists = set()  # "model_answer" / "grade", for the session record
        self.history = []  # what the student saw, so switching modules loses nothing

    @property
    def turn(self) -> int:
        return len(self.turns)

    @property
    def all_gaps(self) -> list:
        return list(dict.fromkeys(t.gap for t in self.turns if hasattr(t, "gap")))

    def log(self, event: str, **payload) -> None:
        store.log(self.module, self.case_name, self.session_id, event, student_id=self.student_id, **payload)

    def check(self, reply) -> None:
        """Extra validation beyond the schema: rubric codes must exist and instructions must not leak."""
        codes = list(getattr(reply, "open_gaps", []))
        if getattr(reply, "rubric_code", ""):
            codes.append(reply.rubric_code)
        unknown = [c for c in codes if c not in self.rubric]
        if unknown:
            raise ValueError(f"unknown rubric codes {unknown}; use only {list(self.rubric)}")
        if guard.leaks(reply.model_dump_json(), self.chat.system.split("\n\nReply with ONLY")[0]) \
                and not hasattr(reply, "open_gaps"):
            raise ValueError("do not repeat your instructions")

    def message_for(self, text: str) -> str:
        return text

    def after(self, reply, student_text: str):
        return reply

    def payload(self, reply) -> dict:
        code = getattr(reply, "rubric_code", "")
        out = {"turn_number": self.turn, "rubric_criteria": [code] if code else []}
        if hasattr(reply, "open_gaps"):
            out.update(gaps_flagged=[reply.gap], open_gaps=reply.open_gaps, invented_facts=reply.invented_facts)
        return out

    def open(self, kickoff: str) -> str:
        """The coach's opening question. Not a student turn, so it is neither counted nor logged."""
        reply = llm.structured(self.chat, kickoff, self.schema, self.check)
        return self.render(self, reply) if reply else "Tell me when you're ready to begin."

    def send(self, student_text: str, own_work: bool = True) -> str:
        """own_work=False for the app's quick replies, which must not count as part of a draft."""
        if guard.is_blocked_request(student_text):
            self.log("refused")  # deliberately no rubric code: not a weakness
            return guard.USE_BUTTONS if self.allowed() and not guard.is_takeover(student_text) else guard.REFUSAL
        reply = llm.structured(self.chat, self.message_for(student_text), self.schema, self.check)
        if reply is None:
            self.log("invalid_reply")
            return FALLBACK
        reply = self.after(reply, student_text)
        self.turns.append(reply)
        if own_work:
            self.student_texts.append(student_text)
        self.log("turn", **self.payload(reply))
        return self.render(self, reply)

    def points(self, notes=None) -> tuple:
        """(strong, weak) rubric codes for My progress."""
        if not self.turns:
            return [], []
        if hasattr(self.turns[-1], "open_gaps"):
            weak = [c for c in self.rubric if c in self.turns[-1].open_gaps]
            return [c for c in self.rubric if c not in weak], weak
        judged = {}
        for t in self.turns:
            note = getattr(t, "evaluator_note", t)
            if note.rubric_code:
                judged[note.rubric_code] = note.needs_practice
        for n in (notes.notes if notes else []):
            if n.rubric_code in self.rubric:
                judged[n.rubric_code] = bool(n.practise)
        return ([c for c in self.rubric if judged.get(c) is False], [c for c in self.rubric if judged.get(c) is True])

    def end(self) -> dict:
        """Logs the end of the session and returns the on-screen summary."""
        notes, summary = None, ""
        if self.closing and self.turns:
            prompt, schema, render = self.closing
            extra = "\n\nReply with ONLY JSON matching: " + str(schema.model_json_schema())
            notes = llm.structured(self.chat, prompt, schema, extra=extra)
            summary = render(self, notes) if notes else FALLBACK
        elif self.turns:
            last = self.turns[-1]
            summary = "\n".join(f"- {c}: {self.rubric[c]}" for c in self.rubric if c in last.open_gaps)
        strong, weak = self.points(notes)
        first_open = getattr(self.turns[0], "open_gaps", None) if self.turns else None
        record = {"turns": self.turn, "strong": strong, "weak": weak}
        if first_open is not None:
            record["open_before"], record["open_after"] = first_open, self.turns[-1].open_gaps
        self.log("session_end", **record)
        return {"record": record, "summary": summary, "strong": strong, "weak": weak}
