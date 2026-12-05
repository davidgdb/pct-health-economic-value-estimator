"""Streamlit AppTest smoke tests for Basic, Advanced, presets, i18n, and all tabs."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from engine.params import DISCLAIMER_TEXT

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def _by_key(widgets: object, key: str) -> object:
    for item in widgets:  # type: ignore[attr-defined]
        if item.key == key:
            return item
    raise KeyError(f"Widget with key {key!r} not found")


def test_app_basic_and_all_tabs_render_without_exceptions() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.run()
    assert not at.exception

    info_texts = [el.value for el in at.info]
    assert any(DISCLAIMER_TEXT in txt for txt in info_texts)

    metric_values = [m.value for m in at.metric]
    assert any("46.56" in val for val in metric_values)
    assert any("7,704.75" in val for val in metric_values)
    be_metric = next(m for m in at.metric if m.label == "Break-Even Adherence")
    assert "58.97 USD" in (be_metric.delta or "") and "+58.97" not in (be_metric.delta or "")
    for dl_key in ("dl_csv", "dl_pdf", "dl_pptx", "dl_docx"):
        _by_key(at.download_button, dl_key)
    assert any("Mewes et al. (2019)" in m.value for m in at.markdown)
    assert any("Currently selected preset" in c.value for c in at.caption)


def test_load_demo_hospital_button_populates_500_patients() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.run()
    assert not at.exception

    ann_key = "param_us_icu_cost_a_saps_2016_off_annual_eligible_patients"
    assert _by_key(at.number_input, ann_key).value is None  # type: ignore[attr-defined]
    assert not at.success
    assert any("Annual eligible patients is blank" in el.value for el in at.info)

    demo_btn = _by_key(at.button, "ui_load_demo_hospital")
    assert demo_btn.label == "Load demo hospital (500 patients per year)"  # type: ignore[attr-defined]
    demo_btn.click().run()  # type: ignore[attr-defined]
    assert not at.exception
    assert _by_key(at.number_input, ann_key).value == 500.0  # type: ignore[attr-defined]
    assert any("500 patients/year" in el.value and "23,281.76" in el.value for el in at.success)

    # Switching stay mode and back preserves the hospital annual patient count loaded by the demo button
    _by_key(at.selectbox, "ui_stay_us_icu_cost_a").set_value("conservative").run()  # type: ignore[attr-defined]
    assert not at.exception
    cons_ann_key = "param_us_icu_cost_a_saps_2016_conservative_annual_eligible_patients"
    assert _by_key(at.number_input, cons_ann_key).value == 500.0  # type: ignore[attr-defined]
    assert any("500 patients/year" in el.value and "694,056.00" in el.value for el in at.success)

    # Toggle two-way table metric to direct cash net while conservative stay mode is active
    _by_key(at.radio, "ui_two_way_metric").set_value("cash").run()  # type: ignore[attr-defined]
    assert not at.exception
    _by_key(at.radio, "ui_two_way_metric").set_value("total").run()  # type: ignore[attr-defined]
    assert not at.exception

    _by_key(at.selectbox, "ui_stay_us_icu_cost_a").set_value("off").run()  # type: ignore[attr-defined]
    assert not at.exception
    assert _by_key(at.number_input, ann_key).value == 500.0  # type: ignore[attr-defined]
    assert any("500 patients/year" in el.value and "23,281.76" in el.value for el in at.success)

    # Overriding annual eligible patients to 0.0 persists across stay-mode switches
    _by_key(at.number_input, ann_key).set_value(0.0).run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any("0 patients/year" in el.value for el in at.success)
    _by_key(at.selectbox, "ui_stay_us_icu_cost_a").set_value("conservative").run()  # type: ignore[attr-defined]
    assert _by_key(at.number_input, cons_ann_key).value == 0.0  # type: ignore[attr-defined]
    _by_key(at.selectbox, "ui_stay_us_icu_cost_a").set_value("off").run()  # type: ignore[attr-defined]
    assert _by_key(at.number_input, ann_key).value == 0.0  # type: ignore[attr-defined]

    # Selecting US ICU Cost Table B exercises negative direct cash WMT branch (accounts for paused CDI: 0.067 ICU days / 131.01 USD)
    _by_key(at.selectbox, "ui_preset_id").set_value("us_icu_cost_b").run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any(
        "Stay days if direct cash is negative" in md.value and "0.067 ICU bed-days" in md.value and "131.01 USD" in md.value
        for md in at.markdown
    )


def test_app_advanced_german_cpi_probabilistic_and_language_switch() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.run()
    assert not at.exception

    # In Basic mode on us_icu_cost_a: SAPS allows adherence edits, low adherence (39.4%) triggers CDI-paused ICU WMT gap (0.086d / 163.36 USD)
    saps_adh = _by_key(at.number_input, "pct_us_icu_cost_a_saps_2016_off_adherence_hospital")
    assert saps_adh.disabled is False  # type: ignore[attr-defined]
    saps_adh.set_value(39.4).run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any("0.086 ICU bed-days" in md.value and "163.36 USD" in md.value for md in at.markdown)
    _by_key(at.number_input, "pct_us_icu_cost_a_saps_2016_off_adherence_hospital").set_value(53.0).run()  # type: ignore[attr-defined]
    _by_key(at.selectbox, "ui_study_us_icu_cost_a").set_value("adapt_sepsis_2025").run()  # type: ignore[attr-defined]
    assert not at.exception
    adapt_adh = _by_key(at.number_input, "pct_us_icu_cost_a_adapt_sepsis_2025_off_adherence_hospital")
    assert adapt_adh.disabled is True  # type: ignore[attr-defined]
    _by_key(at.selectbox, "ui_study_us_icu_cost_a").set_value("saps_2016").run()  # type: ignore[attr-defined]

    # Switch to Advanced mode, edit an advanced parameter, toggle Basic -> Advanced, and confirm override persists
    _by_key(at.radio, "ui_input_mode").set_value("Advanced").run()  # type: ignore[attr-defined]
    assert not at.exception
    abx_key = "param_us_icu_cost_a_saps_2016_off_cost_abx_day"
    _by_key(at.number_input, abx_key).set_value(100.0).run()  # type: ignore[attr-defined]
    assert not at.exception
    _by_key(at.radio, "ui_input_mode").set_value("Basic").run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any("+132.30 USD" in m.value for m in at.metric)
    _by_key(at.radio, "ui_input_mode").set_value("Advanced").run()  # type: ignore[attr-defined]
    assert not at.exception
    assert _by_key(at.number_input, abx_key).value == 100.0  # type: ignore[attr-defined]
    _by_key(at.number_input, abx_key).set_value(57.13).run()  # type: ignore[attr-defined]

    # Custom USD PCT test price ($75.00) updates KPI and exercises custom two-way grid column
    pct_price_key = "param_us_icu_cost_a_saps_2016_off_cost_pct_test"
    _by_key(at.number_input, pct_price_key).set_value(75.0).run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any("-80.14 USD" in m.value for m in at.metric)
    _by_key(at.number_input, pct_price_key).set_value(49.66).run()  # type: ignore[attr-defined]

    # Test dynamic unlock when user supplies adherence_ref on ADAPT-Sepsis in Advanced mode
    _by_key(at.selectbox, "ui_study_us_icu_cost_a").set_value("adapt_sepsis_2025").run()  # type: ignore[attr-defined]
    assert not at.exception
    _by_key(at.number_input, "pct_us_icu_cost_a_adapt_sepsis_2025_off_adherence_ref").set_value(53.0).run()  # type: ignore[attr-defined]
    assert not at.exception
    unlocked_adh = _by_key(at.number_input, "pct_us_icu_cost_a_adapt_sepsis_2025_off_adherence_hospital")
    assert unlocked_adh.disabled is False  # type: ignore[attr-defined]
    _by_key(at.selectbox, "ui_study_us_icu_cost_a").set_value("saps_2016").run()  # type: ignore[attr-defined]

    _by_key(at.checkbox, "ui_apply_cpi_2025").set_value(True).run()  # type: ignore[attr-defined]
    assert not at.exception

    # Switch stay mode to Mewes published model
    _by_key(at.selectbox, "ui_stay_us_icu_cost_a").set_value("published_model").run()  # type: ignore[attr-defined]
    assert not at.exception
    info_texts = [el.value for el in at.info]
    assert any("paused while length-of-stay reduction is active" in txt for txt in info_texts)

    # Toggle probabilistic stay-uncertainty option
    _by_key(at.checkbox, "ui_prob_stay").set_value(True).run()  # type: ignore[attr-defined]
    assert not at.exception

    # Switch preset to Germany ICU under G-DRG (missing EUR unit costs)
    _by_key(at.selectbox, "ui_preset_id").set_value("de_icu_gdrg").run()  # type: ignore[attr-defined]
    assert not at.exception
    warning_texts = [el.value for el in at.warning]
    assert any("Unit costs are missing" in txt for txt in warning_texts)

    # Switch back to Basic mode: missing German unit costs remain editable
    _by_key(at.radio, "ui_input_mode").set_value("Basic").run()  # type: ignore[attr-defined]
    assert not at.exception
    num_labels = [n.label for n in at.number_input]
    assert any("Antibiotic cost per day" in lbl for lbl in num_labels)

    # Compare Scenarios tab: USD vs USD with exact B-A delta (+54.22 / +27,110.00), then CPI toggle, adherence slider, and EUR
    _by_key(at.selectbox, "cmp_preset_b").set_value("us_ward_lrti_cost_a").run()  # type: ignore[attr-defined]
    _by_key(at.number_input, "cmp_annual_patients").set_value(500.0).run()  # type: ignore[attr-defined]
    assert not at.exception
    delta_cash_m = next(m for m in at.metric if m.label == "Delta Direct Cash (B - A)")
    assert delta_cash_m.value == "+54.22 USD"
    assert "27,110.00 USD" in (delta_cash_m.delta or "")
    delta_m = next(m for m in at.metric if m.label == "Delta Total Net (B - A)")
    assert delta_m.value == "+54.22 USD"
    assert "27,110.00 USD" in (delta_m.delta or "")
    delta_abx_m = next(m for m in at.metric if m.label == "Delta Antibiotic Days (B - A)")
    assert "+500.0 d" in (delta_abx_m.delta or "")
    _by_key(at.checkbox, "cmp_cpi_a_us_icu_cost_a").set_value(True).run()  # type: ignore[attr-defined]
    assert not at.exception
    delta_cpi_m = next(m for m in at.metric if m.label == "Delta Total Net (B - A)")
    assert delta_cpi_m.value != "+54.22 USD"
    _by_key(at.slider, "cmp_adh_b_us_ward_lrti_cost_a_prohosp_2009").set_value(75.0).run()  # type: ignore[attr-defined]
    assert not at.exception

    _by_key(at.selectbox, "cmp_preset_b").set_value("de_icu_gdrg").run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any("Do not subtract amounts across currencies" in w.value for w in at.warning)
    assert any("Comparison chart hidden" in i.value for i in at.info)

    # Guided tour radio step renders and switches cleanly
    _by_key(at.radio, "ui_tour_step").set_value(2).run()  # type: ignore[attr-defined]
    assert not at.exception

    # Toggle German UI labels while de_icu_gdrg is active + enter annual patients: verify German metrics & banner
    _by_key(at.number_input, "param_de_icu_gdrg_saps_2016_off_annual_eligible_patients").set_value(500.0).run()  # type: ignore[attr-defined]
    _by_key(at.selectbox, "ui_lang").set_value("de").run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any(m.label == "Direkter Netto-Cash / Pat." for m in at.metric)
    assert any(m.value == "Stueckkosten fehlen" for m in at.metric)
    assert any("Direkt-Cash Stueckkosten fehlen" in s.value for s in at.success)


def test_app_cdi_off_ward_wmt_same_preset_compare_and_filled_german_eur() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.run()
    assert not at.exception

    # Uncheck CDI reduction -> direct cash net drops to -134.04 USD
    _by_key(at.checkbox, "ui_include_cdi").set_value(False).run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any("-134.04 USD" in m.value for m in at.metric)
    _by_key(at.checkbox, "ui_include_cdi").set_value(True).run()  # type: ignore[attr-defined]

    # Ward LRTI Cost B at 39.4% adherence triggers ward bed-day WMT bullet (not ICU)
    _by_key(at.selectbox, "ui_preset_id").set_value("us_ward_lrti_cost_b").run()  # type: ignore[attr-defined]
    _by_key(at.number_input, "pct_us_ward_lrti_cost_b_prohosp_2009_off_adherence_hospital").set_value(39.4).run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any(
        "0.194 general ward bed-days" in md.value and "252.52 USD" in md.value
        for md in at.markdown
    )

    # Compare tab: same preset A vs B with 2025 CPI toggled on B produces positive B-A delta
    _by_key(at.selectbox, "cmp_preset_b").set_value("us_icu_cost_a").run()  # type: ignore[attr-defined]
    _by_key(at.checkbox, "cmp_cpi_b_us_icu_cost_a").set_value(True).run()  # type: ignore[attr-defined]
    assert not at.exception
    delta_cpi = next(m for m in at.metric if m.label == "Delta Total Net (B - A)")
    assert delta_cpi.value == "+10.31 USD"

    # Germany ICU G-DRG with all 5 local EUR unit costs entered -> cost_ready EUR outputs (-20.00 EUR, 58.9%, 36.00 EUR)
    _by_key(at.selectbox, "ui_preset_id").set_value("de_icu_gdrg").run()  # type: ignore[attr-defined]
    assert not at.exception
    sig = "de_icu_gdrg_saps_2016_off"
    _by_key(at.number_input, f"param_{sig}_cost_icu_day").set_value(1200.0)  # type: ignore[attr-defined]
    _by_key(at.number_input, f"param_{sig}_cost_ward_day").set_value(700.0)  # type: ignore[attr-defined]
    _by_key(at.number_input, f"param_{sig}_cost_abx_day").set_value(50.0)  # type: ignore[attr-defined]
    _by_key(at.number_input, f"param_{sig}_cost_pct_test").set_value(0.01)  # type: ignore[attr-defined]
    _by_key(at.number_input, f"param_{sig}_cost_cdi_case").set_value(5000.0).run()  # type: ignore[attr-defined]
    assert not at.exception
    _by_key(at.number_input, f"param_{sig}_cost_pct_test").set_value(40.0).run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any("-20.00 EUR" in m.value for m in at.metric)
    be_eur = next(m for m in at.metric if m.label == "Break-Even Adherence")
    assert be_eur.value == "58.9%"
    assert "36.00 EUR" in (be_eur.delta or "")

    # Probabilistic controls (n_runs, seed) & Compare study/stay selectors + US Ward LRTI Cost Table A
    _by_key(at.selectbox, "ui_prob_runs").set_value(200)  # type: ignore[attr-defined]
    _by_key(at.number_input, "ui_prob_seed").set_value(7).run()  # type: ignore[attr-defined]
    assert not at.exception
    _by_key(at.selectbox, "cmp_study_b_us_icu_cost_a").set_value("proact_2018")  # type: ignore[attr-defined]
    _by_key(at.selectbox, "cmp_stay_b_us_icu_cost_a").set_value("conservative").run()  # type: ignore[attr-defined]
    assert not at.exception
    _by_key(at.selectbox, "ui_preset_id").set_value("us_ward_lrti_cost_a").run()  # type: ignore[attr-defined]
    assert not at.exception
    assert any("+100.78 USD" in m.value for m in at.metric)
