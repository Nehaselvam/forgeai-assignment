from pathlib import Path
import csv
from pypdf import PdfReader


def load_documents(folder):
    documents = []

    for path in Path(folder).iterdir():
        if path.suffix.lower() in {".txt", ".md"}:
            text = path.read_text(encoding="utf-8")

        elif path.suffix.lower() == ".pdf":
            reader = PdfReader(path)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)

        elif path.suffix.lower() == ".csv":
            with path.open(encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))
            text = "\n".join(str(row) for row in rows)

        else:
            continue

        if text.strip():
            documents.append({
                "name": path.name,
                "text": text.strip(),
            })

    return documents