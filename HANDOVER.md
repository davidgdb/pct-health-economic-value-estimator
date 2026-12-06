# Developer and Team Handover Guide

Draft for a student project, not medical or financial advice.

This handover guide is written for the software co-developer and the Group 3 project team supporting clinical evidence, hospital cost inputs, and model design (`input/slides.txt#L99-108`, `[seen in team file]`). Every file in this repository stays strictly under 400 lines and contains zero personal names, commercial brand names in prose, secrets, or local filesystem paths.

## 1. Run and Verify Offline in Four Commands

Run syntax, automated tests, and offline build checks from this project folder:

```bash
python -m compileall .
python -m pytest -q -x
python make.py
```

Launch the interactive web app (starts 100% offline on `US ICU Sepsis - Cost Table A` at `+$46.56/patient` and `44.6%` break-even adherence across 7 pages including `Source finder`, English/German labels, and a 4-step Guided Demo Tour):

```bash
streamlit run app.py
```

## 2. How to Merge or Reuse `engine/` Modules

Slide 4 and `Tab_1.txt` specify a clean boundary between the calculation core and the user interface so the team can present the interactive prototype now and optionally expose `engine/` behind a web API later (`input/slides.txt#L93`, `input/Tab_1.txt#L78-80`, `[seen in team file]`).

Every file inside `engine/` uses **only the Python 3.12 standard library** (`__future__`, `collections.abc`, `dataclasses`, `html`, `json`, `math`, `os`, `random`, `re`, `time`, `typing`, `urllib`, `xml.etree.ElementTree`). Zero third-party UI, chart, or dataframe imports exist in `engine/`:

- `params.py` and `params_sources.py`: All 22 frozen `ParamSpec` definitions (`PARAMS`), bounds, units, provenance tags (`STATUS_TEAM_FILE`, `STATUS_SEARCH_ONLY`, `STATUS_NO_SOURCE`, `STATUS_USER_ENTERED`, `STATUS_AI_UNCONFIRMED`, `STATUS_AI_CONFIRMED`), `DISCLAIMER`, and `EXTRA_TRACED_SOURCES`.
- `presets.py` and `preset_catalog.py`: All 5 `ScenarioPreset` configurations (`PRESETS`), `COST_TABLES`, `STAY_MODES`, `STUDY_ANCHORS`, and `OPEN_CHOICES_SUMMARY`.
- `model.py` and `types.py`: Stateless pathway evaluator (`run_model(inputs, settings) -> ModelResult`) separating `direct_cash_net_per_patient` from `full_cost_diff_net_per_patient` and tracking `full_accounting_available`.
- `breakeven.py`, `sensitivity.py`, `psa.py`, `thresholds.py`, and `validation.py`: Piecewise break-even solvers, tornado bars, sweep curves, two-way tables, seeded triangular Monte Carlo (`run_seeded_psa`), side-by-side preset comparison (`compare_scenarios`), zero-net flip thresholds (`compute_flip_thresholds`), and Mewes et al. (2019) validation (`build_mewes_validation`).
- `source_finder.py` and `guardrails.py`: Offline 70-row `VALIDATED_CATALOG`, synonym lookup (`search_validated_sources`), verbatim quote and number verification (`verify_quote_and_number`), plausibility/unit/currency/year checks (`check_candidate_guardrails`), human confirmation (`confirm_ai_candidate`), and `undo_last_confirmation`.
- `europe_pmc.py`, `ai_http.py`, `ai_ollama.py`, `ai_extract.py`, `ai_agent_tools.py`, `ai_agent.py`, and `ai_search.py`: Sequential Europe PMC search and `fullTextXML` passage reader, local `ollama` client and bounded 4-step / 8-fetch / 90s literature agent (`run_literature_agent`), pasted-text extractor (`extract_from_text`), semantic catalog matcher (`semantic_lookup_validated`), and unified `find_value(question, unit, context)` router.

### Three Integration Options for Co-Developers

1. **Use this repository as the complete Python submission**: Keep `engine/`, `ui/`, `reporting/`, `app.py`, `make.py`, and `tests/` together.
2. **Copy `engine/` unchanged into a REST backend**: Because `engine/` has zero third-party dependencies, copying the `engine/` directory works standalone:

```python
from engine import (
    compare_scenarios,
    compute_break_even_summary,
    compute_flip_thresholds,
    find_value,
    load_preset,
    run_model,
    run_seeded_psa,
    search_validated_sources,
)

inputs, settings, meta = load_preset("us_icu_cost_a_task2")
result = run_model(inputs, settings)
be = compute_break_even_summary(inputs, settings)
hits = search_validated_sources(param_name="cost_pct_test", currency="USD")
```

3. **Cherry-pick submodules**: Take `params.py` + `params_sources.py` + `presets.py` + `preset_catalog.py` + `model.py` + `types.py` for deterministic evaluation, or `source_finder.py` + `guardrails.py` + `ai_*.py` + `europe_pmc.py` for the hybrid Source Finder.

## 3. Key Economic and AI Governance Safeguards

1. **Single-application adherence (`k = A / A_ref`) and piecewise break-even (`engine/model.py`, `engine/breakeven.py`)**: Scales trial reductions once, caps savings at baseline resource counts, flags adherence `< 84%` (Malley et al. 2023, `seen in team file`), and solves exact piecewise kinks (`91.31%` at `$95.81/test`).
2. **CDI stay double-count guard and missing bed-tariff guard**: Pauses stay-inclusive `$11,287.72` CDI savings (`input/us_cost_task_2_midterm.txt#L68`, `seen in team file`) whenever stay reduction `> 0`, and withholds Full Accounting totals when EUR bed tariffs are `None`.
3. **Deterministic AI quote, number, link, and confirmation judge (`engine/guardrails.py`, `engine/ai_agent_tools.py`)**: Every external candidate must contain a literal substring quote from an opened source with the numeric value inside that sentence and an app-fetched canonical link. Every empty or failed state tells the user plainly what to do next. Candidates stay `AI-found, not confirmed` until a human clicks `Use this value`, which stamps `AI-found, confirmed by user, not peer-checked` into `Sources`, CSV, and PDF exports with one-click `Undo`.

## 4. Open Team Choices and Built vs Untested Status

- **Open student and supervisor choices (`OPEN_CHOICES_SUMMARY`)**: Setting/country (`US ICU`, `US Ward LRTI`, `Germany ICU G-DRG`), cost table (`Cost Table A` 2017 USD, `Cost Table B` 2019 USD, `2025 BLS CPI` x1.221), trial anchor (`SAPS 2016`, `ADAPT-Sepsis 2025`, `Schuetz 2018`, `ProHOSP 2009`, `ProACT 2018`, `ProRATA 2010`, `Mewes 2019`), stay switch (`Off`, `Conservative`, `Published model`), and accounting view (`Full Accounting` vs `Direct Cash`) are all live presets and switches rather than hardcoded picks.
- **Built and automatically tested**: Core engine, offline startup, 5 presets, exports, bilingual UI, Guided Tour, offline validated Source Finder, mocked AI/agent/guardrail/Undo flows, and automatic live local `ollama` extraction and agent loop on `http://127.0.0.1:3950` with recorded Europe PMC fixtures (`tests/test_ai_live.py`).
- **Untested in offline CI (requires live internet)**: Live external HTTPS calls to Europe PMC and `generativelanguage.googleapis.com` (`GEMINI_API_KEY`); see `MANUAL_TEST.md`, plus primary PDF verification of `seen in search summary only` bounds and Mewes 2019 sub-tables.
