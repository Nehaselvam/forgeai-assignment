# ForgeAI

ForgeAI is a Python project that builds assistants to answer questions using supplied documents. It includes two fictional examples: an HR leave policy and a marine-parts catalogue.

## Setup

Use Python 3.12. Open PowerShell in the project folder and run:

    py -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt

## Run the procurement assistant

Generate or refresh its files and evaluation report:

    python src\forgeai.py --documents data/demo_procurement --run runs/demo_procurement --reuse

Start chatting:

    python src\runner.py --agent runs/demo_procurement/agent.json --documents data/demo_procurement

Type /quit to exit.

## Run the HR assistant

Generate or refresh its files and evaluation report:

    python src\forgeai.py --documents data/demo_hr --run runs/demo_hr --reuse

Start chatting:

    python src\runner.py --agent runs/demo_hr/agent.json --documents data/demo_hr

## Run the web app locally

The browser interface is in app.py. Start it with:

    python -m streamlit run app.py

It lets you choose the procurement or HR demo, ask questions, and see source citations.

## Project folders

- src contains the Python application code.
- data contains the fictional example documents.
- prompts contains prompts for model-assisted generation.
- runs contains generated assistants and evaluation reports.
- app.py is the Streamlit browser interface.

## Limitations

The examples use small fictional document sets and simple retrieval. The evaluation cases are limited and do not guarantee that every answer will be correct. Verify answers against the cited source document.
