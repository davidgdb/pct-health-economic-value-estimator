"""Hand-worked unit tests and edge-case tests for engine/model.py."""

from __future__ import annotations

import pytest

from engine.model import ModelConfig, run_model
from engine.params import get_default_values


def test_base_case_matches_hand_worked_model_md() -> None:
    inputs = get_default_values()
    inputs["annual_eligible_patients"] = 500.0
    res = run_model(inputs, ModelConfig())

    assert res.cost_ready is True
    assert res.scaling_factor_k == pytest.approx(1.0)
    assert res.cdi_status == "active"
    assert res.amr_active is False
    assert res.low_adherence_warning is True  # 53% < 84%

    assert res.usual_arm.total_cost == pytest.approx(18085.162, abs=1e-4)
    assert res.pct_arm.total_cost == pytest.approx(18038.59848, abs=1e-4)
    assert res.department.lab_cost == pytest.approx(248.30, abs=1e-4)
    assert res.department.pharmacy_cash_saving == pytest.approx(114.26, abs=1e-4)
    assert res.department.cdi_cash_saving == pytest.approx(180.60352, abs=1e-4)
    assert res.department.bed_day_accounting_value == pytest.approx(0.0)
    assert res.department.direct_cash_net_saving == pytest.approx(46.56352, abs=1e-4)
    assert res.department.total_net_cost_difference == pytest.approx(46.56352, abs=1e-4)

    assert res.annual is not None
    assert res.annual.total_net_cost_difference == pytest.approx(23281.76, abs=1e-2)
    assert res.annual.abx_days_avoided == pytest.approx(1000.0)


def test_low_and_high_adherence_capping() -> None:
    low_inputs = get_default_values()
    low_inputs["adherence_hospital"] = 0.394
    low_res = run_model(low_inputs)
    assert low_res.scaling_factor_k == pytest.approx(0.394 / 0.53)
    assert low_res.department.total_net_cost_difference == pytest.approx(-29.100, abs=1e-2)

    high_inputs = get_default_values()
    high_inputs["adherence_hospital"] = 0.908
    high_res = run_model(high_inputs)
    # CDI drop capped at 0.025 baseline even though (0.908/0.53)*0.016 > 0.025
    assert high_res.delta_cdi_prob == pytest.approx(0.025)
    assert high_res.pct_arm.cdi_prob == pytest.approx(0.0)
    assert high_res.low_adherence_warning is False
    assert high_res.department.total_net_cost_difference == pytest.approx(229.644, abs=1e-2)


def test_adherence_locked_when_a_ref_missing() -> None:
    inputs = get_default_values()
    inputs["adherence_ref"] = None
    inputs["adherence_hospital"] = 0.90
    res = run_model(inputs)
    assert res.adherence_scaling_active is False
    assert res.scaling_factor_k == pytest.approx(1.0)
    assert res.delta_abx_days == pytest.approx(2.0)


def test_cdi_stay_double_count_guard_and_cash_accounting_split() -> None:
    inputs = get_default_values()
    inputs["delta_icu_days_ref"] = 0.2
    inputs["delta_ward_days_ref"] = 0.9
    res = run_model(inputs, ModelConfig(prevent_cdi_stay_double_count=True))
    assert res.cdi_status == "suppressed_double_count"
    assert res.delta_cdi_prob == pytest.approx(0.0)
    assert res.department.cdi_cash_saving == pytest.approx(0.0)
    # Direct cash = 2.0 * 57.13 - 248.30 = -134.04; bed-day accounting = 0.2*1893.15 + 0.9*1270.58 = 1522.152
    assert res.department.direct_cash_net_saving == pytest.approx(-134.04, abs=1e-4)
    assert res.department.bed_day_accounting_value == pytest.approx(1522.152, abs=1e-4)
    assert res.department.total_net_cost_difference == pytest.approx(1388.112, abs=1e-4)

    res_unshielded = run_model(inputs, ModelConfig(prevent_cdi_stay_double_count=False))
    assert res_unshielded.cdi_status == "active"
    assert res_unshielded.delta_cdi_prob == pytest.approx(0.016)


