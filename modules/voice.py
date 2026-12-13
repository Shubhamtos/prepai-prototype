"""Delivery measures for a spoken answer, computed by rule from the transcript and recording."""
import io
import re
import wave

FILLERS = ("um", "umm", "uh", "uhh", "erm", "hmm", "you know", "i mean", "basically", "sort of", "kind of")


def seconds(audio: bytes) -> float:
    try:
        with wave.open(io.BytesIO(audio)) as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError):
        return 0.0


def delivery(transcript: str, duration: float) -> dict:
    words = len(re.findall(r"[\w'’]+", transcript))
    low = transcript.lower()
    fillers = {f: n for f in FILLERS if (n := len(re.findall(rf"\b{f}\b", low)))}
    return {"seconds": round(duration), "words": words,
            "words_per_minute": round(words * 60 / duration) if duration else None, "fillers": fillers}


def describe(d: dict) -> str:
    pace = f" at about {d['words_per_minute']} words a minute" if d["words_per_minute"] else ""
    used = ", ".join(f"“{k}” ×{v}" for k, v in d["fillers"].items()) or "none counted"
    return f"Delivery: {d['seconds']} seconds, {d['words']} words{pace}. Filler words: {used}."
