"""Camera answers. The browser keeps the video; the app receives the sound and a few counted numbers.
The numbers describe what the camera saw. They are not a reading of emotion; presence.py rates how the delivery
comes across from them."""
import base64
import binascii
from pathlib import Path
from typing import Optional

import streamlit as st
from pydantic import BaseModel, ConfigDict, Field, ValidationError

MAX_AUDIO_BYTES = 8_000_000  # a little over 3 minutes of 16 kHz mono
_Percent = Optional[float]

HTML = """<div class="cam">
  <video data-live muted playsinline hidden></video>
  <div><button data-start>🎥 Start camera and record</button><button data-stop hidden>⏹ Stop</button></div>
  <p data-status></p>
  <div data-replay hidden>
    <p><b>Your last recording</b> (only on this computer; gone if you refresh the page)</p>
    <video data-playback controls playsinline></video>
    <div><a data-download>Download</a> · <button data-discard>Delete recording</button></div>
  </div>
</div>"""
CSS = """
.cam { font-family: var(--st-font); color: var(--st-text-color); }
.cam video { width: 100%; max-width: 420px; border-radius: 12px; display: block; margin-bottom: 8px; }
.cam video[data-live] { transform: scaleX(-1); }
.cam [hidden] { display: none !important; }
.cam button { border: 1px solid var(--st-primary-color); border-radius: 999px; background: transparent;
  color: inherit; padding: 6px 16px; cursor: pointer; margin-right: 8px; }
.cam a { color: var(--st-primary-color); }
"""


class Seen(BaseModel):
    """Numbers sent by the browser. Untrusted, so bounded and with no extra fields."""
    model_config = ConfigDict(extra="forbid")
    samples: int = Field(ge=0, le=2000)
    face_missing_pct: _Percent = Field(None, ge=0, le=100)
    away_pct: _Percent = Field(None, ge=0, le=100)
    head_movement: _Percent = Field(None, ge=0, le=2000)
    shoulders_pct: _Percent = Field(None, ge=0, le=100)
    tilted_pct: _Percent = Field(None, ge=0, le=100)
    hand_face_pct: _Percent = Field(None, ge=0, le=100)
    hands_seen_pct: _Percent = Field(None, ge=0, le=100)
    hand_movement: _Percent = Field(None, ge=0, le=100)
    eyes_away_pct: _Percent = Field(None, ge=0, le=100)
    off_centre_pct: _Percent = Field(None, ge=0, le=100)
    too_far_pct: _Percent = Field(None, ge=0, le=100)
    too_close_pct: _Percent = Field(None, ge=0, le=100)
    others_pct: _Percent = Field(None, ge=0, le=100)
    brightness: _Percent = Field(None, ge=0, le=255)
    smile_pct: _Percent = Field(None, ge=0, le=100)
    tense_face_pct: _Percent = Field(None, ge=0, le=100)
    shoulder_sway: _Percent = Field(None, ge=0, le=100)
    raised_shoulders_pct: _Percent = Field(None, ge=0, le=100)
    lean_change_pct: _Percent = Field(None, ge=0, le=100)
    arms_crossed_pct: _Percent = Field(None, ge=0, le=100)
    fast_hands_pct: _Percent = Field(None, ge=0, le=100)


def recorder(key: str):
    """Mounts the recorder. Returns the payload once, on the run after the candidate presses Stop."""
    component = st.components.v2.component(
        "prepai_camera", html=HTML, css=CSS, js=(Path(__file__).with_name("camera.js")).read_text(encoding="utf-8"))
    return component(key=f"camera_{key}", data={"key": key}, on_answer_change=lambda: None).answer


