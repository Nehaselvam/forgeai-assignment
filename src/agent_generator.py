import json
from pathlib import Path

from tool_registry import TOOL_REGISTRY


def generate_agent(requirements, documents):
    brief = requirements["brief"].lower()
    document_names = [doc["name"] for doc in documents]

    selected_tools = []

    if any(name.lower().endswith(".csv") for name in document_names):
        selected_tools.append("csv_lookup")

    if any(word in brief for word in ["calculate", "calculation", "total", "sum"]):
        selected_tools.append("calculator")

    if any(word in brief for word in ["weather", "forecast", "temperature"]):
        selected_tools.append("public_weather")

    if any(word in brief for word in ["today", "current date", "what date"]):
        selected_tools.append("current_date")

    tools = [
        name for name in selected_tools
        if name in TOOL_REGISTRY
    ]

    audience = requirements.get("audience") or "the requester"
    tone = requirements.get("tone") or "clear and helpful"
    must_answer = requirements.get("must_answer_topics", "")
    must_refuse = requirements.get("must_refuse_topics", "")

    if "human resources" in brief or "human resources" in must_refuse.lower():
        redirect_contact = "Human Resources"
    else:
        redirect_contact = "the supplier"

    system_prompt = f"""
You are an assistant for {audience}.
Use a {tone} tone.

Answer questions only when the provided documents support the answer.
Do not guess or add facts that are not in the documents.
For supported answers, cite the source document by name.
If the documents do not support an answer, say so clearly and direct the user
to {redirect_contact}.

Topics to answer: {must_answer}
Topics to refuse or redirect: {must_refuse}
""".strip()

    return {
        "name": "ForgeAI generated assistant",
        "system_prompt": system_prompt,
        "documents": document_names,
        "must_answer_topics": must_answer,
        "must_refuse_topics": must_refuse,
        "redirect_contact": redirect_contact,
        "retrieval": {
            "chunk_size": 500,
            "chunk_overlap": 50,
            "top_k": 3,
            "min_match_score": 2,
        },
        "tools": tools,
        "tool_registry": {
            name: TOOL_REGISTRY[name]["description"]
            for name in tools
        },
        "output_contract": {
            "answer": "A clear answer or an explanation that the documents do not say.",
            "sources": "A list of source document names; empty if no source supports the answer.",
        },
    }


def save_agent(agent, output_path):
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(agent, indent=2), encoding="utf-8")
    print(f"Agent definition saved to: {path}")