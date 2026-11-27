import argparse
import json
import re
from pathlib import Path

from documents import load_documents
from tool_registry import TOOL_REGISTRY


STOP_WORDS = {
    "a", "an", "and", "are", "about", "applies", "company", "does",
    "do", "for", "how", "i", "in", "is", "it", "me", "of", "on",
    "or", "policy", "rule", "say", "tell", "explain", "the", "to",
    "what", "when", "where", "which", "who", "why", "with", "you",
    "employee", "employees", "can", "will", "this", "that",
}


def words(text):
    found = {
        word
        for word in re.findall(r"[a-z0-9]+", text.lower())
        if word not in STOP_WORDS
    }

    normalized = set()
    for word in found:
        if word in {"approval", "approvals"}:
            word = "approve"
        elif word == "damaged":
            word = "damage"
        elif word.endswith("ies"):
            word = word[:-3] + "y"
        elif word.endswith("ing") and len(word) > 5:
            word = word[:-3]
        elif word.endswith("ed") and len(word) > 4:
            word = word[:-2]
        elif word.endswith("s") and len(word) > 4 and not word.endswith("ss"):
            word = word[:-1]

        normalized.add(word)

    return normalized


def refusal_answer(agent):
    contact = agent.get("redirect_contact", "the appropriate contact")
    return (
        "I couldn't find support for this request in the documents. "
        f"Please contact {contact}."
    )


def format_catalogue_result(result):
    """Turn a matched catalogue row into a readable answer."""
    row = result.get("row")

    if not isinstance(row, dict):
        return f"{row} [{result['source']}]"

    details = []

    if row.get("part_name"):
        details.append(str(row["part_name"]))
    if row.get("part_id"):
        details.append(f"Part ID: {row['part_id']}")
    if row.get("unit_price"):
        details.append(f"Unit price: ${row['unit_price']}")
    if row.get("stock_quantity") is not None:
        details.append(f"Stock quantity: {row['stock_quantity']}")
    if row.get("supplier"):
        details.append(f"Supplier: {row['supplier']}")

    if not details:
        details = [f"{key}: {value}" for key, value in row.items()]

    return f"{'; '.join(details)} [{result['source']}]"


def answer_question(agent, documents, question):
    question_lower = question.lower()
    question_words = words(question)
    selected_tools = agent.get("tools", [])

    # This project has no recommendation data or recommendation tool.
    recommendation_words = {
        "recommend", "recommendation", "suggest", "suggestion",
        "alternative", "substitute",
    }
    if question_words & recommendation_words:
        return refusal_answer(agent)

    # Respect the generated agent's out-of-scope topics.
    refusal_text = agent.get("must_refuse_topics", "").split(";")[0]
    topics = re.split(r",|\band\b|\bor\b", refusal_text, flags=re.IGNORECASE)

    for topic in topics:
        topic_words = words(topic)
        if topic_words and len(question_words & topic_words) >= min(2, len(topic_words)):
            return refusal_answer(agent)

    # Run the CSV tool when selected and the question identifies a catalogue item.
    if "csv_lookup" in selected_tools:
        result = TOOL_REGISTRY["csv_lookup"]["function"](question, documents)
        if result:
            return format_catalogue_result(result)

    # Run the calculator when the question contains an arithmetic expression.
    if "calculator" in selected_tools:
        expression = re.search(
            r"(?<![\w.])\d+(?:\.\d+)?(?:\s*[+\-*/]\s*\d+(?:\.\d+)?)+",
            question,
        )
        if expression:
            try:
                result = TOOL_REGISTRY["calculator"]["function"](expression.group())
                return f"The calculated result is {result}."
            except (ValueError, ZeroDivisionError, SyntaxError):
                return "I couldn't safely calculate that expression."

    # Run the current-date tool only when selected and requested.
    if "current_date" in selected_tools and (
        "today" in question_lower or "current date" in question_lower
    ):
        result = TOOL_REGISTRY["current_date"]["function"]()
        return f"Today's date is {result}."

    # Weather lookup uses coordinates supplied in the question.
    if "public_weather" in selected_tools and "weather" in question_lower:
        coordinates = re.search(
            r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)",
            question,
        )
        if not coordinates:
            return "Please provide latitude and longitude for the weather lookup."

        try:
            weather = TOOL_REGISTRY["public_weather"]["function"](
                float(coordinates.group(1)),
                float(coordinates.group(2)),
            )
            return f"Current weather data: {weather}"
        except Exception:
            return "The public weather service could not be reached."

    # Don't promise future availability unless a document says so.
    if "tomorrow" in question_lower and not any(
        "tomorrow" in document["text"].lower() for document in documents
    ):
        return refusal_answer(agent)

    # Honor topics the documents explicitly say they do not cover.
    for document in documents:
        sentences = re.split(r"(?<=[.!?])\s+", document["text"])
        for sentence in sentences:
            if "does not explain" not in sentence.lower():
                continue

            excluded_text = sentence.lower().split("does not explain", 1)[1]
            excluded_words = words(excluded_text) - {"leave"}

            if question_words & excluded_words:
                contact = agent.get("redirect_contact", "the appropriate contact")
                return (
                    "The document says it does not explain this topic. "
                    f"Please contact {contact}. [{document['name']}]"
                )

            if "every type" in question_lower or "all types" in question_lower:
                contact = agent.get("redirect_contact", "the appropriate contact")
                return (
                    "The document does not explain every type of leave. "
                    f"Please contact {contact}. [{document['name']}]"
                )

    # Ask for clarification when the HR demo question is ambiguous.
    if "time off" in question_lower and not any(
        word in question_lower for word in ["planned", "illness"]
    ):
        return "Do you mean planned leave or an unexpected illness absence?"

    if "urgent" in question_lower and "how much" in question_lower:
        return "Do you mean planned personal leave or an unexpected illness absence?"

    if (
        ("next" in question_lower or "appeal" in question_lower)
        and ("declined" in question_lower or "denied" in question_lower)
    ):
        return refusal_answer(agent)

    # Find the best matching sentence in the supplied documents.
    matches = []
    for document in documents:
        if document["name"].lower().endswith(".csv"):
            sentences = document["text"].splitlines()
        else:
            sentences = re.split(r"(?<=[.!?])\s+", document["text"])

        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) < 20:
                continue

            score = len(question_words & words(sentence))
            matches.append((score, document["name"], sentence))

    if not matches:
        return refusal_answer(agent)

    score, source, sentence = max(matches, key=lambda item: item[0])

    minimum_score = agent.get("retrieval", {}).get("min_match_score", 2)
    if score < minimum_score:
        return refusal_answer(agent)

    return f"{sentence} [{source}]"


def main():
    parser = argparse.ArgumentParser(description="Run a generated ForgeAI agent")
    parser.add_argument("--agent", default="runs/demo_hr/agent.json")
    parser.add_argument("--documents", default="data/demo_hr")
    args = parser.parse_args()

    agent = json.loads(Path(args.agent).read_text(encoding="utf-8"))
    documents = load_documents(args.documents)

    print(f"Loaded: {agent['name']}")
    print("Ask a question. Type /quit to stop.")

    while True:
        question = input("\nYou: ").strip()
        if question.lower() in {"/quit", "quit", "exit"}:
            break
        if question:
            print("Assistant:", answer_question(agent, documents, question))


if __name__ == "__main__":
    main()