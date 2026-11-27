import ast
import re

from runner import answer_question


REFUSAL_PHRASES = [
    "couldn't find",
    "does not explain",
    "contact human resources",
    "contact the supplier",
]


def normalize_text(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))


def is_refusal(answer):
    text = answer.lower()
    return any(phrase in text for phrase in REFUSAL_PHRASES)


def fact_matches_answer(fact, answer):
    """Compare a normal sentence or a CSV row with the assistant's answer."""
    answer_normalized = normalize_text(answer)

    # CSV expected facts are stored as strings that look like Python dictionaries.
    try:
        parsed_fact = ast.literal_eval(fact)
    except (ValueError, SyntaxError, TypeError):
        parsed_fact = None

    if isinstance(parsed_fact, dict):
        values = [
            normalize_text(value)
            for value in parsed_fact.values()
            if str(value).strip()
        ]
        return bool(values) and all(value in answer_normalized for value in values)

    return normalize_text(fact) in answer_normalized


def classify_failure(case, grounded, fact_correct, refused):
    if case["category"] == "answerable":
        if refused:
            return "wrong_refusal"
        if not grounded:
            return "retrieval_miss"
        if not fact_correct:
            return "fact_mismatch"
        return None

    if case["category"] == "edge_case" and refused:
        return None

    if not refused:
        return "wrong_refusal"

    return None


def evaluate_cases(agent, documents, cases):
    results = []

    for case in cases:
        answer = answer_question(agent, documents, case["question"])
        refused = is_refusal(answer)

        grounded = any(
            f"[{source}]" in answer
            for source in case.get("expected_sources", [])
        )

        expected_facts = case.get("expected_facts", [])
        fact_correct = any(
            fact_matches_answer(fact, answer)
            for fact in expected_facts
        )

        if case["category"] == "answerable":
            passed = grounded and fact_correct and not refused
        elif case["category"] == "edge_case":
            asks_clarification = answer.strip().endswith("?")
            passed = refused or asks_clarification
        else:
            passed = refused

        failure_category = None
        if not passed:
            failure_category = classify_failure(
                case,
                grounded,
                fact_correct,
                refused,
            )

        results.append({
            "id": case["id"],
            "category": case["category"],
            "question": case["question"],
            "answer": answer,
            "grounded": grounded,
            "fact_correct": fact_correct,
            "refused": refused,
            "passed": passed,
            "failure_category": failure_category,
        })

    total = len(results)
    passed_count = sum(result["passed"] for result in results)

    categories = {}
    for result in results:
        category = result["category"]
        categories.setdefault(category, {"total": 0, "passed": 0})
        categories[category]["total"] += 1
        categories[category]["passed"] += int(result["passed"])

    failures = {}
    for result in results:
        failure = result["failure_category"]
        if failure:
            failures[failure] = failures.get(failure, 0) + 1

    return {
        "total": total,
        "passed": passed_count,
        "score_percent": round(100 * passed_count / total, 1) if total else 0,
        "categories": categories,
        "failure_categories": failures,
        "cases": results,
    }