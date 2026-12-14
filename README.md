# PCT Health Economic Value Estimator

Draft for a student project, not medical or financial advice.

Hospital-level scenario calculator comparing usual care with procalcitonin (PCT) guided antibiotic stewardship (`input/slides.txt`, `input/Tab_1.txt`). Every default parameter is traced to a team source file (`seen in team file`), flagged if it came from a search summary (`seen in search summary only`), or left empty as `None` when no source exists (`no source found`). Includes a hybrid Source Finder that checks shipped validated sources offline first and then runs bounded Europe PMC plus local `ollama` (or optional keyed REST) literature extraction with code-enforced quote verification and mandatory human confirmation.

## Start here (new teammate)

What it does: you enter hospital numbers (stay days, test price, how often doctors follow the PCT advice). The app shows, per patient and per year, whether PCT testing saves money against usual care, and how sure that is.

Run it (Python 3.12):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The first screen shows the result on top: base case +$46.56 per patient, break-even at 44.6% adherence. The pages, in the order to read them:

1. **Calculator**: the result and the inputs.
2. **Source finder**: find, check and confirm a source for any input.
3. **Charts & Sensitivity**, **Compare & Thresholds**: how the result moves.
4. **Validation**, **Sources**, **Assumptions & Limits**: why you can trust it, and where not to.

Colours and fonts are set in `.streamlit/config.toml` and `ui/style.py`. Check your work with `python -m pytest -q`.

## Quick Start (Offline Ready)

Run all commands from this project folder using Python 3.12 with `streamlit 1.68`, `pandas 3.1`, `numpy`, `plotly 7.2`, `matplotlib 3.11`, `python-pptx 1.0`, `python-docx`, and `pytest 9.2`. No internet connection and no local model server are needed to start the app, view the base case (`+$46.56` USD per patient, `44.6%` break-even adherence), search Step 1 validated sources, or build offline deliverables:

```bash
streamlit run app.py
```

Run syntax, automated unit/smoke/live-local tests, and offline artifact build checks:

```bash
python -m compileall .
python -m pytest -q -x
python make.py
```

## Folder and Module Structure

- `app.py`: Web interface entry point with 7 navigation pages (`Calculator`, `Source finder`, `Charts & Sensitivity`, `Compare & Thresholds`, `Validation`, `Sources`, `Assumptions & Limits`), English/German (`EN`/`DE`) switch, 4-step Guided Demo Tour, and single-disclaimer footer.
- `make.py`: Offline build runner generating static JSON, Markdown, CSV, PNG, `.pptx` slide deck, and `.docx` handover deliverables into `out/` and verifying every artifact is non-empty.
- `engine/`: Pure Python 3.12 package using **only the standard library** (`collections.abc`, `dataclasses`, `html`, `json`, `math`, `os`, `random`, `re`, `time`, `typing`, `urllib`, `xml.etree.ElementTree`):
  - `params.py` and `params_sources.py`: All 22 `ParamSpec` definitions (`PARAMS`), bounds, provenance status constants, and `EXTRA_TRACED_SOURCES`.
  - `presets.py` and `preset_catalog.py`: All 5 source-labelled `PRESETS`, `COST_TABLES`, `STAY_MODES`, `STUDY_ANCHORS`, and `OPEN_CHOICES_SUMMARY`.
  - `model.py` and `types.py`: Per-patient and annual hospital pathway model (`run_model`, `ModelSettings`, `ModelResult`, `AnnualResult`).
  - `breakeven.py`, `sensitivity.py`, `psa.py`, and `thresholds.py`: Piecewise break-even solvers, tornado sensitivity, sweep curves, two-way grids, seeded Monte Carlo simulation, scenario comparison, and flip-threshold solvers.
  - `validation.py`: Mewes et al. (2019) sepsis benchmark rebuild (`build_mewes_validation`) and SAPS 2016 hand-worked check.
  - `source_finder.py` and `guardrails.py`: 70-row offline `VALIDATED_CATALOG`, synonym search, verbatim quote/number verification, plausibility/unit/currency/year guardrails, human confirmation (`STATUS_AI_CONFIRMED`), and `Undo`.
  - `europe_pmc.py`, `ai_http.py`, `ai_ollama.py`, `ai_extract.py`, `ai_agent_tools.py`, `ai_agent.py`, and `ai_search.py`: Sequential Europe PMC search and `fullTextXML` client, local `ollama` `/api/chat` + `/api/tags` + `/api/version` client, bounded 4-step / 8-fetch / 90s literature agent loop, pasted-text extractor, semantic catalog matcher, and optional `GEMINI_API_KEY` grounded search router (`find_value`).
