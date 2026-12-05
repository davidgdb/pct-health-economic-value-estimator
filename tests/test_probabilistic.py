"""Tests for seeded probabilistic sensitivity analysis (engine/probabilistic.py)."""

from __future__ import annotations

import pytest

from engine.model import ModelConfig
from engine.params import get_default_values
from engine.presets import build_preset_inputs
from engine.probabilistic import run_probabilistic_sensitivity


def test_probabilistic_seed_reproducibility_and_provenance() -> None:
    inputs = get_default_values()
    res1 = run_probabilistic_sensitivity(inputs, ModelConfig(), n_runs=100, seed=42)
    res2 = run_probabilistic_sensitivity(inputs, ModelConfig(), n_runs=100, seed=42)
    res3 = run_probabilistic_sensitivity(inputs, ModelConfig(), n_runs=100, seed=99)

    assert res1.cost_ready is True
    assert res1.n_runs == 100
    assert res1.samples_net == res2.samples_net
    assert res1.net_mean == pytest.approx(res2.net_mean)
    assert res1.samples_net != res3.samples_net

    # Unsourced fields and adherence_ref must never be sampled; stay params fixed unless opted in
    for forbidden in ("annual_eligible_patients", "p_amr_usual", "delta_p_amr_ref", "adherence_ref", "delta_icu_days_ref", "delta_ward_days_ref"):
        assert forbidden not in res1.sampled_params

    assert res1.net_p05 is not None and res1.net_p95 is not None
    assert res1.net_p05 <= res1.net_median <= res1.net_p95  # type: ignore[operator]
    assert res1.prob_cost_saving is not None and 0.0 <= res1.prob_cost_saving <= 1.0


def test_probabilistic_stay_uncertainty_and_edge_cases() -> None:
    inputs = get_default_values()
    with_stay = run_probabilistic_sensitivity(
        inputs,
        ModelConfig(),
        n_runs=80,
        seed=7,
        include_stay_uncertainty=True,
    )
    assert "delta_icu_days_ref" in with_stay.sampled_params
    assert "delta_ward_days_ref" in with_stay.sampled_params
    # Continuous stay draws trigger double-count suppression, so CDI params are not sampled
    assert "p_cdi_usual" not in with_stay.sampled_params
    assert "cost_cdi_case" not in with_stay.sampled_params
    assert with_stay.net_mean is not None and with_stay.cash_net_mean is not None
    assert with_stay.net_mean > with_stay.cash_net_mean

    cdi_off_prob = run_probabilistic_sensitivity(inputs, ModelConfig(include_cdi=False), n_runs=40, seed=7)
    assert "p_cdi_usual" not in cdi_off_prob.sampled_params
    assert "cost_cdi_case" not in cdi_off_prob.sampled_params

    unshielded_stay = run_probabilistic_sensitivity(
        inputs,
        ModelConfig(prevent_cdi_stay_double_count=False),
        n_runs=40,
        seed=7,
        include_stay_uncertainty=True,
    )
    assert "p_cdi_usual" in unshielded_stay.sampled_params
    assert "cost_cdi_case" in unshielded_stay.sampled_params

    de_inputs, _ = build_preset_inputs("de_icu_gdrg")
    de_prob = run_probabilistic_sensitivity(de_inputs, ModelConfig(currency="EUR"), n_runs=50, seed=1)
    assert de_prob.cost_ready is False
    assert de_prob.samples_net == []

    with pytest.raises(ValueError):
        run_probabilistic_sensitivity(inputs, ModelConfig(), n_runs=0, seed=1)


def test_probabilistic_ward_lrti_locked_adherence_amr_and_cpi() -> None:
    ward_inputs, _ = build_preset_inputs("us_ward_lrti_cost_a")
    ward_prob = run_probabilistic_sensitivity(
        ward_inputs, ModelConfig(), n_runs=30, seed=11, include_stay_uncertainty=True
    )
    for unused_icu in ("icu_days_usual", "delta_icu_days_ref", "cost_icu_day"):
        assert unused_icu not in ward_prob.sampled_params
    assert "delta_ward_days_ref" in ward_prob.sampled_params
    assert "0 to 0.7d ward" in ward_prob.note

    locked_inputs, _ = build_preset_inputs("us_icu_cost_a", study_id="adapt_sepsis_2025")
    locked_prob = run_probabilistic_sensitivity(
        locked_inputs, ModelConfig(lock_adherence_scaling=True), n_runs=30, seed=12
    )
    assert "adherence_hospital" not in locked_prob.sampled_params

    amr_inputs = get_default_values()
    amr_inputs["p_amr_usual"] = 0.04
    amr_inputs["delta_p_amr_ref"] = 0.01
    amr_prob = run_probabilistic_sensitivity(amr_inputs, ModelConfig(apply_cpi_2025=True), n_runs=30, seed=13)
    assert "cost_amr_case" in amr_prob.sampled_params
    assert amr_prob.net_mean is not None and amr_prob.net_mean > 0.0
    assert amr_prob.cash_net_p05 is not None and amr_prob.cash_net_p95 is not None
    assert amr_prob.cash_net_p05 <= amr_prob.cash_net_p95

    # Single draw exercises _quantile(n=1); zero_or_missing CDI excludes CDI params; unscaled CPI keeps raw test bounds
    one_draw = run_probabilistic_sensitivity(
        get_default_values(),
        ModelConfig(apply_cpi_2025=True, pct_test_price_unscaled_for_cpi=True),
        n_runs=1,
        seed=5,
    )
    assert one_draw.n_runs == 1
    assert one_draw.net_p05 == one_draw.net_median == one_draw.net_p95

    zero_cdi = get_default_values()
    zero_cdi["p_cdi_usual"] = 0.0
    zero_cdi_prob = run_probabilistic_sensitivity(zero_cdi, ModelConfig(), n_runs=10, seed=5)
    assert "p_cdi_usual" not in zero_cdi_prob.sampled_params
    assert "cost_cdi_case" not in zero_cdi_prob.sampled_params

    # Slide 3 2019 USD preset (allow_cpi_2025=False) and unscaled vs scaled PCT price under 2025 CPI
    b_inputs, _ = build_preset_inputs("us_icu_cost_b")
    b_prob = run_probabilistic_sensitivity(b_inputs, ModelConfig(allow_cpi_2025=False), n_runs=40, seed=42)
    assert b_prob.cost_ready is True and b_prob.net_mean is not None

    scaled_cpi = run_probabilistic_sensitivity(get_default_values(), ModelConfig(apply_cpi_2025=True), n_runs=60, seed=42)
    unscaled_cpi = run_probabilistic_sensitivity(
        get_default_values(),
        ModelConfig(apply_cpi_2025=True, pct_test_price_unscaled_for_cpi=True),
        n_runs=60,
        seed=42,
    )
    assert unscaled_cpi.net_mean is not None and scaled_cpi.net_mean is not None
    assert unscaled_cpi.net_mean > scaled_cpi.net_mean
