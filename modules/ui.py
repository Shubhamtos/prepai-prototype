"""Look, side panel, quick replies and draft upload, adapted from the team's redesign.
Anything model- or student-written that goes into raw HTML is escaped."""
import html
import io
import time

import streamlit as st

from modules import common, llm

CSS = """
<style>
.block-container {padding-top: 3.2rem; max-width: 1250px;}
.hero {background: linear-gradient(120deg,#3B33C9 0%,#6D28D9 55%,#BE2F7B 100%);
  color:#fff; padding:26px 30px; border-radius:18px; margin-bottom:18px;
  box-shadow:0 8px 28px rgba(109,40,217,.35);}
.hero h1 {margin:0; font-size:2rem; color:#fff;}
.hero p {margin:6px 0 0; opacity:.92; font-size:1.02rem;}
.badge {display:inline-block; background:rgba(255,255,255,.18); border-radius:999px;
  padding:3px 12px; font-size:.78rem; margin:10px 6px 0 0;}
.card {background:#171A33; border:1px solid #2B3062; border-radius:14px; padding:16px 18px;
  box-shadow:0 2px 12px rgba(0,0,0,.35); height:100%; color:#D9DCFF;}
.card h4 {margin:0 0 6px; color:#A79BFF;}
.chip {display:inline-block; border-radius:999px; padding:4px 11px; margin:3px 4px 3px 0;
  font-size:.8rem; border:1px solid #3A4080; color:#98A0D8; background:#12152B;}
.chip.on {background:#6D5EF5; color:#fff; border-color:#8B7CFF; box-shadow:0 0 10px rgba(139,124,255,.5);}
.gap {background:#2A2210; border-left:4px solid #F59E0B; border-radius:8px; color:#FDE6B0;
  padding:8px 12px; margin:6px 0; font-size:.9rem;}
.stButton>button {border-radius:999px;}
</style>
"""

QUICK = {
    "case_coach": [
        ("🤔 I'm unsure", "I'm unsure about this. Can you help me think about where to start, without giving me the answer?"),
        ("🎯 Why it matters", "Why does this gap matter for the rubric criterion you named?"),
        ("🔁 Rephrase", "Can you rephrase your last question in simpler words?"),
        ("⏭️ Next gap", "I've thought about that. Let's move to the next gap."),
    ],
    "case_interview_simulator": [
        ("🧱 I'll structure now", "Give me a moment: I'll lay out my structure first."),
        ("📊 Ask for data", "Could you share the data I'd need for the next step?"),
        ("📝 Summarise me", "Let me summarise my approach so far: please tell me what I might be missing."),
        ("⏭️ Next question", "I'm ready for the next question."),
    ],
}

MAX_UPLOAD_MB = 10
UPLOAD_CONSENT = ("This is a photo or scanned file. It has to be sent to Google as it is to be read, before any names "
                  "can be removed. I have checked it contains only my own analysis and no names or confidential data.")


def header():
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        """<div class="hero"><h1>🎓 PrepAI</h1>
<p>Your case-method coach and interview partner. It asks the questions. You do the thinking.</p>
<span class="badge">🧭 Coaching first</span><span class="badge">🔒 No login; names removed before sending</span>
<span class="badge">📚 Grounded in case files</span></div>""", unsafe_allow_html=True)


def steps():
    cards = [("1 · Paste or upload", "Bring your own draft case analysis."),
             ("2 · Check, then send", "See exactly what the coach will read."),
             ("3 · Improve", "Answer one sharp question at a time, tied to the rubric.")]
    for column, (title, body) in zip(st.columns(3), cards):
        column.markdown(f'<div class="card"><h4>{title}</h4>{body}</div>', unsafe_allow_html=True)


def side_panel(session):
    st.subheader("📊 Session insights")
    coach = session.module == "case_coach"
    # The simulator's notes are private until the end, so nothing from them is shown here.
    private = session.module == "case_interview_simulator"
    touched = set() if private and session.summary is None else {
        getattr(getattr(t, "evaluator_note", t), "rubric_code", "") for t in session.turns}
    last = session.turns[-1] if session.turns else None
    still_open = list(getattr(last, "open_gaps", []))
    one, two, three = st.columns(3)
    one.metric("Turns", session.turn)
    two.metric("Open" if coach else "Points", len(still_open) if coach else len(touched - {""}))
    three.metric("Minutes", int((time.time() - session.started) // 60))
    st.markdown("**Rubric criteria touched**")
    st.markdown("".join(f'<span class="chip {"on" if code in touched else ""}">{code} · {html.escape(title)}</span>'
                        for code, title in session.rubric.items()), unsafe_allow_html=True)
    if coach and last:
        st.markdown("**Current gap**")
        st.markdown(f'<div class="gap">{html.escape(last.gap)}</div>', unsafe_allow_html=True)


def read_upload(name: str, data: bytes, pages: int = 10) -> str:
    """Text from a PDF with a text layer is read on the server. Returns "" if a model is needed."""
    if not name.lower().endswith(".pdf"):
        return ""
    from pypdf import PdfReader

    text = "\n".join((page.extract_text() or "") for page in PdfReader(io.BytesIO(data)).pages[:pages]).strip()
    return text if len(text) > 50 else ""


def upload_draft(box_key: str, ask_model):
    """Puts the text of an uploaded draft into the draft box. Nothing reaches the coach from here."""
    st.markdown("**Have it on paper?** Upload your own draft (PDF or photo).")
    st.caption("⚠️ Only YOUR analysis. Never the licensed case PDF or confidential employer data.")
    up = st.file_uploader("Upload draft", type=["pdf", "png", "jpg", "jpeg"], max_upload_size=MAX_UPLOAD_MB,
                          label_visibility="collapsed", key=f"up_{box_key}")
    if up is None or st.session_state.get("uploaded") == (box_key, up.file_id):
        return
    data = up.getvalue()
    try:
        text = read_upload(up.name, data)
    except Exception:  # damaged or password-protected PDF
        st.error("Couldn't read that file. Paste the text instead.")
        return
    if not text:
        if not st.checkbox(UPLOAD_CONSENT, key=f"consent_{box_key}_{up.file_id}"):
            return
        mime = {"pdf": "application/pdf", "png": "image/png"}.get(up.name.lower().rsplit(".", 1)[-1], "image/jpeg")
        text = ask_model(lambda: llm.read_document(data, mime))
        if not text:
            return
    st.session_state.uploaded = (box_key, up.file_id)
    st.session_state[box_key] = text[:6000]


def sample_draft(case_name: str) -> str:
    found = sorted((common.ROOT / "test_harness" / "test_cases").glob(f"{case_name}__*.md"))
    return found[0].read_text(encoding="utf-8") if found else ""


def transcript(session, label: str) -> str:
    """The student's own redacted transcript. A model answer is left out, so it can't be exported."""
    out = [f"# PrepAI session: {label} / {session.case_name}", f"_{common.today()}_", ""]
    skip_reply = False
    for role, text in session.history:
        if role == "user" and text == "Show me a model answer.":
            skip_reply = True
            continue
        if role == "assistant" and skip_reply:
            skip_reply = False
            out.append("**PrepAI:** (model answer not included)\n")
            continue
        speaker = {"user": "**You:**\n\n", "assistant": "**PrepAI:**\n\n"}.get(role, "")
        out.append(f"{speaker}{text}\n")
    if session.summary:
        out.append(f"---\n**Summary:**\n\n{session.summary}")
    return "\n".join(out)