def test_amr_active_only_when_supplied_and_cpi_2025_scaling() -> None:
    inputs = get_default_values()
    inputs["p_amr_usual"] = 0.04
    inputs["delta_p_amr_ref"] = 0.01
    res = run_model(inputs)
    assert res.amr_active is True
    assert res.department.amr_cash_saving == pytest.approx(309.98, abs=1e-4)

    base_cpi = run_model(get_default_values(), ModelConfig(apply_cpi_2025=True))
    assert base_cpi.cpi_multiplier == pytest.approx(580.5 / 475.3)
    assert base_cpi.department.total_net_cost_difference == pytest.approx(56.8696, abs=1e-2)


def test_edge_cases_zero_patients_missing_annual_zero_adherence_and_missing_costs() -> None:
    missing_ann = run_model(get_default_values())
    assert missing_ann.annual is None

    zero_pts = get_default_values()
    zero_pts["annual_eligible_patients"] = 0.0
    zero_pts_res = run_model(zero_pts)
    assert zero_pts_res.annual is not None
    assert zero_pts_res.annual.total_net_cost_difference == pytest.approx(0.0)

    zero_adh = get_default_values()
    zero_adh["adherence_hospital"] = 0.0
    zero_adh_res = run_model(zero_adh)
    assert zero_adh_res.delta_abx_days == pytest.approx(0.0)
    assert zero_adh_res.department.total_net_cost_difference == pytest.approx(-248.30, abs=1e-4)

    de_inputs = get_default_values()
    de_inputs["cost_icu_day"] = None
    de_inputs["cost_pct_test"] = None
    de_res = run_model(de_inputs, ModelConfig(currency="EUR"))
    assert de_res.cost_ready is False
    assert "cost_icu_day" in de_res.missing_cost_inputs
    assert "cost_pct_test" in de_res.missing_cost_inputs
    assert de_res.delta_abx_days == pytest.approx(2.0)
    assert de_res.department.total_net_cost_difference is None


def test_negative_inputs_raise_value_error() -> None:
    bad = get_default_values()
    bad["cost_pct_test"] = -5.0
    with pytest.raises(ValueError):
        run_model(bad)

    for field_name, bad_val in [
        ("icu_days_usual", float("nan")),
        ("ward_days_usual", float("inf")),
        ("p_cdi_usual", 1.2),
        ("delta_p_cdi_ref", 1.1),
        ("adherence_ref", 0.0),
        ("cpi_med_2017", 0.5),
    ]:
        invalid = get_default_values()
        invalid[field_name] = bad_val
        with pytest.raises(ValueError):
            run_model(invalid, ModelConfig(apply_cpi_2025=True))


def test_cpi_guards_and_unscaled_test_price() -> None:
    inputs = get_default_values()
    with pytest.raises(ValueError):
        run_model(inputs, ModelConfig(apply_cpi_2025=True, allow_cpi_2025=False))

    eur_res = run_model(inputs, ModelConfig(currency="EUR", apply_cpi_2025=True))
    assert eur_res.cpi_multiplier == pytest.approx(1.0)
    gbp_res = run_model(inputs, ModelConfig(currency="GBP", apply_cpi_2025=True))
    assert gbp_res.cpi_multiplier == pytest.approx(1.0)

    unscaled = run_model(
        inputs,
        ModelConfig(apply_cpi_2025=True, pct_test_price_unscaled_for_cpi=True),
    )
    assert unscaled.effective_unit_costs["cost_pct_test"] == pytest.approx(49.66)
    assert unscaled.effective_unit_costs["cost_abx_day"] == pytest.approx(57.13 * (580.5 / 475.3))


