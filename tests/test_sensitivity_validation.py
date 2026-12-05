"""Tests for sensitivity analysis, exact piecewise break-even, and validation."""

from __future__ import annotations

import pytest

from engine.model import ModelConfig, run_model
from engine.params import get_default_values
from engine.presets import build_preset_inputs
from engine.sensitivity import (
    break_even_adherence,
    break_even_test_price,
    compute_adherence_curve,
    compute_tornado,
    compute_two_way_grid,
)
from engine.validation import run_all_validations, validate_balk_2017, validate_mewes_2019_sepsis


def test_exact_piecewise_break_even_adherence() -> None:
    base_inputs = get_default_values()
    be_base = break_even_adherence(base_inputs)
    assert be_base.status == "ok"
    assert be_base.adherence == pytest.approx(0.446305, abs=1e-4)

    # At $95.81/test (C_test = $479.05), CDI hits 2.5% cap at A = 82.8125%,
    # so exact piecewise solver continues with abx-only slope to 91.31%.
    high_test = get_default_values()
    high_test["cost_pct_test"] = 95.81
    be_high = break_even_adherence(high_test)
    assert be_high.status == "ok"
    assert be_high.adherence == pytest.approx(0.91313, abs=1e-4)

    # Pure drug-only (CDI off): theoretical break-even is 115.18% (>100%)
    be_no_cdi = break_even_adherence(base_inputs, ModelConfig(include_cdi=False))
    assert be_no_cdi.status == "above_100pct"
    assert be_no_cdi.adherence == pytest.approx(1.15176, abs=1e-4)

    # Blank adherence_hospital still solves break-even adherence and keeps curve cap kinks
    blank_adh = dict(base_inputs)
    blank_adh["adherence_hospital"] = None
    be_blank_adh = break_even_adherence(blank_adh)
    assert be_blank_adh.status == "ok"
    assert be_blank_adh.adherence == pytest.approx(0.446305, abs=1e-4)
    blank_curve = compute_adherence_curve(blank_adh)
    assert any(abs(pt.adherence - 0.828125) < 1e-5 for pt in blank_curve)


def test_break_even_edge_cases_impossible_locked_and_missing() -> None:
    zero_cost = get_default_values()
    zero_cost["cost_pct_test"] = 0.0
    assert break_even_adherence(zero_cost).status == "always_breaks_even"

    zero_tests = get_default_values()
    zero_tests["pct_tests_per_patient"] = 0.0
    assert break_even_adherence(zero_tests).status == "always_breaks_even"

    short_curve = compute_adherence_curve(get_default_values(), steps=1)
    assert len(short_curve) >= 2
    assert short_curve[0].adherence == pytest.approx(0.0)
    assert short_curve[-1].adherence == pytest.approx(1.0)

    impossible = get_default_values()
    impossible["cost_pct_test"] = 500.0  # C_test = $2,500 > max possible capped saving ($682.10)
    be_imp = break_even_adherence(impossible)
    assert be_imp.status == "impossible"
    assert be_imp.adherence is None

    locked = get_default_values()
    locked["adherence_ref"] = None
    assert break_even_adherence(locked).status == "locked_no_a_ref"

    de_inputs, _ = build_preset_inputs("de_icu_gdrg")
    assert break_even_adherence(de_inputs, ModelConfig(currency="EUR")).status == "missing_costs"
    de_filled = dict(de_inputs)
    de_filled.update(
        {
            "cost_icu_day": 1200.0,
            "cost_ward_day": 700.0,
            "cost_abx_day": 50.0,
            "cost_pct_test": 40.0,
            "cost_cdi_case": 5000.0,
        }
    )
    eur_tornado = compute_tornado(de_filled, ModelConfig(currency="EUR"))
    assert all(not b.name.startswith("cost_") for b in eur_tornado)