def parse(payload) -> tuple:
    """(WAV bytes, numbers or None). ValueError if there is no usable sound."""
    try:
        audio = base64.b64decode(payload["audio"], validate=True)
    except (KeyError, TypeError, binascii.Error):
        raise ValueError("No sound was received.")
    if not audio.startswith(b"RIFF") or len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("That recording could not be used. Keep answers under 3 minutes.")
    try:
        seen = Seen.model_validate(payload.get("camera"))
    except ValidationError:
        return audio, None
    return audio, seen.model_dump() if seen.samples >= 10 else None


def setup_problems(seen: dict) -> list:
    """Camera placement, lighting and other people in view. Nothing about appearance or clothing."""
    value = lambda name: seen.get(name) or 0
    out = []
    if seen.get("brightness") is not None and value("brightness") < 60:
        out.append("The picture was dark. Face a window or lamp.")
    elif value("brightness") > 210:
        out.append("The picture was washed out. Reduce the light behind or in front of you.")
    if value("off_centre_pct") > 30:
        out.append("You were often off-centre. Sit in the middle with your eyes in the upper half of the picture.")
    if value("too_far_pct") > 30:
        out.append("You were far from the camera. Move closer.")
    elif value("too_close_pct") > 30:
        out.append("You were very close to the camera. Move back so your shoulders show.")
    if value("others_pct") > 5:
        out.append("Another face was in view. Find a place where nobody walks behind you.")
    return out


def describe(seen: Optional[dict]) -> str:
    if not seen:
        return "**On camera:** nothing was measured this time."
    value = lambda name: seen.get(name) or 0
    out = []
    if value("face_missing_pct") > 10:
        out.append(f"Your face was out of view for about {value('face_missing_pct'):.0f}% of the answer.")
    if seen.get("away_pct") is not None:
        out.append(f"You looked away from the camera for about {value('away_pct'):.0f}% of the answer."
                   if value("away_pct") > 25 else "You mostly faced the camera.")
    if value("eyes_away_pct") > 30:
        out.append(f"Your eyes were turned away for about {value('eyes_away_pct'):.0f}% of the answer.")
    if value("head_movement") > 25:
        out.append("Your head moved a lot. Try to settle before you start.")
    if value("shoulders_pct") < 30:
        out.append("Your shoulders were mostly out of view, so posture was not checked. Sit a little further back.")
    elif value("tilted_pct") > 40:
        out.append("Your shoulders were tilted for much of the answer.")
    if value("hand_face_pct") > 15:
        out.append(f"A hand was near your face for about {value('hand_face_pct'):.0f}% of the answer.")
    if value("shoulders_pct") >= 30:
        if value("shoulder_sway") > 0.15:
            out.append("Your shoulders moved or swayed a lot.")
        if value("raised_shoulders_pct") > 25:
            out.append(f"Your shoulders were raised for about {value('raised_shoulders_pct'):.0f}% of the answer.")
        if value("lean_change_pct") > 30:
            out.append("You leaned in and out noticeably.")
        if value("arms_crossed_pct") > 20:
            out.append(f"Your arms were crossed for about {value('arms_crossed_pct'):.0f}% of the answer.")
    if seen.get("tense_face_pct") is not None:
        out.append(f"Your brows or lips looked tight for about {value('tense_face_pct'):.0f}% of the answer."
                   if value("tense_face_pct") > 20 else "Your face mostly looked relaxed.")
        out.append(f"You smiled for about {value('smile_pct'):.0f}% of the answer." if value("smile_pct") >= 3
                   else "You did not visibly smile. A brief one at the start can help.")
    if value("fast_hands_pct") > 25:
        out.append("Your hands often moved quickly. Slower, fewer gestures read as steadier.")
    if value("hands_seen_pct") > 20:
        out.append("Your hands were visible and gesturing." if value("hand_movement") > 0.3
                   else "Your hands were visible and mostly still.")
    out += setup_problems(seen)
    return "\n".join(["**On camera** (counted in your browser; practice tips, not a score)",
                      *[f"- {line}" for line in out], "",
                      "Lighting, glasses, camera position or reading notes can skew these."])