def test_cdi_off_amr_edge_cases_and_extra_validation() -> None:
    inputs = get_default_values()
    cdi_off = run_model(inputs, ModelConfig(include_cdi=False))
    assert cdi_off.cdi_status == "off_by_user"
    assert cdi_off.delta_cdi_prob == pytest.approx(0.0)
    assert cdi_off.department.cdi_cash_saving == pytest.approx(0.0)
    assert cdi_off.department.total_net_cost_difference == pytest.approx(-134.04, abs=1e-4)

    # Partial AMR inputs stay inactive; active AMR without cost_amr_case marks cost_ready=False
    partial_amr = get_default_values()
    partial_amr["p_amr_usual"] = 0.05
    assert run_model(partial_amr).amr_active is False

    missing_amr_cost = get_default_values()
    missing_amr_cost["p_amr_usual"] = 0.04
    missing_amr_cost["delta_p_amr_ref"] = 0.05  # exceeds baseline -> capped at 0.04
    res_amr_capped = run_model(missing_amr_cost)
    assert res_amr_capped.delta_amr_prob == pytest.approx(0.04)
    assert res_amr_capped.pct_arm.amr_prob == pytest.approx(0.0)

    missing_amr_cost["cost_amr_case"] = None
    res_missing_amr = run_model(missing_amr_cost)
    assert res_missing_amr.cost_ready is False
    assert "cost_amr_case" in res_missing_amr.missing_cost_inputs

    missing_cdi_cost = get_default_values()
    missing_cdi_cost["cost_cdi_case"] = None
    res_missing_cdi = run_model(missing_cdi_cost)
    assert res_missing_cdi.cost_ready is False
    assert "cost_cdi_case" in res_missing_cdi.missing_cost_inputs

    for field_name, bad_val in [
        ("adherence_hospital", -0.1),
        ("adherence_hospital", 1.1),
        ("adherence_hospital", float("nan")),
        ("adherence_ref", 1.1),
        ("p_amr_usual", 1.2),
        ("delta_p_amr_ref", 1.2),
        ("cpi_med_2025", 0.5),
    ]:
        bad = get_default_values()
        bad[field_name] = bad_val
        with pytest.raises(ValueError):
            run_model(bad, ModelConfig(apply_cpi_2025=True))

    # Zero CDI risk gives zero_or_missing; zero ICU days does not require cost_icu_day; missing cpi_2017 falls back to 1.0x
    zero_cdi = get_default_values()
    zero_cdi["p_cdi_usual"] = 0.0
    zero_cdi_res = run_model(zero_cdi)
    assert zero_cdi_res.cdi_status == "zero_or_missing"

    no_icu = get_default_values()
    no_icu["icu_days_usual"] = 0.0
    no_icu["cost_icu_day"] = None
    assert run_model(no_icu).cost_ready is True

    no_cpi_idx = get_default_values()
    no_cpi_idx["cpi_med_2017"] = None
    assert run_model(no_cpi_idx, ModelConfig(apply_cpi_2025=True)).cpi_multiplier == pytest.approx(1.0)

    de_ann = get_default_values()
    de_ann["annual_eligible_patients"] = 500.0
    de_ann["cost_icu_day"] = None
    de_ann_res = run_model(de_ann, ModelConfig(currency="EUR"))
    assert de_ann_res.cost_ready is False
    assert de_ann_res.annual is not None
    assert de_ann_res.annual.abx_days_avoided == pytest.approx(1000.0)
    assert de_ann_res.annual.total_net_cost_difference is None

    for bad_field, bad_val in [
        ("annual_eligible_patients", -1.0),
        ("delta_icu_days_ref", float("nan")),
        ("delta_ward_days_ref", -0.5),
        ("p_cdi_usual", -0.01),
    ]:
        bad_in = get_default_values()
        bad_in[bad_field] = bad_val
        with pytest.raises(ValueError):
            run_model(bad_in)

    # Zero-adherence with stay mode active yields 0 stay/abx savings
    zero_stay_adh = get_default_values()
    zero_stay_adh["delta_icu_days_ref"] = 0.2
    zero_stay_adh["adherence_hospital"] = 0.0
    zero_stay_res = run_model(zero_stay_adh)
    assert zero_stay_res.delta_icu_days == pytest.approx(0.0)
    assert zero_stay_res.delta_cdi_prob == pytest.approx(0.0)
    assert zero_stay_res.department.total_net_cost_difference == pytest.approx(-248.30, abs=1e-4)
