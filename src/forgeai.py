import argparse
import json
from pathlib import Path

from agent_generator import generate_agent, save_agent
from documents import load_documents
from eval_generator import make_eval_cases
from evaluator import evaluate_cases
from groundability import check_groundability
from intake import collect_requirements, save_requirements
from reporting import write_run_reports


def save_scorecard(run_folder, scorecard, iteration=None):
    if iteration is None:
        path = run_folder / "scorecard.json"
    else:
        path = run_folder / f"scorecard_iteration_{iteration}.json"

    path.write_text(json.dumps(scorecard, indent=2), encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description="ForgeAI agent factory")
    parser.add_argument("--documents", default="data/demo_hr")
    parser.add_argument("--run", default="runs/demo_hr")
    parser.add_argument("--reuse", action="store_true")
    args = parser.parse_args()

    documents = load_documents(args.documents)
    if not documents:
        print(f"No readable documents found in {args.documents}")
        return

    print("Documents found:")
    for document in documents:
        print(f"- {document['name']}")

    run_folder = Path(args.run)
    run_folder.mkdir(parents=True, exist_ok=True)
    requirements_path = run_folder / "requirements.json"

    if args.reuse and requirements_path.exists():
        requirements = json.loads(requirements_path.read_text(encoding="utf-8"))
        print(f"\nUsing saved requirements from: {requirements_path}")
    else:
        brief = input("\nDescribe the assistant you want to build: ").strip()
        if not brief:
            print("Please enter a brief and try again.")
            return

        requirements = collect_requirements(
            brief,
            [document["name"] for document in documents],
        )
        save_requirements(requirements, requirements_path)

    groundability = check_groundability(requirements, documents)
    print("\nGroundability check:")
    for result in groundability:
        print(f"- {result['topic']}: {result['status']} - {result['reason']}")

    (run_folder / "groundability.json").write_text(
        json.dumps(groundability, indent=2),
        encoding="utf-8",
    )

    agent = generate_agent(requirements, documents)
    cases = make_eval_cases(requirements, documents)

    (run_folder / "evals.json").write_text(
        json.dumps(cases, indent=2),
        encoding="utf-8",
    )
    print(f"Generated {len(cases)} evaluation cases.")

    iteration_log = {
        "maximum_iterations": 3,
        "iterations": [],
        "remaining_failures": [],
        "stop_reason": "",
    }

    scorecard = evaluate_cases(agent, documents, cases)
    save_scorecard(run_folder, scorecard, iteration=0)

    iteration_log["iterations"].append({
        "iteration": 0,
        "type": "baseline",
        "score_before": None,
        "score_after": scorecard["score_percent"],
        "changes": [],
        "failure_categories": scorecard.get("failure_categories", {}),
    })

    for iteration in range(1, 4):
        failed_cases = [
            case for case in scorecard["cases"] if not case["passed"]
        ]

        if not failed_cases:
            iteration_log["stop_reason"] = (
                "All cases in the generated evaluation set passed."
            )
            break

        failure_categories = set(
            scorecard.get("failure_categories", {}).keys()
        )

        if failure_categories != {"retrieval_miss"}:
            iteration_log["stop_reason"] = (
                "No safe automatic fix is configured for these failure types."
            )
            iteration_log["remaining_failures"] = failed_cases
            break

        retrieval = agent.setdefault("retrieval", {})
        old_threshold = retrieval.get("min_match_score", 2)

        if old_threshold <= 1:
            iteration_log["stop_reason"] = (
                "The retrieval threshold is already at its minimum."
            )
            iteration_log["remaining_failures"] = failed_cases
            break

        before_score = scorecard["score_percent"]
        retrieval["min_match_score"] = old_threshold - 1

        candidate_scorecard = evaluate_cases(agent, documents, cases)
        save_scorecard(run_folder, candidate_scorecard, iteration=iteration)

        if candidate_scorecard["score_percent"] > before_score:
            iteration_log["iterations"].append({
                "iteration": iteration,
                "type": "targeted_fix",
                "score_before": before_score,
                "score_after": candidate_scorecard["score_percent"],
                "changes": [{
                    "field": "retrieval.min_match_score",
                    "from": old_threshold,
                    "to": retrieval["min_match_score"],
                    "why": "Reduced the retrieval threshold to address retrieval misses.",
                    "failures_addressed": sorted(failure_categories),
                }],
                "failure_categories": candidate_scorecard.get(
                    "failure_categories", {}
                ),
            })
            scorecard = candidate_scorecard
            save_agent(agent, run_folder / "agent.json")
        else:
            retrieval["min_match_score"] = old_threshold
            save_agent(agent, run_folder / "agent.json")
            iteration_log["iterations"].append({
                "iteration": iteration,
                "type": "rejected_fix",
                "score_before": before_score,
                "score_after": candidate_scorecard["score_percent"],
                "changes": [{
                    "field": "retrieval.min_match_score",
                    "from": old_threshold,
                    "to": old_threshold - 1,
                    "why": "The candidate change did not improve the evaluation score; it was reverted.",
                    "failures_addressed": sorted(failure_categories),
                }],
                "failure_categories": candidate_scorecard.get(
                    "failure_categories", {}
                ),
            })
            iteration_log["stop_reason"] = (
                "The targeted retrieval change did not improve the score."
            )
            iteration_log["remaining_failures"] = failed_cases
            break

    if not iteration_log["stop_reason"]:
        iteration_log["stop_reason"] = "Reached the three-iteration limit."
        iteration_log["remaining_failures"] = [
            case for case in scorecard["cases"] if not case["passed"]
        ]

    save_agent(agent, run_folder / "agent.json")
    final_scorecard_path = save_scorecard(run_folder, scorecard)
    print(f"Agent definition saved to: {run_folder / 'agent.json'}")
    print(f"Selected tools: {agent['tools'] or 'none'}")
    print(
        f"Evaluation score: {scorecard['passed']}/{scorecard['total']} "
        f"({scorecard['score_percent']}%)"
    )
    print(f"Scorecard saved to: {final_scorecard_path}")

    # Write the honest report, then replace the baseline-only log with the
    # actual iteration history from this run.
    write_run_reports(
        run_folder,
        requirements,
        agent,
        groundability,
        scorecard,
    )
    (run_folder / "iteration_log.json").write_text(
        json.dumps(iteration_log, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()