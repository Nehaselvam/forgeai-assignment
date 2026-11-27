import json
from pathlib import Path


def collect_requirements(brief, document_names):
    print("\nA few details for the agent. Press Enter to skip any question.")

    audience = input("Who will use this assistant? ")
    tone = input("What tone should it use? ")
    answer_topics = input("What topics must it answer? ")
    refuse_topics = input("What topics must it refuse or redirect? ")

    requirements = {
        "brief": brief,
        "scope": brief,
        "audience": audience,
        "tone": tone,
        "must_answer_topics": answer_topics,
        "must_refuse_topics": refuse_topics,
        "documents": document_names,
    }

    return requirements


def save_requirements(requirements, output_path):
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(requirements, indent=2),
        encoding="utf-8",
    )
    print(f"\nRequirements saved to: {path}")