def test_break_even_test_price_and_sensitivity_structures() -> None:
    base_inputs = get_default_values()
    assert break_even_test_price(base_inputs) == pytest.approx(58.9727, abs=1e-3)
    assert break_even_test_price(base_inputs, direct_cash_only=True) == pytest.approx(58.9727, abs=1e-3)

    # Probe works when cost_pct_test is blank, and returns None when 0 tests
    blank_price = dict(base_inputs)
    blank_price["cost_pct_test"] = None
    assert break_even_test_price(blank_price) == pytest.approx(58.9727, abs=1e-3)
    zero_tests = dict(base_inputs)
    zero_tests["pct_tests_per_patient"] = 0.0
    assert break_even_test_price(zero_tests) is None

    # Non-ICU Ward LRTI preset (icu_days_usual=0.0) and ICU-only pathway (ward_days_usual=0.0)
    ward_inputs, _ = build_preset_inputs("us_ward_lrti_cost_a", stay_mode_id="published_model")
    ward_tornado = compute_tornado(ward_inputs)
    assert all(b.name != "icu_days_usual" for b in ward_tornado)

    no_ward_inputs, _ = build_preset_inputs("us_icu_cost_a", stay_mode_id="published_model")
    no_ward_inputs["ward_days_usual"] = 0.0
    no_ward_tornado = compute_tornado(no_ward_inputs)
    assert all(b.name != "ward_days_usual" for b in no_ward_tornado)

    # Stay mode on separates total vs direct-cash break-even test price
    cons_inputs, _ = build_preset_inputs("us_icu_cost_a", stay_mode_id="conservative")
    assert break_even_test_price(cons_inputs, direct_cash_only=False) > break_even_test_price(
        cons_inputs, direct_cash_only=True
    )

    # Missing unit costs return empty tornado and curve; locked scaling keeps curve flat
    de_inputs, _ = build_preset_inputs("de_icu_gdrg")
    assert compute_tornado(de_inputs, ModelConfig(currency="EUR")) == []
    assert compute_adherence_curve(de_inputs, ModelConfig(currency="EUR")) == []
    locked_curve = compute_adherence_curve(base_inputs, ModelConfig(lock_adherence_scaling=True))
    assert len({round(pt.net_per_patient, 6) for pt in locked_curve}) == 1

    # Non-2017 PCT test bounds (27.22 and 95.81) stay unscaled when CPI 2025 is active
    cpi_tornado = compute_tornado(base_inputs, ModelConfig(apply_cpi_2025=True))
    pct_bar = next(b for b in cpi_tornado if b.name == "cost_pct_test")
    net_at_2722 = pct_bar.net_at_low
    # At $27.22/test (unscaled), lab cost is 5 * 27.22 = 136.10 vs scaled 49.66
    cpi_res = 294.86352 * (580.5 / 475.3) - 5.0 * 27.22
    assert net_at_2722 == pytest.approx(cpi_res, abs=1e-2)
    assert pct_bar.base_value == pytest.approx(49.66 * (580.5 / 475.3), abs=1e-2)
    assert pct_bar.low_value == pytest.approx(27.22, abs=1e-2)
    assert pct_bar.high_value == pytest.approx(95.81, abs=1e-2)

    tornado = compute_tornado(base_inputs)
    assert len(tornado) >= 5
    swings = [b.swing for b in tornado]
    assert swings == sorted(swings, reverse=True)
    # Stay reduction swing (Mewes 3.6 ICU days) is largest
    assert tornado[0].name == "delta_icu_days_ref"
    assert all(b.name != "adherence_ref" for b in tornado)

    wb_inputs, _ = build_preset_inputs("us_ward_lrti_cost_b")
    wb_tornado = compute_tornado(wb_inputs, ModelConfig(allow_cpi_2025=False))
    assert all(b.name != "adherence_ref" for b in wb_tornado)

    # Custom sources dict and one-sided bound (delta_p_cdi_ref has low=None, high=0.016)
    one_sided = dict(base_inputs)
    one_sided["delta_p_cdi_ref"] = 0.01
    custom_src = {"delta_p_cdi_ref": ("Custom trial", "seen in team file")}
    one_sided_tornado = compute_tornado(one_sided, sources=custom_src)
    cdi_bar = next(b for b in one_sided_tornado if b.name == "delta_p_cdi_ref")
    assert cdi_bar.source == "Custom trial"
    assert cdi_bar.low_value == pytest.approx(0.01)
    assert cdi_bar.high_value == pytest.approx(0.016)

    curve = compute_adherence_curve(base_inputs)
    assert len(curve) >= 21
    assert curve[0].adherence == pytest.approx(0.0)
    assert curve[-1].adherence == pytest.approx(1.0)
    assert curve[-1].net_per_patient > curve[0].net_per_patient
    assert any(abs(pt.adherence - 0.828125) < 1e-5 for pt in curve)

    # Tornado with pct_test_price_unscaled_for_cpi=True must keep $27.22/test unscaled
    unscaled_tornado = compute_tornado(
        base_inputs,
        ModelConfig(apply_cpi_2025=True, pct_test_price_unscaled_for_cpi=True),
    )
    unscaled_pct_bar = next(b for b in unscaled_tornado if b.name == "cost_pct_test")
    expected_unscaled_low = 294.86352 * (580.5 / 475.3) - 5.0 * 27.22
    assert unscaled_pct_bar.net_at_low == pytest.approx(expected_unscaled_low, abs=1e-2)
    assert unscaled_pct_bar.base_value == pytest.approx(49.66, abs=1e-2)
    assert "2017 base" in unscaled_pct_bar.unit

    grid = compute_two_way_grid(base_inputs)
    assert len(grid.net_per_patient_rows) == len(grid.adherence_values)
    assert len(grid.net_per_patient_rows[0]) == len(grid.test_prices)
    # Row index 1 is 0.53 adherence, col index 1 is $49.66 -> base net +$46.56352
    assert grid.net_per_patient_rows[1][1] == pytest.approx(46.56352, abs=1e-4)

    grid_cpi = compute_two_way_grid(base_inputs, ModelConfig(apply_cpi_2025=True))
    cpi_mult = 580.5 / 475.3
    assert grid_cpi.test_prices[0] == pytest.approx(27.22)
    assert grid_cpi.test_prices[1] == pytest.approx(round(49.66 * cpi_mult, 2))
    assert grid_cpi.net_per_patient_rows[1][0] == pytest.approx(294.86352 * cpi_mult - 5.0 * 27.22, abs=1e-2)

    be_base = break_even_adherence(base_inputs)
    amr_inputs = dict(base_inputs)
    amr_inputs["p_amr_usual"] = 0.04
    amr_inputs["delta_p_amr_ref"] = 0.01
    be_amr = break_even_adherence(amr_inputs)
    assert be_base.status == "ok" and be_base.adherence is not None
    assert be_amr.status == "ok"
    # Gross at A_ref=0.53: 114.26 + 180.60352 + 309.98 = 604.84352 -> 0.53 * 248.30 / 604.84352 = 0.217575
    assert be_amr.adherence == pytest.approx(0.217575, abs=1e-4)

    # Multi-kink piecewise break-even: AMR caps at 0.53, CDI caps at 0.828125, abx-only reaches $900 test cost
    multi = dict(base_inputs)
    multi["p_amr_usual"] = 0.01
    multi["delta_p_amr_ref"] = 0.01  # caps at A = 0.53 (gross $309.98)
    multi["cost_pct_test"] = 180.0   # C_test = $900.00
    be_multi = break_even_adherence(multi)
    # At A=0.828125: abx=178.53125, cdi=282.193, amr=309.98 -> gross=770.70425; remaining 129.29575 / (114.26/0.53) = +0.59974 -> >100%
    assert be_multi.status == "above_100pct"
    assert be_multi.adherence == pytest.approx(0.828125 + 129.29575 / (114.26 / 0.53), abs=1e-4)


