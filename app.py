"""PrepAI prototype UI. Deliberately has no login and no grade/score field."""
import streamlit as st

from modules import case_coach, case_interview_simulator as sim

st.set_page_config(page_title="PrepAI prototype", page_icon="🎓")
st.title("PrepAI prototype")

MODULES = {"Case Coach": case_coach, "Case Interview Simulator": sim}

with st.sidebar:
    module_label = st.selectbox("Module", list(MODULES))
    mod = MODULES[module_label]
    options = case_coach.list_cases() if mod is case_coach else sim.list_prompts()
    choice = st.selectbox("Case" if mod is case_coach else "Case prompt", options)
    st.caption("Coaching only. No grades are given or stored.")
    start = st.button("Start new session")
    end = st.button("End session")

key = (module_label, choice)
if start or st.session_state.get("key") != key:
    st.session_state.key = key
    st.session_state.chat = []
    st.session_state.summary = None
    st.session_state.session = mod.build_session(choice) if choice else None
    st.session_state.started = False

session = st.session_state.session
if session is None:
    st.info("No cases found. Add files under knowledge_files/ or case_interview_bank/.")
    st.stop()

if mod is case_coach and not st.session_state.chat:
    st.write("Paste your draft case analysis below. The coach will ask questions; it will not write or grade it.")

if mod is sim and not st.session_state.started and not st.session_state.summary:
    st.session_state.started = True
    reply = session.send(sim.KICKOFF)
    st.session_state.chat.append(("assistant", reply))

for role, text in st.session_state.chat:
    with st.chat_message(role):
        st.markdown(text)

if st.session_state.summary:
    st.subheader("Gaps still open" if mod is case_coach else "Coaching notes")
    st.markdown(st.session_state.summary or "_Nothing recorded._")
elif end:
    st.session_state.summary = session.end()["summary"]
    st.rerun()
elif text := st.chat_input("Your message"):
    st.session_state.chat.append(("user", text))
    with st.chat_message("user"):
        st.markdown(text)
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            reply = session.send(text)
        st.markdown(reply)
    st.session_state.chat.append(("assistant", reply))
