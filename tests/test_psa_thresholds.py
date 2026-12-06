"""Hand-worked unit tests for seeded PSA, flip thresholds, and scenario comparisons.

Every test derives expected figures step by step by hand before checking engine outputs.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import (
    STATUS_SEARCH_ONLY,
    STATUS_TEAM_FILE,
    apply_cost_table,
    compare_scenarios,
    compute_flip_thresholds,
    load_preset,
    run_model,
    run_seeded_psa,
)


def test_flip_thresholds_cost_table_a_and_cpi_scaling() -> None:
    """Verify exact single-parameter zero-net thresholds on Cost Table A and 2025 CPI.

    Hand-worked calculations on us_icu_cost_a_task2 (stay_mode='off', k = 1.0):
    - Base gross saving = $114.26 (ABX) + $180.60352 (CDI) = $294.86352; test cost = $248.30.
    1. adherence_hospital: 0.53 * 248.30 / 294.86352 = 0.4463047853 ('at least', in [0.394, 0.908]).
    2. cost_pct_test: 294.86352 / 5.0 = $58.972704 ('at most', in [27.22, 95.81], search-summary bound).
    3. pct_tests_per_patient: 294.86352 / 49.66 = 5.9376464 tests ('at most', in [3.0, 7.0]).
    4. delta_abx_days_ref: (248.30 - 180.60352) / 57.13 = 67.69648 / 57.13 = 1.1849550 days ('at least').
    5. delta_p_cdi_ref: (248.30 - 114.26) / 11,287.72 = 134.04 / 11,287.72 = 0.01187485 ('at least',
       within_sourced_range is None because PARAMS.csv leaves low bound empty).
    6. delta_icu_days_ref: already net-positive (+$46.56) at 0.0d, so threshold = 0.0d with note
       highlighting post-guard threshold 134.04 / 1,893.15 = 0.071d if >0d pauses CDI.
    7. Under 2025 BLS CPI (580.5 / 475.3 = 1.2213339x): input threshold stays $58.972704 (2017 USD)
       while note cites effective $72.03 ($58.972704 * 580.5 / 475.3 = $72.0254).
    """
    in_a, cfg_a, _ = load_preset("us_icu_cost_a_task2")
    rows = compute_flip_thresholds(in_a, cfg_a)
    by_name = {r.param_name: r for r in rows}

    assert set(by_name.keys()) == {
        "adherence_hospital",
        "cost_pct_test",
        "pct_tests_per_patient",
        "delta_abx_days_ref",
        "delta_p_cdi_ref",
        "delta_icu_days_ref",
    }

    r_adh = by_name["adherence_hospital"]
    assert r_adh.direction == "at least"
    assert r_adh.reachable is True
    assert r_adh.within_sourced_range is True
    assert r_adh.threshold_value == pytest.approx(0.53 * 248.30 / 294.86352, rel=1e-9)

    r_price = by_name["cost_pct_test"]
    assert r_price.direction == "at most"
    assert r_price.threshold_value == pytest.approx(58.972704, abs=1e-6)
    assert r_price.within_sourced_range is True
    assert r_price.status == STATUS_SEARCH_ONLY

    r_tests = by_name["pct_tests_per_patient"]
    assert r_tests.direction == "at most"
    assert r_tests.threshold_value == pytest.approx(294.86352 / 49.66, rel=1e-9)
    assert r_tests.within_sourced_range is True
    assert r_tests.status == STATUS_SEARCH_ONLY

    r_abx = by_name["delta_abx_days_ref"]
    assert r_abx.direction == "at least"
    assert r_abx.threshold_value == pytest.approx(67.69648 / 57.13, rel=1e-9)
    assert r_abx.status == STATUS_TEAM_FILE

    r_cdi = by_name["delta_p_cdi_ref"]
    assert r_cdi.direction == "at least"
    assert r_cdi.threshold_value == pytest.approx(134.04 / 11287.72, rel=1e-9)
    assert r_cdi.within_sourced_range is None

    r_icu = by_name["delta_icu_days_ref"]
    assert r_icu.threshold_value == pytest.approx(0.0, abs=1e-9)
    assert "0.071d" in r_icu.note

    # Substitute each continuous positive threshold back into run_model to verify net == 0.
    for key in (
        "adherence_hospital",
        "cost_pct_test",
        "pct_tests_per_patient",
        "delta_abx_days_ref",
        "delta_p_cdi_ref",
    ):
        th = by_name[key].threshold_value
        assert th is not None
        chk = run_model({**in_a, key: th}, cfg_a)
        assert chk.headline_net_per_patient == pytest.approx(0.0, abs=1e-7)

    cpi_in, cpi_cfg = apply_cost_table(in_a, cfg_a, "cost_table_a_cpi2025")
    cpi_rows = {r.param_name: r for r in compute_flip_thresholds(cpi_in, cpi_cfg)}
    assert cpi_rows["cost_pct_test"].threshold_value == pytest.approx(58.972704, abs=1e-5)
    assert "72.03" in cpi_rows["cost_pct_test"].note


def test_flip_thresholds_cdi_guard_dip_cost_table_b_and_ward_lrti() -> None:
    """Verify CDI stay-guard dip threshold, unreachable CDI on Table B, and Ward LRTI stay row.

    Hand-worked checks:
    1. Custom ICU drop delta_icu_days_ref = 0.05d on Cost Table A:
       - Pauses $180.60352 CDI credit while gaining 0.05 * $1,893.15 = $94.6575 -> net -$39.3825/pt.
       - Active scenario is net-negative, so threshold must NOT be 0.0d; it must solve
         (248.30 - 114.26) / 1,893.15 = 134.04 / 1,893.15 = 0.07080263d (> 0.05d).
    2. Cost Table B (us_icu_cost_b_slide3, net -$68.462):
       - Needed CDI saving = 479.05 - 348.04 = $131.01 -> 131.01 / 3,909.25 = 0.033513 > 0.025 baseline,
         so delta_p_cdi_ref is unreachable (reachable=False, threshold_value=None).
    3. Ward LRTI (us_ward_lrti_cost_a_task2, is_ward_only=True):
       - Emits delta_ward_days_ref instead of delta_icu_days_ref.
    """
    in_a, cfg_a, _ = load_preset("us_icu_cost_a_task2")
    dip_in = {**in_a, "delta_icu_days_ref": 0.05}
    dip_cfg = dataclasses.replace(cfg_a, stay_mode="custom")
    dip_res = run_model(dip_in, dip_cfg)
    assert dip_res.full_cost_diff_net_per_patient == pytest.approx(-39.3825, abs=1e-6)

    dip_rows = {r.param_name: r for r in compute_flip_thresholds(dip_in, dip_cfg)}
    icu_dip = dip_rows["delta_icu_days_ref"]
    assert icu_dip.reachable is True
    assert icu_dip.threshold_value == pytest.approx(134.04 / 1893.15, rel=1e-7)
    assert icu_dip.threshold_value is not None and icu_dip.threshold_value > dip_in["delta_icu_days_ref"]  # type: ignore[operator]
    chk_dip = run_model({**dip_in, "delta_icu_days_ref": icu_dip.threshold_value}, dip_cfg)
    assert chk_dip.full_cost_diff_net_per_patient == pytest.approx(0.0, abs=1e-8)

    in_b, cfg_b, _ = load_preset("us_icu_cost_b_slide3")
    rows_b = {r.param_name: r for r in compute_flip_thresholds(in_b, cfg_b)}
    assert rows_b["delta_p_cdi_ref"].reachable is False
    assert rows_b["delta_p_cdi_ref"].threshold_value is None
    assert rows_b["delta_icu_days_ref"].threshold_value == pytest.approx(131.01 / 1944.06, rel=1e-7)

    in_w, cfg_w, _ = load_preset("us_ward_lrti_cost_a_task2")
    rows_w = {r.param_name: r for r in compute_flip_thresholds(in_w, cfg_w)}
    assert "delta_ward_days_ref" in rows_w
    assert "delta_icu_days_ref" not in rows_w
    assert rows_w["delta_ward_days_ref"].threshold_value == pytest.approx(0.0, abs=1e-9)


def test_compare_scenarios_matched_cross_currency_and_missing_bed_tariffs() -> None:
    """Verify side-by-side preset comparison math and missing-tariff Full Accounting guards.

    Hand-worked checks:
    - Cost Table B (-$68.462) minus Cost Table A (+$46.56352) = -$115.02552/pt.
    - US USD vs Germany EUR (empty) -> same_currency=False, all deltas None.
    - Germany EUR with variable-only tariffs (cost_icu_day=None, cost_ward_day=None):
      Scenario A (25 EUR/test -> +103 EUR cash) vs Scenario B (40 EUR/test -> +28 EUR cash)
      gives delta_b_minus_a_cash_net = -75.00 EUR while delta_b_minus_a_full_net is None.
    """
    cmp_ab = compare_scenarios("us_icu_cost_a_task2", "off", "us_icu_cost_b_slide3", "off")
    assert cmp_ab.same_currency is True
    assert cmp_ab.delta_b_minus_a_full_net == pytest.approx(-68.462 - 46.56352, abs=1e-5)
    assert cmp_ab.delta_b_minus_a_cash_net == pytest.approx(-115.02552, abs=1e-5)
    assert cmp_ab.delta_b_minus_a_bed_days == pytest.approx(0.0, abs=1e-9)

    cmp_cross = compare_scenarios("us_icu_cost_a_task2", "off", "de_icu_drg_tab1", "off")
    assert cmp_cross.same_currency is False
    assert cmp_cross.delta_b_minus_a_full_net is None
    assert cmp_cross.delta_b_minus_a_cash_net is None
    assert cmp_cross.delta_b_minus_a_bed_days is None

    var_eur_a = {"cost_abx_day": 50.0, "cost_pct_test": 25.0, "cost_cdi_case": 8000.0}
    var_eur_b = {"cost_abx_day": 50.0, "cost_pct_test": 40.0, "cost_cdi_case": 8000.0}
    cmp_eur = compare_scenarios(
        "de_icu_drg_tab1",
        "off",
        "de_icu_drg_tab1",
        "off",
        accounting_view="direct_cash",
        extra_overrides_a=var_eur_a,
        extra_overrides_b=var_eur_b,
    )
    assert cmp_eur.same_currency is True
    assert cmp_eur.result_a.full_accounting_available is False
    assert cmp_eur.delta_b_minus_a_cash_net == pytest.approx(-75.0, abs=1e-6)
    assert cmp_eur.delta_b_minus_a_full_net is None


def test_seeded_psa_reproducibility_bounds_and_missing_tariff_guards() -> None:
    """Verify deterministic seeded Monte Carlo draws, fixed anchors, and Balk bound widening."""
    in_a, cfg_a, _ = load_preset("us_icu_cost_a_task2")
    psa_1 = run_seeded_psa(in_a, cfg_a, n_draws=250, seed=123)
    psa_2 = run_seeded_psa(in_a, cfg_a, n_draws=250, seed=123)
    psa_diff = run_seeded_psa(in_a, cfg_a, n_draws=250, seed=999)

    assert psa_1.can_compute is True
    assert psa_1.n_draws == 250
    assert psa_1.draws_headline == psa_2.draws_headline
    assert psa_1.mean_full_net == pytest.approx(psa_2.mean_full_net, abs=1e-12)
    assert psa_1.p05_full_net <= psa_1.p50_full_net <= psa_1.p95_full_net
    assert 0.0 <= psa_1.prob_positive_full <= 1.0
    assert psa_1.mean_full_net != pytest.approx(psa_diff.mean_full_net, abs=1e-3)

    assert "adherence_ref" in psa_1.fixed_without_range
    assert "p_cdi_usual" in psa_1.fixed_without_range
    assert "delta_p_cdi_ref" in psa_1.fixed_without_range
    assert "adherence_hospital" in psa_1.sampled_params
    assert "icu_days_usual" not in psa_1.sampled_params

    psa_fixed_adh = run_seeded_psa(in_a, cfg_a, n_draws=200, seed=123, hold_adherence_fixed=True)
    assert "adherence_hospital" not in psa_fixed_adh.sampled_params
    assert "adherence_hospital" in psa_fixed_adh.fixed_without_range

    assert run_seeded_psa(in_a, cfg_a, n_draws=0, seed=42).can_compute is False

    in_cons, cfg_cons, _ = load_preset("us_icu_cost_a_task2", stay_mode_override="conservative")
    psa_cons = run_seeded_psa(in_cons, cfg_cons, n_draws=200, seed=42)
    assert "delta_ward_days_ref" in psa_cons.widened_to_active_params
    assert "cost_cdi_case" not in psa_cons.sampled_params

    de_in, de_cfg, _ = load_preset("de_icu_drg_tab1", stay_mode_override="conservative")
    de_var = {**de_in, "cost_abx_day": 50.0, "cost_pct_test": 25.0}
    psa_de = run_seeded_psa(de_var, de_cfg, n_draws=100, seed=42)
    assert psa_de.can_compute is True
    assert psa_de.full_accounting_available is False
    assert psa_de.mean_full_net == 0.0
    assert "icu_days_usual" not in psa_de.sampled_params
    assert "ward_days_usual" not in psa_de.sampled_params