def test_validation_mewes_and_balk_honest_gaps() -> None:
    mewes = validate_mewes_2019_sepsis()
    assert mewes.published_stay_saving == pytest.approx(7704.75)
    assert mewes.engine_stay_saving == pytest.approx(7704.746, abs=1e-3)
    assert mewes.stay_gap_pct is not None and abs(mewes.stay_gap_pct) < 0.01
    assert mewes.engine_total_saving == pytest.approx(7789.5139, abs=1e-2)
    assert mewes.total_gap_abs == pytest.approx(3521.0561, abs=1e-2)
    assert len(mewes.missing_inputs) >= 4

    balk = validate_balk_2017()
    assert balk.published_stay_saving is None
    assert balk.engine_stay_saving == pytest.approx(1522.152, abs=1e-3)
    assert balk.engine_total_saving == pytest.approx(1313.843, abs=1e-2)
    assert balk.total_gap_abs == pytest.approx(1445.157, abs=1e-2)
    assert len(balk.missing_inputs) >= 3
    assert len(run_all_validations()) == 2


def test_hand_worked_slide3_and_ward_lrti_presets() -> None:
    b_inputs, _ = build_preset_inputs("us_icu_cost_b")
    b_res = run_model(b_inputs, ModelConfig(allow_cpi_2025=False))
    assert b_res.department.direct_cash_net_saving == pytest.approx(-68.462, abs=1e-4)
    be_b = break_even_adherence(b_inputs, ModelConfig(allow_cpi_2025=False))
    assert be_b.status == "ok" and be_b.adherence == pytest.approx(0.618389, abs=1e-4)
    assert break_even_test_price(b_inputs, ModelConfig(allow_cpi_2025=False)) == pytest.approx(82.1176, abs=1e-3)

    wa_inputs, _ = build_preset_inputs("us_ward_lrti_cost_a")
    wa_res = run_model(wa_inputs, ModelConfig())
    assert wa_res.usual_arm.icu_days == 0.0
    assert wa_res.department.pharmacy_cash_saving == pytest.approx(168.48, abs=1e-4)
    assert wa_res.department.total_net_cost_difference == pytest.approx(100.78352, abs=1e-4)

    wb_inputs, _ = build_preset_inputs("us_ward_lrti_cost_b")
    wb_res = run_model(wb_inputs, ModelConfig(allow_cpi_2025=False))
    assert wb_res.department.total_net_cost_difference == pytest.approx(105.558, abs=1e-4)

    # Hand-worked ProACT 2018 (-0.05 abx days at 64.8% adherence) and ADAPT-Sepsis 2025 (locked scaling)
    proact_inputs, _ = build_preset_inputs("us_icu_cost_a", study_id="proact_2018", stay_mode_id="off")
    proact_res = run_model(proact_inputs, ModelConfig())
    assert proact_res.department.pharmacy_cash_saving == pytest.approx(2.8565, abs=1e-4)
    assert proact_res.department.total_net_cost_difference == pytest.approx(-64.83998, abs=1e-4)
    be_proact = break_even_adherence(proact_inputs, ModelConfig())
    assert be_proact.status == "ok"
    assert be_proact.adherence == pytest.approx(0.648 * 248.30 / 183.46002, abs=1e-4)

    adapt_inputs, _ = build_preset_inputs("us_icu_cost_a", study_id="adapt_sepsis_2025", stay_mode_id="off")
    adapt_res = run_model(adapt_inputs, ModelConfig(lock_adherence_scaling=True))
    assert adapt_res.department.pharmacy_cash_saving == pytest.approx(50.2744, abs=1e-4)
    assert adapt_res.department.total_net_cost_difference == pytest.approx(-17.42208, abs=1e-4)
    assert break_even_adherence(adapt_inputs, ModelConfig(lock_adherence_scaling=True)).status == "locked_no_a_ref"
    assert break_even_test_price(adapt_inputs, ModelConfig(lock_adherence_scaling=True)) == pytest.approx(46.175584, abs=1e-4)

    # Conservative stay mode pauses CDI and shifts total vs direct-cash break-even test price
    cons_inputs, _ = build_preset_inputs("us_icu_cost_a", stay_mode_id="conservative")
    be_cons = break_even_adherence(cons_inputs, ModelConfig())
    assert be_cons.status == "ok"
    assert be_cons.adherence == pytest.approx(0.53 * 248.30 / 1636.412, abs=1e-4)
    assert break_even_test_price(cons_inputs, ModelConfig(), direct_cash_only=False) == pytest.approx(327.2824, abs=1e-3)
    assert break_even_test_price(cons_inputs, ModelConfig(), direct_cash_only=True) == pytest.approx(22.852, abs=1e-3)
    cons_grid = compute_two_way_grid(cons_inputs, ModelConfig())
    assert cons_grid.net_per_patient_rows[1][1] == pytest.approx(1388.112, abs=1e-4)
    assert cons_grid.direct_cash_net_rows[1][1] == pytest.approx(-134.04, abs=1e-4)

    # Hand-worked Schuetz 2018 (-2.4 abx days) and Mewes 2019 sepsis (-5.83 abx days + published stay)
    schuetz_inputs, _ = build_preset_inputs("us_icu_cost_a", study_id="schuetz_2018", stay_mode_id="off")
    schuetz_res = run_model(schuetz_inputs, ModelConfig(lock_adherence_scaling=True))
    assert schuetz_res.department.pharmacy_cash_saving == pytest.approx(137.112, abs=1e-4)
    assert schuetz_res.department.total_net_cost_difference == pytest.approx(69.41552, abs=1e-4)
    assert break_even_adherence(schuetz_inputs, ModelConfig(lock_adherence_scaling=True)).status == "locked_no_a_ref"
    assert break_even_test_price(schuetz_inputs, ModelConfig(lock_adherence_scaling=True)) == pytest.approx(63.5431, abs=1e-3)

    mewes_inputs, _ = build_preset_inputs("us_icu_cost_a", study_id="mewes_2019_sepsis", stay_mode_id="published_model")
    mewes_res = run_model(mewes_inputs, ModelConfig(lock_adherence_scaling=True))
    assert mewes_res.cdi_status == "suppressed_double_count"
    assert mewes_res.department.direct_cash_net_saving == pytest.approx(84.7679, abs=1e-4)
    assert mewes_res.department.total_net_cost_difference == pytest.approx(7789.5139, abs=1e-4)
    assert break_even_test_price(mewes_inputs, ModelConfig(lock_adherence_scaling=True), direct_cash_only=False) == pytest.approx(1607.5628, abs=1e-3)
    assert break_even_test_price(mewes_inputs, ModelConfig(lock_adherence_scaling=True), direct_cash_only=True) == pytest.approx(66.6136, abs=1e-3)

    # Hand-worked non-ICU negative-cash case: us_ward_lrti_cost_b at 39.4% adherence
    wb_low = dict(wb_inputs)
    wb_low["adherence_hospital"] = 0.394
    wb_low_res = run_model(wb_low, ModelConfig(allow_cpi_2025=False))
    assert wb_low_res.usual_arm.icu_days == 0.0
    assert wb_low_res.department.direct_cash_net_saving == pytest.approx(-225.3765, abs=1e-3)
    non_cdi_gap = float(wb_low_res.department.lab_cost or 0.0) - float(wb_low_res.department.pharmacy_cash_saving or 0.0)
    assert non_cdi_gap == pytest.approx(252.5174, abs=1e-3)
    assert (non_cdi_gap / 1304.75) == pytest.approx(0.1935, abs=1e-3)

    # Zero-effect pathway triggers impossible break-even; tiny EUR test prices stay deduplicated
    no_eff = get_default_values()
    no_eff["delta_abx_days_ref"] = 0.0
    assert break_even_adherence(no_eff, ModelConfig(include_cdi=False)).status == "impossible"

    from engine.presets import build_preset_inputs as _bpi

    for bad_kw in [{"preset_id": "unknown"}, {"preset_id": "us_icu_cost_a", "study_id": "unknown"}, {"preset_id": "us_icu_cost_a", "stay_mode_id": "unknown"}]:
        with pytest.raises(KeyError):
            _bpi(**bad_kw)  # type: ignore[arg-type]

    # Hand-worked CPI-2025 break-even test price, 2019 Cost Table B tornado unit, Ward LRTI tornado, and tiny EUR grid
    base_2017 = get_default_values()
    cpi_mult = 580.5 / 475.3
    expected_be_price_2025 = (294.86352 * cpi_mult) / 5.0
    assert break_even_test_price(base_2017, ModelConfig(apply_cpi_2025=True)) == pytest.approx(expected_be_price_2025, abs=1e-3)
    assert break_even_test_price(
        base_2017, ModelConfig(apply_cpi_2025=True, pct_test_price_unscaled_for_cpi=True)
    ) == pytest.approx(expected_be_price_2025, abs=1e-3)

    b_tor = compute_tornado(b_inputs, ModelConfig(allow_cpi_2025=False))
    b_pct_bar = next(bar for bar in b_tor if bar.name == "cost_pct_test")
    assert "2019 base" in b_pct_bar.unit
    assert b_pct_bar.base_value == pytest.approx(95.81)

    wa_tor = compute_tornado(wa_inputs)
    assert all(bar.name != "icu_days_usual" for bar in wa_tor)
    wa_abx_bar = next(bar for bar in wa_tor if bar.name == "cost_abx_day")
    assert wa_abx_bar.base_value == pytest.approx(56.16)
    assert wa_abx_bar.high_value == pytest.approx(174.02)

    de_tiny_inputs, _ = _bpi("de_icu_gdrg")
    de_tiny_inputs.update(
        {
            "cost_icu_day": 1200.0,
            "cost_ward_day": 700.0,
            "cost_abx_day": 50.0,
            "cost_pct_test": 0.01,
            "cost_cdi_case": 5000.0,
        }
    )
    tiny_grid = compute_two_way_grid(
        de_tiny_inputs,
        ModelConfig(currency="EUR"),
        adherence_values=[0.5, 1.0],
        test_prices=[0.01],
    )
    assert tiny_grid.test_prices == [0.01]
    assert tiny_grid.net_per_patient_rows[0][0] == pytest.approx((180.0 * (0.5 / 0.53)) - 0.05, abs=1e-4)
