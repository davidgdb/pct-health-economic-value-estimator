# PCT Health Economic Value Estimator

Draft for a student project, not medical or financial advice.

This tool compares usual hospital care with procalcitonin (PCT)-guided care from a hospital budget perspective. It separates direct variable cash impacts (lab tests, antibiotic drugs, avoided complications) from bed-day accounting capacity (ICU and ward stays).

## One-Command Run

Run the interactive Streamlit app (supports English and German UI labels):

```bash
streamlit run app.py
```

On first load, `Annual eligible patients` starts blank for real hospital entry. Click `Load demo hospital (500 patients per year)` beside it for a one-click live demo.

Build all static deliverables into `out/` (JSON results, validation report, sources table, PNG charts, executive PDF, PowerPoint slide deck, and Word executive brief):

```bash
python make.py
```

Run the automated test suite:

```bash
pytest -q -x
```

## Folder Structure

- `engine/`: pure-Python calculation core (zero UI, plotting, or network imports).
  - `types.py`: model configuration and result dataclasses (`ModelConfig`, `ModelResult`, `DepartmentBreakdown`, `AnnualResult`).
  - `params.py`: all 22 parameters with units, defaults, low/high bounds, sources, and status labels.
  - `presets.py`: labelled presets for open team choices, clinical study anchors, and length-of-stay switches.
  - `model.py`: per-patient and annual pathway calculation, single adherence scaling, CDI stay double-count guard, CPI price-year guard, and cash vs accounting split.
  - `sensitivity.py` and `tornado.py`: one-way tornado ranges (`tornado.py`), exact piecewise break-even adherence, break-even test price, adherence curve, and two-way grid (`sensitivity.py` re-exports `TornadoBar` and `compute_tornado`).
  - `probabilistic.py`: seeded Monte Carlo simulation across parameters with sourced `[low, high]` ranges.
  - `validation.py`: published study checks against Mewes et al. (2019) and Balk et al. (2017) with exact gaps and missing inputs.
- `reports/`: headless static deliverables.
  - `charts.py`: matplotlib PNG charts (`tornado_<PRESET>.png`, `break_even_<PRESET>.png`, wrapped footer).
  - `pdf_report.py`: one-page executive PDF (`out/executive_summary.pdf`, with English and German support and CPI-aware chart axis for live app exports).
  - `pptx_helpers.py` and `slides_deck.py`: 8-slide PowerPoint presentation (`out/pct_presentation.pptx`).
  - `docx_report.py`: Word executive brief (`out/executive_brief.docx`).
- `ui/`: Streamlit views (`views.py`, `results_view.py`, `tour.py`, `probabilistic_view.py`, `compare.py`, `pages.py`, `exports.py`), English/German labels (`i18n.py`), and interactive Plotly charts (`charts.py`, `charts_compare.py`).
  - `views.py`: preset/study/stay selectors, Basic/Advanced input panels, and the one-click `Load demo hospital (500 patients per year)` button that keeps patient volume across stay switches.
  - `results_view.py`: pathway table, "What Must Be True" (break-even adherence, max test price, antibiotic days needed, setting-aware ICU/ward stay days when cash is negative, Tornado sign-flip drivers), interactive charts with localized hover tooltips and `(2025 CPI-adj.)` axis clarity, and two-way table with a `Total net` vs `Direct cash net` switch (`two_way_test_prices` supports custom USD test prices and deduplicated local prices).
  - `compare.py`: cached side-by-side scenario table, distinct `A:` / `B:` chart legend labels with adherence/CPI badges, B-minus-A delta KPIs (cash, total net, and antibiotic days) with optional annual scaling, and grouped comparison chart.
  - `pages.py`: cached Published Validation benchmarks and Sources & Assumptions table showing active preset units alongside global 2017 defaults.
  - `exports.py`: cached CSV (including `break_even_adherence_status` and annual rows), localized EN/DE one-page PDF, PPTX, and DOCX downloads.
- `app.py`: Streamlit entry point (collapsible 4-step Guided Demo Tour, 4 tabs: Estimator, Compare Scenarios, Published Validation, Sources & Assumptions, plus EN/DE language switch).
- `make.py`: builds all deliverables into `out/` and exits 0 only when all files are written.
- `tests/`: unit, edge-case, probabilistic, validation, provenance, `make.py`, and `streamlit.testing.v1.AppTest` smoke tests.

## Number Traceability

Every default value in `engine/params.py` comes from the team's `PARAMS.csv`, `input/` files, or `params_traced.csv` (excluding rows marked `no source found`). Every number carries its exact source and status (`seen in team file` or `seen in search summary only`) on screen, in `out/sources.csv`, and in CSV exports. Parameters without a verified default (`annual_eligible_patients`, `p_amr_usual`, `delta_p_amr_ref`, and German EUR unit costs) stay blank until the user enters hospital data (or clicks the demo hospital button for patient volume). Seeded probabilistic draws only sample parameters that have sourced `[low, high]` bounds.

## Open Choices (Belong to the Student Team)

All open options are available as labelled presets in the app, the Compare Scenarios tab, and `make.py`:

1. **Country, setting, and cost table:**
   - **US ICU Sepsis - Cost Table A (`us_icu_cost_a`, Recommended):** 2017 USD unit costs from `input/us_cost_task_2_midterm.txt` (single consistent price year, reproduces Mewes stay savings to the penny, optional 2025 CPI adjustment).
   - **US ICU Sepsis - Cost Table B (`us_icu_cost_b`):** 2019 USD unit costs from `input/slides.txt` (Slide 3 / Five Rivers: higher antibiotic and PCT test prices).
   - **US Ward & ED LRTI (`us_ward_lrti_cost_a`, `us_ward_lrti_cost_b`):** non-ICU respiratory pathway using ProHOSP clinical data and Cost Table A or B.
   - **Germany ICU under G-DRG (`de_icu_gdrg`):** original scope from `input/Tab_1.txt`; EUR unit costs stay blank until local hospital tariffs are entered (surfaced directly in Basic mode too).
2. **Clinical study anchor:** SAPS 2016 (recommended default: 2.0 antibiotic days saved at 53% adherence), ADAPT-Sepsis 2025 (-0.88 days), Schuetz 2018 (-2.4 days), ProHOSP 2009 (-3.0 days), ProACT 2018 (-0.05 days), and Mewes 2019 sepsis (-5.83 days).
3. **Length-of-stay switch:** `off` (0.0 days, recommended RCT consensus), `conservative` (Balk 2017 observational: 0.2 ICU + 0.9 derived ward days), or `published_model` (Mewes 2019 assumption: 3.6 ICU + 0.7 ward days).
