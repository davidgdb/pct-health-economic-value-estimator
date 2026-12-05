# Run the PCT estimator

Needs Python 3.12.

    cd pct-estimator
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py

Tests: `python -m pytest -q`. Rebuild charts and reports: `python make.py` (writes into `out/`).
The two-minute click path is in `DEMO.md`.

Draft for a student project, not medical or financial advice.
