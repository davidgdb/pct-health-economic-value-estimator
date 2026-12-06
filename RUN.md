# Run the PCT estimator

Needs Python 3.12.

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py

Tests: `python -m pytest -q`. Rebuild charts and reports: `python make.py` (writes into `out/`).
The two-minute click path is in `DEMO.md`.

## Source finder

The page "Source finder" has two steps.

1. Lookup in the validated team sources. Works offline, no setup.
2. AI search. Needs a local model served by Ollama (default `llama3.2:latest` on `http://127.0.0.1:11434`):

       ollama pull llama3.2
       streamlit run app.py

   Other model or address: set `PCT_AI_MODEL` and `PCT_AI_BASE_URL` before starting the app.
   A found value enters the model only after a person ticks the confirm box and clicks "Use this value". "Undo last applied source" takes it out again.

What is tested: the lookup, the reading of pasted text by the local model, the quote check, confirm and undo.
What is not tested yet: a search against the live Europe PMC service with internet on. Steps for that one test are in `MANUAL_TEST.md`.

Draft for a student project, not medical or financial advice.