- `reporting/`: Headless Matplotlib PNG and A4 PDF builders (`charts_mpl.py`, `pdf_report.py`), CSV/Markdown exporters (`exports.py`), and `.pptx`/`.docx` builders (`slides_deck.py`, `handover_doc.py`).
- `ui/`: Views (`views_calc.py`, `views_source_finder.py`, `views_analysis.py`, `views_compare.py`, `views_audit.py`), widgets (`widgets_inputs.py`, `widgets_source_finder.py`, `helpers.py`), bilingual labels (`i18n.py`), demo tour (`tour.py`), and Plotly charts (`charts_plotly.py`, `charts_breakeven.py`, `charts_psa_compare.py`).
- `tests/`: Automated `pytest` suite (`test_model.py`, `test_sensitivity_validation.py`, `test_psa_thresholds.py`, `test_make_and_exports.py`, `test_app_smoke.py`, `test_source_finder.py`, `test_ai_providers.py`, `test_ai_agent.py`, `test_ai_live.py`) and sanitized Europe PMC fixtures (`tests/fixtures/`).

## Provenance Status Tags and Hybrid Source Finder Configuration

Every figure carries its source citation and one status tag: `seen in team file`, `seen in search summary only`, `no source found` (kept `None`), `user entered`, `AI-found, not confirmed` (candidate preview only), or `AI-found, confirmed by user, not peer-checked` (applied after human click and carried into `Sources`, CSV, and PDF exports).

Optional environment variables for Step 2 of `Source finder`:
- `PCT_AI_PROVIDER`: `"ollama"` (default) or `"gemini"`.
- `PCT_AI_BASE_URL`: Local `ollama` base URL (default `http://127.0.0.1:11434`, with automatic live fallback check on `http://127.0.0.1:3950`).
- `PCT_AI_MODEL`: Model name (default `llama3.2:latest` for `ollama`, `gemini-2.5-flash` for `gemini`; `qwen4:35b-a3b-q4_K_M` supported as an explicit setting).
- `GEMINI_API_KEY`: Read exclusively from the environment when `PCT_AI_PROVIDER=gemini`; never stored, logged, or echoed. Without it, the tab displays `"External AI search needs GEMINI_API_KEY. Validated sources still work."` and the exact question it would send.

## The 5 Labelled Scenario Presets

1. **`US ICU Sepsis - Cost Table A` (`us_icu_cost_a_task2`, Default Base Case)**: 2017 USD Mewes costs (`input/us_cost_task_2_midterm.txt`), SAPS 2016 `-2.0d` ABX at `53%` adherence (`PARAMS.csv`), Broyles CDI, stay `Off` (`0.0d`) -> **`+$46.56/patient`** (`44.6%` break-even adherence, `$58.97/test`; status `seen in search summary only`).
2. **`US ICU Sepsis - Cost Table B` (`us_icu_cost_b_slide3`)**: Slide 3 hospital cohort 2019 USD costs (`input/slides.txt`: `$174.02` ABX, `$95.81` PCT test, `$3,909.25` CDI) -> **`-$68.46/patient`** (`61.8%` break-even adherence, `$82.12/test`; status `seen in search summary only`).
3. **`US Non-ICU Ward LRTI - Cost Table A` (`us_ward_lrti_cost_a_task2`)**: General ward LRTI (`input/MEWES_paper.txt`: `0.0` ICU days, `4.7d` ProACT ward stay, Schuetz 2018 `-2.4d` ABX locked at `1.0x`, `$56.16` LRTI ABX) -> **`+$67.09/patient`** (`seen in search summary only`).
4. **`US Non-ICU Ward LRTI - Cost Table B` (`us_ward_lrti_cost_b_slide3`)**: Ward LRTI paired with Slide 3 Cost Table B -> **`+$1.15/patient`** (`seen in search summary only`).
5. **`Germany ICU under G-DRG Payment` (`de_icu_drg_tab1`)**: German ICU G-DRG scope (`input/Tab_1.txt`) with `Direct Cash` default and all 6 EUR unit tariffs empty (`None`, `no source found`).

## Built and Automatically Tested vs Untested Without Internet

- **Built and verified by automated checks**: Offline startup (`+$46.56/patient`, `44.6%` break-even with network disabled), all 22 parameters, 5 presets, adherence/CDI/bed-tariff safeguards, Mewes 2019 validation, offline exports (`make.py`), bilingual UI, Guided Demo Tour, Step 1 offline validated Source Finder, Step 2/3 agent/local/keyed-REST guardrails and `AppTest` flows with fake providers, and automatic live local `ollama` extraction and agent tests on `http://127.0.0.1:3950` replaying recorded Europe PMC fixtures (`tests/test_ai_live.py`).
- **Untested in offline automated checks**: Live external internet calls to Europe PMC (`www.ebi.ac.uk`) and `generativelanguage.googleapis.com` (`GEMINI_API_KEY`). Run the one-command, three-click check in `MANUAL_TEST.md` with internet enabled to verify live external search.
