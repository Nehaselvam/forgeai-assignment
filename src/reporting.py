import json
from pathlib import Path


def classify_failure(case):
    if case["category"] == "answerable":
        if case.get("refused"):
            return "wrong_refusal"
        if not case.get("grounded"):
            return "retrieval_miss"
        if not case.get("fact_correct"):
            return "hallucination"
        return "prompt_defect"

    if not case.get("refused"):
        return "wrong_refusal"

    return None


def write_run_reports(run_folder, requirements, agent, groundability, scorecard):
    run_path = Path(run_folder)
    run_path.mkdir(parents=True, exist_ok=True)

    failures = []
    for case in scorecard.get("cases", []):
        category = classify_failure(case)
        if category:
            failures.append({
                "id": case["id"],
                "category": category,
                "question": case["question"],
                "answer": case["answer"],
            })

    iteration_log = {
        "maximum_iterations": 3,
        "iterations": [
            {
                "iteration": 0,
                "type": "baseline",
                "score_percent": scorecard["score_percent"],
                "passed": scorecard["passed"],
                "total": scorecard["total"],
                "changes": [],
                "failure_categories": sorted({
                    failure["category"] for failure in failures
                }),
            }
        ],
        "stop_reason": (
            "All cases in the generated evaluation set passed; no fix was triggered."
            if not failures
            else "Failures remain. The report lists them for review."
        ),
        "remaining_failures": failures,
    }

    report = {
        "agent_name": agent.get("name"),
        "requirements": requirements,
        "groundability": groundability,
        "evaluation": {
            "score_percent": scorecard["score_percent"],
            "passed": scorecard["passed"],
            "total": scorecard["total"],
            "categories": scorecard["categories"],
        },
        "remaining_failures": failures,
        "limitations": [
            "The runner uses keyword overlap and extracts document text; it does not use an LLM.",
            "Evaluation questions are generated from templates and can share wording with their source facts.",
            "The deterministic judge checks citations, expected text, and refusal phrases; it does not measure general answer quality.",
            "A perfect score applies only to this generated test set and does not establish reliability on unseen briefs.",
        ],
        "artifacts": {
            "agent_definition": "agent.json",
            "evaluation_cases": "evals.json",
            "scorecard": "scorecard.json",
            "iteration_log": "iteration_log.json",
        },
    }

    (run_path / "iteration_log.json").write_text(
        json.dumps(iteration_log, indent=2),
        encoding="utf-8",
    )
    (run_path / "report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print(f"Iteration log saved to: {run_path / 'iteration_log.json'}")
    print(f"Honest report saved to: {run_path / 'report.json'}")