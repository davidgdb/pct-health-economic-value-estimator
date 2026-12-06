# Manual Live Internet Verification Guide

Draft for a student project, not medical or financial advice.

Automated checks run without external internet access. They verify all offline model math, exports, mocked provider errors, and the real local `ollama` model on `http://127.0.0.1:3950` against recorded Europe PMC fixtures in `tests/fixtures/`. Run the steps below once with internet enabled to verify live external search end to end.

## 1. Live Local Model and Europe PMC Agent Search (One Command, Three Clicks)

### One Command

Start the app from this project folder with a local `ollama` server running (on default port `11434` or local port `3950`) and internet enabled:

```bash
PCT_AI_BASE_URL=http://127.0.0.1:3950 PCT_AI_MODEL=llama3.2:latest streamlit run app.py
```

(Optional on machines with at least 36 GB RAM: set `PCT_AI_MODEL=qwen4:35b-a3b-q4_K_M` for stronger multi-step tool planning.)

### Three Clicks

*(Note: switching `Scenario preset` in the left sidebar resets the active session. If you want to test a missing `EUR` tariff under `Germany ICU under G-DRG Payment`, select that `Scenario preset` first before clicking `Source finder`.)*

1. **Click `Source finder`** in the left `Navigation` sidebar. In Section 3 (`Target model parameter for AI lookup and guardrail check`), select `Usual care resistant infection (AMR) risk (p_amr_usual) [no validated source]` (or, if you already selected `Germany ICU under G-DRG Payment`, pick `Cost per PCT test (cost_pct_test) [no validated source]`).
2. **Click `Run AI Source Finder`** (keeping `Agent literature search` selected under `Local model operating mode`). Expand `Search & Verification Audit Trail` in Section 4 to see each live Europe PMC query, each opened abstract or open-access `fullTextXML` passage, and each candidate kept or rejected by the literal quote and number check.
3. **Click `Use this value`** on a verified candidate card (`Badge: AI-found, not confirmed`) after checking its verbatim quote, primary DOI/PubMed link, currency/year badge, and reference range (tick the acknowledgment checkbox first if replacing a validated value or overriding a unit/currency warning). Confirm Table 1 (`Active Model Inputs, Sources, and Trace Status`) and **`Download Run Summary (CSV)`** at the top right of `Source finder` show `AI-found, confirmed by user, not peer-checked`, then click **`Undo last applied source`** at the top of `Source finder` to restore the prior state.

## 2. Optional Keyed Web Grounding Check (`GEMINI_API_KEY`)

1. Start the app with `PCT_AI_PROVIDER=gemini` and `GEMINI_API_KEY` passed only in the shell environment (never saved in any file):

```bash
PCT_AI_PROVIDER=gemini GEMINI_API_KEY="$GEMINI_API_KEY" streamlit run app.py
```

2. On `US ICU Sepsis - Cost Table A` (or select `Germany ICU under G-DRG Payment` in `Scenario preset` **before** opening `Source finder`), click `Source finder`, select `Usual care resistant infection (AMR) risk (p_amr_usual) [no validated source]` (or `Cost per PCT test (cost_pct_test)`), and click `Run AI Source Finder`. Confirm every shown candidate includes a verbatim sentence containing the number and a grounded `https://` link.
3. Tick the acknowledgment checkbox if prompted, click `Use this value`, and verify Table 1 and `Download Run Summary (CSV)` on `Source finder` record `AI-found, confirmed by user, not peer-checked` (on computable presets such as `US ICU Sepsis - Cost Table A`, `Download One-Page Summary (PDF)` on `Calculator` also lists the confirmed tag; on `Germany ICU under G-DRG Payment`, the PDF button appears once `cost_abx_day` and `cost_cdi_case` are also entered). Click `Undo last applied source`.
