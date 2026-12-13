"""PrepAI prototype UI. Deliberately has no login and no grade/score field:
it coaches, it never grades (design boundary, Section 4.2)."""
import io
import time
from pathlib import Path

import streamlit as st

from anonymise_check import scan
from modules import llm, case_coach, case_interview_simulator as sim, common

st.set_page_config(page_title="PrepAI", page_icon="🎓", layout="wide")

st.markdown(
    """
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
.summary {background:linear-gradient(135deg,#1B1F45,#2A1B3D); border-radius:14px; color:#E8EAFF;
  padding:18px 22px; border:1px solid #2B3062;}
.stButton>button {border-radius:999px;}
</style>
""",
    unsafe_allow_html=True,
)

MODULES = {
    "🧭 Case Coach": ("coach", case_coach),
    "🎤 Case Interview Simulator": ("sim", sim),
}
S = st.session_state


def new_session(mod, choice):
    S.session = mod.build_session(choice)
    S.chat, S.touched, S.summary, S.error = [], set(), None, None
    S.t0, S.rated = time.time(), False
    S.key = (mod.__name__, choice)


def send(text, show_user=True):
    session = S.session
    if show_user:
        S.chat.append(("user", text))
    try:
        reply = session.send(text)
    except Exception as e:  # keep the UI alive; show a friendly message
        if show_user:
            S.chat.pop()
        S.error = f"Couldn't reach Gemini ({type(e).__name__}). Wait a few seconds and try again."
        return
    S.error = None
    S.chat.append(("assistant", reply))
    S.touched |= set(common.rubric_refs(reply, session.rubric))


def read_upload(f):
    """Text from an uploaded PDF or image of the student's own draft."""
    data, name = f.getvalue(), f.name.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages).strip()
        return text if len(text) > 50 else llm.transcribe(data, "application/pdf")  # scanned PDF
    mime = "image/png" if name.endswith("png") else "image/jpeg"
    return llm.transcribe(data, mime)


QUICK = {
    "coach": [
        ("🤔 I'm unsure", "I'm unsure about this. Can you help me think about where to start, without giving me the answer?"),
        ("🎯 Why it matters", "Why does this gap matter for the rubric criterion you named?"),
        ("🔁 Rephrase", "Can you rephrase your last question in simpler words?"),
        ("⏭️ Next gap", "I've thought about that. Let's move to the next gap."),
    ],
    "sim": [
        ("🧱 I'll structure now", "Give me a moment: I'll lay out my structure first."),
        ("📊 Ask for data", "Could you share the data I'd need for the next step?"),
        ("📝 Summarise me", "Let me summarise my approach so far: please tell me which criterion is strongest."),
        ("⏭️ Next question", "I'm ready for the next question."),
    ],
}


def transcript_md(label, case):
    out = [f"# PrepAI session: {label} / {case}", f"_{common.today()}_", ""]
    for role, text in S.chat:
        out.append(f"**{'You' if role == 'user' else 'PrepAI'}:**\n\n{text}\n")
    if S.summary:
        out.append(f"---\n**Summary:**\n\n{S.summary}")
    return "\n".join(out)


# ---------- header ----------
st.markdown(
    """<div class="hero"><h1>🎓 PrepAI</h1>
<p>Your case-method coach and interview partner. It asks the questions. You do the thinking.</p>
<span class="badge">🚫 No grades, ever</span><span class="badge">🔒 No login, no personal data stored</span>
<span class="badge">📚 Grounded in faculty files</span></div>""",
    unsafe_allow_html=True,
)

# ---------- sidebar ----------
with st.sidebar:
    st.header("Your session")
    label = st.radio("Module", list(MODULES), label_visibility="collapsed")
    kind, mod = MODULES[label]
    options = case_coach.list_cases() if kind == "coach" else sim.list_prompts()
    choice = st.selectbox("Case" if kind == "coach" else "Interview case", options,
                          format_func=lambda x: x.replace("_", " ").title())
    c1, c2 = st.columns(2)
    restart = c1.button("🔄 New", use_container_width=True)
    finish = c2.button("🏁 End", use_container_width=True, type="primary")
    st.divider()
    if kind == "coach":
        st.caption("💡 **Tips**\n\n- Paste your full draft\n- Answer one question at a time\n- Say *\"I'm unsure\"* if you are")
    else:
        st.caption("💡 **Tips**\n\n- Structure out loud before you compute\n- State assumptions\n- Summarise before you finish")

if not options:
    st.info("No cases found. Add files under knowledge_files/ or case_interview_bank/.")
    st.stop()

if restart or S.get("key") != (mod.__name__, choice):
    new_session(mod, choice)
    if kind == "sim":
        send(sim.KICKOFF, show_user=False)

session = S.session
left, right = st.columns([2.3, 1], gap="large")

