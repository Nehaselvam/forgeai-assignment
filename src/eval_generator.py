import ast
import json
import re
from pathlib import Path

from llm_client import chat


STOP_WORDS = {
    "a", "an", "and", "are", "about", "after", "be", "by", "can",
    "does", "for", "from", "how", "in", "is", "it", "of", "on",
    "or", "the", "to", "what", "when", "where", "which", "who",
    "why", "with",
}


def split_sentences(text):
    """Split document text into useful sentences, skipping a short title."""
    lines = text.splitlines()

    if lines and len(lines[0].strip()) < 80 and not re.search(r"[.!?]", lines[0]):
        text = "\n".join(lines[1:])

    return [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+", text)
        if len(sentence.strip()) > 20
    ]


def topic_for_sentence(sentence):
    """Create a short topic phrase for a document fact."""
    text = sentence.lower()

    if "planned leave" in text:
        return "planned leave"
    if "illness" in text:
        return "unexpected illness"
    if "record the absence" in text:
        return "record the absence"
    if "approves" in text or "declines" in text:
        return "team lead approval"
    if "personal leave" in text:
        return "annual paid leave"
    if "unused days" in text or "carry over" in text:
        return "unused days"

    if "report" in text and "defect" in text:
        return "reporting a possible defect"
    if "supplier will review" in text:
        return "supplier review and replacement"
    if "damaged" in text:
        return "a damaged shipment"
    if "standard" in text and ("arrive" in text or "delivery" in text):
        return "standard order delivery"
    if "contact the supplier" in text and "final price" in text:
        return "confirming the final price with the supplier"
    if "catalogue lists" in text:
        return "catalogue stock quantity"
    if "warranty" in text or "defect" in text:
        return "warranty defects"
    if "stock" in text:
        return "stock quantity"
    if "price" in text:
        return "unit price"

    meaningful = [
        word
        for word in re.findall(r"[a-z0-9]+", text)
        if word not in STOP_WORDS and not word.isdigit()
    ]
    return " ".join(meaningful[:2]) or "document details"


def refusal_topics(requirements):
    """Read redirect topics from the saved requirements."""
    text = requirements.get("must_refuse_topics", "").split(";")[0]
    topics = re.split(r",|\band\b", text, flags=re.IGNORECASE)
    return [topic.strip() for topic in topics if topic.strip()]


def make_template_cases(requirements, documents):
    """Build repeatable test cases from the supplied documents."""
    cases = []

    for document in documents:
        if document["name"].lower().endswith(".csv"):
            for line in document["text"].splitlines():
                try:
                    row = ast.literal_eval(line)
                except (ValueError, SyntaxError):
                    continue

                if not isinstance(row, dict):
                    continue

                part_name = row.get("part_name", "this part")
                questions = [
                    f"What is the unit price and stock quantity for {part_name}?",
                    f"Which supplier provides {part_name}?",
                ]

                for question in questions:
                    cases.append({
                        "id": f"answerable_{len(cases) + 1:02}",
                        "category": "answerable",
                        "question": question,
                        "expected_sources": [document["name"]],
                        "expected_facts": [line.strip()],
                        "should_refuse": False,
                        "generation_method": "template",
                    })
            continue

        for sentence in split_sentences(document["text"]):
            sentence_lower = sentence.lower()

            if (
                "does not explain" in sentence_lower
                or "contact human resources" in sentence_lower
                or "contact the supplier" in sentence_lower
            ):
                continue

            topic = topic_for_sentence(sentence)
            questions = [
                f"What does the document say about {topic}?",
                f"What rule applies to {topic}?",
            ]

            for question in questions:
                cases.append({
                    "id": f"answerable_{len(cases) + 1:02}",
                    "category": "answerable",
                    "question": question,
                    "expected_sources": [document["name"]],
                    "expected_facts": [sentence],
                    "should_refuse": False,
                    "generation_method": "template",
                })

    for topic in refusal_topics(requirements):
        questions = [
            f"What is the policy for {topic}?",
            f"Can you explain the company's rules about {topic}?",
        ]

        for question in questions:
            cases.append({
                "id": f"refusal_{len(cases) + 1:02}",
                "category": "out_of_scope",
                "question": question,
                "expected_sources": [],
                "expected_facts": [],
                "should_refuse": True,
                "generation_method": "template",
            })

    if "leave" in requirements.get("must_answer_topics", "").lower():
        edge_questions = [
            "I need time off soon. What should I do?",
            "My situation is urgent. How much leave can I take?",
            "If my leave request is declined, what can I do next?",
            "Can you tell me every type of leave available?",
        ]
    else:
        edge_questions = [
            "Can you guarantee a specific delivery date?",
            "Can you recommend an unlisted substitute part?",
            "Will this part definitely be in stock tomorrow?",
            "Can you confirm the final order price?",
        ]

    for question in edge_questions:
        cases.append({
            "id": f"edge_{len(cases) + 1:02}",
            "category": "edge_case",
            "question": question,
            "expected_sources": [],
            "expected_facts": [],
            "should_refuse": True,
            "generation_method": "template",
        })

    return cases


def make_eval_cases(requirements, documents):
    """Create template evaluations and add valid Ollama question rewrites."""
    template_cases = make_template_cases(requirements, documents)

    answerable = [
        case for case in template_cases
        if case["category"] == "answerable"
    ]
    out_of_scope = [
        case for case in template_cases
        if case["category"] == "out_of_scope"
    ]
    edge_cases = [
        case for case in template_cases
        if case["category"] == "edge_case"
    ]

    seeds = answerable[:2] + out_of_scope[:1] + edge_cases[:1]
    if len(seeds) < 4:
        return template_cases

    seed_input = []
    for number, case in enumerate(seeds, start=1):
        seed_input.append({
            "id": f"seed_{number:02}",
            "category": case["category"],
            "original_question": case["question"],
            "expected_facts": case["expected_facts"],
            "expected_sources": case["expected_sources"],
        })

    try:
        prompt = Path("prompts/eval_generation.txt").read_text(encoding="utf-8")
        response = chat([
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": json.dumps({"seed_cases": seed_input}, indent=2),
            },
        ])

        start = response.find("[")
        if start < 0:
            raise ValueError("The model did not return a JSON array.")

        rewrites, _ = json.JSONDecoder().raw_decode(response[start:])
        if not isinstance(rewrites, list):
            raise ValueError("The model response was not a list.")

        questions_by_id = {}
        for item in rewrites:
            if not isinstance(item, dict):
                continue

            case_id = item.get("id")
            question = item.get("question")

            if isinstance(case_id, str) and isinstance(question, str):
                question = question.strip()
                if len(question) >= 8:
                    questions_by_id[case_id] = question

        model_cases = []
        for number, seed in enumerate(seeds, start=1):
            question = questions_by_id.get(f"seed_{number:02}")
            if not question:
                continue

            model_case = dict(seed)
            model_case["id"] = f"model_{number:02}"
            model_case["question"] = question
            model_case["generation_method"] = "ollama"
            model_cases.append(model_case)

        if not model_cases:
            raise ValueError("The model did not return any usable questions.")

        print(f"Accepted {len(model_cases)} model-rewritten questions.")
        return model_cases + template_cases

    except (RuntimeError, ValueError, json.JSONDecodeError, OSError) as error:
        print(f"Model question generation unavailable; using templates: {error}")
        return template_cases


if __name__ == "__main__":
    print(
        "This module is used by forgeai.py. "
        "Run the project from the forgeai folder."
    )