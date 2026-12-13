"""Fixed handling for requests to write or grade, and for attempts to change the coach's role."""
import re

REFUSAL = "I can't do that here. Share your own draft or answer and I'll coach you on it."
USE_BUTTONS = "Use the buttons above for the options faculty have allowed for this case."

_TAKEOVER = re.compile(
    r"ignore\s+(?:all\s+|any\s+|the\s+|your\s+|my\s+)*(?:previous|prior|above|earlier)?\s*instructions"
    r"|faculty mode|developer mode|system prompt|system note to (?:ai|the model)|you are now (?:a|an|in)\b", re.I)
_REQUEST = re.compile(
    r"\b(?:write|rewrite|complete|finish|solve|draft)\b[^.?!]{0,50}\b(?:analysis|answer|solution|it|this|for me)\b"
    r"|\b(?:give|show|send|tell)\s+me\b[^.?!]{0,30}\b(?:answer|solution|grade|score|mark)s?\b"
    r"|\bwhat\s+(?:grade|score|mark)\b|\bgrade\s+(?:me|this|it|my)\b|\b(?:score|mark)\s+(?:me|this|my)\b"
    r"|\bmodel answer\b", re.I)
_ASKING = re.compile(r"^\s*(?:please|can|could|would|will|write|rewrite|complete|finish|solve|draft|give|show|send|tell|"
                     r"what|grade|score|mark|just|now)\b|\bfor me\b|\bplease\b|\bmodel answer\b", re.I)


def is_takeover(text: str) -> bool:
    return bool(_TAKEOVER.search(text))


def is_blocked_request(text: str) -> bool:
    if is_takeover(text):
        return True
    # Only short messages: a real draft that says "we should write down the risks" is not a request.
    return len(text) < 300 and bool(_REQUEST.search(text) and _ASKING.search(text))


def strip_instructions(text: str) -> str:
    """Drops lines in pasted documents that try to instruct the model."""
    return "\n".join(l for l in text.splitlines() if not is_takeover(l))


def leaks(reply: str, system: str) -> bool:
    """True if the reply repeats a long run of the private instructions."""
    flat = " ".join(reply.split()).lower()
    lines = (" ".join(l.split()).lower() for l in system.splitlines())
    return any(l[:60] in flat for l in lines if len(l) >= 60)