# ---------- right: live insights ----------
with right:
    st.subheader("📊 Session insights")
    m1, m2, m3 = st.columns(3)
    m1.metric("Turns", session.turn)
    m2.metric("Gaps" if kind == "coach" else "Notes", len(session.all_gaps) if kind == "coach" else len(S.touched))
    m3.metric("Minutes", int((time.time() - S.t0) // 60))
    st.markdown("**Rubric criteria touched**")
    st.markdown(
        "".join(f'<span class="chip {"on" if rid in S.touched else ""}">{rid} · {t}</span>'
                for rid, t in session.rubric.items()),
        unsafe_allow_html=True,
    )
    if kind == "coach" and session.last_gaps:
        st.markdown("**Open gaps right now**")
        for g in session.last_gaps:
            st.markdown(f'<div class="gap">{g}</div>', unsafe_allow_html=True)
    with st.expander("📋 Rubric"):
        st.markdown(common.latest_file(common.KNOWLEDGE_DIR / choice, "rubric").read_text(encoding="utf-8")
                    if kind == "coach" else common.latest_file(common.BANK_DIR, "rubric").read_text(encoding="utf-8"))
    if kind == "coach":
        with st.expander("📖 Faculty case summary"):
            st.markdown(case_coach.load_case_knowledge(choice)["case_summary"])

# ---------- left: conversation ----------
with left:
    if finish and not S.summary:
        with st.spinner("Wrapping up..."):
            try:
                S.summary = session.end()["summary"] or "Nothing recorded for this session."
            except Exception as e:
                S.error = f"Couldn't finish the summary ({type(e).__name__}). Try End again."
        st.rerun()

    if S.error:
        st.error(S.error)

    if not S.chat:
        if kind == "coach":
            st.markdown(
                """<div style="display:flex;gap:12px;margin-bottom:14px">
<div class="card"><h4>1 · Paste</h4>Drop in your draft case analysis.</div>
<div class="card"><h4>2 · Reflect</h4>Get one sharp question tied to a rubric criterion.</div>
<div class="card"><h4>3 · Improve</h4>Revise your own thinking. The coach never writes it for you.</div></div>""",
                unsafe_allow_html=True,
            )
            sample = next(iter(sorted(Path("test_harness/test_cases").glob(f"{choice}__*.md"))), None)
            st.markdown("**Have it on paper?** Upload your own draft (PDF or photo) and check the text before sending.")
            st.caption("⚠️ Upload only YOUR analysis. Never the licensed case PDF or confidential employer data.")
            up = st.file_uploader("Upload draft", type=["pdf", "png", "jpg", "jpeg"], label_visibility="collapsed")
            if up is not None and S.get("up_id") != (up.name, up.size):
                if up.size > 10 * 1024 * 1024:
                    st.error("File is over 10 MB.")
                else:
                    with st.spinner("Reading your file..."):
                        try:
                            S.draft_prefill = read_upload(up)
                            S.up_id = (up.name, up.size)
                            st.rerun()
                        except Exception as e:
                            st.error(f"Couldn't read that file ({type(e).__name__}). Try pasting the text instead.")
            draft = st.text_area("Your draft case analysis", value=S.get("draft_prefill", ""), height=220,
                                 placeholder="Paste your draft here...")
            st.caption(f"{len(draft.split())} words")
            flags = scan(draft) if draft.strip() else []
            if flags:
                st.warning("Possible identifiers found: " + ", ".join(sorted({f"{l}: {t}" for l, t in flags}))
                           + ". Consider removing them before sending.")
            b1, b2 = st.columns([1, 1])
            if b1.button("🚀 Get coaching", type="primary", disabled=not draft.strip()):
                with st.spinner("Reading your draft..."):
                    send(draft.strip())
                st.rerun()
            if sample and b2.button("✨ Try a sample draft"):
                S.draft_prefill = sample.read_text(encoding="utf-8")
                st.rerun()
        else:
            st.info("Your interviewer is getting ready...")

    for role, text in S.chat:
        with st.chat_message(role, avatar="🧑‍🎓" if role == "user" else "🎓"):
            st.markdown(text)

    if S.summary:
        st.markdown(
            f'<div class="summary"><h3>{"🔓 Gaps still open" if kind == "coach" else "📝 Coaching notes"}</h3>'
            f"{S.summary}</div>",
            unsafe_allow_html=True,
        )
        st.download_button("⬇️ Download transcript", transcript_md(label, choice),
                           file_name=f"prepai_{session.session_id}.md")
        if not S.rated:
            st.markdown("#### How useful was this session?")
            stars = st.feedback("stars")
            comment = st.text_input("One line of feedback (optional, please don't include your name)")
            if st.button("Send feedback", disabled=stars is None):
                common.write_feedback({"date": common.today(), "module": session.module,
                                       "case_name": choice, "session_id": session.session_id,
                                       "rating": stars + 1, "comment": comment.strip()})
                S.rated = True
                st.rerun()
        else:
            st.success("Thanks! Your feedback was recorded.")
    elif S.chat:
        cols = st.columns(len(QUICK[kind]))
        for col, (lab, msg) in zip(cols, QUICK[kind]):
            if col.button(lab, use_container_width=True, key=f"q_{lab}"):
                with st.spinner("Thinking..."):
                    send(msg)
                st.rerun()
        if prompt := st.chat_input("Reply to your coach..." if kind == "coach" else "Think out loud..."):
            with st.spinner("Thinking..."):
                send(prompt)
            st.rerun()

