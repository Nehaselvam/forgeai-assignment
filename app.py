import json
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from documents import load_documents
from runner import answer_question


DEMOS = {
    "Marine Parts Procurement": {
        "agent": ROOT / "runs" / "demo_procurement" / "agent.json",
        "documents": ROOT / "data" / "demo_procurement",
        "scorecard": ROOT / "runs" / "demo_procurement" / "scorecard.json",
        "description": "Ask about the fictional parts catalogue and supplier terms.",
    },
    "Example Company HR": {
        "agent": ROOT / "runs" / "demo_hr" / "agent.json",
        "documents": ROOT / "data" / "demo_hr",
        "scorecard": ROOT / "runs" / "demo_hr" / "scorecard.json",
        "description": "Ask about the fictional Example Company leave policy.",
    },
}

st.set_page_config(
    page_title="ForgeAI Document Assistant",
    page_icon="📚",
    layout="centered",
)

st.title("ForgeAI Document Assistant")
st.caption(
    "Answers use the selected demo documents and cite their source filename."
)

with st.sidebar:
    st.header("Choose a demo")
    selected_demo = st.selectbox("Assistant", list(DEMOS.keys()))
    st.caption(DEMOS[selected_demo]["description"])

config = DEMOS[selected_demo]

if st.session_state.get("active_demo") != selected_demo:
    st.session_state.active_demo = selected_demo
    st.session_state.messages = []

try:
    agent = json.loads(config["agent"].read_text(encoding="utf-8"))
    documents = load_documents(config["documents"])
except (OSError, json.JSONDecodeError, KeyError) as error:
    st.error(f"Could not load this demo's assistant files: {error}")
    st.stop()

with st.sidebar:
    st.subheader("Available documents")
    for document in documents:
        st.write(f"- {document['name']}")

    if config["scorecard"].exists():
        try:
            scorecard = json.loads(config["scorecard"].read_text(encoding="utf-8"))
            st.subheader("Saved evaluation")
            st.metric(
                "Cases passed",
                f"{scorecard.get('passed', 0)} / {scorecard.get('total', 0)}",
                f"{scorecard.get('score_percent', 0)}%",
            )
            st.caption("Small demo test set; not a guarantee of accuracy.")
        except (OSError, json.JSONDecodeError):
            st.caption("No readable evaluation scorecard was found.")

st.info(
    "These demos use fictional documents. Check the cited source before relying on an answer."
)

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

question = st.chat_input("Ask about the selected documents")
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    answer = answer_question(agent, documents, question)
    st.session_state.messages.append({"role": "assistant", "content": answer})
    with st.chat_message("assistant"):
        st.markdown(answer)
