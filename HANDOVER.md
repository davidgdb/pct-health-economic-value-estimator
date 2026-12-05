# Developer Handover Guide

Draft for a student project, not medical or financial advice.

This guide is for the second software developer on the team.

## Clean Module Boundaries

The calculation core in `engine/` has zero dependencies on Streamlit, Plotly, Pandas, Matplotlib, python-pptx, or python-docx. You can import `engine` directly into a FastAPI backend, notebook, or CLI without changing a line of model math.

If you only want to take single modules:
- Take `engine/` (`types.py`, `params.py`, `presets.py`, `model.py`, `sensitivity.py`, `tornado.py`, `probabilistic.py`, `validation.py`) if you are building a separate React + FastAPI web app later (the architecture planned in `input/Tab_1.txt` and `input/slides.txt`).
- Take `reports/` (`charts.py`, `pdf_report.py`, `pptx_helpers.py`, `slides_deck.py`, `docx_report.py`) for headless PNG, PDF, PowerPoint, and Word exports outside Streamlit.
- Take `ui/compare.py`, `ui/probabilistic_view.py`, `ui/results_view.py`, `ui/pages.py`, `ui/tour.py`, `ui/i18n.py`, or `ui/exports.py` independently without touching `engine/`. Notice `ui/compare.py`, `ui/results_view.py`, `ui/probabilistic_view.py`, `ui/pages.py`, and `ui/exports.py` use `@st.cache_data` to keep Streamlit reruns fast (`_cached_pdf_bytes` caches per `lang`), `two_way_test_prices` in `ui/results_view.py` formats display-year price columns cleanly, and `ui/exports.py` embeds `out/tornado_<PRESET>.png` and `out/break_even_<PRESET>.png` into the downloaded PPTX when `python make.py` has been run.
- Take `make.py` to batch-generate all preset deliverables into `out/`.

## How to Add or Merge Changes

1. Keep every Python file under 400 lines (`tests/test_provenance_and_make.py` enforces this limit; `reports/slides_deck.py` is currently 390 lines, so split before adding code there).
2. Add new parameters in `engine/params.py` only if they have a verified source and status (`seen in team file` or `seen in search summary only`). Never invent a default or uncertainty range.
3. Add new country or cost-table presets in `engine/presets.py` using `PresetSpec` so open choices remain visible and labelled.
4. Keep `prevent_cdi_stay_double_count=True` when stay reductions are enabled unless you swap in a non-stay CDI unit cost.
5. Keep `allow_cpi_2025=preset.allow_cpi_2025` on `ModelConfig` so 2019 USD presets cannot be scaled by the 2017-to-2025 CPI multiplier.
6. Keep Streamlit widget `key=` attributes stable and independent of `ui/i18n.py` labels so language toggles (`EN` / `DE`) never reset widget state. Note `annual_eligible_patients` syncs across stay/study switches via `shared_annual_eligible_patients` and `_last_ann_sig` in `ui/views.py`, and non-default parameter edits persist across Basic/Advanced toggles via `ui_param_overrides` (with a `1e-5` tolerance so percentage round-trips do not record spurious overrides).
7. After editing, run the three verification commands:
   - `python -m compileall .`
   - `python -m pytest -q -x`
   - `python make.py`

## Open Items for Team Decision

- Confirm with the supervisors whether the final presentation uses `us_icu_cost_a` (2017 USD, optional 2025 CPI), `us_icu_cost_b` (Slide 3, 2019 USD), or `de_icu_gdrg` with hospital-supplied EUR unit costs.
- Ask the industry partner or the hospital lab for the local PCT test reagent + labor price (`cost_pct_test`) and expected annual eligible patient volume (`annual_eligible_patients`).
- Check the full Mewes et al. (2019) PLoS ONE PDF if the team wants to add mechanical ventilation days and blood culture counts to close the remaining gap in `engine/validation.py`.
- Review `out/pct_presentation.pptx` and `out/executive_brief.docx` with the Story and Costs tracks before tonight's hand-in.
