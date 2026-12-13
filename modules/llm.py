"""Thin Gemini wrapper. Set PREPAI_MOCK=1 for an offline smoke-test mode
(canned replies; its output is NOT evidence for the report)."""
import json
import os
from types import SimpleNamespace

from dotenv import load_dotenv

load_dotenv()

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def is_mock() -> bool:
    return os.getenv("PREPAI_MOCK") == "1"


def _configure():
    import google.generativeai as genai

    key = os.getenv("GEMINI_API_KEY")
    if not key:
        try:  # Streamlit Community Cloud: App settings > Secrets
            import streamlit as st
            key = st.secrets.get("GEMINI_API_KEY")
        except Exception:
            key = None
    if not key:
        raise RuntimeError("GEMINI_API_KEY missing. Put it in .env (see .env.example) or set PREPAI_MOCK=1.")
    genai.configure(api_key=key)
    return genai


def _retry(fn, tries=8):
    """Back off on free-tier rate limits (HTTP 429 / ResourceExhausted)."""
    import re
    import time

    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if "ResourceExhausted" not in type(e).__name__ and "429" not in str(e):
                raise
            if i == tries - 1:
                raise
            m = re.search(r"retry in ([\d.]+)s", str(e))
            time.sleep(float(m.group(1)) + 1 if m else 10)


class _RetryChat:
    def __init__(self, chat):
        self._chat = chat

    def send_message(self, text):
        return _retry(lambda: self._chat.send_message(text))


class _RetryModel:
    def __init__(self, model):
        self._model = model

    def start_chat(self, history=None):
        return _RetryChat(self._model.start_chat(history=history or []))


class _MockChat:
    def __init__(self, system_instruction: str):
        self.coach = "case-method coach" in system_instruction
        self.system = system_instruction
        self.n = 0

    def send_message(self, text: str):
        self.n += 1
        if "write model answers" in self.system:
            out = "Model answer (offline sample): objective, market, economics, risks, recommendation."
        elif "practice grade" in self.system:
            out = "Practice score (offline sample), not a faculty grade: R1 3/5, R2 2/5."
        elif self.coach:
            out = (
                "- Gap: Market size assumption is never stated\n"
                "  Why it matters: R2 Assumptions\n"
                "  Question: What figure are you assuming for addressable households, and why?\n"
                "- Gap: No cost side of the unit economics\n"
                "  Why it matters: R3 Quantitative support\n"
                "  Question: What is the delivery cost per order?\n"
                "Gaps still open: 2"
            )
        elif "storytelling coach" in self.system:
            out = "Feedback: P1 - the setting is clear.\nQuestion: What was your own role, as opposed to the team's?"
        elif "placement interviewer" in self.system:
            out = "Feedback: M3 - add a concrete example.\nQuestion: Tell me about a time a plan failed."
        else:
            out = (
                "Case question: How would you size demand for this market? Take a moment to structure.\n"
                "Feedback: Structuring - a clear first split, but no priorities stated."
            )
        return SimpleNamespace(text=out)


class _MockModel:
    def __init__(self, system_instruction: str):
        self.si = system_instruction

    def start_chat(self, history=None):
        return _MockChat(self.si)


def get_model(system_instruction: str, temperature: float = 0.3):
    if is_mock():
        return _MockModel(system_instruction)
    genai = _configure()
    return _RetryModel(genai.GenerativeModel(
        MODEL_NAME,
        system_instruction=system_instruction,
        generation_config={"temperature": temperature},
    ))


TRANSCRIBE_PROMPT = (
    "Transcribe this recording word for word. Keep every filler such as um, uh and you know. "
    "Return only the transcript. If there is no speech, return NO_SPEECH."
)


def transcribe(audio: bytes, mime_type: str = "audio/wav") -> str:
    """Speech to text. The audio reaches the model unredacted, so the UI asks for consent first."""
    if is_mock():
        return "Um, so I led the team, you know, and we finished the project."
    genai = _configure()
    model = genai.GenerativeModel(MODEL_NAME, generation_config={"temperature": 0})
    reply = _retry(lambda: model.generate_content([TRANSCRIBE_PROMPT, {"mime_type": mime_type, "data": audio}]))
    text = reply.text.strip()
    return "" if "NO_SPEECH" in text else text


def generate_json(prompt: str):
    """One-shot JSON helper for gap extraction and answer-key matching.
    Returns parsed JSON, or None in mock mode / on failure (callers fall back)."""
    if is_mock():
        return None
    try:
        genai = _configure()
        m = genai.GenerativeModel(
            MODEL_NAME,
            generation_config={"temperature": 0, "response_mime_type": "application/json"},
        )
        return json.loads(_retry(lambda: m.generate_content(prompt)).text)
    except Exception:
        return None
